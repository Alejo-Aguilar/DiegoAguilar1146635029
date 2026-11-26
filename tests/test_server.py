import httpx
import pytest

import server


def test_inicio_sin_sesion_muestra_login(anonymous):
    texto = anonymous.get("/").get_data(as_text=True)
    assert "Iniciar sesión" in texto
    assert "/estudiantes" not in texto


def test_inicio_con_sesion_muestra_modulos(client):
    texto = client.get("/").get_data(as_text=True)
    assert "estudiante@correo.itm.edu.co" in texto
    assert "/estudiantes" in texto
    assert "/cursos" in texto


@pytest.fixture
def management(monkeypatch):
    calls = []

    async def fake_request(method, user_id, payload=None):
        calls.append((method, user_id, payload))
        metadata = payload["user_metadata"] if payload else {"document_type": "CC", "phone": "3001234567"}
        return {"user_metadata": metadata}

    monkeypatch.setattr(server, "management_request", fake_request)
    return calls


def test_perfil_prellena_user_metadata(client, management):
    texto = client.get("/profile").get_data(as_text=True)
    assert 'value="3001234567"' in texto
    assert management == [("GET", "auth0|test", None)]


def test_perfil_guarda_user_metadata(client, management):
    datos = {"document_type": "CC", "document_number": "123456", "address": "Calle 1", "phone": "300"}
    texto = client.post("/profile", data=datos).get_data(as_text=True)
    assert "Datos guardados correctamente" in texto
    assert management[0] == ("PATCH", "auth0|test", {"user_metadata": datos})


def test_perfil_error_de_api(client, monkeypatch):
    async def failing(*_args, **_kwargs):
        raise httpx.ConnectError("sin conexión")

    monkeypatch.setattr(server, "management_request", failing)
    response = client.get("/profile")
    assert response.status_code == 502
    assert "No fue posible comunicarse" in response.get_data(as_text=True)
