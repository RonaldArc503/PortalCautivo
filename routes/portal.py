import logging

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from services.firebase_auth import FirebasePortalError, FirebasePortalService, FirebaseUser
from services.queue import enqueue_connection_save
from services.unifi import UniFiClient, UniFiPortalError
from utils.context import build_context, get_client_mac, safe_redirect_url
from utils.security import is_rate_limited
from utils.validators import (
    format_carnet_input,
    format_person_name,
    is_valid_carnet,
    is_valid_institutional_email,
    is_valid_mac,
    normalize_institutional_email,
)

portal_bp = Blueprint("portal", __name__)
logger = logging.getLogger(__name__)


@portal_bp.get("/")
def index():
    context = _request_context()
    return _render_auth_form("login.html", context, {})


@portal_bp.get("/login")
def login_form():
    context = _request_context()
    return _render_auth_form("login.html", context, {})


@portal_bp.post("/login")
def login_submit():
    return _authenticate_and_authorize("login")


@portal_bp.get("/register")
def register_form():
    context = _request_context()
    return _render_auth_form("register.html", context, {})


@portal_bp.post("/register")
def register_submit():
    return _authenticate_and_authorize("register")


def _request_context(extra: dict[str, str] | None = None) -> dict[str, str]:
    raw_context = dict(session.get("unifi_context", {}))
    raw_context.update(request.args.to_dict(flat=True))
    if extra:
        raw_context.update(extra)

    context = build_context(raw_context)
    if context:
        session["unifi_context"] = context
    return context


def _authenticate_and_authorize(action: str):
    remote_addr = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    if is_rate_limited(remote_addr):
        logger.warning("Rate limited auth from %s", remote_addr)
        return _auth_error(action, session.get("unifi_context", {}), "Too many attempts. Try again in one minute.", 429, request.form)

    context = _request_context(request.form.to_dict(flat=True))
    client_mac = get_client_mac(context)
    if not client_mac or not is_valid_mac(client_mac):
        logger.warning("Missing or invalid client MAC. Context=%s", context)
        return _auth_error(action, context, "Unable to identify this device. Please reconnect to the WiFi network.", 400, request.form)

    if request.form.get("accept_terms") != "yes":
        return _auth_error(action, context, "Please accept the WiFi access terms.", 400, request.form)

    first_name = format_person_name(request.form.get("first_name") or "")
    last_name = format_person_name(request.form.get("last_name") or "")
    email = normalize_institutional_email(request.form.get("email") or "")
    carnet = format_carnet_input(request.form.get("carnet") or request.form.get("password") or "")

    if not email:
        return _auth_error(action, context, "Email is required.", 400, request.form)
    if not is_valid_institutional_email(email):
        return _auth_error(action, context, "Use an institutional email ending in @catolica.edu.sv.", 400, request.form)
    if not carnet:
        return _auth_error(action, context, "Carnet is required.", 400, request.form)
    if not is_valid_carnet(carnet):
        return _auth_error(action, context, "Carnet must match 2022-CG-654.", 400, request.form)
    if action == "register":
        if not first_name:
            return _auth_error(action, context, "First name is required.", 400, request.form)
        if not last_name:
            return _auth_error(action, context, "Last name is required.", 400, request.form)

    try:
        firebase = FirebasePortalService(current_app.config["CONFIG_OBJECT"])
        if action == "register":
            user = firebase.register_user(first_name, last_name, email, carnet)
        else:
            user = firebase.login_user(email, carnet)
    except FirebasePortalError as exc:
        logger.warning("Firebase %s failed for email=%s: %s", action, email, exc)
        return _auth_error(action, context, str(exc), 401, request.form)

    session["pending_authorization_context"] = context
    session["firebase_user"] = {
        "uid": user.uid,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "carnet": user.carnet,
    }
    return render_template("loading.html", continue_url=url_for("portal.authorize_pending"))


def _render_auth_form(template: str, context: dict[str, str], form_data: dict[str, str], error: str | None = None, status_code: int = 200):
    return (
        render_template(
            template,
            context=context,
            error=error,
            client_mac=get_client_mac(context),
            form_data=form_data,
        ),
        status_code,
    )


def _auth_error(action: str, context: dict[str, str], error: str, status_code: int, form):
    template = "register.html" if action == "register" else "login.html"
    form_data = form.to_dict(flat=True)
    if action == "login":
        form_data["carnet"] = format_carnet_input(form_data.get("password", ""))
    return _render_auth_form(template, context, form_data, error, status_code)


@portal_bp.get("/authorize")
def authorize_pending():
    context = session.get("pending_authorization_context") or session.get("unifi_context", {})
    client_mac = get_client_mac(context)
    if not client_mac or not is_valid_mac(client_mac):
        return _render_auth_form("login.html", context, {}, "Unable to identify this device. Please reconnect to the WiFi network.", 400)

    try:
        result = UniFiClient(current_app.config["CONFIG_OBJECT"]).authorize_guest(client_mac)
        logger.info("Guest authorized. mac=%s result=%s", client_mac, result.message)
    except UniFiPortalError as exc:
        logger.exception("UniFi authorization failed for mac=%s", client_mac)
        return _render_auth_form("login.html", context, {}, str(exc), 502)

    user_data = session.get("firebase_user") or {}
    if user_data.get("uid") and user_data.get("email"):
        if enqueue_connection_save(user_data, context, client_mac, result.response):
            logger.info("Queued Firestore save for uid=%s mac=%s", user_data.get("uid"), client_mac)
        else:
            try:
                user = FirebaseUser(
                    uid=user_data["uid"],
                    email=user_data["email"],
                    id_token="",
                    refresh_token="",
                    first_name=user_data.get("first_name", ""),
                    last_name=user_data.get("last_name", ""),
                    carnet=user_data.get("carnet", ""),
                )
                FirebasePortalService(current_app.config["CONFIG_OBJECT"]).save_connection(
                    user,
                    context,
                    client_mac,
                    result.response,
                )
            except FirebasePortalError as exc:
                logger.exception("Firestore save failed for uid=%s mac=%s", user_data.get("uid"), client_mac)
                session["portal_notice"] = str(exc)

    session.pop("pending_authorization_context", None)
    session.pop("firebase_user", None)
    session["last_redirect_url"] = safe_redirect_url(context)
    return redirect(url_for("portal.success"))


@portal_bp.get("/success")
def success():
    redirect_url = session.get("last_redirect_url") or safe_redirect_url(session.get("unifi_context", {}))
    portal_notice = session.pop("portal_notice", None)
    return render_template("success.html", redirect_url=redirect_url, portal_notice=portal_notice)


@portal_bp.get("/health")
def health():
    return {"status": "ok"}, 200


@portal_bp.get("/terms")
def terms():
    context = _request_context()
    return render_template("terms.html", context=context)


@portal_bp.get("/guest/s/<site>")
@portal_bp.get("/guest/s/<site>/")
def unifi_guest_entry(site: str):
    context = _request_context({"site": site})
    return _render_auth_form("login.html", context, {})
