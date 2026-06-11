from flask import Flask

from config import Config
from routes.admin import admin_bp
from routes.portal import portal_bp
from utils.logging import configure_logging
from utils.security import apply_security_headers, register_error_handlers


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    configure_logging(app)
    apply_security_headers(app)
    register_error_handlers(app)
    app.register_blueprint(admin_bp)
    app.register_blueprint(portal_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host=Config.FLASK_HOST, port=Config.FLASK_PORT, debug=Config.FLASK_DEBUG)
