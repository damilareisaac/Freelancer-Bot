import json
from collections import Counter

from freelancer_bot.analysis.proposal_quality import evaluate_proposal


def _competitor_stats(row):
    stats = row.get("competitor_stats") or {}
    if isinstance(stats, str):
        try:
            stats = json.loads(stats)
        except ValueError:
            stats = {}
    return stats


def analyze_bid_history(rows):
    rows = list(rows or [])
    real = [r for r in rows if r.get("status") not in {"dry_run", "failed"}]
    status_counts = Counter(r.get("status") or "unknown" for r in real)

    variants = {}
    for row in real:
        variant = row.get("variant") or "unknown"
        entry = variants.setdefault(
            variant,
            {
                "total": 0,
                "status_counts": {},
                "question_count": 0,
                "avg_words": 0,
            },
        )
        entry["total"] += 1
        status = row.get("status") or "unknown"
        entry["status_counts"][status] = entry["status_counts"].get(status, 0) + 1
        proposal = row.get("proposal") or ""
        if "?" in proposal:
            entry["question_count"] += 1
        entry["avg_words"] += len(proposal.split())
    for entry in variants.values():
        total = entry["total"] or 1
        entry["avg_words"] = round(entry["avg_words"] / total, 1)
        entry["question_rate"] = round(entry["question_count"] / total, 3)
        sc = entry["status_counts"]
        decided = sc.get("awarded", 0) + sc.get("rejected", 0)
        entry["win_rate"] = (
            round(sc.get("awarded", 0) / decided, 3) if decided else None
        )
        entry["engagement_rate"] = round(
            (sc.get("awarded", 0) + sc.get("shortlisted", 0)) / total, 3
        )

    ratios = []
    overbids = []
    for row in real:
        stats = _competitor_stats(row)
        median = (stats.get("price") or {}).get("median")
        if median and row.get("amount"):
            ratio = float(row["amount"]) / float(median)
            ratios.append(ratio)
            if ratio > 1.1:
                overbids.append(
                    {
                        "project_id": row.get("project_id"),
                        "title": row.get("title"),
                        "amount": row.get("amount"),
                        "median": median,
                        "ratio": round(ratio, 2),
                        "status": row.get("status"),
                    }
                )

    issue_counts = Counter()
    pending_checked = 0
    for row in real:
        if row.get("status") not in {"pending", "shortlisted"}:
            continue
        stats = _competitor_stats(row)
        issues = evaluate_proposal(
            row.get("proposal") or "",
            urgent=bool(stats.get("urgent")),
        )
        pending_checked += 1
        for issue in issues:
            issue_counts[issue.split(":")[0]] += 1

    recommendations = []
    if variants:
        ranked = sorted(
            variants.items(),
            key=lambda item: (item[1]["engagement_rate"], item[1]["win_rate"] or 0),
            reverse=True,
        )
        best = ranked[0]
        if best[1]["engagement_rate"] > 0:
            recommendations.append(
                f"Best performing variant so far: {best[0]} "
                f"(engagement {best[1]['engagement_rate']:.0%})"
            )
    if issue_counts.get("missing_question"):
        recommendations.append(
            f"{issue_counts['missing_question']} pending proposals lack a question."
        )
    if issue_counts.get("ai_cliche"):
        recommendations.append(
            f"{issue_counts['ai_cliche']} pending proposals contain AI/corporate clichés."
        )
    if overbids:
        recommendations.append(
            f"{len(overbids)} bids are more than 10% above the competitor median."
        )
    if ratios:
        average_ratio = round(sum(ratios) / len(ratios), 2)
    else:
        average_ratio = None

    return {
        "total_bids": len(real),
        "status_counts": dict(status_counts),
        "average_price_vs_median": average_ratio,
        "overbids": overbids[:20],
        "variants": variants,
        "pending_proposals_checked": pending_checked,
        "pending_proposal_issues": dict(issue_counts),
        "recommendations": recommendations,
    }
