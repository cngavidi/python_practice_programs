
import logging
from typing import Dict, List, Optional
from pathlib import Path

from repositories.git_repository import GitRepository
from config.settings import settings
from exceptions.exceptions import GitMCPError, RepositoryNotFoundError

logger = logging.getLogger(__name__)

class GitService:
    """High-level Git operations service."""

    def __init__(self):
        self._repository_cache: Dict[str, GitRepository] = {}

    def _get_repository(self, repository_path: str) -> GitRepository:
        """Get or create a GitRepository instance with caching."""
        abs_path = str(Path(repository_path).resolve())

        if abs_path not in self._repository_cache:
            if len(self._repository_cache) >= settings.CACHE_SIZE:
                # Simple LRU: remove first item
                oldest_key = next(iter(self._repository_cache))
                del self._repository_cache[oldest_key]

            self._repository_cache[abs_path] = GitRepository(abs_path)

        return self._repository_cache[abs_path]

    async def get_status(self, repository_path: str) -> str:
        """Get formatted status of a Git repository."""
        try:
            repo = self._get_repository(repository_path)
            status = await repo.get_status()

            return self._format_status(status)

        except Exception as e:
            logger.error(f"Error getting status for {repository_path}: {e}")
            raise GitMCPError(f"Failed to get repository status: {e}")

    async def clone_repository(self, repository_url: str, destination_path: str) -> str:
        """Clone a repository."""
        try:
            result = await GitRepository.clone_repository(repository_url, destination_path)

            # Add to cache after successful clone
            abs_path = str(Path(destination_path).resolve())
            if abs_path not in self._repository_cache:
                self._repository_cache[abs_path] = GitRepository(abs_path)

            return result

        except Exception as e:
            logger.error(f"Error cloning {repository_url}: {e}")
            raise GitMCPError(f"Failed to clone repository: {e}")

    async def get_branches(self, repository_path: str, include_remote: bool = False) -> List[str]:
        """Get list of branches."""
        try:
            repo = self._get_repository(repository_path)
            return await repo.get_branches(include_remote)

        except Exception as e:
            logger.error(f"Error getting branches for {repository_path}: {e}")
            raise GitMCPError(f"Failed to get branches: {e}")

    async def checkout_branch(self, repository_path: str, branch_name: str, create_new: bool = False) -> str:
        """Checkout a branch."""
        try:
            repo = self._get_repository(repository_path)
            return await repo.checkout_branch(branch_name, create_new)

        except Exception as e:
            logger.error(f"Error checking out branch {branch_name} in {repository_path}: {e}")
            raise GitMCPError(f"Failed to checkout branch: {e}")

    async def get_log(self, repository_path: str, max_count: int = 10) -> List[Dict[str, str]]:
        """Get commit log."""
        try:
            repo = self._get_repository(repository_path)
            return await repo.get_log(max_count)

        except Exception as e:
            logger.error(f"Error getting log for {repository_path}: {e}")
            raise GitMCPError(f"Failed to get commit log: {e}")

    def _format_status(self, status: Dict) -> str:
        """Format status dictionary into a readable string."""
        lines = []
        lines.append(f"Branch: {status['branch']}")

        if status['ahead'] > 0:
            lines.append(f"Ahead by {status['ahead']} commit(s)")
        if status['behind'] > 0:
            lines.append(f"Behind by {status['behind']} commit(s)")

        if status['clean']:
            lines.append("Working directory clean")
        else:
            lines.append("Changes detected:")
            for file_info in status['files']:
                lines.append(f"  {file_info['status']}: {file_info['file']}")

        return '\n'.join(lines)

    def clear_cache(self) -> None:
        """Clear the repository cache."""
        self._repository_cache.clear()
        logger.info("Repository cache cleared")
