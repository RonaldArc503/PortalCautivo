import functools
import hmac
import logging
from typing import Any

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from services.firebase_auth import FirebasePortalError, FirebasePortalService
from services.unifi import UniFiClient, UniFiPortalError
from utils.validators import is_valid_mac

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
logger = logging.getLogger(__name__)


def admin_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin.login"))
        return view(*args, **kwargs)

    return wrapped


@admin_bp.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        config = current_app.config["CONFIG_OBJECT"]

        valid_username = hmac.compare_digest(username, config.ADMIN_USERNAME)
        valid_password = hmac.compare_digest(password, config.ADMIN_PASSWORD)
        if valid_username and valid_password:
            session["admin_logged_in"] = True
            session.permanent = True
            return redirect(url_for("admin.dashboard"))

        flash("Usuario o contrasena incorrecta.", "danger")

    return render_template("admin/login.html")


@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    try:
        users = FirebasePortalService(current_app.config["CONFIG_OBJECT"]).list_users()
    except FirebasePortalError as exc:
        logger.exception("Unable to load admin users dashboard")
        users = []
        flash(str(exc), "danger")

    active = [user for user in users if not user.get("blocked", False)]
    blocked = [user for user in users if user.get("blocked", False)]
    return render_template("admin/dashboard.html", users=users, active=active, blocked=blocked)


@admin_bp.post("/block/<uid>")
@admin_required
def block_user(uid: str):
    payload: dict[str, Any] = request.get_json(silent=True) or request.form.to_dict(flat=True)
    mac = payload.get("mac", "").strip()
    config = current_app.config["CONFIG_OBJECT"]
    try:
        FirebasePortalService(config).set_user_blocked(uid, True, mac)
    except FirebasePortalError as exc:
        logger.exception("Unable to block user uid=%s", uid)
        return jsonify({"success": False, "message": str(exc)}), 500

    if mac and is_valid_mac(mac) and config.UNIFI_ENABLE_BLOCK:
        try:
            result = UniFiClient(config).block_client(mac)
            logger.info("UniFi block-client completed for uid=%s mac=%s result=%s", uid, mac, result.message)
        except UniFiPortalError:
            logger.exception("Firebase block succeeded, but UniFi block-client failed for uid=%s mac=%s", uid, mac)
            return jsonify(
                {
                    "success": True,
                    "message": "Usuario bloqueado en Firebase. No se pudo bloquear el MAC en UniFi.",
                    "unifiBlocked": False,
                }
            )
        return jsonify({"success": True, "message": "Usuario bloqueado.", "unifiBlocked": True})

    if mac and is_valid_mac(mac):
        logger.warning("Skipping UniFi block-client for uid=%s because UNIFI_ENABLE_BLOCK=false", uid)
    elif mac:
        logger.warning("Skipping UniFi block-client for uid=%s because mac is invalid: %s", uid, mac)
    else:
        logger.warning("Skipping UniFi block-client for uid=%s because no mac was provided", uid)

    return jsonify({"success": True, "message": "Usuario bloqueado.", "unifiBlocked": False})


@admin_bp.post("/unblock/<uid>")
@admin_required
def unblock_user(uid: str):
    try:
        FirebasePortalService(current_app.config["CONFIG_OBJECT"]).set_user_blocked(uid, False)
    except FirebasePortalError as exc:
        logger.exception("Unable to unblock user uid=%s", uid)
        return jsonify({"success": False, "message": str(exc)}), 500
    return jsonify({"success": True, "message": "Usuario desbloqueado."})


@admin_bp.get("/logout")
def logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin.login"))
