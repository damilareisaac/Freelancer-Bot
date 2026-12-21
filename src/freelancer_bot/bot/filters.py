import time

from freelancer_bot.config import Settings
from freelancer_bot.pricing.price_action import PriceAction


class ProjectFilter:
    def __init__(self, skills: list[dict] | None = None) -> None:
        self.skill_ids: set[int] = set()
        self.skill_names: set[str] = set()
        self.skill_display_names: list[str] = []
        for skill in skills or []:
            if skill.get("id") is not None:
                self.skill_ids.add(int(skill["id"]))
            name = str(skill.get("name") or "").strip()
            if name:
                self.skill_names.add(name.lower())
                self.skill_display_names.append(name)

        settings = Settings.from_env()
        self.require_skill_match = settings.bid_require_skill_match
        self.skip_preferred_only = settings.bid_skip_preferred_only
        self.skip_qualification_required = settings.bid_skip_qualification_required
        self.skip_nda = settings.bid_skip_nda
        self.min_bid_count = settings.bid_min_bid_count
        self.max_bid_count = settings.bid_max_bid_count
        self.max_age_hours = settings.bid_max_age_hours
        self.min_budget = settings.bid_min_budget
        self.max_budget = settings.bid_max_budget
        self.allowed_languages = set(settings.bid_allowed_languages)
        self.allowed_countries = set(settings.bid_allowed_countries)
        self.min_client_rating = settings.bid_min_client_rating
        self.min_client_reviews = settings.bid_min_client_reviews
        self.require_payment_verified = settings.bid_require_payment_verified

    def evaluate(
        self,
        project: dict,
        price: PriceAction | None = None,
    ) -> tuple[bool, str]:
        upgrades = project.get("upgrades") or {}
        if self.skip_preferred_only and upgrades.get("pf_only"):
            return False, "preferred-freelancer-only project"
        if self.skip_qualification_required and upgrades.get("qualified"):
            return False, "qualification-required project"
        if self.skip_nda and upgrades.get("NDA"):
            return False, "NDA required"

        if self.require_skill_match and (self.skill_ids or self.skill_names):
            project_skills = project.get("jobs") or []
            project_ids = {
                int(job["id"])
                for job in project_skills
                if job.get("id") is not None
            }
            project_names = {
                str(job.get("name") or "").strip().lower()
                for job in project_skills
                if job.get("name")
            }
            if not (project_ids & self.skill_ids) and not (
                project_names & self.skill_names
            ):
                return False, "no matching account skills"

        bid_stats = project.get("bid_stats") or {}
        bid_count = int(bid_stats.get("bid_count") or 0)
        if self.min_bid_count and bid_count < self.min_bid_count:
            return False, f"only {bid_count} bids"
        if self.max_bid_count and bid_count > self.max_bid_count:
            return False, f"{bid_count} bids exceeds max {self.max_bid_count}"

        if self.max_age_hours:
            timestamp = (
                project.get("time_updated")
                or project.get("time_submitted")
                or project.get("submitdate")
            )
            if timestamp and time.time() - float(timestamp) > self.max_age_hours * 3600:
                return False, f"older than {self.max_age_hours} hours"

        language = str(project.get("language") or "").lower()
        if self.allowed_languages and language not in self.allowed_languages:
            return False, f"language {language!r} not allowed"

        if price is not None:
            value = float(price.upper or 0)
            if self.min_budget and value < self.min_budget:
                return False, f"upper budget {value} below minimum"
            if self.max_budget and value > self.max_budget:
                return False, f"upper budget {value} above maximum"

        owner = project.get("_owner") or {}
        if owner:
            country = (
                ((owner.get("location") or {}).get("country") or {}).get("code")
                or (owner.get("country") or {}).get("code")
                or ""
            ).lower()
            if self.allowed_countries and country not in self.allowed_countries:
                return False, f"client country {country!r} not allowed"

            history = (owner.get("reputation") or {}).get("entire_history") or {}
            rating = float(
                history.get("overall")
                or owner.get("rating")
                or 0
            )
            reviews = int(
                history.get("reviews")
                or owner.get("review_count")
                or 0
            )
            if self.min_client_rating and rating < self.min_client_rating:
                return False, f"client rating {rating} below minimum"
            if self.min_client_reviews and reviews < self.min_client_reviews:
                return False, f"client reviews {reviews} below minimum"

            status = owner.get("status") or {}
            if self.require_payment_verified and not status.get("payment_verified"):
                return False, "client payment method not verified"

        return True, ""
