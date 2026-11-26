# This quickstart uses Flask, but the Auth0 Python SDK works with any
# framework. For FastAPI, see: https://github.com/auth0/auth0-fastapi
import json
from os import environ as env
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
from auth0_server_python.auth_server.server_client import ServerClient
from auth0_server_python.auth_types import LogoutOptions, StartInteractiveLoginOptions, StateData, TransactionData
from auth0_server_python.store.abstract import AbstractDataStore
from dotenv import load_dotenv
from flask import Flask, after_this_request, redirect, render_template, request
from flask_wtf.csrf import CSRFProtect, generate_csrf
from markupsafe import Markup, escape

import db
from crud import bp as crud_bp

load_dotenv()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=env.get("AUTH0_SECRET"),
    DATABASE=env.get("DATABASE_PATH", str(Path(app.instance_path) / "app.db")),
    PRODUCTOS_PATH=env.get("PRODUCTOS_PATH", str(Path(app.instance_path) / "productos.json")),
)
CSRFProtect(app)
db.init_db(app)
app.register_blueprint(crud_bp)


# highlight-start stores
# The SDK requires two stores: one for session data (user profile, tokens)
# and one for short-lived OAuth flow data (PKCE verifiers, state params).
# Both extend AbstractDataStore which provides encrypt() and decrypt().
# This implementation stores data in encrypted cookies, but you could
# also use Redis, PostgreSQL, or any other backend by implementing
# the same set/get/delete interface.
class CookieStore(AbstractDataStore):
    def __init__(self, secret, cookie_name, max_age, model):
        super().__init__({"secret": secret})
        self.cookie_name = cookie_name
        self.max_age = max_age
        self.model = model

    async def set(self, identifier, state, **_):
        @after_this_request
        def apply(response):
            data = state.model_dump() if hasattr(state, "model_dump") else state
            response.set_cookie(
                self.cookie_name,
                self.encrypt(identifier, data),
                httponly=True,
                samesite="Lax",
                secure=not env.get("APP_BASE_URL", "").startswith("http://"),
                max_age=self.max_age,
            )
            return response

    async def get(self, identifier, options=None):
        try:
            encrypted = options["request"].cookies.get(self.cookie_name)
            return self.model.model_validate(self.decrypt(identifier, encrypted)) if encrypted else None
        except Exception:
            app.logger.warning("Failed to decrypt cookie %s", self.cookie_name, exc_info=True)
            return None

    async def delete(self, *_, **__):
        @after_this_request
        def apply(response):
            response.delete_cookie(self.cookie_name)
            return response
# highlight-end stores


# highlight-start auth-client
def auth0():
    session_secret = env.get("AUTH0_SECRET")

    return ServerClient(
        domain=env.get("AUTH0_DOMAIN"),
        client_id=env.get("AUTH0_CLIENT_ID"),
        client_secret=env.get("AUTH0_CLIENT_SECRET"),
        redirect_uri=env.get("APP_BASE_URL") + "/callback",
        authorization_params={"scope": "openid profile email"},
        secret=session_secret,
        state_store=CookieStore(session_secret, "_a0_session", 259200, StateData),  # 3 days
        transaction_store=CookieStore(session_secret, "_a0_tx", 300, TransactionData),  # 5 min
    )
# highlight-end auth-client


async def current_user():
    return await auth0().get_user({"request": request})


# Routes look the user up through this hook so tests can replace it.
app.config["USER_LOADER"] = current_user


# highlight-start management-api
# The Management API needs its own access token, obtained with the
# Client Credentials grant. The application must be authorized for the
# "Auth0 Management API" with the read:users and update:users scopes.
async def management_token():
    domain = env.get("AUTH0_DOMAIN")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"https://{domain}/oauth/token",
            json={
                "grant_type": "client_credentials",
                "client_id": env.get("AUTH0_CLIENT_ID"),
                "client_secret": env.get("AUTH0_CLIENT_SECRET"),
                "audience": f"https://{domain}/api/v2/",
            },
        )
        response.raise_for_status()
        return response.json()["access_token"]


async def management_request(method, user_id, payload=None):
    token = await management_token()
    url = f"https://{env.get('AUTH0_DOMAIN')}/api/v2/users/{quote(user_id, safe='')}"
    async with httpx.AsyncClient() as client:
        response = await client.request(
            method, url, json=payload, headers={"Authorization": f"Bearer {token}"},
        )
        response.raise_for_status()
        return response.json()
# highlight-end management-api


METADATA_FIELDS = {
    "document_type": "Tipo de documento",
    "document_number": "Número de documento",
    "address": "Dirección",
    "phone": "Teléfono",
}

DOCUMENT_TYPES = {
    "CC": "Cédula de ciudadanía",
    "TI": "Tarjeta de identidad",
    "CE": "Cédula de extranjería",
    "PA": "Pasaporte",
}


def page(title, body, nav=True):
    # body is HTML built in this module with every dynamic value passed through escape().
    return render_template("base.html", title=title, body=Markup(body), nav=nav)  # nosec B704


@app.route("/", methods=["GET"])
async def home():
    # highlight-start session
    user = await app.config["USER_LOADER"]()
    # highlight-end session

    if user:
        return page("Inicio", f"""
            <p>Sesión iniciada como <strong>{escape(user.get("email", ""))}</strong></p>
            <h1>Panel de gestión</h1>
            <div class="cards">
                <div class="card"><h2>Productos</h2><p>Registrar, consultar, modificar y eliminar productos.</p>
                    <a class="button" href="/productos">Ir a productos</a></div>
                <div class="card"><h2>Estudiantes</h2><p>Registrar, consultar, modificar y eliminar estudiantes.</p>
                    <a class="button" href="/estudiantes">Ir a estudiantes</a></div>
                <div class="card"><h2>Cursos</h2><p>Registrar, consultar, modificar y eliminar cursos.</p>
                    <a class="button" href="/cursos">Ir a cursos</a></div>
                <div class="card"><h2>Mis datos</h2><p>Actualizar mis datos personales en Auth0.</p>
                    <a class="button" href="/profile">Modificar mis datos</a></div>
            </div>
            <h2>Perfil del usuario</h2>
            <pre>{escape(json.dumps(user, indent=2, ensure_ascii=False))}</pre>
        """)

    return page("Iniciar sesión", """
        <h1>Bienvenido</h1>
        <p>Inicia sesión con Auth0 para gestionar estudiantes, cursos y tus datos personales.</p>
        <a class="button" href="/login">Iniciar sesión</a>
        <a class="button" href="/login?screen_hint=signup">Registrarse</a>
    """, nav=False)


@app.route("/profile", methods=["GET", "POST"])
async def profile():
    user = await app.config["USER_LOADER"]()
    if not user:
        return redirect("/login")

    message = ""
    try:
        if request.method == "POST":
            # highlight-start update-metadata
            # PATCH /api/v2/users/{id} merges the given keys into user_metadata.
            metadata = {key: request.form.get(key, "").strip() for key in METADATA_FIELDS}
            auth0_user = await management_request("PATCH", user["sub"], {"user_metadata": metadata})
            # highlight-end update-metadata
            message = '<p class="ok">Datos guardados correctamente en user_metadata de Auth0.</p>'
        else:
            auth0_user = await management_request("GET", user["sub"])
    except httpx.HTTPError:
        app.logger.exception("Management API error")
        return page("Error", '<p class="error">No fue posible comunicarse con la API de Auth0. Revisa los logs del servidor.</p>'), 502

    metadata = auth0_user.get("user_metadata", {})
    current_type = metadata.get("document_type", "")
    options = "".join(
        f'<option value="{code}"{" selected" if code == current_type else ""}>{label}</option>'
        for code, label in DOCUMENT_TYPES.items()
    )

    return page("Mis datos", f"""
        <h1>Mis datos personales</h1>
        {message}
        <form method="post">
            <input type="hidden" name="csrf_token" value="{generate_csrf()}">
            <label for="document_type">{METADATA_FIELDS["document_type"]}</label>
            <select id="document_type" name="document_type" required>
                <option value="">Seleccione…</option>{options}
            </select>
            <label for="document_number">{METADATA_FIELDS["document_number"]}</label>
            <input id="document_number" name="document_number" value="{escape(metadata.get("document_number", ""))}" required>
            <label for="address">{METADATA_FIELDS["address"]}</label>
            <input id="address" name="address" value="{escape(metadata.get("address", ""))}" required>
            <label for="phone">{METADATA_FIELDS["phone"]}</label>
            <input id="phone" name="phone" type="tel" value="{escape(metadata.get("phone", ""))}" required>
            <button type="submit">Guardar</button>
        </form>
        <h2>user_metadata actual en Auth0</h2>
        <pre>{escape(json.dumps(metadata, indent=2, ensure_ascii=False))}</pre>
    """)


@app.route("/login", methods=["GET"])
async def login():
    # highlight-start login
    url = await auth0().start_interactive_login(
        options=StartInteractiveLoginOptions(
            authorization_params=dict(request.args),
        ),
        store_options={"request": request},
    )
    # highlight-end login
    return redirect(url)


@app.route("/callback", methods=["GET"])
async def callback():
    try:
        # highlight-start callback
        await auth0().complete_interactive_login(
            url=request.url, store_options={"request": request},
        )
        # highlight-end callback
        return redirect("/")
    except Exception:
        app.logger.exception("Callback error")
        return page("Error", '<p class="error">No fue posible completar el inicio de sesión. Revisa los logs del servidor.</p>',
                    nav=False), 400


@app.route("/logout", methods=["GET"])
async def logout():
    # highlight-start logout
    url = await auth0().logout(
        options=LogoutOptions(return_to=env.get("APP_BASE_URL")),
        store_options={"request": request},
    )
    # highlight-end logout
    return redirect(url)


if __name__ == "__main__":
    url = urlparse(env.get("APP_BASE_URL"))
    app.run(host=url.hostname, port=url.port or 5000)
