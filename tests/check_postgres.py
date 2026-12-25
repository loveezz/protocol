"""Интеграционная проверка установленного пакета в пустой тестовой базе PostgreSQL."""

import os
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from loveezz_protocol.database import engine
from loveezz_protocol.main import app


def check():
    if os.getenv("PROTOCOL_TEST_DATABASE") != "yes" or inspect(engine).get_table_names(schema="public"):
        raise RuntimeError("Укажите пустую тестовую базу и PROTOCOL_TEST_DATABASE=yes.")
    prefix = "t_" + uuid4().hex[:8]
    parent, child = prefix + "_parent", prefix + "_child"
    admin = "/admin/tables"
    table = f"{admin}/{child}"
    url = f"/api/{child}"
    with TestClient(app) as c:
        assert c.get("/admin").status_code == 200
        assert c.get("/docs").status_code == 200
        assert c.get("/assets/app.js").status_code == 200
        assert c.get("/swagger/swagger-ui-bundle.js").status_code == 200
        assert c.post(admin, json={"name": "bad name"}).status_code == 422
        assert c.post(admin, json={"name": parent}).status_code == 201
        assert c.post(admin, json={"name": child}).status_code == 201
        types = {
            "parent_id": "integer",
            "title": "text",
            "stock": "bigint",
            "active": "boolean",
            "price": "numeric",
            "created": "date",
            "settings": "jsonb",
        }
        for col, kind in types.items():
            assert c.post(table + "/columns", json={"name": col, "type": kind}).status_code == 201
        fk = {"column": "parent_id", "target": parent, "reference": "id"}
        assert c.post(table + "/relations", json=fk).status_code == 201
        assert c.post(url, json={"parent_id": 42}).status_code == 409
        assert c.post(f"/api/{parent}", json={}).json() == {"id": 1}
        record = {
            "parent_id": 1,
            "title": "Заказ",
            "stock": "9007199254740993",
            "active": False,
            "price": "9.20",
            "created": "2026-02-20",
            "settings": {"label": "Пример"},
        }
        assert c.post(url, json=record).json() == {"id": 2, **record}
        assert c.patch(url + "/2", json={"title": "Товар"}).json()["title"] == "Товар"
        assert c.get(url + "/2").json()["stock"] == record["stock"]
        assert c.request("DELETE", f"{admin}/{parent}", json={"confirm": parent}).status_code == 409
        assert c.request("DELETE", table, json={"confirm": "wrong"}).status_code == 422
        assert c.request("DELETE", table + "/columns/title", json={"confirm": "title"}).status_code == 200
        assert "title" not in c.get(url + "/2").json()
    # Запускаем приложение повторно, не пересоздавая схему.
    with TestClient(app) as c:
        assert url in c.get("/openapi.json").json()["paths"]
        assert len(c.get(url).json()) == 1
        assert c.delete(url + "/2").status_code == 204
        assert c.get(url).json() == []
        assert c.request("DELETE", table, json={"confirm": child}).status_code == 200
        assert c.get(url).status_code == 404
        assert c.request("DELETE", f"{admin}/{parent}", json={"confirm": parent}).status_code == 200
    with TestClient(app) as c:
        assert url not in c.get("/openapi.json").json()["paths"]
        assert c.get("/admin/schema").json()["tables"] == []
    print("PostgreSQL CRUD, schema changes and restart passed")


if __name__ == "__main__":
    check()
