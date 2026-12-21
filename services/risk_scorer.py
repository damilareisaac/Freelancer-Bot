import os
import re

from services.scope_estimator import estimate_complexity

RISK_TERMS = {
    "whatsapp": 25,
    "telegram": 25,
    "paypal": 20,
    "western union": 35,
    "gift card": 35,
    "crypto": 20,
    "bitcoin": 20,
    "usdt": 25,
    "cash app": 25,
    "zelle": 20,
    "venmo": 15,
    "google docs": 15,
    "docs.google.com": 20,
    "off platform": 35,
    "off-platform": 35,
    "registration fee": 35,
    "training fee": 35,
    "security deposit": 25,
    "paid training": 20,
    "upfront fee": 25,
    "pay to apply": 35,
}


class RiskScorer:
    def __init__(self, max_score=None):
        if max_score is None:
            value = os.environ.get("BID_MAX_RISK_SCORE", "60")
            max_score = float(value) if value not in (None, "") else 60.0
        self.max_score = float(max_score)

    def score(self, project):
        text = " ".join(
            [str(project.get("title") or ""), str(project.get("description") or "")]
        ).lower()
        flags = []
        points = 0
        for term, weight in RISK_TERMS.items():
            if term in text:
                flags.append(term)
                points += weight
        if re.search(r"https?://\S+", text):
            points += 10
            flags.append("external link")
        if re.search(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b", text):
            points += 10
            flags.append("email in description")
        complexity = estimate_complexity(project)
        budget = project.get("budget") or {}
        upper = float(budget.get("maximum") or budget.get("minimum") or 0)
        if complexity >= 4 and 0 < upper < 100:
            points += 30
            flags.append("budget too low for scope")
        elif complexity >= 3.5 and 0 < upper < 50:
            points += 20
            flags.append("low budget for scope")
        owner = project.get("_owner") or {}
        if owner:
            status = owner.get("status") or {}
            if status.get("payment_verified") is False:
                points += 20
                flags.append("client payment not verified")
            history = (owner.get("reputation") or {}).get("entire_history") or {}
            rating = float(history.get("overall") or 0)
            if 0 < rating < 3.5:
                points += 15
                flags.append("low client rating")
        score = min(100, int(points))
        level = "high" if score >= 60 else "medium" if score >= 25 else "low"
        return {
            "score": score,
            "level": level,
            "flags": flags,
            "complexity": complexity,
        }
