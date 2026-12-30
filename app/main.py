# app/main.py
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

import app.config as config
import app.models
from app.config.secrets import APP_SECRET_KEY, ENV, FRONTEND_ORIGIN
from app.scheduler import shutdown_scheduler, start_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Run migrations in a thread pool to avoid blocking the event loop
    # in async context
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, config.run_migrations)
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(lifespan=lifespan)

# ==============================
# CORS / SESSION (OAuth 용)
# ==============================
# CORS origins 설정
if ENV in ["local", "dev"]:
    # 개발 환경에서는 localhost:3000 허용
    allowed_origins = [
        "http://localhost:3000",
        FRONTEND_ORIGIN,
    ]
else:
    # Production 환경에서는 실제 도메인만 허용
    allowed_origins = [FRONTEND_ORIGIN]

# CSRF protection - requires X-Requested-With header for state-changing requests
# Disabled in local/dev environments for easier testing in /docs
if ENV not in ["local", "dev"]:
    from app.middleware import CSRFMiddleware

    app.add_middleware(CSRFMiddleware)

# Google OAuth 에서 state, code 저장할 세션
app.add_middleware(SessionMiddleware, secret_key=APP_SECRET_KEY)

# Starlette applies the last added user middleware first. Keep CORS outermost so
# responses produced directly by CSRF middleware still include CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================
# EXCEPTION HANDLERS
# ==============================
from fastapi import Request
from fastapi.responses import JSONResponse

from app.exceptions import AppError


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    content = {"ok": False, "error": exc.code, "message": exc.message}
    if exc.data is not None:
        content["data"] = exc.data
    return JSONResponse(
        status_code=exc.status_code,
        content=content,
    )


# ==============================
# ROUTERS
# ==============================
from app.routes import (
    activities,
    auth,
    certificates,
    profile_image,
    projects,
    registration,
    requests,
    users,
)

app.include_router(
    registration.router,
    prefix="/semester-registrations",
    tags=["Semester registrations"],
)
app.include_router(auth.router, prefix="/auth", tags=["Auth"])
app.include_router(users.router, prefix="/users", tags=["Users"])
app.include_router(projects.router, prefix="/projects", tags=["Projects"])
app.include_router(requests.router, prefix="/requests", tags=["Requests"])
app.include_router(activities.router, prefix="/activities", tags=["Activities"])
app.include_router(
    profile_image.router, prefix="/profile-image", tags=["Profile Image"]
)
app.include_router(certificates.router, prefix="/certificates", tags=["Certificates"])

# Dev-only auth endpoints (only included in local/dev environments)
if ENV in ("local", "dev"):
    app.include_router(auth.dev_router, prefix="/auth", tags=["Auth (Dev)"])


# ==============================
# HEALTH CHECK
# ==============================
@app.get("/health-check")
def health_check():
    return {"ok": True}


@app.get("/health")
def health():
    return {"ok": True}
