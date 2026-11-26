"""SQLite data access for the CRUD entities.

Table and column names come only from the entity definitions in crud.py,
never from user input, and every value is passed as a query parameter.
"""
import re
import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS estudiantes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cedula TEXT NOT NULL UNIQUE,
    nombres TEXT NOT NULL,
    correo TEXT NOT NULL UNIQUE,
    programa TEXT NOT NULL,
    semestre INTEGER NOT NULL CHECK (semestre BETWEEN 1 AND 10)
);
CREATE TABLE IF NOT EXISTS cursos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    creditos INTEGER NOT NULL CHECK (creditos BETWEEN 1 AND 6),
    docente TEXT NOT NULL,
    cupo INTEGER NOT NULL CHECK (cupo BETWEEN 1 AND 60)
);
"""


def get_db():
    if "db" not in g:
        # Flask runs async views in a worker thread and closes the connection in the
        # request thread; the connection still belongs to a single request.
        g.db = sqlite3.connect(current_app.config["DATABASE"], check_same_thread=False)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(_=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def create_schema(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)


def init_db(app):
    create_schema(app.config["DATABASE"])
    app.teardown_appcontext(close_db)


IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


class Repository:
    """Generic table access.

    Bandit reports B608 on the f-strings below. They are safe: the table and column
    names come from the entity definitions (never from the request) and are checked
    against IDENTIFIER here, while every value goes through a "?" parameter.
    """

    def __init__(self, table, columns, search_columns):
        for name in [table, *columns, *search_columns]:
            if not IDENTIFIER.match(name):
                raise ValueError(f"Identificador SQL no permitido: {name!r}")
        self.table = table
        self.columns = columns
        self.search_columns = search_columns

    def list(self, query=""):
        sql = f"SELECT * FROM {self.table}"  # nosec B608
        params = []
        if query:
            sql += " WHERE " + " OR ".join(f"{col} LIKE ?" for col in self.search_columns)
            params = [f"%{query}%"] * len(self.search_columns)
        return get_db().execute(sql + " ORDER BY id DESC", params).fetchall()

    def get(self, item_id):
        return get_db().execute(f"SELECT * FROM {self.table} WHERE id = ?", (item_id,)).fetchone()  # nosec B608

    def create(self, data):
        placeholders = ", ".join("?" for _ in self.columns)
        db = get_db()
        cursor = db.execute(
            f"INSERT INTO {self.table} ({', '.join(self.columns)}) VALUES ({placeholders})",  # nosec B608
            [data[col] for col in self.columns],
        )
        db.commit()
        return cursor.lastrowid

    def update(self, item_id, data):
        assignments = ", ".join(f"{col} = ?" for col in self.columns)
        db = get_db()
        db.execute(
            f"UPDATE {self.table} SET {assignments} WHERE id = ?",  # nosec B608
            [data[col] for col in self.columns] + [item_id],
        )
        db.commit()

    def delete(self, item_id):
        db = get_db()
        db.execute(f"DELETE FROM {self.table} WHERE id = ?", (item_id,))  # nosec B608
        db.commit()
