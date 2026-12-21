import random

from freelancer_bot.config import Settings

VARIANTS = {
    "question_led": (
        "Open with one specific, insightful question about the client's goal, "
        "then give a concise approach and what they will get."
    ),
    "mini_plan": (
        "Use a compact 3-step plan in plain sentences, showing exactly how you "
        "would move from requirements to delivery. Keep it natural, not bullet-heavy."
    ),
    "direct_recommendation": (
        "Lead with a clear recommendation for how to solve the project, explain "
        "why that approach fits, and end with a focused next step."
    ),
    "concise_proof": (
        "Keep it short and specific. If verified portfolio context is provided and "
        "clearly relevant, reference one real example naturally; otherwise focus on approach."
    ),
}


class ProposalVariantSelector:
    def __init__(self, forced=None):
        value = forced if forced is not None else Settings.from_env().bid_proposal_variant
        self.forced = str(value).strip() or None
        self.random = random.Random()

    def choose(self, project=None):
        if self.forced in VARIANTS:
            return self.forced
        keys = list(VARIANTS)
        project_id = (project or {}).get("id")
        if project_id is not None:
            return keys[int(project_id) % len(keys)]
        return self.random.choice(keys)

    @staticmethod
    def instruction(name):
        return VARIANTS.get(name, VARIANTS["question_led"])
