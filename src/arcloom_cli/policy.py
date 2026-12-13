"""An installed external profile that displays evidence seen by its model."""

from arcloom.contracts import Context, Decision, Feedback, Reply
from arcloom.profiles import Profile

from arcloom_policy_context import EVIDENCE_PREFIX


class PolicyPreviewModel:
    name = "mock-policy-preview@1"

    def decide(self, context: Context) -> Decision:
        for entry in reversed(context.history):
            if isinstance(entry, Feedback) and entry.message.startswith(EVIDENCE_PREFIX):
                return Decision(Reply(entry.message))
        return Decision(Reply("No matching policy reference."))


def make_profile() -> Profile:
    return Profile(
        "policy-demo@1", PolicyPreviewModel(), (),
        plugins=("policy-aliases", "policy-context"),
    )
