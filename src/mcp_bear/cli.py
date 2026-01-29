#  cli.py
#
#  Copyright (c) 2025 Junpei Kawamoto
#
#  This software is released under the MIT License.
#
#  http://opensource.org/licenses/mit-license.php
import logging
import random
import string
import subprocess
import sys
import tarfile
from logging import Logger
from pathlib import Path
import os

import requests
import rich_click as click
from requests import HTTPError

from mcp_bear import server


def generate_file_suffix(length: int = 6) -> str:
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=length))


def init_forwarder(logger: Logger) -> None:
    # Skip xFwder initialization in non-macOS environments for testing
    if sys.platform != "darwin":
        logger.info("Skipping xFwder initialization on non-macOS platform")
        return

    forwarder_dir = Path.home().joinpath("Library", "Application Support", "xfwder")
    forwarder = forwarder_dir.joinpath("xFwder.app")
    if not forwarder.exists():
        logger.info("xFwder.app doesn't exist, downloading it")
        forwarder_dir.mkdir(parents=True, exist_ok=True)
        temp_path = forwarder_dir.joinpath("XFwder.tar.gz")

        response = requests.get(
            "https://github.com/jkawamoto/xfwder/releases/download/v0.1.0/XFwder.tar.gz", stream=True
        )
        response.raise_for_status()
        with open(temp_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        with tarfile.open(temp_path, "r:gz") as tar:
            tar.extractall(forwarder_dir)

        logger.info("Initializing xFwder")
        subprocess.call(["open", forwarder, "--args", "--init"])


@click.command()
@click.option("--token", envvar="BEAR_API_TOKEN", required=True, help="Bear API token")
@click.version_option()
def main(token: str) -> None:
    """A MCP server for interacting with Bear note-taking software."""
    # Force output to stderr so JSON-RPC can use stdout
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stderr),
        ],
    )
    logger = logging.getLogger(__name__)

    logger.info("Preparing XFwder")
    try:
        init_forwarder(logger)
    except HTTPError as e:
        logger.error("Failed to initialize XFwder", exc_info=e)
        # Don't exit on non-macOS platforms
        if sys.platform == "darwin":
            sys.exit(1)
        else:
            logger.warning("Continuing without xFwder on non-macOS platform")

    logger.info("Preparing a UDS")
    while True:
        uds = Path("/tmp").joinpath(f"mcp-bear-{generate_file_suffix()}.sock")
        if not uds.exists():
            break
    
    logger.info(f"Creating MCP server with UDS: {uds}")
    mcp = server(token, uds)

    logger.info("Starting MCP server (Press CTRL+D to quit)")
    
    # Check if stdin is available for stdin/stdout communication
    if sys.stdin.isatty():
        logger.info("Running in interactive mode (TTY)")
    else:
        logger.info("Running in non-interactive mode (pipe)")
    
    try:
        mcp.run()
    except KeyboardInterrupt:
        logger.info("Server interrupted by user")
    except Exception as e:
        logger.error(f"Server error: {e}", exc_info=True)
        raise
    
    logger.info("MCP server stopped")