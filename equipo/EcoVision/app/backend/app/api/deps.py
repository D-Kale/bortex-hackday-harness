from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy import Engine
from sqlmodel import Session
from starlette.requests import HTTPConnection

from app.api.ws.manager import ConnectionManager
from app.core.config import Settings
from app.schemas.rules import WasteRulesConfig
from app.vision.worker import VisionWorker


def get_app_settings(conn: HTTPConnection) -> Settings:
    return conn.app.state.settings


def get_rules(conn: HTTPConnection) -> WasteRulesConfig:
    return conn.app.state.rules


def get_engine(conn: HTTPConnection) -> Engine:
    return conn.app.state.engine


def get_session(request: Request) -> Generator[Session, None, None]:
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session


def get_vision_worker(conn: HTTPConnection) -> VisionWorker:
    return conn.app.state.vision_worker


def get_ws_manager(conn: HTTPConnection) -> ConnectionManager:
    return conn.app.state.ws_manager
