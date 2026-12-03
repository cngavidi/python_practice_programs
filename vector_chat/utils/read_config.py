import configparser
import os
from typing import Optional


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
            print(f"Warning: Config file not found in any of these locations: {possible_paths}")
            return None

        # Get the value from the specified section and key
        if section in config and key in config[section]:
            return config[section][key]
        else:
            print(f"Warning: Section '{section}' or key '{key}' not found in config")
            return None

    except Exception as e:
        print(f"Error reading config: {e}")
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
        print(f"Error reading all config values: {e}")
        return {}


if __name__ == "__main__":
    # Test the configuration reader
    print("Testing configuration reader...")

    # Test getting OpenAI API key
    api_key = get_config_value("openai", "open_api_key")
    if api_key:
        print(f"OpenAI API key found: {api_key[:10]}...")
    else:
        print("OpenAI API key not found")

    # Test getting all config values
    all_config = get_all_config_values()
    print(f"Found {len(all_config)} configuration sections")
    for section in all_config:
        print(f"  - {section}: {len(all_config[section])} keys")
