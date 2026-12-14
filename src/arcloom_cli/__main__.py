"""Run an installed ArcLoom profile from a terminal."""

import argparse
import json
import os
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from arcloom_documents import DOCUMENT_INSTRUCTIONS, DOCUMENT_PROFILE, REQUIRE_CITATION
from arcloom_shipping import (
    REQUIRE_TRACKING, SHIPPING_INSTRUCTIONS, SHIPPING_PROFILE, ShippingModel, shipping_tool,
)

from arcloom_chat_completions import ChatModel
from arcloom import RunControl, ToolAccess
from arcloom.contracts import Task
from arcloom.discovery import load_entry_point
from arcloom.loops import ToolLoop
from arcloom_single_tool import SingleToolLoop
from arcloom.profiles import Profile
from arcloom_retry import RETRY_TRANSIENT
from arcloom_json_state import JsonStateStore
from arcloom_jsonl import JsonlTrace


def main() -> int:
    with ExitStack() as resources:
        return _run(resources)


def _run(resources) -> int:
    parser = argparse.ArgumentParser(description="Run an ArcLoom profile.")
    parser.add_argument("request", help="Example: Where is ORD-1001?")
    scenarios = parser.add_mutually_exclusive_group()
    scenarios.add_argument("--domain", choices=("shipping", "documents"), default="shipping")
    scenarios.add_argument("--config", type=Path, help="Load a trusted versioned profile recipe.")
    parser.add_argument("--lock", type=Path, help="Verify a recipe against an arcloom-config lock.")
    scenarios.add_argument("--profile", help="Load a named profile from an installed Python package.")
    parser.add_argument("--plugin", action="append", default=[], metavar="NAME",
                        help="Enable an installed arcloom.plugins entry point; repeat to compose plugins.")
    parser.add_argument("--skills-dir", type=Path, help="Discover local <name>/SKILL.md files (skills extra).")
    driver = parser.add_mutually_exclusive_group()
    driver.add_argument("--loop", choices=("multi-step", "single-tool"), help="Override the profile's loop.")
    driver.add_argument("--strategy", help="Select an installed arcloom.strategies entry point.")
    parser.add_argument("--state-dir", type=Path, help="Write task state snapshots to this directory.")
    parser.add_argument("--retry", action="store_true", help="Install the transient-error retry policy.")
    parser.add_argument("--check", action="store_true", help="Install the domain's finish check.")
    parser.add_argument("--timeout-once", action="store_true", help="Use a tool that fails on attempt one.")
    parser.add_argument("--premature-reply", action="store_true", help="Use a mock model that guesses before looking.")
    parser.add_argument("--model", help="Model ID for a Chat Completions endpoint. Defaults to the offline mock.")
    parser.add_argument("--api-base", default=os.getenv("ARCLOOM_API_BASE"), help="Base API URL, including /v1 if needed.")
    parser.add_argument("--trace-dir", type=Path, default=Path("results/traces"))
    parser.add_argument("--session", help="Open a persistent conversation (sessions extra).")
    parser.add_argument("--user-id", help="Owner of the local session.")
    parser.add_argument("--tenant-id", default="local", help="Tenant of the local session.")
    parser.add_argument("--session-db", type=Path, default=Path("results/sessions.sqlite"))
    parser.add_argument("--request-id", help="Stable ID of a session turn, reused on retries.")
    parser.add_argument("--context-config", type=Path, help="Trusted JSON context pipeline configuration.")
    parser.add_argument("--context-limit", type=int, help="Total request budget including output headroom.")
    parser.add_argument("--reserve-output", type=int, help="Reserved output tokens, default 256.")
    parser.add_argument("--token-encoding", help="Optional tiktoken encoding. Defaults to UTF-8 byte accounting.")
    parser.add_argument("--context-artifacts", type=Path, help="Offload oversized tool results to this SQLite file.")
    parser.add_argument("--timeout", type=float, help="Cooperative deadline in seconds (single run only).")
    parser.add_argument("--allow-tool", action="append", help="Narrow the profile's tool set to these names.")
    parser.add_argument("--deny-tool", action="append", help="Deny additional tools.")
    args = parser.parse_args()
    if args.timeout is not None and args.session:
        parser.error("Use the durable control API for session tasks")
    if args.config and (args.allow_tool or args.deny_tool):
        parser.error("Set permissions in the locked recipe")
    try:
        signal = RunControl(timeout=args.timeout)
    except ValueError as error:
        parser.error(str(error))
    if args.context_config is not None and args.context_limit is not None:
        parser.error("Choose either --context-config or --context-limit")
    if args.context_limit is None and any(
        item is not None for item in (args.reserve_output, args.token_encoding, args.context_artifacts)
    ):
        parser.error("Context options require --context-limit")
    if args.context_artifacts and not args.user_id:
        parser.error("--context-artifacts requires --user-id")
    if args.session is not None and (not args.session.strip() or not args.user_id):
        parser.error("--session requires a name and --user-id")
    if args.request_id is not None and not args.session:
        parser.error("--request-id requires --session")

    if args.lock and not args.config:
        parser.error("--lock requires --config")
    if args.config:
        if (args.model or args.loop or args.strategy or args.plugin or args.skills_dir or args.check
                or args.retry or args.timeout_once or args.premature_reply or args.state_dir
                or args.context_limit is not None or args.context_config is not None):
            parser.error("Put all component selections in --config")
        try:
            from arcloom_config import assemble, read_recipe, read_lock

            lock = read_lock(args.lock) if args.lock else None
            app = resources.enter_context(assemble(read_recipe(args.config), expected=lock))
            profile = app.profile
            instructions = ""
        except (ImportError, OSError, ValueError, TypeError) as error:
            parser.error(str(error))
    elif args.profile:
        if args.premature_reply or args.timeout_once or args.check:
            parser.error("--premature-reply, --timeout-once and --check apply to the built-in domains")
        try:
            exported = load_entry_point("arcloom.profiles", args.profile)
            profile = exported() if callable(exported) else exported
        except (ValueError, ImportError) as error:
            parser.error(str(error))
        if not isinstance(profile, Profile):
            parser.error(f"External profile {args.profile!r} must export a Profile or a factory returning one")
        instructions = ""
    elif args.domain == "documents":
        if args.premature_reply or args.timeout_once:
            parser.error("--premature-reply and --timeout-once belong to the shipping profile")
        profile, instructions, check = DOCUMENT_PROFILE, DOCUMENT_INSTRUCTIONS, REQUIRE_CITATION
    else:
        profile, instructions, check = SHIPPING_PROFILE, SHIPPING_INSTRUCTIONS, REQUIRE_TRACKING
        if args.premature_reply:
            profile = replace(profile, model=ShippingModel(premature_reply=True))
        if args.timeout_once:
            profile = replace(profile, tools=(shipping_tool(timeout_on_first_attempt=True),))

    if args.model:
        try:
            url = urlsplit(args.api_base or "")
            has_user_info = url.username is not None or url.password is not None
        except ValueError:
            parser.error("--model requires a valid --api-base or ARCLOOM_API_BASE")
        if url.scheme not in ("http", "https") or not url.hostname or has_user_info or url.query or url.fragment:
            parser.error("--model requires a valid --api-base or ARCLOOM_API_BASE")
        if args.premature_reply:
            parser.error("--premature-reply applies to the mock model")
        model = ChatModel(args.api_base, args.model, os.getenv("ARCLOOM_API_KEY", ""))
        profile = replace(profile, model=model)
    if args.state_dir is not None:
        profile = replace(profile, state_store=JsonStateStore(args.state_dir))
    if args.loop:
        loops = {"multi-step": ToolLoop, "single-tool": SingleToolLoop}
        profile = replace(profile, loop=loops[args.loop](), strategy=None)
    if args.strategy:
        profile = replace(profile, loop=None, strategy=args.strategy)
    if args.retry:
        profile = replace(profile, retry_policy=RETRY_TRANSIENT)
    if args.check:
        profile = replace(profile, finish_checks=(check,))
    if args.plugin:
        profile = replace(profile, plugins=profile.plugins + tuple(args.plugin))
    if args.skills_dir:
        try:
            from arcloom_skills import local_skills
        except ModuleNotFoundError as error:
            if error.name not in ("arcloom_skills", "yaml"):
                raise
            parser.error('Install arcloom-skills to use --skills-dir.')
        profile = replace(profile, plugins=profile.plugins + (local_skills(args.skills_dir),))

    if args.context_config is not None:
        try:
            from arcloom_context import ContextPipeline

            config = json.loads(args.context_config.read_text(encoding="utf-8-sig"))
            policy = resources.enter_context(ContextPipeline.from_config(config))
            profile = replace(profile, context_policy=policy)
            reader = getattr(policy.offloader, "reader", None)
            if reader is not None:
                profile = replace(profile, plugins=profile.plugins + (reader(),))
        except (OSError, ValueError, TypeError, ImportError) as error:
            parser.error(str(error))
    elif args.context_limit is not None:
        try:
            from arcloom_context import CachedCounter, ContextPipeline, Deduplicate, RankByQuery, TiktokenCounter

            counter = CachedCounter(TiktokenCounter(args.token_encoding)) if args.token_encoding else None
            offloader = None
            if args.context_artifacts:
                from arcloom_artifacts import ArtifactStore
                from arcloom_context.offload import ArtifactOffloader

                store = ArtifactStore(args.context_artifacts, tenant_id=args.tenant_id, actor=args.user_id)
                offloader = ArtifactOffloader(store)
                profile = replace(profile, plugins=profile.plugins + (offloader.reader(),))
            policy = ContextPipeline(
                Deduplicate(), RankByQuery(), limit=args.context_limit,
                reserve_output=256 if args.reserve_output is None else args.reserve_output,
                counter=counter, offloader=offloader,
            )
            profile = replace(profile, context_policy=resources.enter_context(policy))
        except (ValueError, ImportError) as error:
            parser.error(str(error))

    if args.allow_tool or args.deny_tool:
        allowed = profile.access.allow
        if args.allow_tool:
            requested = set(args.allow_tool)
            allowed = tuple(requested if allowed is None else requested.intersection(allowed))
        denied = tuple(set(args.deny_tool or ()).union(profile.access.deny))
        profile = replace(profile, access=ToolAccess(allow=allowed, deny=denied))
    trace = JsonlTrace(args.trace_dir)
    turn_info = {}
    if args.session:
        try:
            from arcloom_sessions import Busy, SessionStore
        except ImportError as error:
            parser.error(f"Install the sessions extra: {error}")
        try:
            sessions = SessionStore(args.session_db, tenant_id=args.tenant_id, user_id=args.user_id)
            chat = sessions.open(args.session)
            agent = chat.bind(profile, instructions=instructions, observer=trace)
            result = agent.send(args.request, request_id=args.request_id)
        except (Busy, PermissionError, ValueError, ImportError) as error:
            parser.error(str(error))
        turn_info = {
            "session": args.session, "turn": result.number,
            "task_id": result.task_id, "request_id": result.request_id,
        }
    else:
        try:
            harness = profile.build(trace)
        except (ValueError, ImportError) as error:
            parser.error(str(error))
        try:
            result = harness.run(Task(f"{args.profile or (args.config.stem if args.config else args.domain)}-cli", args.request, instructions), control=signal)
        except PermissionError as error:
            parser.error(str(error))
    if not args.session:
        turn_info.update(tree_steps=result.tree_steps, tree_tool_calls=result.tree_tool_calls,
                         known_tokens=result.tree_tokens, missing_usage=result.missing_usage,
                         effects=result.effects, stop_reason=result.stop_reason)
    print(json.dumps({
        **turn_info,
        "profile": profile.name,
        "status": result.status,
        "answer": result.answer,
        "steps": result.steps,
        "strategy_steps": result.strategy_steps,
        "tool_calls": result.tool_calls,
        "run_id": result.run_id,
        "trace": str(trace.path_for(result.run_id)),
    }, indent=2))
    return 0 if result.status in ("completed", "needs_input") else 1


if __name__ == "__main__":
    raise SystemExit(main())
