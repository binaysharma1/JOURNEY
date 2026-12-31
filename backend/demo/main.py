import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from database import check_database_connection, create_db_and_tables
from routers.users import router as users_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        create_db_and_tables()
        check_database_connection()
    except SQLAlchemyError as error:
        raise RuntimeError("Database connection failed during startup") from error
    yield


app = FastAPI(title="Aeroservice API", lifespan=lifespan)
allowed_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if "*" in allowed_origins:
    raise RuntimeError("CORS_ALLOWED_ORIGINS must contain explicit origins")
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Accept", "Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )
app.include_router(users_router)


@app.get("/")
def read_root() -> dict[str, str]:
    return {"message": "Aeroservice API is running"}


@app.get("/health")
def health_check() -> dict[str, str]:
    try:
        check_database_connection()
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503,
            detail={"status": "unhealthy", "database": "unreachable"},
        ) from error

    return {"status": "healthy", "database": "reachable"}
