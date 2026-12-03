import asyncio
import logging
from mcp.server.fastmcp import FastMCP
from mcp.server.stdio import stdio_server

from config.settings import settings
from services.git_service import GitService
from exceptions.exceptions import GitMCPError

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper()),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize MCP server
mcp = FastMCP(settings.APP_NAME)

# Initialize Git service
git_service = GitService()

@mcp.tool()
async def git_status(repository_path: str) -> str:
    """Get the status of a Git repository."""
    try:
        return await git_service.get_status(repository_path)
    except GitMCPError as e:
        logger.error(f"Git status error: {e}")
        raise

@mcp.tool()
async def git_clone(repository_url: str, destination_path: str) -> str:
    """Clone a Git repository."""
    try:
        return await git_service.clone_repository(repository_url, destination_path)
    except GitMCPError as e:
        logger.error(f"Git clone error: {e}")
        raise

async def main():
    """Main entry point for the Git MCP server."""
    logger.info(f"Starting {settings.APP_NAME}")

    async with stdio_server() as (read_stream, write_stream):
        await mcp.run(read_stream, write_stream, mcp.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())