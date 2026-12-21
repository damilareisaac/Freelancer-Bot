import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from freelancer_bot.llm.proposal_action import ProposalAction, default_proposal


class ProposalActionTest(unittest.TestCase):
    def make_chat_response(self, content):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )

    def test_creates_openrouter_client_with_defaults(self):
        with patch.dict(
            os.environ,
            {"OPENROUTER_API_KEY": "key"},
            clear=True,
        ), patch("freelancer_bot.llm.proposal_action.OpenAI") as openai_cls:
            action = ProposalAction()
            client = action.get_client()

        self.assertIs(client, openai_cls.return_value)
        openai_cls.assert_called_once_with(
            api_key="key",
            base_url="https://openrouter.ai/api/v1",
            default_headers={"X-Title": "Freelancer-Bot"},
            timeout=60,
            max_retries=2,
        )
        self.assertEqual(action.model, "deepseek/deepseek-v4.1-flash")

    def test_creates_openrouter_client_with_custom_settings(self):
        env = {
            "OPENROUTER_API_KEY": "key",
            "OPENROUTER_BASE_URL": "https://router.example/v1",
            "OPENROUTER_MODEL": "deepseek/test-model",
            "OPENROUTER_SITE_URL": "https://bot.example",
            "OPENROUTER_APP_NAME": "My Bot",
        }
        with patch.dict(os.environ, env, clear=True), patch(
            "freelancer_bot.llm.proposal_action.OpenAI"
        ) as openai_cls:
            action = ProposalAction()
            action.get_client()

        openai_cls.assert_called_once_with(
            api_key="key",
            base_url="https://router.example/v1",
            default_headers={
                "X-Title": "My Bot",
                "HTTP-Referer": "https://bot.example",
            },
            timeout=60,
            max_retries=2,
        )
        self.assertEqual(action.model, "deepseek/test-model")

    def test_get_proposal_uses_chat_completions(self):
        with patch.dict(
            os.environ,
            {
                "OPENROUTER_API_KEY": "key",
                "OPENROUTER_MODEL": "test-model",
            },
            clear=True,
        ):
            action = ProposalAction()

        client = MagicMock()
        client.chat.completions.create.return_value = self.make_chat_response(
            "I can build this integration and start promptly. I'll review the CSV format, "
            "handle edge cases, and deliver a clear summary for your team. "
            "What is your first priority?"
        )
        with patch.object(action, "get_client", return_value=client):
            result = action.get_proposal(
                "Build a CSV report tool",
                title="CSV Tool",
                competitor_context="Competitor median price: 350",
                user_skills="Python, Django",
                proof_context="Relevant portfolio item: BI Dashboard",
                style_instruction="Use a compact 3-step plan.",
                urgency_context="Urgent project - acknowledge urgency.",
            )

        self.assertIn("I can build this integration", result)
        self.assertIn("?", result)
        client.chat.completions.create.assert_called_once()
        kwargs = client.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["model"], "test-model")
        self.assertEqual(kwargs["max_tokens"], 500)
        self.assertEqual(
            kwargs["extra_body"],
            {"reasoning": {"enabled": False}},
        )
        self.assertEqual(kwargs["messages"][0]["role"], "system")
        prompt = kwargs["messages"][1]["content"]
        self.assertIn("Build a CSV report tool", prompt)
        self.assertIn("CSV Tool", prompt)
        self.assertIn("Competitor median price: 350", prompt)
        self.assertIn("Python, Django", prompt)
        self.assertIn("BI Dashboard", prompt)
        self.assertIn("compact 3-step plan", prompt)
        self.assertIn("marked urgent", prompt)

    def test_missing_question_is_added_after_retry(self):
        action = ProposalAction()
        client = MagicMock()
        client.chat.completions.create.side_effect = [
            self.make_chat_response(
                "I can build this report tool for your team and deliver the summary "
                "with clear formatting and careful handling of edge cases."
            ),
            self.make_chat_response(
                "I can build this report tool for your team and deliver the summary "
                "with clear formatting and careful handling of edge cases. "
                "What is your first priority?"
            ),
        ]
        with patch.object(action, "get_client", return_value=client):
            result = action.get_proposal("Build a CSV report tool")
        self.assertEqual(client.chat.completions.create.call_count, 2)
        self.assertIn("?", result)
        self.assertIn("I can build this report tool", result)

    def test_empty_response_falls_back_to_default(self):
        action = ProposalAction()
        client = MagicMock()
        client.chat.completions.create.return_value = self.make_chat_response(
            "   "
        )
        with patch.object(action, "get_client", return_value=client):
            result = action.get_proposal("Build a CSV report tool")

        self.assertEqual(result, default_proposal)

    def test_api_error_falls_back_to_default(self):
        action = ProposalAction()
        client = MagicMock()
        client.chat.completions.create.side_effect = RuntimeError("bad key")
        with patch.object(action, "get_client", return_value=client):
            result = action.get_proposal("Build a CSV report tool")

        self.assertEqual(result, default_proposal)


if __name__ == "__main__":
    unittest.main()
