from collections.abc import Mapping
from urllib.parse import urlparse

from config import Config


def build_context(values: Mapping[str, str]) -> dict[str, str]:
    context: dict[str, str] = {}
    excluded = set(Config.FORM_FIELD_PARAM_NAMES)
    for key in values:
        if key in excluded:
            continue
        value = values.get(key)
        if value:
            context[key] = str(value).strip()
    return context


def get_client_mac(context: Mapping[str, str]) -> str | None:
    for key in Config.CLIENT_MAC_PARAM_NAMES:
        value = context.get(key)
        if value:
            return value.strip().lower()
    client_id = context.get("id", "").strip().lower()
    if _looks_like_mac(client_id):
        return client_id
    return None


def safe_redirect_url(context: Mapping[str, str]) -> str:
    candidate = context.get("url") or Config.safe_default_redirect()
    parsed = urlparse(candidate)
    if parsed.scheme not in Config.ALLOWED_REDIRECT_SCHEMES or not parsed.netloc:
        return Config.safe_default_redirect()

    host = parsed.netloc.lower()
    path = parsed.path.lower()
    blocked_markers = (
        "generate_204",
        "hotspot-detect.html",
        "connecttest.txt",
        "ncsi.txt",
        "captive.apple.com",
        "connectivitycheck.gstatic.com",
    )
    if any(marker in host or marker in path for marker in blocked_markers):
        return Config.safe_default_redirect()

    return candidate


def context_to_query_args(context: Mapping[str, str]) -> dict[str, str]:
    return {key: value for key, value in context.items() if value}


def _looks_like_mac(value: str) -> bool:
    parts = value.split(":")
    if len(parts) != 6:
        return False
    return all(len(part) == 2 and all(char in "0123456789abcdef" for char in part) for part in parts)
