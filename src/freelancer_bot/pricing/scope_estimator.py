import re

HIGH_COMPLEXITY_TERMS = {
    "marketplace", "multi-tenant", "saas", "platform", "machine learning",
    "deep learning", "llm", "generative ai", "computer vision", "ocr",
    "real-time", "realtime", "microservice", "kubernetes", "blockchain",
    "payment", "authentication", "mobile app", "ios", "android", "scalable",
    "integration", "erp", "crm", "e-commerce", "ecommerce", "inpainting",
    "voice cloning", "recommendation", "analytics", "automation", "workflow",
}
MEDIUM_COMPLEXITY_TERMS = {
    "api", "dashboard", "database", "admin", "frontend", "backend",
    "full-stack", "fullstack", "report", "import", "export", "scraping",
    "web app", "website", "portal", "booking", "inventory", "notifications",
    "custom", "migration",
}


def estimate_complexity(project):
    text = " ".join(
        [
            str(project.get("title") or ""),
            str(project.get("description") or ""),
            " ".join(str(j.get("name") or "") for j in (project.get("jobs") or [])),
        ]
    ).lower()
    words = re.findall(r"\b[a-zA-Z0-9]+\b", text)
    high_hits = sum(1 for term in HIGH_COMPLEXITY_TERMS if term in text)
    medium_hits = sum(1 for term in MEDIUM_COMPLEXITY_TERMS if term in text)
    requirement_lines = sum(
        1
        for line in str(project.get("description") or "").splitlines()
        if line.strip().startswith(("-", "*", "•")) or re.match(r"^\s*\d+[.)]", line)
    )

    score = 2.0
    score += min(2.0, high_hits * 0.4)
    score += min(0.6, medium_hits * 0.2)
    if len(words) > 60:
        score += min(0.8, (len(words) - 60) / 350)
    score += min(0.3, requirement_lines * 0.04)
    return round(max(1.0, min(5.0, score)), 2)
