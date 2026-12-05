import os
import json
import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from utils.read_config import get_config_value


@dataclass
class OpenAIConfig:
    """OpenAI configuration."""
    api_key: str
    model: str = "gpt-5.4"
    embedding_model: str = "text-embedding-3-small"
    max_tokens: int = 150
    temperature: float = 0.0


@dataclass
class VectorStoreConfig:
    """Vector store configuration."""
    pinecone_api_key: Optional[str]
    index_name: str
    cloud: str
    region: str
    embedding_dimension: int
    embedding_model: str
    chunk_size: int
    chunk_overlap: int


@dataclass
class AppConfig:
    """Application configuration."""
    openai: OpenAIConfig
    vector_store: VectorStoreConfig
    debug: bool = False
    log_level: str = "INFO"


class ConfigManager:
    """Centralized configuration management."""

    _instance: Optional['ConfigManager'] = None
    _config: Optional[AppConfig] = None
    _messages: Optional[Dict[str, Any]] = None
    _tools: Optional[Dict[str, Any]] = None
    _api_config: Optional[Dict[str, Any]] = None
    _hospital_data: Optional[Dict[str, Any]] = None

    def __new__(cls) -> 'ConfigManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def get_config(self) -> AppConfig:
        """Get application configuration."""
        if self._config is None:
            self._config = self._load_config()
        return self._config

    def get_messages(self) -> Dict[str, Any]:
        """Get UI messages configuration."""
        if self._messages is None:
            self._messages = self._load_json_config('messages.json')
        return self._messages

    def get_tools(self) -> Dict[str, Any]:
        """Get tool definitions."""
        if self._tools is None:
            self._tools = self._load_json_config('tool_definitions.json')
        return self._tools

    def get_api_config(self) -> Dict[str, Any]:
        """Get API configuration."""
        if self._api_config is None:
            self._api_config = self._load_json_config('api_config.json')
        return self._api_config

    def get_hospital_data(self) -> Dict[str, Any]:
        """Get hospital data from JSON file."""
        if self._hospital_data is None:
            self._hospital_data = self._load_json_config('hospital_data.json')
        return self._hospital_data

    def _load_json_config(self, filename: str) -> Dict[str, Any]:
        """Load JSON configuration file."""
        try:
            config_path = os.path.join(os.path.dirname(__file__), '..', 'config', filename)
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logging.getLogger(__name__).error(
                "Failed to load JSON configuration", extra={"error_type": type(e).__name__}
            )
            return {}

    def _load_config(self) -> AppConfig:
        """Load application configuration."""
        try:
            # CHANGE: Import from the correct location
            import sys
            import os

            # Add the parent directory to the Python path
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if parent_dir not in sys.path:
                sys.path.append(parent_dir)

            # OpenAI configuration
            openai_config = OpenAIConfig(
                api_key=get_config_value("openai", "open_api_key"),
                model=os.getenv("OPENAI_MODEL", "gpt-5.4"),
                embedding_model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
                max_tokens=int(os.getenv("OPENAI_MAX_TOKENS", "499")),
                temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.0"))
            )

            # Vector store configuration
            vector_config = VectorStoreConfig(
                pinecone_api_key=os.getenv("PINECONE_API_KEY"),
                index_name=os.getenv("PINECONE_INDEX_NAME", "vector-chat"),
                cloud=os.getenv("PINECONE_CLOUD", "aws"),
                region=os.getenv("PINECONE_REGION", "us-east-1"),
                embedding_dimension=int(os.getenv("PINECONE_DIMENSION", "1536")),
                embedding_model=openai_config.embedding_model,
                chunk_size=int(os.getenv("VECTOR_CHUNK_SIZE", "400")),
                chunk_overlap=int(os.getenv("VECTOR_CHUNK_OVERLAP", "40")),
            )

            return AppConfig(
                openai=openai_config,
                vector_store=vector_config,
                debug=os.getenv("DEBUG", "False").lower() == "true",
                log_level=os.getenv("LOG_LEVEL", "INFO")
            )

        except Exception as e:
            logging.getLogger(__name__).error(
                "Failed to load application configuration", extra={"error_type": type(e).__name__}
            )
            raise


# Global configuration instance
config_manager = ConfigManager()
