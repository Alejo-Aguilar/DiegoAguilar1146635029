"""Pruebas unitarias del registro de productos (productos.py).

Cada operación CRUD tiene al menos un caso exitoso y un caso de error. Las
pruebas usan un repositorio en memoria (fixture), un archivo JSON temporal y un
mock del repositorio, sin base de datos ni servidor web.
"""
import json
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from productos import (
    Producto,
    ProductoDuplicado,
    ProductoInvalido,
    ProductoNoEncontrado,
    ProductoService,
    RepositorioJSON,
    RepositorioMemoria,
    validar,
)

TECLADO = {"nombre": "Teclado mecánico", "descripcion": "Teclado USB en español",
           "precio": "185000", "cantidad": "12"}
MOUSE = {"nombre": "Mouse inalámbrico", "descripcion": "Mouse óptico de 1600 DPI",
         "precio": "45900.50", "cantidad": "30"}


@pytest.fixture
def servicio():
    return ProductoService(RepositorioMemoria())


@pytest.fixture
def con_teclado(servicio):
    servicio.crear(TECLADO)
    return servicio


# ---------- Crear ----------

def test_crear_producto_exitoso(servicio):
    producto = servicio.crear(TECLADO)
    assert producto == Producto(1, "Teclado mecánico", "Teclado USB en español", Decimal("185000.00"), 12)


def test_crear_asigna_ids_unicos_y_no_los_reutiliza(servicio):
    primero = servicio.crear(TECLADO)
    servicio.eliminar(primero.id)
    segundo = servicio.crear(MOUSE)
    assert (primero.id, segundo.id) == (1, 2)


def test_crear_con_datos_invalidos_falla(servicio):
    with pytest.raises(ProductoInvalido) as error:
        servicio.crear({"nombre": "", "descripcion": "abc", "precio": "-5", "cantidad": "dos"})
    assert set(error.value.errores) == {"nombre", "descripcion", "precio", "cantidad"}
    assert servicio.listar() == []


def test_crear_con_nombre_repetido_falla(con_teclado):
    with pytest.raises(ProductoDuplicado):
        con_teclado.crear(dict(MOUSE, nombre="TECLADO MECÁNICO"))


# ---------- Leer ----------

def test_obtener_producto_existente(con_teclado):
    assert con_teclado.obtener(1).nombre == "Teclado mecánico"


def test_obtener_producto_inexistente_falla(servicio):
    with pytest.raises(ProductoNoEncontrado, match="id 99"):
        servicio.obtener(99)


def test_listar_ordena_del_mas_reciente_al_mas_antiguo(con_teclado):
    con_teclado.crear(MOUSE)
    assert [p.id for p in con_teclado.listar()] == [2, 1]


def test_listar_filtra_por_nombre_o_descripcion(con_teclado):
    con_teclado.crear(MOUSE)
    assert [p.nombre for p in con_teclado.listar("dpi")] == ["Mouse inalámbrico"]
    assert con_teclado.listar("monitor") == []


# ---------- Actualizar ----------

def test_actualizar_producto_exitoso(con_teclado):
    actualizado = con_teclado.actualizar(1, dict(TECLADO, precio="179900", cantidad="8"))
    assert (actualizado.precio, actualizado.cantidad) == (Decimal("179900.00"), 8)
    assert con_teclado.obtener(1) == actualizado


def test_actualizar_producto_inexistente_falla(servicio):
    with pytest.raises(ProductoNoEncontrado):
        servicio.actualizar(99, TECLADO)


def test_actualizar_con_datos_invalidos_no_modifica(con_teclado):
    with pytest.raises(ProductoInvalido):
        con_teclado.actualizar(1, dict(TECLADO, precio="0"))
    assert con_teclado.obtener(1).precio == Decimal("185000.00")


def test_actualizar_con_nombre_de_otro_producto_falla(con_teclado):
    con_teclado.crear(MOUSE)
    with pytest.raises(ProductoDuplicado):
        con_teclado.actualizar(2, dict(MOUSE, nombre="Teclado mecánico"))


def test_actualizar_conservando_su_propio_nombre(con_teclado):
    assert con_teclado.actualizar(1, dict(TECLADO, cantidad="3")).cantidad == 3


# ---------- Eliminar ----------

def test_eliminar_producto_exitoso(con_teclado):
    con_teclado.eliminar(1)
    assert con_teclado.listar() == []


def test_eliminar_producto_inexistente_falla(servicio):
    with pytest.raises(ProductoNoEncontrado):
        servicio.eliminar(99)


# ---------- Resumen del inventario ----------

def test_resumen_de_inventario_vacio(servicio):
    assert servicio.resumen() == {"total_productos": 0, "unidades": 0, "valor_inventario": Decimal("0.00")}


def test_resumen_suma_unidades_y_valor(con_teclado):
    con_teclado.crear(MOUSE)
    assert con_teclado.resumen() == {
        "total_productos": 2,
        "unidades": 42,
        "valor_inventario": Decimal("185000.00") * 12 + Decimal("45900.50") * 30,
    }


# ---------- Validaciones (casuística 2^n de precio y cantidad) ----------

@pytest.mark.parametrize("precio,cantidad,errores_esperados", [
    ("1500", "4", set()),                       # correcto / correcto
    ("1500", "-4", {"cantidad"}),               # correcto / incorrecto
    ("gratis", "4", {"precio"}),                # incorrecto / correcto
    ("gratis", "-4", {"precio", "cantidad"}),   # incorrecto / incorrecto
])
def test_combinaciones_de_precio_y_cantidad(precio, cantidad, errores_esperados):
    _, errores = validar(dict(TECLADO, precio=precio, cantidad=cantidad))
    assert set(errores) == errores_esperados


@pytest.mark.parametrize("campo,valor,mensaje", [
    ("nombre", "TV", "entre 3 y 80 caracteres"),
    ("descripcion", None, "Descripción es obligatorio"),
    ("precio", "", "Precio es obligatorio"),
    ("precio", "0", "mayor que cero"),
    ("precio", "NaN", "mayor que cero"),
    ("precio", "100000000.01", "no puede superar"),
    ("cantidad", "", "Cantidad es obligatorio"),
    ("cantidad", "2.5", "número entero"),
    ("cantidad", "100001", "no puede superar"),
])
def test_mensajes_de_validacion(campo, valor, mensaje):
    _, errores = validar(dict(TECLADO, **{campo: valor}))
    assert mensaje in errores[campo]


def test_validar_normaliza_los_datos():
    limpio, errores = validar({"nombre": "  Monitor   24  ", "descripcion": "Monitor IPS",
                               "precio": "650000,456", "cantidad": "0"})
    assert errores == {}
    assert limpio == {"nombre": "Monitor 24", "descripcion": "Monitor IPS",
                      "precio": Decimal("650000.46"), "cantidad": 0}


# ---------- Almacenamiento en archivo JSON ----------

def test_repositorio_json_persiste_entre_instancias(tmp_path):
    ruta = tmp_path / "datos" / "productos.json"
    ProductoService(RepositorioJSON(ruta)).crear(TECLADO)

    recargado = ProductoService(RepositorioJSON(ruta)).obtener(1)
    assert recargado.precio == Decimal("185000.00")
    assert json.loads(ruta.read_text(encoding="utf-8"))["productos"][0]["precio"] == "185000.00"


def test_repositorio_json_sin_archivo_inicia_vacio(tmp_path):
    assert ProductoService(RepositorioJSON(tmp_path / "no-existe.json")).listar() == []


# ---------- Doble de prueba (mock) ----------

def test_un_error_de_validacion_no_toca_el_almacenamiento():
    repositorio = MagicMock()
    servicio = ProductoService(repositorio)
    datos_invalidos = dict(TECLADO, precio="abc")
    with pytest.raises(ProductoInvalido):
        servicio.crear(datos_invalidos)
    repositorio.cargar.assert_not_called()
    repositorio.guardar.assert_not_called()


def test_crear_guarda_una_sola_vez():
    repositorio = MagicMock()
    repositorio.cargar.return_value = {"siguiente_id": 7, "productos": []}
    producto = ProductoService(repositorio).crear(TECLADO)
    assert producto.id == 7
    repositorio.guardar.assert_called_once()
    assert repositorio.guardar.call_args.args[0]["siguiente_id"] == 8
