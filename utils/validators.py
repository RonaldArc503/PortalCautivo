import re
import unicodedata

MAC_RE = re.compile(r"^[0-9a-fA-F]{2}([:-]?[0-9a-fA-F]{2}){5}$")
INSTITUTIONAL_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@catolica\.edu\.sv$")
CARNET_RE = re.compile(r"^\d{4}-[A-Z]{2}-\d{3}$")


def normalize_spaces(value: str) -> str:
    return " ".join(value.split())


def format_person_name(value: str) -> str:
    cleaned = "".join(ch for ch in value if unicodedata.category(ch).startswith("L") or ch.isspace())
    cleaned = normalize_spaces(cleaned.strip())
    if not cleaned:
        return ""
    return " ".join(part[:1].upper() + part[1:].lower() for part in cleaned.split(" "))


def is_valid_person_name(value: str) -> bool:
    cleaned = normalize_spaces(value.strip())
    return bool(cleaned) and all(unicodedata.category(ch).startswith("L") or ch == " " for ch in cleaned)


def normalize_institutional_email(value: str) -> str:
    return value.strip().lower()


def is_valid_institutional_email(value: str) -> bool:
    return bool(INSTITUTIONAL_EMAIL_RE.match(normalize_institutional_email(value)))


def format_carnet_input(value: str) -> str:
    cleaned = "".join(ch for ch in value.upper() if ch.isalnum())[:9]
    if not cleaned:
        return ""

    parts: list[str] = [cleaned[:4]]
    if len(cleaned) > 4:
        parts.append(cleaned[4:6])
    if len(cleaned) > 6:
        parts.append(cleaned[6:9])
    return "-".join(part for part in parts if part)


def is_valid_carnet(value: str) -> bool:
    return bool(CARNET_RE.match(format_carnet_input(value)))


def is_valid_mac(value: str) -> bool:
    return bool(MAC_RE.match(value.strip()))
