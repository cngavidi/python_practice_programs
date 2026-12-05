import configparser
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


def get_config_value(section: str, key: str, config_file: str = "config/config.ini") -> Optional[str]:

    try:
        # Get the directory of the current script
        current_dir = os.path.dirname(os.path.abspath(__file__))

        # Try multiple possible config file locations
        possible_paths = [
            os.path.join(current_dir, config_file),
            os.path.join(current_dir, "..", config_file),
            os.path.join(current_dir, "config.ini"),
            os.path.join(current_dir, "..", "config", "config.ini"),
            config_file  # Try as absolute path
        ]

        config = configparser.ConfigParser()

        for config_path in possible_paths:
            if os.path.exists(config_path):
                config.read(config_path)
                break
        else:
            # If no config file found, return None
            logger.warning("Configuration file was not found")
            return None

        # Get the value from the specified section and key
        if section in config and key in config[section]:
            return config[section][key]
        else:
            logger.warning("Configuration value was not found")
            return None

    except Exception as e:
        logger.error("Failed to read configuration", extra={"error_type": type(e).__name__})
        return None


def get_all_config_values(config_file: str = "config/config.ini") -> dict:

    try:
        current_dir = os.path.dirname(os.path.abspath(__file__))

        possible_paths = [
            os.path.join(current_dir, config_file),
            os.path.join(current_dir, "..", config_file),
            os.path.join(current_dir, "config.ini"),
            os.path.join(current_dir, "..", "config", "config.ini"),
            config_file
        ]

        config = configparser.ConfigParser()

        for config_path in possible_paths:
            if os.path.exists(config_path):
                config.read(config_path)
                break
        else:
            return {}

        # Convert to dictionary
        result = {}
        for section_name in config.sections():
            result[section_name] = dict(config[section_name])

        return result

    except Exception as e:
        logger.error("Failed to read configuration values", extra={"error_type": type(e).__name__})
        return {}


if __name__ == "__main__":
    # Test the configuration reader
    logger.info("Testing configuration reader")

    # Test getting OpenAI API key
    api_key = get_config_value("openai", "open_api_key")
    if api_key:
        logger.info("OpenAI API key is configured")
    else:
        logger.warning("OpenAI API key is not configured")

    # Test getting all config values
    all_config = get_all_config_values()
    logger.info("Configuration sections loaded", extra={"section_count": len(all_config)})
    for section in all_config:
        logger.info("Configuration section loaded", extra={"section": section, "key_count": len(all_config[section])})
