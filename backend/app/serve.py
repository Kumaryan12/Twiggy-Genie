"""Run a single durable API worker on the platform-assigned port."""

import uvicorn

from .db import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.port,
        workers=1,
        access_log=False,
        proxy_headers=False,
        timeout_graceful_shutdown=65,
    )
