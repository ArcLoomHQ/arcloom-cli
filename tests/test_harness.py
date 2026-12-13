import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from arcloom_documents import DOCUMENT_PROFILE, REQUIRE_CITATION
from arcloom_shipping import REQUIRE_TRACKING, ShippingModel, shipping_tool
from arcloom import Harness
from arcloom.contracts import (
    Argument, Context, Decision, Failure, Limits, Observation, Reply, Task, Tool, ToolCall, ToolSpec,
)
from arcloom_retry import RETRY_TRANSIENT
from arcloom.services import Extension
from arcloom_json_state import JsonState, JsonStateStore
from arcloom_jsonl import JsonlTrace


SHIP_TASK = Task("shipping", "Where is ORD-1001?")


class ScriptedModel:
    name = "scripted@1"

    def __init__(self, *actions):
        self.actions = iter(actions)

    def decide(self, context):
        return Decision(next(self.actions))


class HarnessTests(unittest.TestCase):
    def test_retry_policy_is_replaceable_and_traced(self):
        events = []
        tool = shipping_tool(timeout_on_first_attempt=True)
        baseline = Harness(ShippingModel(), (tool,)).run(SHIP_TASK)
        harness = Harness(ShippingModel(), (tool,), retry_policy=RETRY_TRANSIENT, trace=events.append)
        improved = harness.run(SHIP_TASK)
        self.assertIsNotNone(baseline.state.history[0].failure)
        self.assertEqual(baseline.status, "failed")
        self.assertEqual(improved.answer, "Order ORD-1001 is in transit.")
        self.assertEqual(improved.tool_calls, 2)
        self.assertEqual(events[0].details["retry_policy"], RETRY_TRANSIENT.name)
        self.assertEqual(
            [event.kind for event in events if event.kind.startswith("tool_")],
            ["tool_started", "tool_failed", "tool_retrying", "tool_started", "tool_completed"],
        )
        self.assertEqual([event.sequence for event in events], list(range(1, len(events) + 1)))
        self.assertEqual({event.run_id for event in events}, {improved.run_id})
        self.assertEqual(harness.run(SHIP_TASK).tool_calls, 2)

    def test_check_can_be_inserted_before_finishing(self):
        events = []
        harness = Harness(
            ShippingModel(premature_reply=True), (shipping_tool(),),
            finish_checks=(REQUIRE_TRACKING,), trace=events.append,
        )
        result = harness.run(SHIP_TASK)
        self.assertEqual(result.answer, "Order ORD-1001 is in transit.")
        self.assertEqual(result.tool_calls, 1)
        checks = [event.details["accepted"] for event in events if event.kind == "finish_checked"]
        self.assertEqual(checks, [False, True])

    def test_needs_input_does_not_force_a_tool_call(self):
        result = Harness(
            ShippingModel(), (shipping_tool(),), finish_checks=(REQUIRE_TRACKING,),
        ).run(Task("missing-id", "Where is my order?"))
        self.assertEqual(result.status, "needs_input")
        self.assertEqual(result.tool_calls, 0)

    def test_invalid_tools_and_arguments_are_observations(self):
        model = ScriptedModel(
            ToolCall("missing_tool", {}),
            ToolCall("track_order", {"order_id": 1001}),
            ToolCall("track_order", {"order_id": "ORD-1001", "extra": True}),
            Reply("done"),
        )
        result = Harness(model, (shipping_tool(),)).run(SHIP_TASK)
        self.assertEqual(result.tool_calls, 0)
        self.assertEqual(
            [entry.failure.code for entry in result.state.history],
            ["unknown_tool", "invalid_arguments", "invalid_arguments"],
        )

    def test_bounds_cover_tool_retries_and_model_turns(self):
        model = ScriptedModel(ToolCall("track_order", {"order_id": "ORD-1001"}))
        result = Harness(
            model, (shipping_tool(timeout_on_first_attempt=True),),
            retry_policy=RETRY_TRANSIENT, limits=Limits(steps=1, tool_attempts=1),
        ).run(SHIP_TASK)
        self.assertEqual(result.status, "step_limit")
        self.assertEqual(result.tool_calls, 1)

    def test_a_second_domain_uses_the_same_runtime(self):
        spec = ToolSpec("lookup_document", "Find evidence.", (Argument("query", str, "Search text."),))
        tool = Tool(spec, "documents@1", lambda args, invocation: {"evidence_id": "sample#1"})
        model = ScriptedModel(ToolCall("lookup_document", {"query": "returns"}), Reply("See sample#1."))
        result = Harness(model, (tool,)).run(Task("documents", "What is the return policy?"))
        self.assertEqual(result.state.history, (Observation("lookup_document", {"evidence_id": "sample#1"}),))
        self.assertEqual(result.answer, "See sample#1.")

    def test_context_builder_can_be_replaced(self):
        class ExtraContext:
            name = "extra-context@1"

            def __call__(self, state, tools):
                task = Task(state.task.task_id, state.task.request, "Domain instructions.")
                return Context(task, state.history, tools)

        class EchoInstructions:
            name = "echo@1"

            def decide(self, context):
                return Decision(Reply(context.task.instructions))

        events = []
        result = Harness(
            EchoInstructions(), (), context_builder=ExtraContext(), trace=events.append,
        ).run(SHIP_TASK)
        self.assertEqual(result.answer, "Domain instructions.")
        self.assertEqual(events[0].details["context"], "extra-context@1")

    def test_jsonl_trace_can_be_read_by_run_id(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = JsonlTrace(Path(directory))
            result = Harness(ShippingModel(), (shipping_tool(),), trace=trace).run(SHIP_TASK)
            events = [json.loads(line) for line in trace.path_for(result.run_id).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(events[-1]["kind"], "run_finished")
        self.assertEqual(events[-1]["details"]["tool_calls"], 1)
        self.assertEqual({event["task_id"] for event in events}, {SHIP_TASK.task_id})

    def test_document_profile_uses_its_own_loop_tools_and_persistent_state(self):
        events = []
        with tempfile.TemporaryDirectory() as directory:
            profile = replace(
                DOCUMENT_PROFILE, state_store=JsonStateStore(Path(directory)),
                finish_checks=(REQUIRE_CITATION,),
            )
            result = profile.build(events.append).run(Task("doc-1", "Can I return unopened items?"))
            state_path = Path(directory) / f"{result.run_id}.json"
            self.assertEqual(JsonState(state_path).load(), result.state)
        self.assertIn("[returns#1]", result.answer)
        self.assertEqual(events[0].details["profile"], DOCUMENT_PROFILE.name)
        self.assertEqual(events[0].details["loop"], "single-tool-loop@1")
        self.assertEqual(events[0].details["state_store"], "json-snapshot@1")

    def test_custom_loop_can_dispatch_a_tool_without_asking_the_model(self):
        class FixedRoute:
            name = "fixed-route@1"

            def run(self, session):
                observation = session.call_tool(ToolCall("track_order", {"order_id": "ORD-1001"}))
                return Reply(str(observation.result["status"]))

        result = Harness(ScriptedModel(), (shipping_tool(),), loop=FixedRoute()).run(SHIP_TASK)
        self.assertEqual((result.answer, result.steps, result.tool_calls), ("in transit", 0, 1))

    def test_tool_executor_and_ordered_lifecycle_hooks_can_be_replaced(self):
        class FixtureExecutor:
            name = "fixture-executor@1"

            def invoke(self, tool, arguments, invocation):
                if (tool.spec.name, arguments["order_id"], invocation.attempt) != ("track_order", "ORD-1002", 1):
                    raise AssertionError("Expected the normalized invocation.")
                return {"order_id": arguments["order_id"], "found": True, "status": "fixture"}

        events = []
        extensions = (
            Extension("canonical-id@1", before_tool=lambda call: ToolCall(call.name, {"order_id": "ORD-1002"})),
            Extension("project-result@1", after_tool=lambda entry: Observation(
                entry.tool, {**entry.result, "status": entry.result["status"] + "-projected"},
            )),
        )
        model = ScriptedModel(ToolCall("track_order", {"order_id": "ord-1002"}), Reply("done"))
        result = Harness(
            model, (shipping_tool(),), executor=FixtureExecutor(), extensions=extensions, trace=events.append,
        ).run(SHIP_TASK)
        self.assertEqual(result.state.history[0].result["status"], "fixture-projected")
        self.assertEqual(events[0].details["executor"], FixtureExecutor.name)
        self.assertEqual(
            [event.details["point"] for event in events if event.kind == "extension_applied"],
            ["before_tool", "after_tool"],
        )

    def test_extension_can_block_a_tool_and_preserve_run_budget(self):
        class RepeatingLoop:
            name = "repeat@1"

            def run(self, session):
                while True:
                    session.call_tool(ToolCall("track_order", {"order_id": "ORD-1001"}))

        extension = Extension("blocked-tool@1", before_tool=lambda call: Failure("blocked"))
        result = Harness(
            ScriptedModel(), (shipping_tool(),), loop=RepeatingLoop(),
            extensions=(extension,), limits=Limits(tool_actions=2),
        ).run(SHIP_TASK)
        self.assertEqual((result.status, result.tool_calls), ("tool_limit", 0))
        self.assertEqual([entry.failure.code for entry in result.state.history], ["blocked", "blocked"])
