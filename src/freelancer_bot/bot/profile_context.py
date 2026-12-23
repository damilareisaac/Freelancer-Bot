import subprocess
from functools import lru_cache
from pathlib import Path

from freelancer_bot.config import Settings


@lru_cache(maxsize=4)
def _read_pdf_cached(path_str, mtime):
    path = Path(path_str)
    if not path.exists():
        return ""
    if path.suffix.lower() == ".txt":
        return path.read_text(errors="ignore")[:6000]
    try:
        result = subprocess.run(
            ["pdftotext", str(path), "-"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout[:6000]
    except Exception:
        pass
    return ""


def load_profile_pdf_text(path=None):
    path = Path(path or Settings.from_env().profile_pdf_path).expanduser()
    if not path.exists():
        return ""
    return _read_pdf_cached(str(path), path.stat().st_mtime)


def build_profile_context(client, user_id, pdf_path=None):
    user = client.get_self_user()
    try:
        portfolios = client.get_portfolios(user_id)
    except Exception:
        portfolios = []
    try:
        reputation = client.get_reputation(user_id)
    except Exception:
        reputation = {}

    location = ((user.get("location") or {}).get("country") or {}).get("name")
    skills = ", ".join(str(j.get("name") or "") for j in (user.get("jobs") or []))
    history = (reputation or {}).get("entire_history") or {}
    portfolios_text = "; ".join(
        f"{item.get('title')}: {(item.get('description') or '')[:120]}"
        for item in portfolios[:12]
    )
    pdf_text = load_profile_pdf_text(pdf_path)

    lines = [
        f"Freelancer username: {user.get('username')}",
        f"Display name: {user.get('display_name')}",
        f"Location: {location or 'not specified'}",
        f"Primary language: {user.get('primary_language') or 'not specified'}",
        f"Skills: {skills}",
        f"Rating: {round(float(history.get('overall') or 0), 2)} from {history.get('reviews') or 0} reviews; completion rate {history.get('completion_rate') or 0}",
        f"Portfolios: {portfolios_text[:2500]}",
    ]
    if pdf_text:
        lines.append("LinkedIn profile PDF text:\n" + pdf_text[:4500])
    return "\n".join(lines)
