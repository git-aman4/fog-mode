"""Thin local FastAPI shim wrapping the EXACT same fogmode_handlers Lambda functions."""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))



def _load_dotenv(path: Path) -> None:
    """Tiny stdlib .env loader (KEY=VALUE lines); real environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, Request, Response  # noqa: E402
from fogmode_handlers.api import dispatch  # noqa: E402
from fogmode_handlers.monitor import run_monitor_tick  # noqa: E402
from fogmode_handlers.notify import SnsNotifier  # noqa: E402
from fogmode_handlers.service import FogModeService  # noqa: E402
from fogmode_store.json_store import JsonFileStore  # noqa: E402

DATA_PATH = Path(__file__).resolve().parent.parent / "local_data.json"
STORE = JsonFileStore(DATA_PATH)
SERVICE = FogModeService(
    store=STORE,
    notifier=SnsNotifier(topic_arn=os.environ.get("SNS_TOPIC_ARN", "")),
)


async def _local_ticker() -> None:
    interval = max(5, int(os.environ.get("LOCAL_TICK_SECONDS", "15")))
    while True:
        await asyncio.sleep(interval)
        run_monitor_tick(SERVICE, emit_emf=False)


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    task: asyncio.Task[None] | None = None
    if os.environ.get("ENABLE_LOCAL_TICKER", "1") == "1":
        task = asyncio.create_task(_local_ticker())
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="Fog Mode Local Shim", version="1.0.0", lifespan=lifespan)


@app.api_route("/api/{full_path:path}", methods=["GET", "POST", "DELETE", "OPTIONS"])
async def proxy_api(full_path: str, request: Request) -> Response:
    raw_body = (await request.body()).decode("utf-8")
    event: dict[str, Any] = {
        "rawPath": f"/api/{full_path}",
        "requestContext": {"http": {"method": request.method}},
        "queryStringParameters": dict(request.query_params),
        "body": raw_body or None,
        "isBase64Encoded": False,
    }
    res = dispatch(event, SERVICE)
    return Response(
        content=res.get("body", ""),
        status_code=int(res["statusCode"]),
        headers=res.get("headers", {}),
        media_type="application/json" if res.get("body") else None,
    )


@app.get("/")
async def root() -> dict[str, Any]:
    return {"service": "fog-mode-local", "docs": "/docs", "health": "/api/health"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
