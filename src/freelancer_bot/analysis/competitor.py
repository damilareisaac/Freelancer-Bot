import re
import statistics
from collections import Counter


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * q
    lower_index = int(position)
    upper_index = min(lower_index + 1, len(ordered) - 1)
    weight = position - lower_index
    return ordered[lower_index] * (1 - weight) + ordered[upper_index] * weight


def _sanitize_text(text: str, limit: int = 280) -> str:
    text = re.sub(r"https?://\S+", "[link]", text or "")
    text = re.sub(r"\S+@\S+", "[email]", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        return f"{text[:limit].rstrip()}..."
    return text


def analyze_bids(
    bids: list[dict],
    my_bidder_id: int | None = None,
) -> dict:
    bids = list(bids or [])
    competitor_bids = [
        bid
        for bid in bids
        if my_bidder_id is None
        or int(bid.get("bidder_id", 0)) != int(my_bidder_id)
    ]

    amounts = sorted(
        float(bid["amount"])
        for bid in competitor_bids
        if isinstance(bid.get("amount"), (int, float)) and bid["amount"] > 0
    )
    periods = sorted(
        int(bid["period"])
        for bid in competitor_bids
        if isinstance(bid.get("period"), (int, float)) and bid["period"] > 0
    )
    milestones = [
        int(bid["milestone_percentage"])
        for bid in competitor_bids
        if isinstance(bid.get("milestone_percentage"), (int, float))
    ]
    milestone_counts = Counter(milestones)

    visible_bids = []
    for bid in competitor_bids:
        description = _sanitize_text(str(bid.get("description") or ""))
        if not description:
            continue
        visible_bids.append((bid, description))
    visible_bids.sort(
        key=lambda item: int(item[0].get("time_submitted") or 0),
        reverse=True,
    )
    snippets = [
        {
            "amount": bid.get("amount"),
            "period": bid.get("period"),
            "milestone_percentage": bid.get("milestone_percentage"),
            "description": description,
        }
        for bid, description in visible_bids[:5]
    ]

    price_stats = None
    if amounts:
        price_stats = {
            "min": round(min(amounts), 2),
            "q1": round(_quantile(amounts, 0.25), 2),
            "median": round(statistics.median(amounts), 2),
            "q3": round(_quantile(amounts, 0.75), 2),
            "max": round(max(amounts), 2),
        }

    period_stats = None
    if periods:
        period_stats = {
            "min": min(periods),
            "median": round(statistics.median(periods), 2),
            "max": max(periods),
        }

    return {
        "total_bids": len(bids),
        "competitor_bids": len(competitor_bids),
        "priced_bids": len(amounts),
        "visible_descriptions": len(visible_bids),
        "price": price_stats,
        "period": period_stats,
        "milestone_mode": (
            milestone_counts.most_common(1)[0][0] if milestone_counts else None
        ),
        "milestone_distribution": dict(milestone_counts),
        "snippets": snippets,
    }


def format_analysis_for_prompt(analysis: dict, max_snippets: int = 4) -> str:
    if not analysis:
        return "No competitor bid data is available."

    lines = [
        f"Total bids: {analysis.get('total_bids', 0)}; "
        f"competitor bids: {analysis.get('competitor_bids', 0)}; "
        f"priced bids: {analysis.get('priced_bids', 0)}; "
        f"visible proposals: {analysis.get('visible_descriptions', 0)}."
    ]

    price = analysis.get("price")
    if price:
        lines.append(
            "Competitor prices: "
            f"min {price['min']}, median {price['median']}, max {price['max']}."
        )

    period = analysis.get("period")
    if period:
        lines.append(
            "Competitor periods: "
            f"min {period['min']} days, median {period['median']} days, "
            f"max {period['max']} days."
        )

    milestone_mode = analysis.get("milestone_mode")
    if milestone_mode is not None:
        lines.append(f"Most common milestone split: {milestone_mode}%.")

    snippets = analysis.get("snippets") or []
    if snippets:
        lines.append(
            "Recent competitor proposal excerpts (use only to spot common "
            "patterns and gaps; do not copy wording or mention competitors):"
        )
        for index, snippet in enumerate(snippets[:max_snippets], start=1):
            amount = snippet.get("amount")
            period_days = snippet.get("period")
            description = snippet.get("description")
            lines.append(
                f"{index}. amount={amount}, period={period_days}d: {description}"
            )

    return "\n".join(lines)
