"""Run the installed service providers in two domains, then switch implementations."""

from dataclasses import replace

from arcloom_documents import DOCUMENT_PROFILE
from arcloom_shipping import SHIPPING_PROFILE
from arcloom.contracts import Context, Decision, Feedback, Model, Task

from arcloom_policy_context import EVIDENCE_PREFIX
from arcloom_cli.policy import make_profile


class RecordingModel:
    """Observe the input while letting each domain model handle its own request."""

    def __init__(self, model: Model) -> None:
        self.name = model.name
        self.model = model
        self.references: list[str] = []

    def decide(self, context: Context) -> Decision:
        self.references = [
            entry.message for entry in context.history
            if isinstance(entry, Feedback) and entry.message.startswith(EVIDENCE_PREFIX)
        ]
        return self.model.decide(context)


def main() -> None:
    cases = (
        (SHIPPING_PROFILE, "What is the shipping status of ORD-1001?", "[shipping#1]"),
        (DOCUMENT_PROFILE, "Can I return unopened items?", "[returns#1]"),
    )
    for domain, question, expected in cases:
        model = RecordingModel(domain.model)
        profile = replace(domain, model=model, plugins=("policy-basic", "policy-context"))
        result = profile.build().run(Task("reuse", question))
        assert result.status == "completed"
        assert any(expected in reference for reference in model.references)
        print(f"{domain.name}: {result.answer}\n  {model.references[0]}")

    task = Task("swap", "Can I get a refund?")
    for provider, expected in (
        ("policy-basic", "No matching policy reference."),
        ("policy-aliases", "Policy reference: [returns#1]"),
    ):
        profile = replace(make_profile(), plugins=(provider, "policy-context"))
        result = profile.build().run(task)
        assert result.answer.startswith(expected)
        print(f"{provider}: {result.answer}")


if __name__ == "__main__":
    main()
