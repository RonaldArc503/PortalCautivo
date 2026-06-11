import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import firebase_admin
import requests
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials, firestore
from google.api_core.exceptions import AlreadyExists
from requests import RequestException

from config import Config
from utils.validators import (
    format_carnet_input,
    format_person_name,
    is_valid_carnet,
    is_valid_institutional_email,
    is_valid_person_name,
    normalize_institutional_email,
)

logger = logging.getLogger(__name__)


class FirebasePortalError(RuntimeError):
    pass


@dataclass(frozen=True)
class FirebaseUser:
    uid: str
    email: str
    id_token: str
    refresh_token: str
    first_name: str = ""
    last_name: str = ""
    carnet: str = ""

    @property
    def full_name(self) -> str:
        return " ".join(part for part in (self.first_name, self.last_name) if part).strip()


class FirebasePortalService:
    def __init__(self, config: type[Config] = Config):
        self.config = config

    def register_user(self, first_name: str, last_name: str, email: str, carnet: str) -> FirebaseUser:
        first_name = format_person_name(first_name)
        last_name = format_person_name(last_name)
        email = normalize_institutional_email(email)
        carnet = format_carnet_input(carnet)

        if not first_name or not is_valid_person_name(first_name):
            raise FirebasePortalError("First name can only contain letters and spaces.")
        if not last_name or not is_valid_person_name(last_name):
            raise FirebasePortalError("Last name can only contain letters and spaces.")
        if not is_valid_institutional_email(email):
            raise FirebasePortalError("Use an institutional email ending in @catolica.edu.sv.")
        if not is_valid_carnet(carnet):
            raise FirebasePortalError("Carnet must match 2022-CG-654.")

        payload = {
            "email": email,
            "password": carnet,
            "returnSecureToken": True,
        }
        data = self._auth_request("accounts:signUp", payload)
        user = self._user_from_auth_response(data, first_name, last_name, carnet)

        try:
            self._create_user_profile(user, first_name, last_name, email, carnet)
        except FirebasePortalError:
            self._delete_auth_user(user.uid)
            raise

        return user

    def login_user(self, email: str, carnet: str) -> FirebaseUser:
        email = normalize_institutional_email(email)
        carnet = format_carnet_input(carnet)

        if not is_valid_institutional_email(email):
            raise FirebasePortalError("Use an institutional email ending in @catolica.edu.sv.")
        if not is_valid_carnet(carnet):
            raise FirebasePortalError("Carnet must match 2022-CG-654.")

        payload = {
            "email": email,
            "password": carnet,
            "returnSecureToken": True,
        }
        data = self._auth_request("accounts:signInWithPassword", payload)
        user = self._user_with_profile(self._user_from_auth_response(data, carnet=carnet))
        if self.is_user_blocked(user.uid):
            raise FirebasePortalError("This account is blocked. Contact the network administrator.")
        return user

    def save_connection(
        self,
        user: FirebaseUser,
        context: dict[str, str],
        client_mac: str,
        authorization_response: dict[str, Any] | None,
    ) -> None:
        db = self._firestore_client()
        now = datetime.now(timezone.utc)
        user_ref = db.collection(self.config.FIREBASE_USERS_COLLECTION).document(user.uid)
        student = {
            "uid": user.uid,
            "email": user.email,
            "firstName": user.first_name,
            "lastName": user.last_name,
            "fullName": user.full_name,
            "carnet": user.carnet,
        }
        user_update = {
            "uid": user.uid,
            "email": user.email,
            "carnet": user.carnet,
            "lastDeviceMac": client_mac,
            "lastDeviceAp": context.get("ap", ""),
            "lastDeviceSsid": context.get("ssid", ""),
            "lastDeviceGatewayId": context.get("id", ""),
            "lastDeviceSite": context.get("site", self.config.UNIFI_SITE),
            "lastUnifiContext": context,
            "lastLoginAt": now,
            "updatedAt": now,
        }
        if user.first_name:
            user_update["firstName"] = user.first_name
        if user.last_name:
            user_update["lastName"] = user.last_name
        if user.full_name:
            user_update["fullName"] = user.full_name

        user_ref.set(user_update, merge=True)
        user_ref.collection("connections").add(
            {
                "uid": user.uid,
                "email": user.email,
                "carnet": user.carnet,
                "student": student,
                "mac": client_mac,
                "ssid": context.get("ssid", ""),
                "ap": context.get("ap", ""),
                "gatewayId": context.get("id", ""),
                "site": context.get("site", self.config.UNIFI_SITE),
                "unifiContext": context,
                "type": "guest_authorized",
                "redirectUrl": context.get("url", ""),
                "authorizationResponse": authorization_response or {},
                "createdAt": now,
            }
        )

    def list_users(self) -> list[dict[str, Any]]:
        try:
            users: list[dict[str, Any]] = []
            for snapshot in self._firestore_client().collection(self.config.FIREBASE_USERS_COLLECTION).stream():
                data = snapshot.to_dict() or {}
                data["uid"] = data.get("uid") or snapshot.id
                users.append(data)
            users.sort(key=lambda item: (item.get("fullName") or item.get("email") or item.get("uid") or "").lower())
            return users
        except FirebasePortalError:
            raise
        except Exception as exc:
            raise FirebasePortalError("Unable to load users from Firestore.") from exc

    def is_user_blocked(self, uid: str) -> bool:
        if not uid:
            return False
        try:
            snapshot = self._firestore_client().collection(self.config.FIREBASE_USERS_COLLECTION).document(uid).get()
            if not snapshot.exists:
                return False
            data = snapshot.to_dict() or {}
            return bool(data.get("blocked", False))
        except FirebasePortalError:
            raise
        except Exception as exc:
            raise FirebasePortalError("Unable to verify account access right now.") from exc

    def set_user_blocked(self, uid: str, blocked: bool, mac: str = "") -> None:
        if not uid:
            raise FirebasePortalError("User id is required.")

        now = datetime.now(timezone.utc)
        update_data: dict[str, Any] = {
            "blocked": blocked,
            "updatedAt": now,
        }
        if blocked:
            update_data.update(
                {
                    "blockedAt": now,
                    "blockedBy": "admin",
                    "lastBlockedMac": mac,
                }
            )
        else:
            update_data["unblockedAt"] = now

        try:
            self._firestore_client().collection(self.config.FIREBASE_USERS_COLLECTION).document(uid).set(
                update_data,
                merge=True,
            )
        except FirebasePortalError:
            raise
        except Exception as exc:
            raise FirebasePortalError("Unable to update this user in Firestore.") from exc

    def _auth_request(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.config.FIREBASE_WEB_API_KEY:
            raise FirebasePortalError("Firebase Web API key is not configured.")

        url = (
            f"{self.config.FIREBASE_AUTH_REST_BASE_URL.rstrip('/')}/{method}"
            f"?key={self.config.FIREBASE_WEB_API_KEY}"
        )
        try:
            response = requests.post(url, json=payload, timeout=10)
            data = response.json() if response.content else {}
        except (RequestException, ValueError) as exc:
            raise FirebasePortalError("Firebase authentication is unavailable.") from exc

        if response.status_code >= 400:
            message = data.get("error", {}).get("message", "Firebase authentication failed.")
            raise FirebasePortalError(self._friendly_auth_error(message))
        return data

    def _firestore_client(self):
        try:
            if not firebase_admin._apps:
                if self.config.FIREBASE_CREDENTIALS_JSON:
                    info = json.loads(self.config.FIREBASE_CREDENTIALS_JSON)
                    cred = credentials.Certificate(info)
                    firebase_admin.initialize_app(
                        cred,
                        {"projectId": self.config.FIREBASE_PROJECT_ID or info.get("project_id")},
                    )
                elif self.config.FIREBASE_CREDENTIALS_PATH:
                    cred = credentials.Certificate(self.config.FIREBASE_CREDENTIALS_PATH)
                    firebase_admin.initialize_app(cred, {"projectId": self.config.FIREBASE_PROJECT_ID})
                else:
                    firebase_admin.initialize_app(options={"projectId": self.config.FIREBASE_PROJECT_ID})

            return firestore.client()
        except Exception as exc:
            raise FirebasePortalError("Firestore is not configured or unavailable.") from exc

    def _create_user_profile(
        self,
        user: FirebaseUser,
        first_name: str,
        last_name: str,
        email: str,
        carnet: str,
    ) -> None:
        db = self._firestore_client()
        now = datetime.now(timezone.utc)

        index_ref = db.collection(self.config.FIREBASE_CARNET_INDEX_COLLECTION).document(carnet)
        try:
            index_ref.create(
                {
                    "uid": user.uid,
                    "email": email,
                    "carnet": carnet,
                    "createdAt": now,
                }
            )
        except AlreadyExists as exc:
            raise FirebasePortalError("That carnet is already registered.") from exc
        except Exception as exc:
            raise FirebasePortalError("Unable to reserve this carnet right now.") from exc

        user_ref = db.collection(self.config.FIREBASE_USERS_COLLECTION).document(user.uid)
        try:
            user_ref.set(
                {
                    "uid": user.uid,
                    "firstName": first_name,
                    "lastName": last_name,
                    "fullName": " ".join(part for part in (first_name, last_name) if part).strip(),
                    "email": email,
                    "carnet": carnet,
                    "createdAt": now,
                    "updatedAt": now,
                },
                merge=True,
            )
        except Exception as exc:
            index_ref.delete()
            raise FirebasePortalError("Unable to save the user profile right now.") from exc

    def _delete_auth_user(self, uid: str) -> None:
        try:
            firebase_auth.delete_user(uid)
        except Exception:
            logger.exception("Failed to clean up Firebase Auth user uid=%s after profile creation error", uid)

    def _user_with_profile(self, user: FirebaseUser) -> FirebaseUser:
        try:
            snapshot = (
                self._firestore_client()
                .collection(self.config.FIREBASE_USERS_COLLECTION)
                .document(user.uid)
                .get()
            )
            if not snapshot.exists:
                return user
            data = snapshot.to_dict() or {}
            return FirebaseUser(
                uid=user.uid,
                email=user.email,
                id_token=user.id_token,
                refresh_token=user.refresh_token,
                first_name=data.get("firstName", user.first_name) or user.first_name,
                last_name=data.get("lastName", user.last_name) or user.last_name,
                carnet=data.get("carnet", user.carnet) or user.carnet,
            )
        except Exception:
            logger.exception("Failed to load Firestore profile for uid=%s", user.uid)
            return user

    @staticmethod
    def _user_from_auth_response(
        data: dict[str, Any],
        first_name: str = "",
        last_name: str = "",
        carnet: str = "",
    ) -> FirebaseUser:
        return FirebaseUser(
            uid=data.get("localId", ""),
            email=data.get("email", ""),
            id_token=data.get("idToken", ""),
            refresh_token=data.get("refreshToken", ""),
            first_name=first_name,
            last_name=last_name,
            carnet=carnet,
        )

    @staticmethod
    def _friendly_auth_error(message: str) -> str:
        messages = {
            "EMAIL_EXISTS": "That email is already registered.",
            "EMAIL_NOT_FOUND": "No account exists for that email.",
            "INVALID_LOGIN_CREDENTIALS": "Invalid email or password.",
            "INVALID_PASSWORD": "Invalid email or password.",
            "USER_DISABLED": "This account is disabled.",
            "WEAK_PASSWORD : Password should be at least 6 characters": "Password must be at least 6 characters.",
            "INVALID_EMAIL": "Enter a valid email address.",
            "MISSING_PASSWORD": "Carnet is required.",
        }
        return messages.get(message, message.replace("_", " ").capitalize())
