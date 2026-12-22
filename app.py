import os
from flask import Flask, render_template
from werkzeug.security import generate_password_hash
import database as db
from routes import bp


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-in-prod")
    app.config["DB_PATH"] = db.DB_PATH

    admin_password = os.environ.get("ADMIN_PASSWORD", "admin123")
    app.config["ADMIN_PASSWORD_HASH"] = generate_password_hash(admin_password)

    if test_config:
        app.config.update(test_config)
        if "ADMIN_PASSWORD" in test_config:
            app.config["ADMIN_PASSWORD_HASH"] = generate_password_hash(test_config["ADMIN_PASSWORD"])

    db.init_db(app.config["DB_PATH"])
    app.register_blueprint(bp)

    @app.errorhandler(404)
    def not_found(_):
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def internal_error(_):
        return render_template("500.html"), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)