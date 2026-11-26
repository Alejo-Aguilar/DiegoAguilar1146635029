"""Generic CRUD (crear, consultar, modificar, eliminar) for the app entities.

Each entity is described once (fields + validation rules) and the same
blueprint, templates and repository serve all of them, so there is no
duplicated code per entity.
"""
import re
import sqlite3
from dataclasses import dataclass
from functools import wraps
from typing import Any, Callable, Optional, Tuple

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for

from db import Repository
from productos import ProductoDuplicado, ProductoNoEncontrado, ProductoService, RepositorioJSON
from productos import validar as validar_producto

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

PROGRAMAS = (
    "Tecnología en Desarrollo de Software",
    "Ingeniería de Sistemas",
    "Ingeniería de Software",
    "Tecnología en Sistemas de Información",
)


@dataclass
class Field:
    name: str
    label: str
    kind: str = "text"  # text | email | int | decimal | choice
    pattern: Optional[str] = None
    pattern_hint: str = ""
    min_len: int = 1
    max_len: int = 100
    min_value: int = 0
    max_value: int = 0
    choices: Tuple[str, ...] = ()
    unique: bool = False

    def clean(self, raw):
        """Return (value, error) for the submitted raw string."""
        value = (raw or "").strip()
        if not value:
            return value, f"{self.label} es obligatorio."
        if self.kind == "int":
            return self._clean_int(value)
        if self.kind == "choice":
            return (value, None) if value in self.choices else (value, f"{self.label} no es una opción válida.")
        if not self.min_len <= len(value) <= self.max_len:
            return value, f"{self.label} debe tener entre {self.min_len} y {self.max_len} caracteres."
        if self.kind == "email" and not EMAIL_RE.match(value):
            return value, f"{self.label} no tiene un formato de correo válido."
        if self.pattern and not re.fullmatch(self.pattern, value):
            return value, f"{self.label} {self.pattern_hint}"
        return value, None

    def _clean_int(self, value):
        if not value.isdigit():
            return value, f"{self.label} debe ser un número entero."
        number = int(value)
        if not self.min_value <= number <= self.max_value:
            return value, f"{self.label} debe estar entre {self.min_value} y {self.max_value}."
        return number, None


@dataclass
class Entity:
    slug: str
    singular: str
    plural: str
    fields: Tuple[Field, ...]
    search_columns: Tuple[str, ...]
    search_hint: str
    article: str = "esa"
    validator: Optional[Callable] = None
    repo: Any = None

    def __post_init__(self):
        if self.repo is None:
            self.repo = Repository(self.slug, [f.name for f in self.fields], self.search_columns)

    @property
    def unique_labels(self):
        return " o ".join(f.label.lower() for f in self.fields if f.unique)

    def validate(self, form):
        if self.validator is not None:
            return self.validator(form)
        data, errors = {}, {}
        for f in self.fields:
            value, error = f.clean(form.get(f.name))
            data[f.name] = value
            if error:
                errors[f.name] = error
        return data, errors


class ProductoRepository:
    """Adapts ProductoService (JSON storage) to the repository interface used by the blueprint."""

    @staticmethod
    def _service():
        return ProductoService(RepositorioJSON(current_app.config["PRODUCTOS_PATH"]))

    def list(self, query=""):
        return [p.as_dict() for p in self._service().listar(query)]

    def get(self, item_id):
        try:
            return self._service().obtener(item_id).as_dict()
        except ProductoNoEncontrado:
            return None

    def create(self, data):
        return self._service().crear(data).id

    def update(self, item_id, data):
        self._service().actualizar(item_id, data)

    def delete(self, item_id):
        self._service().eliminar(item_id)

    def summary(self):
        return self._service().resumen()


ENTITIES = {
    "productos": Entity(
        slug="productos",
        singular="Producto",
        plural="Productos",
        search_columns=("nombre", "descripcion"),
        search_hint="Buscar por nombre o descripción",
        article="ese",
        validator=validar_producto,
        repo=ProductoRepository(),
        fields=(
            Field("nombre", "Nombre", min_len=3, max_len=80, unique=True),
            Field("descripcion", "Descripción", min_len=5, max_len=300),
            Field("precio", "Precio (COP)", kind="decimal"),
            Field("cantidad", "Cantidad disponible", kind="int", min_value=0, max_value=100000),
        ),
    ),
    "estudiantes": Entity(
        slug="estudiantes",
        singular="Estudiante",
        plural="Estudiantes",
        search_columns=("cedula", "nombres", "correo"),
        search_hint="Buscar por cédula, nombre o correo",
        fields=(
            Field("cedula", "Cédula", pattern=r"\d{6,10}", pattern_hint="debe tener entre 6 y 10 dígitos.",
                  unique=True),
            Field("nombres", "Nombre completo", min_len=3, max_len=80),
            Field("correo", "Correo electrónico", kind="email", max_len=120, unique=True),
            Field("programa", "Programa", kind="choice", choices=PROGRAMAS),
            Field("semestre", "Semestre", kind="int", min_value=1, max_value=10),
        ),
    ),
    "cursos": Entity(
        slug="cursos",
        singular="Curso",
        plural="Cursos",
        search_columns=("codigo", "nombre", "docente"),
        search_hint="Buscar por código, nombre o docente",
        fields=(
            Field("codigo", "Código", pattern=r"[A-Z0-9-]{3,12}",
                  pattern_hint="debe tener de 3 a 12 caracteres: mayúsculas, números o guion.", unique=True),
            Field("nombre", "Nombre del curso", min_len=3, max_len=100),
            Field("creditos", "Créditos", kind="int", min_value=1, max_value=6),
            Field("docente", "Docente", min_len=3, max_len=80),
            Field("cupo", "Cupo", kind="int", min_value=1, max_value=60),
        ),
    ),
}

bp = Blueprint("crud", __name__)


def login_required(view):
    @wraps(view)
    async def wrapper(*args, **kwargs):
        user = await current_app.config["USER_LOADER"]()
        if not user:
            return redirect(url_for("login"))
        return await view(*args, **kwargs)
    return wrapper


def get_entity(slug):
    entity = ENTITIES.get(slug)
    if entity is None:
        abort(404)
    return entity


def get_item(entity, item_id):
    item = entity.repo.get(item_id)
    if item is None:
        abort(404)
    return item


def save(entity, data, item_id=None):
    """Create or update; returns (id, error) where error is set if a unique value already exists."""
    try:
        if item_id is None:
            return entity.repo.create(data), None
        entity.repo.update(item_id, data)
        return item_id, None
    except (sqlite3.IntegrityError, ProductoDuplicado):
        return None, f"Ya existe un registro con {entity.article} {entity.unique_labels}."


@bp.route("/<slug>", methods=["GET"])
@login_required
async def list_items(slug):
    entity = get_entity(slug)
    query = request.args.get("q", "").strip()
    summary = entity.repo.summary() if hasattr(entity.repo, "summary") else None
    return render_template("crud_list.html", entity=entity, items=entity.repo.list(query), query=query,
                           summary=summary)


@bp.route("/<slug>/<int:item_id>", methods=["GET"])
@login_required
async def detail(slug, item_id):
    entity = get_entity(slug)
    return render_template("crud_detail.html", entity=entity, item=get_item(entity, item_id))


@bp.route("/<slug>/nuevo", methods=["GET", "POST"])
@bp.route("/<slug>/<int:item_id>/editar", methods=["GET", "POST"])
@login_required
async def form(slug, item_id=None):
    entity = get_entity(slug)
    values = dict(get_item(entity, item_id)) if item_id else {}
    errors = {}
    if request.method == "POST":
        values, errors = entity.validate(request.form)
        if not errors:
            saved_id, error = save(entity, values, item_id)
            if error is None:
                flash(f"{entity.singular} {'actualizado' if item_id else 'creado'} correctamente.", "ok")
                return redirect(url_for("crud.detail", slug=slug, item_id=saved_id))
            flash(error, "error")
    return render_template("crud_form.html", entity=entity, values=values, errors=errors, item_id=item_id)


@bp.route("/<slug>/<int:item_id>/eliminar", methods=["POST"])
@login_required
async def delete(slug, item_id):
    entity = get_entity(slug)
    get_item(entity, item_id)
    entity.repo.delete(item_id)
    flash(f"{entity.singular} eliminado correctamente.", "ok")
    return redirect(url_for("crud.list_items", slug=slug))
