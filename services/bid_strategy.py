from dataclasses import dataclass
import os

from actions.price_action import PriceAction
from services.scope_estimator import estimate_complexity


@dataclass
class BidDecision:
    amount: int
    period: int
    milestone_percentage: int
    rationale: str


class BidStrategy:
    def __init__(self) -> None:
        self.mode = str(
            os.environ.get("BID_PRICING_STRATEGY") or "competitive"
        ).strip().lower()
        self.default_milestone = int(
            os.environ.get("BID_DEFAULT_MILESTONE") or 100
        )

    def decide(
        self,
        price: PriceAction,
        analysis: dict | None = None,
        project: dict | None = None,
    ) -> BidDecision:
        analysis = analysis or {}
        lower = max(0, int(price.lower or 0))
        upper = max(lower, int(price.upper or 0))

        complexity = estimate_complexity(project or {})
        price_stats = analysis.get("price") or {}
        amount = self._choose_amount(lower, upper, price_stats, complexity)

        period_stats = analysis.get("period") or {}
        if period_stats.get("median"):
            period = int(round(float(period_stats["median"])))
        else:
            period = int(price.get_timeline())
        if complexity >= 4:
            period = int(round(period * 1.25))
        elif complexity <= 1.5:
            period = int(round(period * 0.85))
        period = max(1, min(100, period))

        milestone_mode = analysis.get("milestone_mode")
        if (
            milestone_mode is not None
            and 0 < int(milestone_mode) <= 100
            and analysis.get("priced_bids", 0) >= 2
        ):
            milestone = int(milestone_mode)
        else:
            milestone = max(1, min(100, self.default_milestone))

        rationale_parts = [f"pricing={self.mode}"]
        if price_stats:
            rationale_parts.append(
                f"competitor median={price_stats.get('median')}"
            )
        if period_stats:
            rationale_parts.append(
                f"competitor median period={period_stats.get('median')}d"
            )
        rationale_parts.append(f"milestone={milestone}%")
        rationale_parts.append(f"complexity={complexity}")
        return BidDecision(
            amount=amount,
            period=period,
            milestone_percentage=milestone,
            rationale=", ".join(rationale_parts),
        )

    def _choose_amount(
        self,
        lower: int,
        upper: int,
        price_stats: dict,
        complexity: float = 3.0,
    ) -> int:
        if self.mode == "premium" or not price_stats:
            return max(1, upper)

        min_price = float(price_stats.get("min") or 0)
        median_price = float(price_stats.get("median") or 0)
        q1_price = float(price_stats.get("q1") or min_price)
        q3_price = float(price_stats.get("q3") or median_price)

        if self.mode == "aggressive":
            target = min_price or q1_price or upper
        elif complexity <= 1.5:
            target = ((q1_price or median_price) + median_price) / 2
        elif complexity >= 4:
            fraction = min(1.0, (complexity - 3) / 2)
            target = median_price + (q3_price - median_price) * fraction
        else:
            target = median_price or min_price or upper

        if lower > 0:
            target = max(lower, target)
        if upper > 0:
            target = min(upper, target)
        return max(1, int(round(target)))
