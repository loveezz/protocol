"""Локальная панель управления и обновляемый API PostgreSQL."""

import argparse
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

import fastapi_offline
import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from . import models  # Регистрируем прежние модели для явного вызова Base.metadata.create_all.
from .catalog import (
    TYPES,
    ColumnSpec,
    Confirmation,
    Relation,
    TableSpec,
    alter_table,
    create_table,
    describe,
    drop_relation,
    lookup,
    reflect,
)
from .crud import build_api, database_error, validation_error
from .database import SessionLocal, engine

assets = Path(__file__).with_name("static")
schema_lock = Lock()


def get_db():  # Оставляем зависимость для пользовательских обработчиков FastAPI.
    with SessionLocal() as db:  # Закрываем сессию после завершения запроса.
        yield db  # Передаём сессию обработчику.


def get_orders(db):  # Сохраняем совместимость с импортом из корневого main.py.
    table = lookup(app.state.tables, models.Order.__tablename__)  # Используем текущую структуру orders.
    return db.execute(select(table)).mappings().all()  # Отдаём все фактические столбцы заказа.


def refresh(change=None):
    # Выполняем DDL и проверку новых маршрутов в одной транзакции.
    with schema_lock:
        with engine.begin() as conn:
            if change:
                conn.exec_driver_sql("SET LOCAL lock_timeout = '4s'")
                conn.exec_driver_sql(change(app.state.tables))
            tables, skipped = reflect(conn)
            api = build_api(tables)
            schema = {
                "database": engine.url.database,
                "types": list(TYPES),
                "tables": [describe(t) for t in tables.values()],
                "skipped": skipped,
            }
        app.state.tables = tables
        app.state.schema = schema
        app.state.api = api  # Текущие запросы заканчивают работу с прежней версией маршрутов.
        return schema


@asynccontextmanager
async def lifespan(application):
    try:
        await run_in_threadpool(refresh)
    except (SQLAlchemyError, UnicodeError):
        raise RuntimeError(
            "Не удалось открыть PostgreSQL. Проверьте DATABASE_URL, пароль и права на public."
        ) from None
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, openapi_url=None, redoc_url=None)
app.add_exception_handler(SQLAlchemyError, database_error)
app.add_exception_handler(RequestValidationError, validation_error)


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Ограничиваем доступ локальными клиентами и не принимаем запросы с чужих сайтов.
    host = request.headers.get("host", "")
    client = request.client.host if request.client else ""
    origin = request.headers.get("origin")
    local_hosts = {"127.0.0.1", "localhost", "::1"}
    if client == "testclient":
        local_hosts.add("testserver")
    if (
        client not in {"127.0.0.1", "::1", "testclient"}
        or request.url.hostname not in local_hosts
        or (origin and origin != f"{request.url.scheme}://{host}")
        or request.headers.get("sec-fetch-site") not in {None, "none", "same-origin"}
    ):
        return JSONResponse({"detail": "Доступ разрешён только с локального компьютера."}, 403)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    if request.url.path.startswith("/admin"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
    return response


@app.get("/")
def index():
    return RedirectResponse("/admin")


@app.get("/admin")
def admin():
    return FileResponse(assets / "index.html")


@app.get("/admin/schema")
def schema():
    return app.state.schema


@app.post("/admin/refresh")
def reload_schema():
    return refresh()


@app.post("/admin/tables", status_code=201)
def add_table(body: TableSpec):
    return refresh(lambda tables: create_table(body))


@app.delete("/admin/tables/{name}")
def drop_table(name: str, body: Confirmation):
    return refresh(lambda tables: alter_table(tables, name, body))


@app.post("/admin/tables/{name}/columns", status_code=201)
def add_column(name: str, body: ColumnSpec):
    return refresh(lambda tables: alter_table(tables, name, body))


@app.delete("/admin/tables/{name}/columns/{column}")
def drop_column(name: str, column: str, body: Confirmation):
    return refresh(lambda tables: alter_table(tables, name, body, column))


@app.post("/admin/tables/{name}/relations", status_code=201)
def add_relation(name: str, body: Relation):
    return refresh(lambda tables: alter_table(tables, name, body))


@app.delete("/admin/tables/{name}/relations/{constraint}")
def remove_relation(name: str, constraint: str, body: Confirmation):
    return refresh(lambda tables: drop_relation(tables, name, constraint, body))


app.mount("/assets", StaticFiles(directory=assets))
app.mount("/swagger", StaticFiles(directory=Path(fastapi_offline.__file__).with_name("static")))


async def dispatch(scope, receive, send):
    await app.state.api(scope, receive, send)


app.mount("/", dispatch)
app.openapi = lambda: app.state.api.openapi()


def cli():
    parser = argparse.ArgumentParser(prog="protocol", description="Локальная панель PostgreSQL")
    parser.add_argument("command", choices=["start"])
    parser.parse_args()
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False)
