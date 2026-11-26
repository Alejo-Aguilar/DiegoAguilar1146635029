import asyncio

import httpx
import pytest
from auth0_server_python.auth_types import StateData
from flask import Flask

import server


class FakeAuth0:
    def __init__(self, fail_callback=False):
        self.fail_callback = fail_callback

    async def start_interactive_login(self, options, store_options):
        params = options.authorization_params or {}
        return "https://example.us.auth0.com/authorize?screen_hint=" + params.get("screen_hint", "")

    async def complete_interactive_login(self, url, store_options):
        if self.fail_callback:
            raise ValueError("state inválido")

    async def logout(self, options, store_options):
        return "https://example.us.auth0.com/v2/logout?returnTo=" + options.return_to

    async def get_user(self, store_options):
        return {"sub": "auth0|real"}


@pytest.fixture
def fake_auth0(monkeypatch):
    def use(**kwargs):
        monkeypatch.setattr(server, "auth0", lambda: FakeAuth0(**kwargs))
    return use


def test_login_redirige_a_universal_login(anonymous, fake_auth0):
    fake_auth0()
    response = anonymous.get("/login?screen_hint=signup")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("screen_hint=signup")


def test_callback_exitoso_y_fallido(anonymous, fake_auth0):
    fake_auth0()
    assert anonymous.get("/callback?code=abc&state=xyz").headers["Location"] == "/"
    fake_auth0(fail_callback=True)
    response = anonymous.get("/callback?code=abc&state=xyz")
    assert response.status_code == 400
    assert "No fue posible completar el inicio de sesión" in response.get_data(as_text=True)


def test_logout_redirige_a_auth0(client, fake_auth0):
    fake_auth0()
    response = client.get("/logout")
    assert response.headers["Location"].startswith("https://example.us.auth0.com/v2/logout")


def test_current_user_usa_el_sdk(app, fake_auth0):
    fake_auth0()
    with app.test_request_context("/"):
        assert asyncio.run(server.current_user()) == {"sub": "auth0|real"}


def test_auth0_client_configurado():
    client = server.auth0()
    assert client._redirect_uri.endswith("/callback")


def test_cookie_store_cifra_y_descifra(app):
    store = server.CookieStore("s" * 64, "_test", 60, StateData)
    state = {"user": {"sub": "auth0|1"}, "id_token": "t", "refresh_token": None,
             "token_sets": [], "internal": {"sid": "1", "created_at": 1}}
    with app.test_request_context("/"):
        encrypted = store.encrypt("_test", state)
    with app.test_request_context("/", headers={"Cookie": f"_test={encrypted}"}):
        from flask import request
        restored = asyncio.run(store.get("_test", {"request": request}))
        assert restored.user.sub == "auth0|1"
    with app.test_request_context("/", headers={"Cookie": "_test=corrupto"}):
        from flask import request
        assert asyncio.run(store.get("_test", {"request": request})) is None


def test_cookie_store_set_y_delete_modifican_respuesta():
    store = server.CookieStore("s" * 64, "_test", 60, StateData)
    app = Flask(__name__)

    @app.route("/_cookie/<accion>")
    async def cookie_view(accion):
        if accion == "set":
            await store.set("_test", {"user": {"sub": "auth0|1"}})
        else:
            await store.delete("_test")
        return "ok"

    test_client = app.test_client()
    assert "_test=" in test_client.get("/_cookie/set").headers["Set-Cookie"]
    assert "_test=;" in test_client.get("/_cookie/delete").headers["Set-Cookie"]


def test_management_api_usa_token_y_codifica_el_id(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "tok"})
        return httpx.Response(200, json={"user_metadata": {}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(server.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    result = asyncio.run(server.management_request("GET", "auth0|abc"))

    assert result == {"user_metadata": {}}
    assert requests[1].url.raw_path.endswith(b"/api/v2/users/auth0%7Cabc")
    assert requests[1].headers["Authorization"] == "Bearer tok"
