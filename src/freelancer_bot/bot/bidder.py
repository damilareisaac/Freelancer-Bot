from functools import partial

from freelancer_bot.pricing import PriceAction
from freelancer_bot.llm import ProposalAction
from freelancer_bot.api import FreelancerApiClient, FreelancerApiError
from freelancer_bot.config import NDA_ENV_FIELDS, Settings, load_nda_identity
from freelancer_bot.logging_config import get_logger
from freelancer_bot.pricing.strategy import BidStrategy
from freelancer_bot.analysis.competitor import analyze_bids, format_analysis_for_prompt
from freelancer_bot.bot.filters import ProjectFilter
from freelancer_bot.analysis.proof_selector import ProofSelector
from freelancer_bot.analysis.proposal_variants import ProposalVariantSelector
from freelancer_bot.analysis.risk_scorer import RiskScorer

logger = partial(get_logger, __name__)

class BidProjectPage:
    def __init__(
        self,
        client: FreelancerApiClient,
        user_id: int,
        project_filter: ProjectFilter | None = None,
        bid_strategy: BidStrategy | None = None,
        history_store=None,
        proof_selector: ProofSelector | None = None,
        variant_selector: ProposalVariantSelector | None = None,
        risk_scorer: RiskScorer | None = None,
        bid_guard=None,
    ) -> None:
        self.client = client
        self.user_id = user_id
        self.proposal_action = ProposalAction()
        self.project_filter = project_filter or ProjectFilter()
        self.bid_strategy = bid_strategy or BidStrategy()
        self.history_store = history_store
        self.proof_selector = proof_selector or ProofSelector()
        self.variant_selector = variant_selector or ProposalVariantSelector()
        self.risk_scorer = risk_scorer or RiskScorer()
        self.bid_guard = bid_guard
        self.signed_nda_projects: set[int] = set()
        self.dry_run = Settings.from_env().dry_run

    def bid_project(self, project: dict) -> str:
        link = self.get_project_url(project)
        price_action = PriceAction.from_project(project)
        if not price_action.is_fit_for_bid():
            return "skipped"
        if not self.is_open(project):
            return "skipped"
        eligible, reason = self.project_filter.evaluate(project, price_action)
        if not eligible:
            logger(to_console=True).info(f"Skipping {link}: {reason}")
            return "skipped"
        risk = self.risk_scorer.score(project)
        if self.risk_scorer.max_score > 0 and risk["score"] >= self.risk_scorer.max_score:
            logger(to_console=True).info(
                f"Skipping {link}: risk score {risk['score']} "
                f"({', '.join(risk['flags'])})"
            )
            return "skipped"
        bids = self.get_project_bids(project)
        if self.contains_own_bid(bids) or (
            len(bids) >= 100 and self.has_existing_bid(project)
        ):
            logger(to_console=True).info(f"Already bid on {link}; skipping")
            self.proposal_action.delete_proposal_from_cache(link)
            return "already_bid"

        if self.requires_nda(project) and not self.sign_nda(project):
            return "skipped"

        analysis = analyze_bids(bids, self.user_id)
        analysis["risk"] = risk
        analysis["urgent"] = self.is_urgent_project(project)
        competitor_context = format_analysis_for_prompt(analysis)
        variant = self.variant_selector.choose(project)
        proposal = self.get_proposal(
            project,
            link,
            competitor_context,
            variant,
        )
        decision = self.bid_strategy.decide(price_action, analysis, project)
        if self.dry_run:
            logger(to_console=True).info(
                f"[DRY RUN] Would bid {decision.amount} "
                f"{price_action.get_currency()} for {decision.period} days "
                f"(milestone {decision.milestone_percentage}%, variant {variant}) "
                f"on {link} [{decision.rationale}]"
            )
            logger(to_console=True).info(f"[DRY RUN] Proposal:\n{proposal}")
            if self.history_store:
                self.history_store.record_dry_run(
                    project, proposal, decision, analysis, link, variant
                )
            return "dry_run"

        if self.bid_guard:
            allowed, reason = self.bid_guard.can_bid(decision.amount)
            if not allowed:
                logger(to_console=True).info(
                    f"Skipping {link}: {reason}"
                )
                return "limit_reached"

        try:
            bid = self.client.place_bid(
                project_id=int(project["id"]),
                bidder_id=self.user_id,
                description=proposal,
                amount=decision.amount,
                period=decision.period,
                milestone_percentage=decision.milestone_percentage,
            )
        except FreelancerApiError as e:
            message = f"{e} {getattr(e, 'error_code', '')}".lower()
            quota_words = (
                "bid limit", "bid quota", "available bid", "no more bids",
                "out of bids", "bid credit", "exceeded your bid",
                "bid count limit", "monthly bid",
            )
            if any(word in message for word in quota_words):
                logger(to_console=True).error(
                    f"Freelancer bid quota appears exhausted on {link}: {e}"
                )
                return "quota_exhausted"
            logger(to_console=True).info(f"Unable to place bid on {link}: {e}")
            self.proposal_action.update_bid_cache(link, proposal)
            if self.history_store:
                self.history_store.record_failed_attempt(
                    project, str(e), decision, analysis, link, variant
                )
            return "failed"
        except Exception as e:
            logger(to_console=True).exception(f"Unable to place bid on {link}: {e}")
            self.proposal_action.update_bid_cache(link, proposal)
            if self.history_store:
                self.history_store.record_failed_attempt(
                    project, str(e), decision, analysis, link, variant
                )
            return "failed"

        logger(to_console=True).info(
            f"Successful Bid on: {link} (bid id: {bid.get('id', 'unknown')}, variant {variant})"
        )
        self.proposal_action.delete_proposal_from_cache(link)
        if self.bid_guard:
            self.bid_guard.record_bid(decision.amount)
        if self.history_store:
            self.history_store.record_bid(
                project, proposal, decision, analysis, bid, link, variant
            )
        return "bid_placed"

    def get_project_bids(self, project: dict) -> list[dict]:
        try:
            result = self.client.get_project_bids(
                int(project["id"]),
                limit=100,
                full_description=True,
            )
            return result.get("bids") or []
        except FreelancerApiError as e:
            logger(to_console=True).error(
                f"Unable to read bids for project {project.get('id')}: {e}"
            )
            return []

    def contains_own_bid(self, bids: list[dict]) -> bool:
        return any(
            int(bid.get("bidder_id", 0)) == int(self.user_id)
            for bid in bids
        )

    def get_proposal(
        self,
        project: dict,
        link: str,
        competitor_context: str = "",
        variant: str = "",
    ) -> str:
        cached_proposal = self.proposal_action.check_proposal_in_cache_for_link(link)
        if cached_proposal:
            return cached_proposal

        description_text = (
            project.get("description")
            or project.get("preview_description")
            or ""
        )
        body = self.proposal_action.get_proposal(
            description_text,
            title=str(project.get("title") or ""),
            competitor_context=competitor_context,
            user_skills=", ".join(self.project_filter.skill_display_names),
            proof_context=self.proof_selector.build_context(project),
            style_instruction=ProposalVariantSelector.instruction(variant),
            urgency_context=(
                "Urgent project - acknowledge urgency, availability to start promptly, "
                "and a fast path to first deliverable."
                if self.is_urgent_project(project)
                else ""
            ),
        )
        return f"Hi there,\n\n{body}\n\nKind regards,\nIsaac"

    def has_existing_bid(self, project: dict) -> bool:
        try:
            return self.client.has_bid(int(project["id"]), self.user_id)
        except FreelancerApiError as e:
            logger(to_console=True).error(
                f"Unable to check existing bids for project {project.get('id')}: {e}"
            )
            return False

    @staticmethod
    def is_urgent_project(project: dict) -> bool:
        urgency_keywords = (
            "urgent", "asap", "as soon as possible", "immediately",
            "tight deadline", "fast turnaround", "right away",
        )
        text = f"{project.get('title') or ''} {project.get('description') or ''}".lower()
        return bool(
            project.get("urgent")
            or (project.get("upgrades") or {}).get("urgent")
            or any(word in text for word in urgency_keywords)
        )

    @staticmethod
    def is_open(project: dict) -> bool:
        status = project.get("status")
        frontend_status = project.get("frontend_project_status", "open")
        return (
            status == "active"
            and frontend_status == "open"
            and not project.get("deleted")
        )

    @staticmethod
    def get_project_url(project: dict) -> str:
        return f"https://www.freelancer.com/projects/{project.get('seo_url', '')}"

    @staticmethod
    def requires_nda(project: dict) -> bool:
        upgrades = project.get("upgrades") or {}
        return bool(upgrades.get("NDA") or upgrades.get("nda"))

    def sign_nda(self, project: dict) -> bool:
        project_id = int(project["id"])
        if project_id in self.signed_nda_projects:
            return True

        identity, missing = load_nda_identity()

        if missing:
            logger(to_console=True).error(
                "Cannot sign NDA for project %s; missing environment variables: %s"
                % (project_id, ", ".join(missing))
            )
            return False

        if self.dry_run:
            self.signed_nda_projects.add(project_id)
            logger(to_console=True).info(
                f"[DRY RUN] Would sign NDA for project {project_id}"
            )
            return True

        try:
            self.client.sign_nda(project_id, identity)
        except FreelancerApiError as e:
            if "already" in str(e).lower():
                self.signed_nda_projects.add(project_id)
                return True
            logger(to_console=True).error(
                f"Unable to sign NDA for project {project_id}: {e}"
            )
            return False
        except Exception as e:
            logger(to_console=True).exception(
                f"Unable to sign NDA for project {project_id}: {e}"
            )
            return False

        self.signed_nda_projects.add(project_id)
        logger().info(f"SIGNED NDA for project {project_id}")
        return True
