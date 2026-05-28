import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, request


def configure_logging(app: Flask) -> None:
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    handler = RotatingFileHandler(log_dir / "portal.log", maxBytes=1_000_000, backupCount=5)
    handler.setFormatter(formatter)
    handler.setLevel(logging.INFO)

    logging.basicConfig(level=logging.INFO, handlers=[handler, logging.StreamHandler()])

    @app.before_request
    def log_request():
        app.logger.info(
            "request method=%s path=%s remote=%s args=%s",
            request.method,
            request.path,
            request.headers.get("X-Forwarded-For", request.remote_addr),
            dict(request.args),
        )
