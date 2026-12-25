"""Чтение схемы public и изменения структуры PostgreSQL в транзакции."""

import re
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import MetaData, UniqueConstraint, inspect

# В DDL попадают только имена после проверки и значения из закрытого списка типов.
NAME = r"^[A-Za-z_][A-Za-z0-9_]{0,62}$"
Name = Annotated[str, Field(pattern=NAME)]
TYPES = {
    "integer": "INTEGER",
    "bigint": "BIGINT",
    "text": "TEXT",
    "varchar": "VARCHAR(255)",
    "numeric": "NUMERIC",
    "float": "DOUBLE PRECISION",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "timestamp": "TIMESTAMP",
    "timestamptz": "TIMESTAMPTZ",
    "uuid": "UUID",
    "jsonb": "JSONB",
}


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ColumnSpec(Spec):
    name: Name
    type: str
    nullable: bool = True
    unique: bool = False


class TableSpec(Spec):
    name: Name
    columns: list[ColumnSpec] = Field(default_factory=list, max_length=100)


class Relation(Spec):
    column: Name
    target: Name
    reference: Name


class Confirmation(Spec):
    confirm: str


def check(value, message):
    if not value:
        raise HTTPException(422, message)


def quote(name):
    check(re.fullmatch(NAME, name), "Недопустимое имя.")
    return f'"{name}"'


def definition(column):
    check(column.type in TYPES, "Неизвестный тип столбца.")
    sql = f"{quote(column.name)} {TYPES[column.type]}"
    if not column.nullable:
        sql += " NOT NULL"
    if column.unique:
        sql += " UNIQUE"
    return sql


def generated(column):
    return bool(
        column.identity or column.computed or (column.primary_key and column.server_default is not None)
    )


def unique(column):
    if column.primary_key and len(column.table.primary_key) == 1:
        return True
    return any(
        isinstance(c, UniqueConstraint) and list(c.columns.keys()) == [column.name]
        for c in column.table.constraints
    )


def describe(table):
    columns = []
    for c in table.columns:
        columns.append(
            {
                "name": c.name,
                "type": str(c.type),
                "nullable": c.nullable,
                "primary": c.primary_key,
                "unique": unique(c),
                "generated": generated(c),
                "default": c.server_default is not None,
            }
        )
    relations = []
    for fk in table.foreign_key_constraints:
        for element in fk.elements:
            relations.append(
                {"name": fk.name, "column": element.parent.name, "target": element.target_fullname}
            )
    return {
        "name": table.name,
        "columns": columns,
        "relations": relations,
        "primary": list(table.primary_key.columns.keys()),
    }


def reflect(conn):
    # Представления и системные схемы не участвуют в автоматическом CRUD.
    inspector = inspect(conn)
    names = inspector.get_table_names(schema="public")
    allowed = [n for n in names if re.fullmatch(NAME, n)]
    metadata = MetaData()
    if allowed:
        metadata.reflect(conn, schema="public", only=allowed, resolve_fks=False)
    tables = {}
    for table in metadata.tables.values():
        if all(re.fullmatch(NAME, c.name) for c in table.columns) and len(table.columns):
            tables[table.name] = table
    return tables, sorted(set(names) - tables.keys())


def lookup(tables, name):
    if name not in tables:
        raise HTTPException(404, "Таблица не найдена. Обновите список.")
    return tables[name]


def create_table(spec):
    check(all(c.name != "id" for c in spec.columns), "Столбец id создаётся автоматически.")
    fields = ['"id" INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY']
    fields.extend(definition(c) for c in spec.columns)
    return f"CREATE TABLE public.{quote(spec.name)} ({', '.join(fields)})"


def drop_relation(tables, name, constraint, spec):
    table = lookup(tables, name)
    check(spec.confirm == constraint, "Введите точное имя связи.")
    check(any(fk.name == constraint for fk in table.foreign_key_constraints), "Связь не найдена.")
    return f"ALTER TABLE public.{quote(name)} DROP CONSTRAINT {quote(constraint)} RESTRICT"


def alter_table(tables, name, spec, column=None):
    table = lookup(tables, name)
    prefix = f"ALTER TABLE public.{quote(name)}"
    if isinstance(spec, ColumnSpec):
        return f"{prefix} ADD COLUMN {definition(spec)}"
    if isinstance(spec, Relation):
        target = lookup(tables, spec.target)
        check(spec.column in table.c and spec.reference in target.c, "Столбец не найден.")
        check(unique(target.c[spec.reference]), "Выберите уникальный столбец или первичный ключ.")
        for fk in table.c[spec.column].foreign_keys:
            check(
                fk.target_fullname
                not in {f"{spec.target}.{spec.reference}", f"public.{spec.target}.{spec.reference}"},
                "Такая связь уже существует.",
            )
        return (
            f"{prefix} ADD FOREIGN KEY ({quote(spec.column)}) "
            f"REFERENCES public.{quote(spec.target)} ({quote(spec.reference)})"
        )
    if column is None:
        check(spec.confirm == name, "Введите точное имя таблицы.")
        return f"DROP TABLE public.{quote(name)} RESTRICT"
    check(spec.confirm == column, "Введите точное имя столбца.")
    check(column in table.c, "Столбец не найден.")
    check(not table.c[column].primary_key, "Удаление первичного ключа заблокировано.")
    check(len(table.columns) > 1, "Нельзя удалить последний столбец.")
    return f"{prefix} DROP COLUMN {quote(column)} RESTRICT"
