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


@dataclass(frozen=True)
class UniFiCommandResult:
    ok: bool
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

    def block_client(self, client_mac: str) -> UniFiCommandResult:
        if not self.config.UNIFI_ENABLE_BLOCK:
            logger.warning("UniFi client blocking disabled by UNIFI_ENABLE_BLOCK=false")
            return UniFiCommandResult(True, "Client blocking bypassed by configuration")

        last_error: Exception | None = None

        for attempt in range(1, self.config.UNIFI_RETRY_COUNT + 2):
            try:
                self.login()
                return self._post_block_client(client_mac)
            except (RequestException, UniFiPortalError) as exc:
                last_error = exc
                logger.warning("UniFi block-client attempt %s failed: %s", attempt, exc)

        raise UniFiPortalError(f"UniFi client blocking failed: {last_error}")

    def _post_authorize_guest(self, client_mac: str, minutes: int) -> AuthorizationResult:
        payload = {
            "cmd": "authorize-guest",
            "mac": client_mac,
            "minutes": minutes,
        }

        logger.info("Authorizing UniFi guest mac=%s minutes=%s", client_mac, minutes)
        data = self._post_stamgr_command(payload, "Guest authorization")
        return AuthorizationResult(True, "Guest authorized", data)

    def _post_block_client(self, client_mac: str) -> UniFiCommandResult:
        payload = {
            "cmd": "block-sta",
            "mac": client_mac,
        }

        logger.info("Blocking UniFi client mac=%s", client_mac)
        data = self._post_stamgr_command(payload, "Client blocking")
        return UniFiCommandResult(True, "Client blocked", data)

    def _post_stamgr_command(self, payload: dict[str, Any], operation: str) -> dict[str, Any]:
        url = (
            f"{self.config.normalized_unifi_base_url()}"
            f"/api/s/{self.config.UNIFI_SITE}/cmd/stamgr"
        )

        response = self.session.post(
            url,
            json=payload,
            timeout=self.config.UNIFI_TIMEOUT_SECONDS,
        )
        if response.status_code not in {200, 201}:
            raise UniFiPortalError(f"{operation} failed with HTTP {response.status_code}")

        data = response.json() if response.content else {}
        meta = data.get("meta", {})
        if meta.get("rc") == "error":
            message = meta.get("msg", f"UniFi returned an error during {operation.lower()}")
            raise UniFiPortalError(message)

        return data
