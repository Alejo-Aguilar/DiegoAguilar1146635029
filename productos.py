"""Registro de productos: lógica del CRUD (Guía de trabajo No. 4).

El módulo no depende de Flask: la capa web solo traduce formularios y rutas a
estas operaciones, por eso se puede probar de forma unitaria y aislada.

    servicio = ProductoService(RepositorioJSON("productos.json"))
    producto = servicio.crear({"nombre": "Teclado", "descripcion": "Teclado USB",
                               "precio": "85000", "cantidad": "10"})
"""
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

PRECIO_MAXIMO = Decimal("100000000")
CANTIDAD_MAXIMA = 100000
CENTAVOS = Decimal("0.01")


class ProductoError(Exception):
    """Error base del registro de productos."""


class ProductoNoEncontrado(ProductoError, LookupError):
    def __init__(self, producto_id):
        super().__init__(f"No existe un producto con id {producto_id}.")
        self.producto_id = producto_id


class ProductoInvalido(ProductoError, ValueError):
    def __init__(self, errores):
        super().__init__("; ".join(errores.values()))
        self.errores = errores


class ProductoDuplicado(ProductoError):
    def __init__(self, nombre):
        super().__init__(f"Ya existe un producto llamado «{nombre}».")


@dataclass(frozen=True)
class Producto:
    id: int
    nombre: str
    descripcion: str
    precio: Decimal
    cantidad: int

    def as_dict(self):
        return asdict(self)


def _texto(valor, etiqueta, minimo, maximo):
    texto = " ".join(str(valor or "").split())
    if not texto:
        return texto, f"{etiqueta} es obligatorio."
    if not minimo <= len(texto) <= maximo:
        return texto, f"{etiqueta} debe tener entre {minimo} y {maximo} caracteres."
    return texto, None


def _precio(valor):
    texto = str(valor if valor is not None else "").strip().replace(",", ".")
    if not texto:
        return texto, "Precio es obligatorio."
    try:
        precio = Decimal(texto)
    except InvalidOperation:
        return texto, "Precio debe ser un número, por ejemplo 12500 o 12500.50."
    if not precio.is_finite() or precio <= 0:
        return texto, "Precio debe ser mayor que cero."
    if precio > PRECIO_MAXIMO:
        return texto, f"Precio no puede superar {PRECIO_MAXIMO}."
    return precio.quantize(CENTAVOS, rounding=ROUND_HALF_UP), None


def _cantidad(valor):
    texto = str(valor if valor is not None else "").strip()
    if not texto:
        return texto, "Cantidad es obligatorio."
    if not texto.isdigit():
        return texto, "Cantidad debe ser un número entero mayor o igual a cero."
    cantidad = int(texto)
    if cantidad > CANTIDAD_MAXIMA:
        return texto, f"Cantidad no puede superar {CANTIDAD_MAXIMA}."
    return cantidad, None


def validar(datos):
    """Limpia y valida los datos de un producto. Retorna (datos_limpios, errores)."""
    limpio, errores = {}, {}
    reglas = {
        "nombre": lambda v: _texto(v, "Nombre", 3, 80),
        "descripcion": lambda v: _texto(v, "Descripción", 5, 300),
        "precio": _precio,
        "cantidad": _cantidad,
    }
    for campo, regla in reglas.items():
        valor, error = regla(datos.get(campo))
        limpio[campo] = valor
        if error:
            errores[campo] = error
    return limpio, errores


class RepositorioJSON:
    """Guarda los productos en un archivo JSON (lectura completa, escritura atómica)."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def cargar(self):
        if not self.ruta.exists():
            return {"siguiente_id": 1, "productos": []}
        with self.ruta.open(encoding="utf-8") as archivo:
            return json.load(archivo)

    def guardar(self, estado):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporal = tempfile.mkstemp(dir=self.ruta.parent, suffix=".tmp")
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            json.dump(estado, archivo, ensure_ascii=False, indent=2)
        os.replace(temporal, self.ruta)


class RepositorioMemoria:
    """Mismo contrato que RepositorioJSON, guardando el estado en un diccionario."""

    def __init__(self):
        self.estado = {"siguiente_id": 1, "productos": []}

    def cargar(self):
        return json.loads(json.dumps(self.estado))

    def guardar(self, estado):
        self.estado = json.loads(json.dumps(estado))


def _a_producto(registro):
    return Producto(registro["id"], registro["nombre"], registro["descripcion"],
                    Decimal(registro["precio"]), registro["cantidad"])


def _a_registro(producto_id, datos):
    return {"id": producto_id, "nombre": datos["nombre"], "descripcion": datos["descripcion"],
            "precio": str(datos["precio"]), "cantidad": datos["cantidad"]}


class ProductoService:
    """Operaciones CRUD sobre el registro de productos."""

    def __init__(self, repositorio):
        self.repositorio = repositorio

    def crear(self, datos):
        limpio = self._validar(datos)
        estado = self.repositorio.cargar()
        self._verificar_nombre_unico(estado, limpio["nombre"])
        registro = _a_registro(estado["siguiente_id"], limpio)
        estado["productos"].append(registro)
        estado["siguiente_id"] += 1
        self.repositorio.guardar(estado)
        return _a_producto(registro)

    def listar(self, consulta=""):
        consulta = consulta.strip().lower()
        productos = [_a_producto(r) for r in self.repositorio.cargar()["productos"]]
        if consulta:
            productos = [p for p in productos
                         if consulta in p.nombre.lower() or consulta in p.descripcion.lower()]
        return sorted(productos, key=lambda p: p.id, reverse=True)

    def obtener(self, producto_id):
        estado = self.repositorio.cargar()
        return _a_producto(self._buscar(estado, producto_id))

    def actualizar(self, producto_id, datos):
        limpio = self._validar(datos)
        estado = self.repositorio.cargar()
        registro = self._buscar(estado, producto_id)
        self._verificar_nombre_unico(estado, limpio["nombre"], excepto=producto_id)
        registro.update(_a_registro(producto_id, limpio))
        self.repositorio.guardar(estado)
        return _a_producto(registro)

    def resumen(self):
        """Totales del inventario: productos registrados, unidades y valor (precio x cantidad)."""
        productos = self.listar()
        return {
            "total_productos": len(productos),
            "unidades": sum(p.cantidad for p in productos),
            "valor_inventario": sum((p.precio * p.cantidad for p in productos), Decimal("0.00")),
        }

    def eliminar(self, producto_id):
        estado = self.repositorio.cargar()
        registro = self._buscar(estado, producto_id)
        estado["productos"].remove(registro)
        self.repositorio.guardar(estado)

    @staticmethod
    def _validar(datos):
        limpio, errores = validar(datos)
        if errores:
            raise ProductoInvalido(errores)
        return limpio

    @staticmethod
    def _buscar(estado, producto_id):
        for registro in estado["productos"]:
            if registro["id"] == producto_id:
                return registro
        raise ProductoNoEncontrado(producto_id)

    @staticmethod
    def _verificar_nombre_unico(estado, nombre, excepto=None):
        for registro in estado["productos"]:
            if registro["id"] != excepto and registro["nombre"].lower() == nombre.lower():
                raise ProductoDuplicado(nombre)
