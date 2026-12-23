import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from freelancer_bot.bot.notifications import WhatsAppNotifier
from freelancer_bot.cli.watch_messages import process_threads
from freelancer_bot.config import Settings
from freelancer_bot.llm.auto_responder import AutoResponder


class WhatsAppNotifierTest(unittest.TestCase):
    def make_notifier(self, env):
        with patch.dict(os.environ, env, clear=False):
            settings = Settings.from_env()
        return WhatsAppNotifier(settings)

    @patch("freelancer_bot.bot.notifications.requests.post")
    def test_meta_provider(self, post_mock):
        post_mock.return_value = SimpleNamespace(status_code=200, text="ok")
        notifier = self.make_notifier({
            "WHATSAPP_PROVIDER": "meta",
            "WHATSAPP_ACCESS_TOKEN": "token",
            "WHATSAPP_PHONE_NUMBER_ID": "123",
            "WHATSAPP_TO": "447000000000",
        })
        self.assertTrue(notifier.send("hello"))
        post_mock.assert_called_once()

    @patch("freelancer_bot.bot.notifications.requests.post")
    def test_twilio_provider(self, post_mock):
        post_mock.return_value = SimpleNamespace(status_code=201, text="ok")
        notifier = self.make_notifier({
            "WHATSAPP_PROVIDER": "twilio",
            "TWILIO_ACCOUNT_SID": "sid",
            "TWILIO_AUTH_TOKEN": "token",
            "TWILIO_FROM": "+14150000000",
            "WHATSAPP_TO": "+447000000000",
        })
        self.assertTrue(notifier.send("hello"))
        post_mock.assert_called_once()


class AutoResponderTest(unittest.TestCase):
    def make_responder(self, env=None, user_id=42):
        with patch.dict(os.environ, env or {}, clear=False):
            return AutoResponder("Verified profile context", user_id=user_id)

    def test_triages_high_risk_topics(self):
        responder = self.make_responder()
        result = responder.respond(
            [{"from_user": 99, "message": "Can we change the budget and sign the NDA?"}]
        )
        self.assertEqual(result["decision"], "triage")

    def test_auto_reply_json(self):
        responder = self.make_responder({"AUTO_REPLY_ENABLED": "true"})
        client = MagicMock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(
                content='{"decision":"auto_reply","reason":"simple","reply":"Gracias, lo reviso y te confirmo."}'
            ))]
        )
        with patch.object(responder, "get_client", return_value=client):
            result = responder.respond([{"from_user": 99, "message": "Gracias!"}])
        self.assertEqual(result["decision"], "auto_reply")
        self.assertIn("Gracias", result["reply"])


    def test_standard_legal_willingness_can_auto_reply(self):
        responder = self.make_responder({"AUTO_REPLY_ENABLED": "true"})
        client = MagicMock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(
                content='{"decision":"auto_reply","reason":"standard legal confirmation","reply":"Sí, estoy dispuesto a revisar y firmar el NDA, DPA RGPD y cesión de PI como parte del proceso estándar."}'
            ))]
        )
        with patch.object(responder, "get_client", return_value=client):
            result = responder.respond([{"from_user": 99, "message": "Are you willing to sign the NDA, GDPR DPA and IP assignment?"}])
        self.assertEqual(result["decision"], "auto_reply")
        self.assertIn("NDA", result["reply"])


class WatchProcessTest(unittest.TestCase):
    def test_processes_auto_reply_and_triage(self):
        client = MagicMock()
        client.get_threads.return_value = {
            "threads": [
                {"id": 1, "thread": {"message": {"id": 10, "from_user": 99}, "context": {"type": "project", "id": 5}}},
                {"id": 2, "thread": {"message": {"id": 20, "from_user": 99}, "context": {"type": "project", "id": 6}}},
            ]
        }
        client.get_messages.return_value = {"messages": [{"from_user": 99, "message": "hi"}]}
        client._request.return_value = {"result": {"title": "Project"}}
        responder = MagicMock()
        responder.respond.side_effect = [
            {"decision": "auto_reply", "reply": "Hola, gracias.", "client_message": "hi"},
            {"decision": "triage", "reply": "", "client_message": "need contract", "reason": "legal"},
        ]
        notifier = MagicMock()
        with tempfile.TemporaryDirectory() as tmp:
            state_path = os.path.join(tmp, "state.json")
            state = {}
            processed = process_threads(client, 42, responder, notifier, state, state_path)
            self.assertEqual(processed, 2)
            self.assertEqual(client.post_message.call_count, 1)
            notifier.send.assert_called_once()
            self.assertEqual(state["1"], 10)
            self.assertEqual(state["2"], 20)
            self.assertTrue(os.path.exists(state_path))


if __name__ == "__main__":
    unittest.main()