"""Создаём отдельные маршруты и схемы Swagger для каждой таблицы."""

import base64
import json
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from pydantic import ConfigDict, Field, TypeAdapter, ValidationError, create_model
from sqlalchemy import JSON, BigInteger, delete, insert, select, update
from sqlalchemy.exc import SQLAlchemyError

from .catalog import generated
from .database import engine


def database_error(request, exc):
    code = getattr(getattr(exc, "orig", None), "pgcode", None)
    messages = {
        "23505": "Значение должно быть уникальным.",
        "23503": "Нарушена связь между таблицами. Проверьте связанные записи.",
        "23502": "Обязательный столбец содержит пустые значения.",
        "23514": "Значение нарушает ограничение таблицы.",
        "42P07": "Таблица с таким именем уже существует.",
        "42701": "Столбец с таким именем уже существует.",
        "42710": "Такая связь уже существует.",
        "42804": "Типы столбцов несовместимы.",
        "2BP01": "Есть зависимые объекты. Сначала удалите связи.",
        "42501": "У пользователя PostgreSQL недостаточно прав.",
        "55P03": "Таблица занята. Повторите операцию позже.",
        "22001": "Строка длиннее допустимого размера.",
    }
    return JSONResponse(
        {"detail": messages.get(code, "PostgreSQL отклонил операцию. Проверьте данные и структуру.")}, 409
    )


def validation_error(request, exc):
    first = exc.errors()[0]
    field = ".".join(str(k) for k in first["loc"][1:])
    return JSONResponse({"detail": f"{field}: {first['msg']}"}, 422)


def python_type(column):
    if isinstance(column.type, JSON):
        return Any
    try:
        return column.type.python_type
    except NotImplementedError:
        return Any


def model(table, mode):
    fields = {}
    for i, c in enumerate(table.columns):
        if mode != "Row" and (generated(c) or (mode == "Patch" and c.primary_key)):
            continue
        kind = python_type(c)
        if mode == "Row" and (isinstance(c.type, BigInteger) or kind is bytes):
            kind = str  # Передаём большие числа без потери точности в браузере.
        if c.nullable:
            kind = kind | None
        optional = mode == "Patch" or (mode == "Create" and (c.nullable or c.server_default is not None))
        fields[f"field_{i}"] = (kind, Field(None if optional else ..., alias=c.name))
    return create_model(f"{table.name}_{mode}", __config__=ConfigDict(extra="forbid"), **fields)


def representation(table, row):
    if row is None:
        raise HTTPException(404, "Запись не найдена.")
    result = dict(row)
    for c in table.columns:
        value = result[c.name]
        if isinstance(value, bytes):
            result[c.name] = base64.b64encode(value).decode()
        elif isinstance(c.type, BigInteger) and value is not None:
            result[c.name] = str(value)
    return result


def condition(table, key):
    keys = list(table.primary_key)
    try:
        values = [key] if len(keys) == 1 else json.loads(key)
        if not isinstance(values, list) or len(values) != len(keys):
            raise ValueError
        return [c == TypeAdapter(python_type(c)).validate_python(value) for c, value in zip(keys, values)]
    except (ValidationError, TypeError, ValueError):
        raise HTTPException(422, "Некорректный первичный ключ.") from None


def routes(api, table):
    name = str(table.name)
    path = f"/api/{name}"
    item = path + "/{key}"
    tags = [name]
    Row, Create, Patch = (model(table, mode) for mode in ("Row", "Create", "Patch"))
    ordered = select(table).order_by(*table.primary_key.columns)

    @api.get(path, tags=tags, response_model=list[Row], summary="Список записей")
    def listing(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
        with engine.connect() as conn:
            rows = conn.execute(ordered.limit(limit).offset(offset)).mappings()
            return [representation(table, row) for row in rows]

    if name == "orders":

        @api.get("/orders", tags=tags, response_model=list[Row], summary="Все заказы")
        def all_orders():
            with engine.connect() as conn:
                return [representation(table, row) for row in conn.execute(ordered).mappings()]

    @api.post(path, tags=tags, response_model=Row, status_code=201, summary="Создать запись")
    def create(body: Create):
        values = body.model_dump(by_alias=True, exclude_unset=True)
        with engine.begin() as conn:
            stmt = insert(table).values(values).returning(*table.columns)
            return representation(table, conn.execute(stmt).mappings().one())

    if not table.primary_key.columns:
        return  # Без ключа нельзя однозначно определить строку для обновления или удаления.

    @api.get(item, tags=tags, response_model=Row, summary="Найти запись по ключу")
    def read(key: str):
        with engine.connect() as conn:
            stmt = select(table).where(*condition(table, key))
            return representation(table, conn.execute(stmt).mappings().first())

    @api.patch(item, tags=tags, response_model=Row, summary="Изменить запись")
    def change(key: str, body: Patch):
        values = body.model_dump(by_alias=True, exclude_unset=True)
        if not values:
            raise HTTPException(422, "Выберите поля для изменения.")
        with engine.begin() as conn:
            stmt = update(table).where(*condition(table, key)).values(values).returning(*table.columns)
            return representation(table, conn.execute(stmt).mappings().first())

    @api.delete(item, tags=tags, status_code=204, summary="Удалить запись")
    def remove(key: str):
        with engine.begin() as conn:
            if not conn.execute(delete(table).where(*condition(table, key))).rowcount:
                raise HTTPException(404, "Запись не найдена.")
        return Response(status_code=204)


def build_api(tables):
    api = FastAPI(
        title="Protocol · PostgreSQL",
        version="0.2.0",
        docs_url=None,
        redoc_url=None,
        description="Для составного ключа передайте JSON-массив значений в порядке первичного ключа.",
    )
    api.add_exception_handler(SQLAlchemyError, database_error)
    api.add_exception_handler(RequestValidationError, validation_error)
    for table in tables.values():
        routes(api, table)

    @api.get("/docs", include_in_schema=False)
    def docs():
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="Protocol · Swagger",
            swagger_js_url="/swagger/swagger-ui-bundle.js",
            swagger_css_url="/swagger/swagger-ui.css",
            swagger_favicon_url="/swagger/favicon.png",
            swagger_ui_parameters={"validatorUrl": None},
        )

    api.openapi()  # Проверяем генерацию документации до фиксации DDL.
    return api
