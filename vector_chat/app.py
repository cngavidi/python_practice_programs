import os
from flask import Flask, request, jsonify
from flask_cors import CORS

from utils.config_manager import config_manager
from services.chat_service import ChatService
from observability import configure_observability, configure_logging


def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app)

    # Configure logging
    config = config_manager.get_config()
    api_config = config_manager.get_api_config()
    app.config["MAX_CONTENT_LENGTH"] = api_config.get("guardrails", {}).get("max_request_bytes", 32768)

    configure_logging(config.log_level)
    configure_observability(app)

    # Initialize chat service
    chat_service = ChatService()

    @app.route(api_config.get("endpoints", {}).get("chat", "/chat"), methods=['POST'])
    def chat_endpoint():
        try:
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                error_msg = api_config.get("error_messages", {}).get("invalid_json", "Invalid JSON")
                return jsonify({"error": error_msg}), 400

            result, status = chat_service.process_chat(data)
            return jsonify(result), status

        except Exception as e:
            app.logger.error("Chat endpoint failed", extra={"error_type": type(e).__name__})
            error_msg = api_config.get("error_messages", {}).get("internal_error", "Internal error")
            return jsonify({"error": error_msg}), 500

    @app.route(api_config.get("endpoints", {}).get("health", "/"), methods=["GET"])
    def health():
        return jsonify({"status": "healthy", "service": "Hospital Chat Service"}), 200

    @app.route(api_config.get("endpoints", {}).get("refresh_data", "/refresh-hospital-data"), methods=["POST"])
    def refresh_hospital_data_endpoint():
        try:
            chat_service.refresh_hospital_data()
            return jsonify({"success": True}), 200
        except Exception as e:
            app.logger.error("Hospital data refresh failed", extra={"error_type": type(e).__name__})
            return jsonify({"error": "Failed to refresh hospital data"}), 500

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Endpoint not found"}), 404

    @app.errorhandler(413)
    def request_too_large(error):
        return jsonify({"error": "Request body is too large"}), 413

    @app.errorhandler(500)
    def internal_error(error):
        error_msg = api_config.get("error_messages", {}).get("internal_error", "Internal error")
        return jsonify({"error": error_msg}), 500

    return app


if __name__ == "__main__":
    app = create_app()
    config = config_manager.get_config()

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5001")),
        debug=config.debug
    )
