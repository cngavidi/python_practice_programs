import asyncio
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import logging

from config.settings import settings
from exceptions.exceptions import (
    GitMCPError,
    RepositoryNotFoundError,
    InvalidRepositoryError,
    GitOperationError,
    PermissionError as GitPermissionError
)

logger = logging.getLogger(__name__)

class GitRepository:
    """Git repository operations handler."""

    def __init__(self, repository_path: str):
        self.repository_path = Path(repository_path).resolve()
        self._validate_repository_path()

    def _validate_repository_path(self) -> None:
        """Validate that the repository path is allowed and exists."""
        if not self.repository_path.exists():
            raise RepositoryNotFoundError(f"Repository path does not exist: {self.repository_path}")

        if not (self.repository_path / ".git").exists():
            raise InvalidRepositoryError(f"Not a Git repository: {self.repository_path}")

        # Check against allowed repositories if configured
        if settings.allowed_repository_list:
            path_str = str(self.repository_path)
            if not any(pattern in path_str for pattern in settings.allowed_repository_list):
                raise GitPermissionError(f"Repository not in allowed list: {self.repository_path}")

    async def _run_git_command(self, command: List[str], check_output: bool = True) -> Tuple[str, str]:
        """Run a Git command asynchronously."""
        full_command = ["git"] + command

        try:
            process = await asyncio.create_subprocess_exec(
                *full_command,
                cwd=self.repository_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                timeout=settings.TIMEOUT_SECONDS
            )

            stdout, stderr = await process.communicate()

            stdout_str = stdout.decode('utf-8', errors='replace').strip()
            stderr_str = stderr.decode('utf-8', errors='replace').strip()

            if check_output and process.returncode != 0:
                raise GitOperationError(
                    f"Git command failed: {' '.join(command)}\n"
                    f"Exit code: {process.returncode}\n"
                    f"Error: {stderr_str}"
                )

            return stdout_str, stderr_str

        except asyncio.TimeoutError:
            raise GitOperationError(f"Git command timed out: {' '.join(command)}")
        except Exception as e:
            raise GitOperationError(f"Failed to execute Git command: {e}")

    async def get_status(self) -> Dict[str, any]:
        """Get repository status."""
        stdout, _ = await self._run_git_command(["status", "--porcelain=v1"])

        status = {
            "clean": len(stdout) == 0,
            "files": [],
            "branch": await self.get_current_branch(),
            "ahead": 0,
            "behind": 0
        }

        if stdout:
            for line in stdout.split('\n'):
                if line.strip():
                    status_code = line[:2]
                    filename = line[3:]
                    status["files"].append({
                        "file": filename,
                        "status": self._parse_status_code(status_code)
                    })

        # Get ahead/behind info
        try:
            stdout, _ = await self._run_git_command(
                ["rev-list", "--left-right", "--count", f"{status['branch']}...origin/{status['branch']}"],
                check_output=False
            )
            if stdout:
                ahead, behind = stdout.split('\t')
                status["ahead"] = int(ahead)
                status["behind"] = int(behind)
        except:
            pass  # Ignore if remote tracking branch doesn't exist

        return status

    async def get_current_branch(self) -> str:
        """Get the current branch name."""
        stdout, _ = await self._run_git_command(["branch", "--show-current"])
        return stdout or "HEAD"

    async def get_branches(self, include_remote: bool = False) -> List[str]:
        """Get list of branches."""
        command = ["branch"]
        if include_remote:
            command.append("-a")

        stdout, _ = await self._run_git_command(command)
        branches = []

        for line in stdout.split('\n'):
            if line.strip():
                branch = line.strip().lstrip('* ').strip()
                if branch and not branch.startswith('('):
                    branches.append(branch)

        return branches

    async def checkout_branch(self, branch_name: str, create_new: bool = False) -> str:
        """Checkout a branch."""
        command = ["checkout"]
        if create_new:
            command.append("-b")
        command.append(branch_name)

        stdout, stderr = await self._run_git_command(command)
        return stdout or stderr

    async def get_log(self, max_count: int = 10, format_type: str = "oneline") -> List[Dict[str, str]]:
        """Get commit log."""
        command = ["log", f"--max-count={max_count}", f"--pretty=format:%H|%an|%ae|%ad|%s"]

        stdout, _ = await self._run_git_command(command)
        commits = []

        for line in stdout.split('\n'):
            if line.strip():
                parts = line.split('|', 4)
                if len(parts) == 5:
                    commits.append({
                        "hash": parts[0],
                        "author": parts[1],
                        "email": parts[2],
                        "date": parts[3],
                        "message": parts[4]
                    })

        return commits

    def _parse_status_code(self, code: str) -> str:
        """Parse Git status code to human-readable format."""
        status_map = {
            "??": "untracked",
            "A ": "added",
            "M ": "modified",
            " M": "modified",
            "MM": "modified",
            "D ": "deleted",
            " D": "deleted",
            "R ": "renamed",
            "C ": "copied",
            "U ": "unmerged",
            " U": "unmerged",
            "UU": "unmerged"
        }
        return status_map.get(code, "unknown")

    @staticmethod
    async def clone_repository(repository_url: str, destination_path: str) -> str:
        """Clone a repository to the specified destination."""
        destination = Path(destination_path).resolve()

        # Ensure parent directory exists
        destination.parent.mkdir(parents=True, exist_ok=True)

        command = ["git", "clone", repository_url, str(destination)]

        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                timeout=settings.TIMEOUT_SECONDS
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                error_msg = stderr.decode('utf-8', errors='replace').strip()
                raise GitOperationError(f"Failed to clone repository: {error_msg}")

            return f"Successfully cloned {repository_url} to {destination}"

        except asyncio.TimeoutError:
            raise GitOperationError("Clone operation timed out")
        except Exception as e:
            raise GitOperationError(f"Failed to clone repository: {e}")