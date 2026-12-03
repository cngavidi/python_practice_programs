

from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field, validator

class Settings(BaseSettings):
    APP_NAME: str = Field(default="Git MCP Server", description="Application name")
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    ALLOWED_REPOSITORIES: str = Field(default="", description="Comma-separated list of allowed repository patterns")
    DEFAULT_BRANCH: str = Field(default="main", description="Default branch name")
    CACHE_SIZE: int = Field(default=100, description="Cache size for repository operations")
    TIMEOUT_SECONDS: int = Field(default=30, description="Timeout for Git operations")
    MAX_REPOSITORY_SIZE: int = Field(default=1000000000, description="Maximum repository size in bytes (1GB)")
    ENABLE_AUTHENTICATION: bool = Field(default=False, description="Enable authentication for Git operations")

    class Config:
        env_file = ".env"
        case_sensitive = False

    @validator('LOG_LEVEL')
    def validate_log_level(cls, v):
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if v.upper() not in valid_levels:
            raise ValueError(f'LOG_LEVEL must be one of {valid_levels}')
        return v.upper()

    @validator('TIMEOUT_SECONDS')
    def validate_timeout(cls, v):
        if v <= 0:
            raise ValueError('TIMEOUT_SECONDS must be positive')
        return v

    @property
    def allowed_repository_list(self) -> List[str]:
        """Get allowed repositories as a list."""
        if not self.ALLOWED_REPOSITORIES:
            return []
        return [repo.strip() for repo in self.ALLOWED_REPOSITORIES.split(',') if repo.strip()]

settings = Settings()
