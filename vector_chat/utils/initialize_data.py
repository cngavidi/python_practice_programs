"""Initialize vector database with hospital data."""
import logging
import os
import json
from openai import OpenAI
from utils.config_manager import config_manager
from services.vector_store_service import VectorStoreService

logger = logging.getLogger(__name__)


def load_hospital_data_from_json() -> dict:
    """Load hospital data from the hospital_data.json file."""
    try:
        # Try to load from the config directory
        config_dir = os.path.join(os.path.dirname(__file__), '..', 'config')
        hospital_data_file = os.path.join(config_dir, 'hospital_data.json')

        if os.path.exists(hospital_data_file):
            with open(hospital_data_file, 'r', encoding='utf-8') as f:
                hospital_data = json.load(f)
                logger.info("Hospital data loaded from configuration")
                return hospital_data
        else:
            logger.error("Hospital data file was not found")
            return {}

    except Exception as e:
        logger.error("Failed to load hospital data", extra={"error_type": type(e).__name__})
        return {}


def initialize_vector_database():
    """Initialize the vector database with hospital data."""
    try:
        # Initialize services
        config = config_manager.get_config()
        openai_client = OpenAI(api_key=config.openai.api_key)
        vector_service = VectorStoreService(openai_client)

        # Load hospital data from JSON file
        hospital_data = load_hospital_data_from_json()

        if not hospital_data:
            logger.warning("No hospital data to index")
            return

        # Index the hospital data
        vector_service.index_hospital_data(hospital_data)

        logger.info(
            "Hospital data indexed successfully",
            extra={
                "user_count": len(hospital_data.get("users", [])),
                "doctor_count": len(hospital_data.get("doctors", [])),
            },
        )

        # Count validation rules
        request_validation = hospital_data.get('request_validation', {})
        process_logic = hospital_data.get('process_logic', {})
        response_formatting = hospital_data.get('response_formatting', {})

        logger.info(
            "Hospital rules loaded",
            extra={
                "request_validation_rule_count": sum(len(rules) for rules in request_validation.values()),
                "process_rule_count": sum(len(rules) for rules in process_logic.values()),
                "response_formatting_rule_count": sum(len(rules) for rules in response_formatting.values()),
            },
        )

    except Exception as e:
        logger.error("Failed to initialize vector database", extra={"error_type": type(e).__name__})


if __name__ == "__main__":
    initialize_vector_database()
