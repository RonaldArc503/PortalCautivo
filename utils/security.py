import time
from collections import defaultdict, deque

from flask import Flask, render_template

from config import Config

_hits: dict[str, deque[float]] = defaultdict(deque)


def is_rate_limited(identity: str) -> bool:
    now = time.time()
    window = Config.RATE_LIMIT_WINDOW_SECONDS
    bucket = _hits[identity]
    while bucket and bucket[0] < now - window:
        bucket.popleft()
    bucket.append(now)
    return len(bucket) > Config.RATE_LIMIT_MAX_REQUESTS


def apply_security_headers(app: Flask) -> None:
    app.config["CONFIG_OBJECT"] = Config

    @app.after_request
    def set_headers(response):
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", title="Page not found", message="The requested portal page was not found."), 404

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("error.html", title="Portal error", message="The portal could not complete this request."), 500
