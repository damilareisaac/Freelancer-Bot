import re

STOP_WORDS = {
    "with", "your", "that", "this", "from", "have", "will", "need", "into",
    "using", "build", "project", "looking", "want", "would", "should", "about",
    "their", "there", "them", "then", "also", "more", "very", "some", "just",
}


def _tokens(text):
    words = re.findall(r"[a-zA-Z0-9]+", str(text or "").lower())
    return {w for w in words if len(w) >= 4 and w not in STOP_WORDS}


def _job_ids_and_names(jobs):
    ids = set()
    names = set()
    for job in jobs or []:
        if isinstance(job, dict):
            if job.get("id") is not None:
                try:
                    ids.add(int(job["id"]))
                except (TypeError, ValueError):
                    pass
            if job.get("name"):
                names.add(str(job["name"]).lower())
        elif isinstance(job, int):
            ids.add(job)
        elif str(job).isdigit():
            ids.add(int(str(job)))
        elif str(job).strip():
            names.add(str(job).strip().lower())
    return ids, names


class ProofSelector:
    def __init__(self, portfolios=None, reputation=None, profile=None):
        self.portfolios = list(portfolios or [])
        self.reputation = reputation or {}
        self.profile = profile or {}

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
        try:
            profile = client.get_self_user()
        except Exception:
            profile = {}
        return cls(portfolios=portfolios, reputation=reputation, profile=profile)

    def select_portfolio(self, project):
        project_job_ids, project_job_names = _job_ids_and_names(project.get("jobs"))
        project_tokens = _tokens(
            f"{project.get('title') or ''} {project.get('description') or ''}"
        )
        best = None
        best_score = 0
        for item in self.portfolios:
            score = 0
            item_ids, item_names = _job_ids_and_names(item.get("jobs"))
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
        country = ((self.profile or {}).get("location") or {}).get("country") or {}
        location_name = country.get("name")
        primary_language = (self.profile or {}).get("primary_language")
        if location_name:
            language_names = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "pt": "Portuguese", "ar": "Arabic", "fa": "Persian", "zh": "Chinese", "hi": "Hindi"}
            fact = f"Verified profile location: {location_name}"
            if primary_language:
                fact += f"; primary language: {language_names.get(str(primary_language).lower(), primary_language)}"
            parts.append(fact)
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
