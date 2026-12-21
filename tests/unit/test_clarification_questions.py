import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from freelancer_bot.llm.clarification_questions import QuestionGenerator


class QuestionGeneratorTest(unittest.TestCase):
    def test_generates_questions_from_model_output(self):
        generator = QuestionGenerator()
        client = MagicMock()
        content = "1. Which Linux distribution do you want?\n- How many concurrent users need access?\n* Is the ERP a desktop or browser app?"
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )
        with patch.object(generator, "get_client", return_value=client):
            questions = generator.generate({"title": "ERP migration", "description": "Move to Linux", "jobs": []})
        self.assertEqual(len(questions), 3)
        self.assertIn("Linux distribution", questions[0])

    def test_falls_back_on_error(self):
        generator = QuestionGenerator()
        with patch.object(generator, "get_client", side_effect=RuntimeError("bad key")):
            questions = generator.generate({"title": "ERP migration", "description": "Move to Linux"})
        self.assertTrue(questions)
        self.assertIn("?", questions[0])


if __name__ == "__main__":
    unittest.main()
