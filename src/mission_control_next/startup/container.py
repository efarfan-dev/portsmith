"""container entry point. compose publishes the port on host loopback."""

import os
from pathlib import Path

import uvicorn

from mission_control_next.web_api.server import create_app


def main() -> None:
    """start the container's web service on its port."""
    port = int(os.environ.get("MISSION_CONTROL_PORT", "8765"))
    if not 1 <= port <= 65535:
        raise ValueError("Select a port between 1 and 65535.")
    app = create_app(Path("/workspace"), port, initialize=True)
    uvicorn.run(app, host="0.0.0.0", port=8765, proxy_headers=False, access_log=False, server_header=False, ws="none")


if __name__ == "__main__":
    main()
