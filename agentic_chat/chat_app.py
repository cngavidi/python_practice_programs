import logging
import os
from flask import Flask, request, jsonify
from flask_cors import CORS

from config import config_manager
from chat_service import ChatService


def create_app() -> Flask:
    """Application factory pattern."""
    application = Flask(__name__)
    CORS(application)

    # Configure logging
    configuration = config_manager.get_config()
    logging.basicConfig(
        level=getattr(logging, configuration.log_level),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Initialize chat service
    chat_service = ChatService()

    @application.route('/chat', methods=['POST'])
    def chat_endpoint():
        """Handle chat requests."""
        try:
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({"error": "Invalid or missing JSON body"}), 400

            result, status = chat_service.process_chat(data)
            return jsonify(result), status

        except Exception as e:
            logging.error(f"Chat endpoint error: {e}")
            return jsonify({"error": "Internal server error"}), 500

    @application.route("/", methods=["GET"])
    def health():
        """Health check endpoint."""
        return jsonify({"status": "healthy", "service": "Hospital Chat Service"}), 200

    @application.route("/refresh-hospital-data", methods=["POST"])
    def refresh_hospital_data_endpoint():
        """Refresh hospital data cache."""
        try:
            data = chat_service.refresh_hospital_data()
            return jsonify({"success": True, "data": data}), 200
        except Exception as e:
            logging.error(f"Failed to refresh hospital data: {e}")
            return jsonify({"error": "Failed to refresh hospital data"}), 500

    @application.errorhandler(404)
    def not_found():
        return jsonify({"error": "Endpoint not found"}), 404

    @application.errorhandler(500)
    def internal_error():
        return jsonify({"error": "Internal server error"}), 500

    return application


if __name__ == "__main__":
    app = create_app()
    config = config_manager.get_config()

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=config.debug
    )
