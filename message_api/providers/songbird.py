"""
Songbird SMS gateway: `POST {base}/sendtext` with a JSON body, so keys never
appear in a URL. Status "0" is accepted; "101" (internal error) and "137"
(rate limit) may be retried. The gateway refuses a message without
`callerID`: a masked message sends the registered mask, a non-masked one a
number the gateway has not registered.
"""
from django.conf import settings

import requests
from urllib3.exceptions import ConnectTimeoutError, MaxRetryError

from message_api.providers.base import Provider, SendError

ACCEPTED = "0"
RETRYABLE = {"101", "137"}


def _never_reached(error):
    """A refused or timed-out connection, so nothing was sent."""
    if isinstance(error, requests.ConnectTimeout):
        return True
    cause = error.args[0] if error.args else None
    return isinstance(cause, MaxRetryError) and isinstance(
        cause.reason, ConnectTimeoutError)


class SongbirdProvider(Provider):
    can_check_delivery = True

    def _post(self, path, payload):
        base = settings.SONGBIRD_SMS_BASE_URL.rstrip("/")
        if not base:
            raise SendError("SONGBIRD_SMS_BASE_URL is not set on the server.")
        keys = self.account.get_credentials()
        body = {
            "apikey": keys.get("api_key", ""),
            "secretkey": keys.get("secret_key", ""), **payload}
        try:
            response = requests.post(
                f"{base}/{path}", json=body, timeout=settings.SMS_TIMEOUT,
                allow_redirects=False)
        except requests.ConnectionError as error:
            if _never_reached(error):
                raise SendError(
                    "Could not reach the SMS gateway.", retry_safe=True)
            raise SendError(
                "The connection to the gateway failed. The message may "
                "have been sent.")
        except requests.Timeout:
            raise SendError(
                "The gateway did not answer in time. The message may have "
                "been sent.")
        except requests.RequestException as error:
            raise SendError(
                f"Gateway request failed ({type(error).__name__}).")
        if response.status_code >= 500:
            raise SendError(
                f"Gateway error (HTTP {response.status_code}).",
                retry_safe=True)
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise SendError(
                f"Unexpected gateway answer (HTTP {response.status_code}).")
        return data

    def send(self, message):
        key = "masked_sender_id" if message.masked else "non_masked_sender_id"
        caller = self.config.get(key)
        if not caller:
            kind = "masked" if message.masked else "non-masked"
            raise SendError(f"This sender has no {kind} sender value.")
        data = self._post("sendtext", {
            "callerID": caller, "toUser": message.to.lstrip("+"),
            "messageContent": message.body})
        code = str(data.get("Status", "")).strip()
        if code != ACCEPTED:
            text = " ".join(filter(None, [
                str(data.get("Text") or "").strip(),
                str(data.get("StatusDescription") or "").strip()]))
            raise SendError(
                f"Gateway refused the message ({code}): {text}"[:500],
                retry_safe=code in RETRYABLE)
        return str(data.get("Message_ID") or "")

    def delivery_status(self, message_id):
        return self._post("getstatus", {"messageid": message_id})
