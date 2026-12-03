"""Initialize vector database with hospital data."""
import os
import json
from openai import OpenAI
from utils.config_manager import config_manager
from services.vector_store_service import VectorStoreService


def load_hospital_data_from_json() -> dict:
    """Load hospital data from the hospital_data.json file."""
    try:
        # Try to load from the config directory
        config_dir = os.path.join(os.path.dirname(__file__), '..', 'config')
        hospital_data_file = os.path.join(config_dir, 'hospital_data.json')

        if os.path.exists(hospital_data_file):
            with open(hospital_data_file, 'r', encoding='utf-8') as f:
                hospital_data = json.load(f)
                print(f"✅ Loaded hospital data from {hospital_data_file}")
                return hospital_data
        else:
            print(f"❌ Hospital data file not found at {hospital_data_file}")
            return {}

    except Exception as e:
        print(f"❌ Error loading hospital data: {e}")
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
            print("❌ No hospital data to index")
            return

        # Index the hospital data
        vector_service.index_hospital_data(hospital_data)

        print("✅ Hospital data loaded and indexed successfully!")
        print(f"📊 Data Summary:")
        print(f"   - Users: {len(hospital_data.get('users', []))}")
        print(f"   - Doctors: {len(hospital_data.get('doctors', []))}")

        # Count validation rules
        request_validation = hospital_data.get('request_validation', {})
        process_logic = hospital_data.get('process_logic', {})
        response_formatting = hospital_data.get('response_formatting', {})

        print(f"   - Request Validation Rules: {sum(len(rules) for rules in request_validation.values())}")
        print(f"   - Process Logic Rules: {sum(len(rules) for rules in process_logic.values())}")
        print(f"   - Response Formatting Rules: {sum(len(rules) for rules in response_formatting.values())}")

        print(f"   - Hospital: {hospital_data.get('hospital', 'N/A')}")

    except Exception as e:
        print(f"❌ Error initializing vector database: {e}")


if __name__ == "__main__":
    initialize_vector_database()
