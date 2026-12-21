import re

STOP_WORDS = {
    "with", "your", "that", "this", "from", "have", "will", "need", "into",
    "using", "build", "project", "looking", "want", "would", "should", "about",
    "their", "there", "them", "then", "also", "more", "very", "some", "just",
}


def _tokens(text):
    words = re.findall(r"[a-zA-Z0-9]+", str(text or "").lower())
    return {w for w in words if len(w) >= 4 and w not in STOP_WORDS}


class ProofSelector:
    def __init__(self, portfolios=None, reputation=None):
        self.portfolios = list(portfolios or [])
        self.reputation = reputation or {}

    @classmethod
    def from_client(cls, client, user_id):
        try:
            portfolios = client.get_portfolios(user_id)
        except Exception:
            portfolios = []
        try:
            reputation = client.get_reputation(user_id)
        except Exception:
            reputation = {}
        return cls(portfolios=portfolios, reputation=reputation)

    def select_portfolio(self, project):
        project_jobs = project.get("jobs") or []
        project_job_ids = {int(j["id"]) for j in project_jobs if j.get("id") is not None}
        project_job_names = {str(j.get("name") or "").lower() for j in project_jobs if j.get("name")}
        project_tokens = _tokens(
            f"{project.get('title') or ''} {project.get('description') or ''}"
        )
        best = None
        best_score = 0
        for item in self.portfolios:
            score = 0
            item_jobs = item.get("jobs") or []
            item_ids = {int(j["id"]) for j in item_jobs if j.get("id") is not None}
            item_names = {str(j.get("name") or "").lower() for j in item_jobs if j.get("name")}
            score += 3 * len(project_job_ids & item_ids)
            score += 3 * len(project_job_names & item_names)
            item_tokens = _tokens(
                f"{item.get('title') or ''} {item.get('description') or ''}"
            )
            score += len(project_tokens & item_tokens)
            if score > best_score:
                best = item
                best_score = score
        return best if best_score > 0 else None

    def build_context(self, project):
        parts = []
        item = self.select_portfolio(project)
        if item:
            title = str(item.get("title") or "").strip()
            description = re.sub(r"\s+", " ", str(item.get("description") or "")).strip()
            if len(description) > 220:
                description = description[:220].rstrip() + "..."
            line = f"Relevant portfolio item: {title}"
            if description:
                line += f" - {description}"
            parts.append(line)
        history = (self.reputation or {}).get("entire_history") or {}
        rating = float(history.get("overall") or 0)
        reviews = int(history.get("reviews") or 0)
        if rating > 0 and reviews > 0:
            line = f"Verified profile: {rating:.1f}/5 rating from {reviews} reviews"
            completion = history.get("completion_rate")
            if completion:
                line += f", {float(completion) * 100:.0f}% completion rate"
            on_time = history.get("on_time")
            if on_time:
                line += f", {float(on_time) * 100:.0f}% on time"
            parts.append(line)
        return "\n".join(parts)
