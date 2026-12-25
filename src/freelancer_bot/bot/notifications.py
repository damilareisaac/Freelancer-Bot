import requests

from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = get_logger(__name__)


class TelegramNotifier:
    def __init__(self, settings=None):
        self.settings = settings or Settings.from_env()

    @property
    def enabled(self):
        return bool(
            self.settings.telegram_bot_token and self.settings.telegram_chat_id
        )

    def send(self, message):
        settings = self.settings
        if not self.enabled:
            logger.info("Telegram not configured; triage message:\n%s", message)
            return False
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        payload = {
            "chat_id": settings.telegram_chat_id,
            "text": message[:4000],
            "disable_web_page_preview": True,
        }
        try:
            response = requests.post(url, json=payload, timeout=20)
            if response.status_code >= 400:
                logger.error(
                    "Telegram send failed (%s): %s",
                    response.status_code,
                    response.text[:300],
                )
                return False
            return True
        except requests.RequestException as e:
            detail = str(e).replace(settings.telegram_bot_token, "***")
            logger.error("Telegram request failed: %s", detail)
            return False
