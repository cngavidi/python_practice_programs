import os
import logging
from typing import Optional
from dataclasses import dataclass
from pdf_assignment.read_config import get_config_value


@dataclass
class DatabaseConfig:
    host: str
    user: str
    password: str
    database: str
    port: int


@dataclass
class OpenAIConfig:
    api_key: str
    model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    max_tokens: int = 150
    temperature: float = 0.7


@dataclass
class VectorStoreConfig:
    persist_dir: str
    collection_name: str
    embedding_model: str


@dataclass
class AppConfig:
    database: DatabaseConfig
    openai: OpenAIConfig
    vector_store: VectorStoreConfig
    debug: bool = False
    log_level: str = "INFO"


class ConfigManager:
    """Centralized configuration management for the application."""
    
    _instance: Optional['ConfigManager'] = None
    _config: Optional[AppConfig] = None
    
    def __new__(cls) -> 'ConfigManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def get_config(self) -> AppConfig | None:
        """Get application configuration, loading it if not already loaded."""
        if self._config is None:
            self._config = self._load_config()
        return self._config
    
    def _load_config(self) -> AppConfig:
        """Load configuration from environment and config files."""
        try:
            # Database configuration
            db_config = DatabaseConfig(
                host=os.getenv("DB_HOST", "sql.freedb.tech"),
                user=os.getenv("DB_USER", "freedb_gavidi"),
                password=get_config_value("mysql", "password") or os.getenv("DB_PASSWORD", ""),
                database=os.getenv("DB_NAME", "freedb_python_mysql_db"),
                port=int(os.getenv("DB_PORT", "3306"))
            )
            
            # OpenAI configuration
            openai_config = OpenAIConfig(
                api_key=get_config_value("openai", "open_api_key") or os.getenv("OPENAI_API_KEY", ""),
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                embedding_model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
                max_tokens=int(os.getenv("OPENAI_MAX_TOKENS", "150")),
                temperature=float(os.getenv("OPENAI_TEMPERATURE", "0.7"))
            )
            
            # Vector store configuration
            vector_config = VectorStoreConfig(
                persist_dir=os.getenv("VECTOR_PERSIST_DIR", "python-assignment/doc_appointment/.chroma"),
                collection_name=os.getenv("VECTOR_COLLECTION", "hospital_knowledge"),
                embedding_model=openai_config.embedding_model
            )
            
            return AppConfig(
                database=db_config,
                openai=openai_config,
                vector_store=vector_config,
                debug=os.getenv("DEBUG", "False").lower() == "true",
                log_level=os.getenv("LOG_LEVEL", "INFO")
            )
            
        except Exception as e:
            logging.error(f"Failed to load configuration: {e}")
            raise


# Global configuration instance
config_manager = ConfigManager()
