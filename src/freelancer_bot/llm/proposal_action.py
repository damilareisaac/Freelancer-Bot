from functools import partial
import json
from openai import OpenAI

from freelancer_bot.analysis.proposal_quality import (
    AI_CLICHES,
    evaluate_proposal,
    unverified_personal_claim,
)
from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = partial(get_logger, __name__)
default_proposal = """I have read through your project description,\
I can help you complete the project. I will be looking forward to hearing from you \
to discuss it further."""


class ProposalAction:
    def __init__(self) -> None:
        settings = Settings.from_env()
        self.open_router_api_key = settings.openrouter_api_key
        self.base_url = settings.openrouter_base_url
        self.model = settings.openrouter_model
        self.site_url = settings.openrouter_site_url
        self.app_name = settings.openrouter_app_name
        self.timeout = settings.openrouter_timeout_seconds
        self.max_retries = settings.openrouter_max_retries
        self.daily_cost_limit = settings.openrouter_daily_cost_limit
        self.cost_today = 0.0
        self.bid_cache_file_path = "bid_cache.json"
        self._client = None

    def get_client(self) -> OpenAI:
        if self._client is None:
            default_headers = {"X-Title": self.app_name}
            if self.site_url:
                default_headers["HTTP-Referer"] = self.site_url
            self._client = OpenAI(
                api_key=self.open_router_api_key,
                base_url=self.base_url,
                default_headers=default_headers,
                timeout=self.timeout,
                max_retries=self.max_retries,
            )
        return self._client

    def get_proposal(
        self,
        description,
        title: str = "",
        competitor_context: str = "",
        user_skills: str = "",
        proof_context: str = "",
        style_instruction: str = "",
        urgency_context: str = "",
    ) -> str:
        description = str(description or "")[:6000]
        extra_context = ""
        if user_skills:
            extra_context += f"\nIsaac's verified account skills: {user_skills}\n"
        if proof_context:
            extra_context += (
                "\nVerified profile context (real account data only; use sparingly "
                "and only if genuinely relevant; never invent links or metrics):\n"
                f"{proof_context}\n"
            )
        if competitor_context:
            extra_context += (
                "\nCompetitor context (use only to spot patterns and gaps; "
                "do not copy wording, mention competitors, or invent experience):\n"
                f"{competitor_context}\n"
            )
        if style_instruction:
            extra_context += f"\nWriting style for this bid: {style_instruction}\n"
        if urgency_context:
            extra_context += (
                "\nUrgency note: this project is marked urgent or explicitly asks "
                "for a fast turnaround. Acknowledge that urgency naturally and "
                "mention that you can start promptly, without overpromising.\n"
            )
        hint = str(
            f"""
            Project title: {title}
            Project description:
            {description}
            {extra_context}
            Write the body of a bid proposal from Isaac, an experienced software and AI engineer.

            Guidelines:
            - Sound like a busy senior engineer writing a direct reply, not an AI assistant or salesperson.
            - Use natural contractions where they fit (I'm, I'd) and vary sentence length.
            - Reference one concrete detail from the project and briefly explain your approach.
            - Keep it concise: 70-120 words, plain text only, no bullet lists or markdown.
            - Be honest and specific. Never claim past projects, clients, years of experience, or domain history. Do not invent metrics or tools.
            - Avoid AI/corporate phrases such as "I'd love to", "leverage", "seamless", "robust", "comprehensive", "passionate", "proven track record", or "look no further". Do not start with "I can help" or "I understand".
            - Focus on how you would approach this project, not on claiming similar past work.
            - Write in the same language as the project description.
            - Do not include a greeting, sign-off, your name, headings, markdown, emojis, or placeholders like [your rate].
            - Include one specific, genuine question that invites the client to reply. Put it near the start when it fits naturally; otherwise end with it.
            - If the project is urgent, address the urgency naturally and mention availability to start promptly.
            - Never claim to be based in, from, or a native/fluent speaker of any country or language unless it is explicitly present in Verified profile context. Never claim citizenship, visas, or work authorization.
            """
        )
        try:
            res = self.get_client().chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You write concise, natural freelance project proposals in plain text.",
                    },
                    {"role": "user", "content": hint},
                ],
                max_tokens=500,
                temperature=0.5,
                extra_body={"reasoning": {"enabled": False}},
            )
            if self.daily_cost_limit > 0:
                usage = getattr(res, "usage", None)
                cost = getattr(usage, "cost", None) if usage else None
                if cost is None and usage is not None:
                    cost = getattr(usage, "model_extra", {}).get("cost")
                try:
                    self.cost_today += float(cost or 0)
                except (TypeError, ValueError):
                    pass
            response_text = (res.choices[0].message.content or "").strip()
            if not response_text:
                logger(to_console=True).error("Empty proposal from OpenRouter")
                return default_proposal
            issues = evaluate_proposal(
                response_text,
                proof_context=proof_context,
                urgent=bool(urgency_context),
            )
            if issues:
                logger(to_console=True).error(
                    f"Proposal failed quality check ({', '.join(issues)}); retrying once"
                )
                retry_hint = hint + (
                    "\nFix these issues in the rewrite: " + ", ".join(issues) + ". "
                    "Write as a real engineer in plain text. Include one specific question. "
                    "Do not make unverified location, language, visa, or experience claims. "
                    "Avoid these phrases: " + ", ".join(AI_CLICHES[:12]) + "."
                )
                retry = self.get_client().chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You write concise, natural freelance project proposals in plain text.",
                        },
                        {"role": "user", "content": retry_hint},
                    ],
                    max_tokens=500,
                    temperature=0.4,
                    extra_body={"reasoning": {"enabled": False}},
                )
                response_text = (retry.choices[0].message.content or "").strip()
                if not response_text or evaluate_proposal(
                    response_text,
                    proof_context=proof_context,
                    urgent=bool(urgency_context),
                ):
                    fallback = (
                        "I'd start by clarifying the key requirements, then break the work "
                        "into clear milestones so you can review progress early. "
                        "What would a successful first deliverable look like for you?"
                    )
                    if urgency_context:
                        fallback = (
                            "I can start promptly and focus first on the most urgent piece. "
                            "What would you like completed in the first milestone?"
                        )
                    response_text = fallback
            if "?" not in response_text:
                response_text = (
                    response_text.rstrip()
                    + " What would a successful first deliverable look like for you?"
                )
            if len(response_text) > 1500:
                logger().info(
                    f"OpenRouter response of length {len(response_text)} is too long, truncating..."
                )
                return f"{response_text[:1400]}..."

            return response_text
        except Exception as e:
            logger(to_console=True).error(f"Error in OpenRouter: {e}")
            return default_proposal

    def draft_reply(self, conversation, project_title: str = "") -> str:
        fallback = (
            "Thanks for the message. I'd be happy to discuss the project in "
            "more detail. Could you share the next step you'd like to take?"
        )
        hint = (
            f"Project: {project_title}\n"
            f"Conversation:\n{conversation}\n\n"
            "Write a concise, natural reply from Isaac, a software and AI engineer. "
            "Be helpful, specific, and professional. Plain text only, no markdown, "
            "no invented experience, no placeholders. Keep it under 90 words."
        )
        try:
            res = self.get_client().chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You write concise, natural client replies for a freelance engineer.",
                    },
                    {"role": "user", "content": hint},
                ],
                max_tokens=250,
                temperature=0.4,
                extra_body={"reasoning": {"enabled": False}},
            )
            text = (res.choices[0].message.content or "").strip()
            return text or fallback
        except Exception as e:
            logger(to_console=True).error(f"Error in OpenRouter reply draft: {e}")
            return fallback

    def read_bid_cache(self):
        with open("bid_cache.json", "r+") as f:
            try:
                json_file = json.load(f)
            except Exception as e:
                logger().exception(f"Error reading bid json file: {e}")
                json_file = {}
        return json_file

    def update_bid_cache(self, link, proposal):
        bid_cache = self.read_bid_cache()
        with open(self.bid_cache_file_path, "w+") as f:
            bid_cache.update({link: proposal})
            json.dump(bid_cache, f, indent=4)

    def delete_proposal_from_cache(self, link):
        bid_cache = self.read_bid_cache()
        if link in bid_cache:
            del bid_cache[link]
        with open(self.bid_cache_file_path, "w+") as f:
            json.dump(bid_cache, f, indent=4)

    def check_proposal_in_cache_for_link(self, link):
        bid_cache = self.read_bid_cache()
        if link in bid_cache:
            return bid_cache[link]
        return None
