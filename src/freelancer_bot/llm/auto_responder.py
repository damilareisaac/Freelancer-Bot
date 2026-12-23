import json
import re

from openai import OpenAI

from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = get_logger(__name__)

TRIAGE_TERMS = (
    "price", "precio", "presupuesto", "budget", "descuento", "discount",
    "deadline", "plazo", "certificado", "certificate", "credencial",
    "password", "contraseña", "payment", "pago", "factura", "invoice",
    "legal action", "lawyer", "abogado", "liability", "indemn", "penalty",
    "signature", "sign here", "firmar aquí", "contract attached",
    "agreement attached", "non-standard", "custom contract", "modificar contrato",
    "seguridad social", "sistema red", "naf", "ta300", "a1", "award",
    "adjudic", "personal data", "datos personales",
)


class AutoResponder:
    def __init__(self, profile_context, user_id=None):
        self.settings = Settings.from_env()
        self.profile_context = profile_context
        self.user_id = user_id
        self.client = None

    def get_client(self):
        if self.client is None:
            headers = {"X-Title": self.settings.openrouter_app_name}
            if self.settings.openrouter_site_url:
                headers["HTTP-Referer"] = self.settings.openrouter_site_url
            self.client = OpenAI(
                api_key=self.settings.openrouter_api_key,
                base_url=self.settings.openrouter_base_url,
                default_headers=headers,
                timeout=self.settings.openrouter_timeout_seconds,
                max_retries=self.settings.openrouter_max_retries,
            )
        return self.client

    @staticmethod
    def has_triage_trigger(text):
        lower = str(text or "").lower()
        return any(term in lower for term in TRIAGE_TERMS)

    def respond(self, messages, project=None):
        client_message = ""
        lines = []
        for message in messages or []:
            sender = "Client" if message.get("from_user") != self.user_id else "Isaac"
            text = str(message.get("message") or "").strip()
            lines.append(f"{sender}: {text[:1200]}")
            if sender == "Client":
                client_message = text
        if not client_message.strip():
            return {"decision": "triage", "reason": "empty client message", "reply": "", "client_message": ""}

        if not self.settings.auto_reply_enabled:
            return {
                "decision": "triage",
                "reason": "auto reply disabled",
                "reply": "",
                "client_message": client_message,
            }

        if self.has_triage_trigger(client_message):
            return {
                "decision": "triage",
                "reason": "high-risk topic requires Isaac review",
                "reply": "",
                "client_message": client_message,
            }

        project = project or {}
        project_text = (
            f"Project title: {project.get('title') or ''}\n"
            f"Project description: {(project.get('description') or '')[:3000]}"
        )
        prompt = f"""
Verified profile context (only use facts from this context):
{self.profile_context[:7000]}

Project context:
{project_text}

Conversation:
{chr(10).join(lines[-10:])}

You are handling incoming Freelancer messages as Isaac. Decide whether to auto-reply or triage to Isaac.
Return ONLY valid JSON:
{{"decision": "auto_reply" or "triage", "reason": "short reason", "reply": "reply text if auto_reply else empty"}}

Auto-reply is only allowed for low-risk messages: greetings, thanks, acknowledgement, scheduling/next-step coordination, availability (individual, team available if needed, around 4 hours/day flexible), standard stack (Python/PySide6, SQLite, Tesseract OCR, PDF libraries, browser automation), asking for requirements/files, confirming receipt of documents, or confirming willingness to sign standard NDA, GDPR DPA, intellectual property assignment, exclusivity/non-reuse and development agreements as standard process before access.
Do NOT sign or accept documents automatically. Triage to Isaac for: attached contracts/agreements, signature requests, modified or non-standard legal terms, prices/budget/deadline changes, new or unclear scope, credentials/certificates/personal data, commitments, complaints, sensitive topics, or anything uncertain.
Rules for reply:
- Same language as the client's latest message.
- Short, natural, professional, plain text.
- Never invent experience, certifications, location, native language, or links.
- Never agree to price, deadline, scope changes, or legal terms automatically.
- Ask one useful question if helpful.
"""
        try:
            response = self.get_client().chat.completions.create(
                model=self.settings.openrouter_model,
                messages=[
                    {"role": "system", "content": "You triage and draft concise Freelancer client replies. Return JSON only."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=450,
                temperature=0.3,
                extra_body={"reasoning": {"enabled": False}},
            )
            text = (response.choices[0].message.content or "").strip()
            match = re.search(r"\{.*\}", text, flags=re.S)
            if not match:
                raise ValueError("no JSON in response")
            data = json.loads(match.group(0))
            decision = str(data.get("decision") or "triage").lower()
            reply = str(data.get("reply") or "").strip()
            if decision == "auto_reply" and reply:
                if not self.has_triage_trigger(reply):
                    return {
                        "decision": "auto_reply",
                        "reason": str(data.get("reason") or ""),
                        "reply": reply,
                        "client_message": client_message,
                    }
            return {
                "decision": "triage",
                "reason": str(data.get("reason") or "requires human review"),
                "reply": "",
                "client_message": client_message,
            }
        except Exception as e:
            logger.error("AutoResponder failed (%s); triaging", e)
            return {
                "decision": "triage",
                "reason": f"auto-responder error: {e}",
                "reply": "",
                "client_message": client_message,
            }
