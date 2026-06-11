import logging
from typing import Any

from config import Config
from services.firebase_auth import FirebasePortalError, FirebasePortalService, FirebaseUser

logger = logging.getLogger(__name__)


def save_connection_job(
    user_data: dict[str, Any],
    context: dict[str, str],
    client_mac: str,
    authorization_response: dict[str, Any],
) -> None:
    try:
        user = FirebaseUser(
            uid=user_data.get("uid", ""),
            email=user_data.get("email", ""),
            id_token="",
            refresh_token="",
            first_name=user_data.get("first_name", ""),
            last_name=user_data.get("last_name", ""),
            carnet=user_data.get("carnet", ""),
        )
        FirebasePortalService(Config).save_connection(
            user,
            context,
            client_mac,
            authorization_response,
        )
    except FirebasePortalError:
        logger.exception("Firestore save failed for uid=%s mac=%s", user_data.get("uid"), client_mac)
        raise
