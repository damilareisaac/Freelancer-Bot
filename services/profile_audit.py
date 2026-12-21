def audit_profile(client, user_id):
    user = client.get_self_user()
    try:
        portfolios = client.get_portfolios(user_id)
    except Exception:
        portfolios = []
    try:
        reputation = client.get_reputation(user_id)
    except Exception:
        reputation = {}

    skills = user.get("jobs") or []
    description = str(user.get("profile_description") or "")
    history = (reputation or {}).get("entire_history") or {}
    status = user.get("status") or {}
    suggestions = []

    if not str(user.get("tagline") or "").strip():
        suggestions.append("Add a clear, specific profile tagline.")
    if not user.get("hourly_rate"):
        suggestions.append("Set a competitive hourly rate.")
    if len(description) < 200:
        suggestions.append("Expand the profile description with concrete strengths and outcomes.")
    if len(skills) < 10:
        suggestions.append("Add more relevant skills to your profile.")
    if len(portfolios) < 3:
        suggestions.append("Add at least 3 portfolio items with clear descriptions.")
    if not status.get("profile_complete"):
        suggestions.append("Complete all profile sections.")
    if not status.get("identity_verified"):
        suggestions.append("Complete identity verification.")
    rating = float(history.get("overall") or 0)
    if rating and rating < 4.5:
        suggestions.append("Focus on improving recent client ratings.")

    return {
        "metrics": {
            "username": user.get("username"),
            "tagline": user.get("tagline"),
            "hourly_rate": user.get("hourly_rate"),
            "profile_description_length": len(description),
            "skills_count": len(skills),
            "portfolio_count": len(portfolios),
            "rating": round(rating, 2) if rating else None,
            "reviews": history.get("reviews"),
            "completion_rate": history.get("completion_rate"),
            "profile_complete": status.get("profile_complete"),
            "identity_verified": status.get("identity_verified"),
        },
        "suggestions": suggestions,
    }
