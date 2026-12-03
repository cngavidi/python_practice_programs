class GitMCPError(Exception):
    """Base exception for Git MCP operations."""

    def __init__(self, message: str, error_code: str = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code or "GIT_MCP_ERROR"

class RepositoryNotFoundError(GitMCPError):
    """Raised when a repository is not found."""

    def __init__(self, message: str):
        super().__init__(message, "REPOSITORY_NOT_FOUND")

class InvalidRepositoryError(GitMCPError):
    """Raised when a path is not a valid Git repository."""

    def __init__(self, message: str):
        super().__init__(message, "INVALID_REPOSITORY")

class GitOperationError(GitMCPError):
    """Raised when a Git operation fails."""

    def __init__(self, message: str):
        super().__init__(message, "GIT_OPERATION_ERROR")

class PermissionError(GitMCPError):
    """Raised when access to a repository is denied."""

    def __init__(self, message: str):
        super().__init__(message, "PERMISSION_DENIED")

class AuthenticationError(GitMCPError):
    """Raised when authentication fails."""

    def __init__(self, message: str):
        super().__init__(message, "AUTHENTICATION_ERROR")

class ValidationError(GitMCPError):
    """Raised when input validation fails."""

    def __init__(self, message: str):
        super().__init__(message, "VALIDATION_ERROR")

class TimeoutError(GitMCPError):
    """Raised when an operation times out."""

    def __init__(self, message: str):
        super().__init__(message, "TIMEOUT_ERROR")

class ConfigurationError(GitMCPError):
    """Raised when there's a configuration issue."""

    def __init__(self, message: str):
        super().__init__(message, "CONFIGURATION_ERROR")