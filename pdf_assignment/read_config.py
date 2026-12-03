import configparser
import os


def get_config_value(section, key):
    config_file = os.path.join('../config', 'config.ini')
    config = configparser.ConfigParser()
    config.read(config_file)

    try:
        value = config.get(section, key)
        return value
    except (configparser.NoSectionError, configparser.NoOptionError) as e:
        print(f"Error: {e}")
        return None


if __name__ == "__main__":
    key_value = get_config_value('search', 'search_0')
    print(f"Value for 'key1': {key_value}")
