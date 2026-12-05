"""Start a desktop-owned service and honor its shutdown request."""

import asyncio
from pathlib import Path
import sys

import uvicorn


async def serve(port, stop_file):
    server = uvicorn.Server(uvicorn.Config(
        "monitoring.app:app", host="127.0.0.1", port=port, access_log=False,
    ))

    async def wait_for_stop():
        while not stop_file.exists():
            await asyncio.sleep(.2)
        server.should_exit = True

    watcher = asyncio.create_task(wait_for_stop())
    try:
        await server.serve()
    finally:
        watcher.cancel()


if __name__ == "__main__":
    asyncio.run(serve(int(sys.argv[1]), Path(sys.argv[2])))
