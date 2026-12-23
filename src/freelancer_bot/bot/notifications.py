import requests

from freelancer_bot.config import Settings
from freelancer_bot.logging_config import get_logger

logger = get_logger(__name__)


class WhatsAppNotifier:
    def __init__(self, settings=None):
        self.settings = settings or Settings.from_env()

    @property
    def enabled(self):
        return self.settings.whatsapp_provider in {"meta", "twilio"}

    def send(self, message):
        provider = self.settings.whatsapp_provider
        if provider == "meta":
            return self._send_meta(message)
        if provider == "twilio":
            return self._send_twilio(message)
        logger.info("WhatsApp not configured; triage message:\n%s", message)
        return False

    def _send_meta(self, message):
        settings = self.settings
        if not (settings.whatsapp_access_token and settings.whatsapp_phone_number_id and settings.whatsapp_to):
            logger.error("Meta WhatsApp settings are incomplete; message not sent")
            return False
        url = f"https://graph.facebook.com/v20.0/{settings.whatsapp_phone_number_id}/messages"
        if settings.whatsapp_template_name:
            payload = {
                "messaging_product": "whatsapp",
                "to": settings.whatsapp_to,
                "type": "template",
                "template": {
                    "name": settings.whatsapp_template_name,
                    "language": {"code": settings.whatsapp_template_language},
                    "components": [
                        {
                            "type": "body",
                            "parameters": [{"type": "text", "text": message[:1000]}],
                        }
                    ],
                },
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "to": settings.whatsapp_to,
                "type": "text",
                "text": {"body": message[:4000]},
            }
        try:
            response = requests.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
                timeout=20,
            )
            if response.status_code >= 400:
                logger.error("Meta WhatsApp send failed (%s): %s", response.status_code, response.text[:300])
                return False
            return True
        except requests.RequestException as e:
            logger.error("Meta WhatsApp request failed: %s", e)
            return False

    def _send_twilio(self, message):
        settings = self.settings
        if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from and settings.whatsapp_to):
            logger.error("Twilio WhatsApp settings are incomplete; message not sent")
            return False
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
        to_number = settings.whatsapp_to if settings.whatsapp_to.startswith("whatsapp:") else f"whatsapp:{settings.whatsapp_to}"
        from_number = settings.twilio_from if settings.twilio_from.startswith("whatsapp:") else f"whatsapp:{settings.twilio_from}"
        try:
            response = requests.post(
                url,
                data={"From": from_number, "To": to_number, "Body": message[:1600]},
                auth=(settings.twilio_account_sid, settings.twilio_auth_token),
                timeout=20,
            )
            if response.status_code >= 400:
                logger.error("Twilio WhatsApp send failed (%s): %s", response.status_code, response.text[:300])
                return False
            return True
        except requests.RequestException as e:
            logger.error("Twilio WhatsApp request failed: %s", e)
            return False
