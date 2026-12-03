import logging
import os
from flask import Flask, request, jsonify
from flask_cors import CORS

from utils.config_manager import config_manager
from services.chat_service import ChatService


def create_app() -> Flask:
    print("Application factory pattern.")
    app = Flask(__name__)
    CORS(app)

    # Configure logging
    config = config_manager.get_config()
    api_config = config_manager.get_api_config()

    logging.basicConfig(
        level=getattr(logging, config.log_level),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Initialize chat service
    chat_service = ChatService()

    @app.route(api_config.get("endpoints", {}).get("chat", "/chat"), methods=['POST'])
    def chat_endpoint():
        print("Handle chat requests.")
        try:
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                error_msg = api_config.get("error_messages", {}).get("invalid_json", "Invalid JSON")
                return jsonify({"error": error_msg}), 400

            result, status = chat_service.process_chat(data)
            return jsonify(result), status

        except Exception as e:
            logging.error(f"Chat endpoint error: {e}")
            error_msg = api_config.get("error_messages", {}).get("internal_error", "Internal error")
            return jsonify({"error": error_msg}), 500

    @app.route(api_config.get("endpoints", {}).get("health", "/"), methods=["GET"])
    def health():
        print("Health check endpoint.")
        return jsonify({"status": "healthy", "service": "Hospital Chat Service"}), 200

    @app.route(api_config.get("endpoints", {}).get("refresh_data", "/refresh-hospital-data"), methods=["POST"])
    def refresh_hospital_data_endpoint():
        print("Refresh hospital data cache.")
        try:
            data = chat_service.refresh_hospital_data()
            return jsonify({"success": True, "data": data}), 200
        except Exception as e:
            logging.error(f"Failed to refresh hospital data: {e}")
            return jsonify({"error": "Failed to refresh hospital data"}), 500

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Endpoint not found"}), 404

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
        port=int(os.getenv("PORT", "5000")),
        debug=config.debug
    )
