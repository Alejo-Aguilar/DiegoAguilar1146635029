# Gestión de productos ITM · Flask + Auth0 · CI/CD

[![CI/CD](https://github.com/Alejo-Aguilar/DiegoAguilar1146635029/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/Alejo-Aguilar/DiegoAguilar1146635029/actions/workflows/ci-cd.yml)

Proyecto del curso **Aplicaciones y servicios web** (ITM) — Guía de trabajo No. 5: integración y despliegue continuo con **GitHub Actions**.

Sitio publicado automáticamente por el flujo: <https://alejo-aguilar.github.io/DiegoAguilar1146635029/>

La aplicación Flask:

1. Autentica usuarios con el **Universal Login de Auth0**.
2. Ofrece un **CRUD completo** de **productos** (almacenados en JSON, con resumen del valor del inventario) y de **estudiantes** y **cursos** (SQLite), con búsqueda y validaciones.
3. Permite modificar los datos personales del usuario (`/profile`) en `user_metadata` con la **Auth0 Management API v2**.
4. Incluye **pruebas automatizadas** (pytest, ~99 % de cobertura), análisis estático con **SonarQube** y un flujo de **CI/CD**.

## Flujo de CI/CD

El archivo [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml) se ejecuta automáticamente con cada commit (push a cualquier rama), con cada pull request hacia `main` y a mano desde la pestaña *Actions*:

| Trabajo | Qué hace | Si falla |
|---------|----------|----------|
| `pruebas` | Instala Python 3.12 y las dependencias con uv, ejecuta pytest y exige cobertura mínima del 90 %; guarda `coverage.xml` como artefacto | El commit queda marcado en rojo y no se despliega |
| `seguridad` | **Bandit** revisa el código y **pip-audit** las librerías con vulnerabilidades conocidas | El commit queda marcado en rojo y no se despliega |
| `despliegue` | Solo en `main` y si los dos anteriores pasan: genera el reporte de cobertura en HTML y publica el sitio en **GitHub Pages** | — |

## Arquitectura

| Archivo | Responsabilidad |
|---------|-----------------|
| `productos.py` | **Guía 4:** lógica del CRUD de productos (id, nombre, descripción, precio, cantidad), validaciones y almacenamiento en JSON o en memoria; no depende de Flask |
| `server.py` | App Flask, autenticación con Auth0, perfil y Management API |
| `crud.py` | Definición de las entidades (campos y reglas de validación) y blueprint genérico del CRUD |
| `db.py` | Acceso a SQLite con consultas parametrizadas (`Repository`) |
| `templates/` | Plantillas Jinja con escape automático (base, listado, formulario y detalle) |
| `tests/` | Pruebas de CRUD, validaciones, seguridad, autenticación y perfil. `tests/test_productos.py` tiene las pruebas unitarias de productos (caso exitoso y de error por operación, mocks y fixtures) |

Buenas prácticas de seguridad aplicadas: consultas SQL parametrizadas, escape de HTML en las plantillas, protección **CSRF** (Flask-WTF) en todos los formularios, validación del lado del servidor, eliminación solo por `POST`, rutas protegidas por sesión y secretos fuera del repositorio (`.env`).

## Requisitos

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Un tenant de Auth0

## Configuración en Auth0

1. **Applications → Applications → (tu app Regular Web Application)**
   - Allowed Callback URLs: `http://localhost:5000/callback`
   - Allowed Logout URLs: `http://localhost:5000`
2. **Applications → APIs → Auth0 Management API → Application Access**: dar a la app *Client Access* con los permisos `read:users` y `update:users`.
3. **Branding → Universal Login**: logo del ITM, colores institucionales e imagen de fondo.

## Ejecución

```bash
uv sync
cp .env.example .env   # y completar los valores
uv run python start.py
```

Abrir `http://localhost:5000`.

## Pruebas

```bash
uv run pytest --cov --cov-report=term-missing --cov-report=xml
uv run pytest tests/test_productos.py -v   # solo las pruebas unitarias de productos
```

## Análisis con SonarQube

1. Instalar Java 21 y descargar **SonarQube Community** y **SonarScanner**.
2. Levantar SonarQube (`bin\windows-x86-64\StartSonar.bat`) y entrar a `http://localhost:9000`.
3. Crear un proyecto local con la clave `gestion-academica-itm` y generar un token.
4. Desde la carpeta del proyecto, generar la cobertura y ejecutar el escáner (la configuración está en `sonar-project.properties`):

```bash
uv run pytest --cov --cov-report=xml
sonar-scanner -Dsonar.host.url=http://localhost:9000 -Dsonar.token=<token>
```

## Rutas

| Ruta | Descripción |
|------|-------------|
| `/` | Inicio: botones de login/registro o módulos y perfil del usuario autenticado |
| `/productos`, `/estudiantes`, `/cursos` | Listado y búsqueda (`?q=`) |
| `/<entidad>/nuevo` | Crear (GET formulario, POST guardar) |
| `/<entidad>/<id>` | Consultar un registro |
| `/<entidad>/<id>/editar` | Modificar |
| `/<entidad>/<id>/eliminar` | Eliminar (solo POST, con confirmación) |
| `/login` | Redirige al Universal Login de Auth0 |
| `/callback` | Recibe el código de autorización y crea la sesión (cookie cifrada) |
| `/profile` | GET: lee `user_metadata` y prellena el formulario. POST: guarda en `user_metadata` |
| `/logout` | Cierra la sesión local y en Auth0 |

## Diagrama de flujo

```mermaid
flowchart TD
    A[Usuario abre localhost:5000] --> B{¿Sesión activa?}
    B -- No --> C[Clic en Iniciar sesión]
    C --> D[/login: SDK genera state + PKCE/]
    D --> E[Universal Login de Auth0 con branding ITM]
    E --> F[Usuario ingresa credenciales o se registra]
    F --> G[Auth0 redirige a /callback con code]
    G --> H[SDK intercambia code por tokens y guarda sesión en cookie cifrada]
    H --> I[Perfil del usuario]
    B -- Sí --> I
    I --> J[Clic en Modificar mis datos /profile]
    J --> K[App pide token a /oauth/token con client_credentials]
    K --> L[GET /api/v2/users/id]
    L --> M[Formulario prellenado con user_metadata]
    M --> N[Usuario edita y presiona Guardar]
    N --> O[App pide token de Management API]
    O --> P[PATCH /api/v2/users/id con user_metadata]
    P --> Q{¿Respuesta 200?}
    Q -- Sí --> R[Mensaje de éxito y formulario con datos actualizados]
    Q -- No --> S[Mensaje de error y log en servidor]
```
