import logging
from dataclasses import dataclass
from typing import Any

import requests
from requests import RequestException

from config import Config

logger = logging.getLogger(__name__)


class UniFiPortalError(RuntimeError):
    pass


@dataclass(frozen=True)
class AuthorizationResult:
    authorized: bool
    message: str
    response: dict[str, Any] | None = None


class UniFiClient:
    def __init__(self, config: type[Config] = Config):
        self.config = config
        self.session = requests.Session()
        self.session.verify = config.UNIFI_VERIFY_SSL

    def login(self) -> None:
        url = f"{self.config.normalized_unifi_base_url()}/api/login"
        payload = {
            "username": self.config.UNIFI_USERNAME,
            "password": self.config.UNIFI_PASSWORD,
        }
        logger.info("Logging into UniFi controller at %s", url)

        response = self.session.post(
            url,
            json=payload,
            timeout=self.config.UNIFI_TIMEOUT_SECONDS,
        )
        if response.status_code not in {200, 201}:
            raise UniFiPortalError(f"UniFi login failed with HTTP {response.status_code}")

    def authorize_guest(self, client_mac: str, minutes: int | None = None) -> AuthorizationResult:
        if not self.config.UNIFI_ENABLE_AUTH:
            logger.warning("UniFi authorization disabled by UNIFI_ENABLE_AUTH=false")
            return AuthorizationResult(True, "Authorization bypassed for local testing")

        minutes = minutes or self.config.ACCESS_MINUTES
        last_error: Exception | None = None

        for attempt in range(1, self.config.UNIFI_RETRY_COUNT + 2):
            try:
                self.login()
                return self._post_authorize_guest(client_mac, minutes)
            except (RequestException, UniFiPortalError) as exc:
                last_error = exc
                logger.warning("UniFi authorization attempt %s failed: %s", attempt, exc)

        raise UniFiPortalError(f"UniFi authorization failed: {last_error}")

    def _post_authorize_guest(self, client_mac: str, minutes: int) -> AuthorizationResult:
        url = (
            f"{self.config.normalized_unifi_base_url()}"
            f"/api/s/{self.config.UNIFI_SITE}/cmd/stamgr"
        )
        payload = {
            "cmd": "authorize-guest",
            "mac": client_mac,
            "minutes": minutes,
        }

        logger.info("Authorizing UniFi guest mac=%s minutes=%s", client_mac, minutes)
        response = self.session.post(
            url,
            json=payload,
            timeout=self.config.UNIFI_TIMEOUT_SECONDS,
        )
        if response.status_code not in {200, 201}:
            raise UniFiPortalError(f"Guest authorization failed with HTTP {response.status_code}")

        data = response.json() if response.content else {}
        if data.get("meta", {}).get("rc") == "error":
            message = data.get("meta", {}).get("msg", "UniFi returned an authorization error")
            raise UniFiPortalError(message)

        return AuthorizationResult(True, "Guest authorized", data)
