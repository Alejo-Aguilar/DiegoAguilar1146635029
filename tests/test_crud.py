import pytest

from conftest import CURSO, ESTUDIANTE, PRODUCTO

ENTITIES = [("estudiantes", ESTUDIANTE, "nombres"), ("cursos", CURSO, "nombre")]


def create(client, slug, data):
    return client.post(f"/{slug}/nuevo", data=data, follow_redirects=True)


@pytest.mark.parametrize("slug,data,_", ENTITIES)
def test_crear_y_listar(client, slug, data, _):
    response = create(client, slug, data)
    assert response.status_code == 200
    assert "creado correctamente" in response.get_data(as_text=True)

    listado = client.get(f"/{slug}").get_data(as_text=True)
    assert data["codigo" if slug == "cursos" else "cedula"] in listado


@pytest.mark.parametrize("slug,data,_", ENTITIES)
def test_listado_vacio(client, slug, data, _):
    assert "Aún no hay" in client.get(f"/{slug}").get_data(as_text=True)


@pytest.mark.parametrize("slug,data,campo", ENTITIES)
def test_consultar_especifico_por_busqueda(client, slug, data, campo):
    create(client, slug, data)
    texto = client.get(f"/{slug}?q={data[campo].split()[0]}").get_data(as_text=True)
    assert data[campo] in texto

    vacio = client.get(f"/{slug}?q=no-existe").get_data(as_text=True)
    assert "No se encontraron" in vacio


@pytest.mark.parametrize("slug,data,campo", ENTITIES)
def test_detalle_modificar_y_eliminar(client, slug, data, campo):
    create(client, slug, data)
    assert data[campo] in client.get(f"/{slug}/1").get_data(as_text=True)

    formulario = client.get(f"/{slug}/1/editar").get_data(as_text=True)
    assert data[campo] in formulario

    cambiado = dict(data, **{campo: "Nombre Modificado"})
    response = client.post(f"/{slug}/1/editar", data=cambiado, follow_redirects=True)
    texto = response.get_data(as_text=True)
    assert "actualizado correctamente" in texto
    assert "Nombre Modificado" in texto

    response = client.post(f"/{slug}/1/eliminar", follow_redirects=True)
    assert "eliminado correctamente" in response.get_data(as_text=True)
    assert client.get(f"/{slug}/1").status_code == 404


@pytest.mark.parametrize("slug,data,_", ENTITIES)
def test_no_permite_duplicados(client, slug, data, _):
    create(client, slug, data)
    response = create(client, slug, data)
    assert "Ya existe un registro" in response.get_data(as_text=True)


def test_duplicado_al_modificar(client):
    create(client, "estudiantes", ESTUDIANTE)
    otro = dict(ESTUDIANTE, cedula="1036999999", correo="otro@correo.itm.edu.co")
    create(client, "estudiantes", otro)
    response = client.post("/estudiantes/2/editar", data=dict(otro, cedula=ESTUDIANTE["cedula"]))
    assert "Ya existe un registro con esa cédula o correo electrónico" in response.get_data(as_text=True)


@pytest.mark.parametrize("campo,valor,mensaje", [
    ("cedula", "", "Cédula es obligatorio"),
    ("cedula", "12ab", "debe tener entre 6 y 10 dígitos"),
    ("nombres", "Al", "debe tener entre 3 y 80 caracteres"),
    ("correo", "sin-arroba", "no tiene un formato de correo válido"),
    ("programa", "Medicina", "no es una opción válida"),
    ("semestre", "cinco", "debe ser un número entero"),
    ("semestre", "11", "debe estar entre 1 y 10"),
])
def test_validaciones_estudiante(client, campo, valor, mensaje):
    response = create(client, "estudiantes", dict(ESTUDIANTE, **{campo: valor}))
    texto = response.get_data(as_text=True)
    assert mensaje in texto
    assert "Aún no hay" in client.get("/estudiantes").get_data(as_text=True)


@pytest.mark.parametrize("campo,valor,mensaje", [
    ("codigo", "ab", "debe tener de 3 a 12 caracteres"),
    ("creditos", "9", "debe estar entre 1 y 6"),
    ("cupo", "0", "debe estar entre 1 y 60"),
])
def test_validaciones_curso(client, campo, valor, mensaje):
    response = create(client, "cursos", dict(CURSO, **{campo: valor}))
    assert mensaje in response.get_data(as_text=True)


def test_entidad_inexistente_y_registro_inexistente(client):
    assert client.get("/inventario").status_code == 404
    assert client.get("/estudiantes/99").status_code == 404
    assert client.post("/estudiantes/99/eliminar").status_code == 404


def test_la_salida_escapa_html(client):
    create(client, "estudiantes", dict(ESTUDIANTE, nombres="<script>alert(1)</script>"))
    texto = client.get("/estudiantes").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in texto
    assert "&lt;script&gt;" in texto


def test_busqueda_no_permite_inyeccion_sql(client):
    create(client, "estudiantes", ESTUDIANTE)
    texto = client.get("/estudiantes?q=' OR '1'='1").get_data(as_text=True)
    assert "No se encontraron" in texto


@pytest.mark.parametrize("url", ["/estudiantes", "/cursos/nuevo", "/estudiantes/1", "/profile"])
def test_requiere_autenticacion(anonymous, url):
    response = anonymous.get(url)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_post_sin_token_csrf_es_rechazado(client, app):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/estudiantes/nuevo", data=ESTUDIANTE)
    assert response.status_code == 400


# ---------- Productos (almacenamiento JSON) ----------

def test_productos_crud_completo_por_la_web(client):
    response = create(client, "productos", PRODUCTO)
    texto = response.get_data(as_text=True)
    assert "Producto creado correctamente" in texto
    assert "185000.00" in texto

    assert "Teclado mecánico" in client.get("/productos?q=teclado").get_data(as_text=True)
    assert "No se encontraron" in client.get("/productos?q=monitor").get_data(as_text=True)

    response = client.post("/productos/1/editar", data=dict(PRODUCTO, cantidad="7"), follow_redirects=True)
    assert "Producto actualizado correctamente" in response.get_data(as_text=True)
    assert 'value="7"' in client.get("/productos/1/editar").get_data(as_text=True)

    response = client.post("/productos/1/eliminar", follow_redirects=True)
    assert "Producto eliminado correctamente" in response.get_data(as_text=True)
    assert client.get("/productos/1").status_code == 404


def test_productos_errores_por_la_web(client):
    response = create(client, "productos", dict(PRODUCTO, precio="-1"))
    assert "Precio debe ser mayor que cero" in response.get_data(as_text=True)

    create(client, "productos", PRODUCTO)
    response = create(client, "productos", PRODUCTO)
    assert "Ya existe un registro con ese nombre" in response.get_data(as_text=True)

    assert client.post("/productos/99/editar", data=PRODUCTO).status_code == 404
    assert client.post("/productos/99/eliminar").status_code == 404


def test_productos_muestra_resumen_del_inventario(client):
    create(client, "productos", PRODUCTO)
    texto = client.get("/productos").get_data(as_text=True)
    assert "Valor del inventario (COP)" in texto
    assert "2,220,000.00" in texto
    assert "Resumen del inventario" not in client.get("/estudiantes").get_data(as_text=True)


def test_repositorio_rechaza_identificadores_sql_no_validos():
    from db import Repository
    with pytest.raises(ValueError, match="no permitido"):
        Repository("productos; DROP TABLE x", ["nombre"], ["nombre"])
