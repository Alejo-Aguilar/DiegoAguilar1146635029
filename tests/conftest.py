import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault("AUTH0_DOMAIN", "example.us.auth0.com")
os.environ.setdefault("AUTH0_CLIENT_ID", "test-client")
os.environ.setdefault("AUTH0_CLIENT_SECRET", "test-secret")
os.environ.setdefault("AUTH0_SECRET", "x" * 64)
os.environ.setdefault("APP_BASE_URL", "http://localhost:5000")

import db  # noqa: E402
import server  # noqa: E402

TEST_USER = {"sub": "auth0|test", "email": "estudiante@correo.itm.edu.co", "name": "Estudiante"}

ESTUDIANTE = {
    "cedula": "1036123456",
    "nombres": "Ana María Pérez",
    "correo": "ana.perez@correo.itm.edu.co",
    "programa": "Tecnología en Desarrollo de Software",
    "semestre": "5",
}

PRODUCTO = {
    "nombre": "Teclado mecánico",
    "descripcion": "Teclado mecánico USB con distribución en español",
    "precio": "185000",
    "cantidad": "12",
}

CURSO = {
    "codigo": "580202009",
    "nombre": "Aplicaciones y servicios web",
    "creditos": "2",
    "docente": "Jonathan Sánchez Giraldo",
    "cupo": "35",
}


@pytest.fixture
def app(tmp_path):
    app = server.app
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, DATABASE=str(tmp_path / "test.db"),
                      PRODUCTOS_PATH=str(tmp_path / "productos.json"))
    original_loader = app.config["USER_LOADER"]
    db.create_schema(app.config["DATABASE"])
    yield app
    app.config["USER_LOADER"] = original_loader


@pytest.fixture
def anonymous(app):
    async def no_user():
        return None
    app.config["USER_LOADER"] = no_user
    return app.test_client()


@pytest.fixture
def client(app):
    async def fake_user():
        return TEST_USER
    app.config["USER_LOADER"] = fake_user
    return app.test_client()
