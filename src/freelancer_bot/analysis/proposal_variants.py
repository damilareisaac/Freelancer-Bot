import random

from freelancer_bot.config import Settings

VARIANTS = {
    "question_led": (
        "Open with one specific, insightful question about the client's goal, "
        "then give a concise approach and what they will get."
    ),
    "mini_plan": (
        "Use a compact 3-step plan in plain sentences, showing exactly how you "
        "would move from requirements to delivery. Keep it natural, not bullet-heavy, "
        "and include one relevant question to invite a reply."
    ),
    "direct_recommendation": (
        "Lead with a clear recommendation for how to solve the project, explain "
        "why that approach fits, and include one focused question to invite a reply."
    ),
    "concise_proof": (
        "Keep it short and specific. If verified portfolio context is provided and "
        "clearly relevant, reference one real example naturally; otherwise focus on "
        "approach. Include one relevant question to start a conversation."
    ),
}


class ProposalVariantSelector:
    def __init__(self, forced=None, history_store=None):
        value = forced if forced is not None else Settings.from_env().bid_proposal_variant
        self.forced = str(value).strip() or None
        self.history_store = history_store
        self.random = random.Random()

    @staticmethod
    def _weights(by_variant):
        keys = list(VARIANTS)
        weights = []
        for key in keys:
            stats = by_variant.get(key) or {}
            counts = stats.get("status_counts") or {}
            score = (
                1.0
                + 3.0 * counts.get("awarded", 0)
                + 2.0 * counts.get("shortlisted", 0)
                + 0.5 * counts.get("pending", 0)
                - 1.0 * counts.get("rejected", 0)
            )
            weights.append(max(0.25, score))
        return keys, weights

    def choose(self, project=None):
        if self.forced in VARIANTS:
            return self.forced
        keys = list(VARIANTS)
        if self.history_store:
            try:
                analytics = self.history_store.analytics()
                by_variant = analytics.get("by_variant") or {}
                if by_variant:
                    keys, weights = self._weights(by_variant)
                    if weights != [1.0] * len(weights):
                        return self.random.choices(keys, weights=weights)[0]
            except Exception:
                pass
        project_id = (project or {}).get("id")
        if project_id is not None:
            return keys[int(project_id) % len(keys)]
        return self.random.choice(keys)

    @staticmethod
    def instruction(name):
        return VARIANTS.get(name, VARIANTS["question_led"])
