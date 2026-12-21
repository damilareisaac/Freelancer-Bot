import re

from openai import OpenAI

from freelancer_bot.config import Settings


class QuestionGenerator:
    def __init__(self):
        settings = Settings.from_env()
        self.api_key = settings.openrouter_api_key
        self.base_url = settings.openrouter_base_url
        self.model = settings.openrouter_model
        self.site_url = settings.openrouter_site_url
        self.app_name = settings.openrouter_app_name
        self.timeout = settings.openrouter_timeout_seconds
        self.max_retries = settings.openrouter_max_retries

    def get_client(self):
        headers = {"X-Title": self.app_name}
        if self.site_url:
            headers["HTTP-Referer"] = self.site_url
        return OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            default_headers=headers,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )

    @staticmethod
    def fallback_questions():
        return [
            "What are the must-have acceptance criteria for the first deliverable?",
            "Which existing systems, files, or access will be available at kickoff?",
            "What is the ideal deadline and your preferred way to review progress?",
        ]

    def generate(self, project):
        title = str(project.get("title") or "")
        description = str(project.get("description") or project.get("preview_description") or "")[:6000]
        skills = ", ".join(str(j.get("name") or "") for j in (project.get("jobs") or []))
        hint = f"""
        Project title: {title}
        Skills: {skills}
        Project description:
        {description}

        Write 3 short, specific clarification questions that a busy senior software engineer would ask before bidding.
        Requirements:
        - Focus on ambiguity that affects scope, architecture, risk, timeline, or access.
        - Do not ask about details already clearly answered in the description.
        - Keep each question under 30 words and practical for the client to answer.
        - Return plain text with one question per line, no greeting or explanation.
        """
        try:
            response = self.get_client().chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You write concise, high-signal project clarification questions.",
                    },
                    {"role": "user", "content": hint},
                ],
                max_tokens=300,
                temperature=0.4,
                extra_body={"reasoning": {"enabled": False}},
            )
            text = (response.choices[0].message.content or "").strip()
            questions = []
            for line in text.splitlines():
                line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip()
                if line.endswith("?") or ("?" in line and len(line) > 10):
                    questions.append(line)
            if questions:
                return questions[:4]
        except Exception:
            pass
        return self.fallback_questions()
