import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

load_dotenv()

from routes import accounts, workspace
from workspace_store import initialize, purge_expired

async def expire_workspaces():
    while True:
        await asyncio.sleep(60)
        try:
            await run_in_threadpool(purge_expired)
        except Exception:
            logging.getLogger(__name__).exception("Could not purge expired workspace data")

@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_in_threadpool(initialize)
    await run_in_threadpool(purge_expired)
    cleanup = asyncio.create_task(expire_workspaces())
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup

app = FastAPI(title="SkillOrbit API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "SKILLORBIT_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "PUT", "POST", "DELETE", "PATCH"],
    allow_headers=["Content-Type", "Authorization", "X-Column-Mapping"],
)
app.include_router(workspace.router, prefix="/api/workspace")
app.include_router(accounts.router, prefix="/api/account")

from recruitment import include_recruitment_routes

include_recruitment_routes(app)

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    if request.url.path.startswith("/api/account/"):
        return JSONResponse(status_code=422, content={"detail": "Check the account fields and try again."})
    return await request_validation_exception_handler(request, error)

@app.middleware("http")
async def avoid_caching_candidate_data(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

@app.get("/api/health")
def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}



if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 3001)))
