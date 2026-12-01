"""Carga datos de demo en MongoDB para un cliente (T08).

Uso, desde la carpeta m2-clientes y con el venv activado (MongoDB levantado):

    python scripts/cargar_demo.py <clienteId>

El clienteId es el ID de cliente-demo en Keycloak (Users → cliente-demo → ID). Carga:
- el perfil, si todavía no existe;
- 4 direcciones de Resistencia (Casa, Facultad, Trabajo y una reciente);
- preferencias (auto y moto, SMS y push), si el cliente todavía no tiene;
- un bloqueo ya levantado, para que el historial del operador tenga algo.

Se puede correr las veces que quieras sin duplicar: cada dato de demo tiene un id fijo (se arma con
uuid5 a partir del clienteId) y solo se inserta si no existe. No pisa lo que el cliente ya cargó y
no borra nada (los bloqueos nunca se borran, ver AGENTS.md).

Usa la misma configuración que la API (MONGO_URL y MONGO_DB de config.py o del .env), y los modelos
de models.py para validar los datos, así quedan con los mismos campos que guarda la API.
"""
import os
import sys
import uuid
from datetime import timedelta

# Para poder importar config, database, models y rutas al correrlo como "python scripts/cargar_demo.py"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pymongo.errors import DuplicateKeyError  # noqa: E402

import database  # noqa: E402
from models import BloqueoNuevo, ClienteNuevo, DireccionNueva, Preferencias  # noqa: E402
from rutas.comunes import ahora  # noqa: E402

# Quién figura como operador del bloqueo de demo: el id fijo de operador-demo en el realm (T06)
OPERADOR_DEMO = "0be00000-0000-4000-8000-000000000001"

PERFIL = ClienteNuevo(nombre="Ana", apellido="Pérez", telefono="+5493624555123")

DIRECCIONES = [
    ("casa", DireccionNueva(tipo="FAVORITA", alias="Casa", texto="Av. Sarmiento 1234, Resistencia, Chaco",
                            coordenadas={"latitud": -27.4512, "longitud": -58.9867})),
    ("facultad", DireccionNueva(tipo="FAVORITA", alias="Facultad",
                                texto="French 414, Resistencia, Chaco (UTN FRRe)",
                                coordenadas={"latitud": -27.4504, "longitud": -58.9793})),
    ("trabajo", DireccionNueva(tipo="FAVORITA", alias="Trabajo", texto="Av. 25 de Mayo 550, Resistencia, Chaco",
                               coordenadas={"latitud": -27.4566, "longitud": -58.9876})),
    ("reciente", DireccionNueva(tipo="RECIENTE", texto="Terminal de Ómnibus, Av. Malvinas Argentinas 2000, Resistencia",
                                coordenadas={"latitud": -27.4769, "longitud": -59.0113})),
]

PREFERENCIAS = Preferencias(tiposVehiculo=["AUTO", "MOTO"], canales=["SMS", "PUSH"], accesibilidad=[])

BLOQUEO = BloqueoNuevo(motivo="Deuda pendiente de un viaje anterior (dato de demo)")
MOTIVO_LEVANTAMIENTO = "El cliente regularizó el pago (dato de demo)"


def id_demo(cliente_id: str, que: str) -> str:
    """Id fijo para cada dato de demo: correr el script de nuevo da el mismo id y no se duplica."""
    return str(uuid.uuid5(uuid.UUID(cliente_id), f"demo-{que}"))


def _insertar_si_no_existe(coleccion, doc: dict) -> bool:
    try:
        coleccion.insert_one(doc)
        return True
    except DuplicateKeyError:
        return False


def cargar(cliente_id: str) -> dict:
    """Carga los datos de demo. Devuelve cuántas cosas nuevas agregó de cada tipo."""
    cliente_id = str(uuid.UUID(cliente_id))  # valida que sea un UUID (como el sub del token)
    momento = ahora()
    agregado = {"perfil": 0, "direcciones": 0, "preferencias": 0, "bloqueos": 0}

    # Perfil: igual que POST /api/v1/clientes
    perfil = {"_id": cliente_id, **PERFIL.model_dump(exclude_none=True), "creadoEn": momento, "actualizadoEn": momento}
    agregado["perfil"] = int(_insertar_si_no_existe(database.coleccion_clientes(), perfil))

    # Preferencias: igual que PUT .../preferencias, pero solo si el cliente no tiene
    resultado = database.coleccion_clientes().update_one(
        {"_id": cliente_id, "preferencias": {"$exists": False}},
        {"$set": {"preferencias": PREFERENCIAS.model_dump(mode="json", exclude_none=True)}},
    )
    agregado["preferencias"] = resultado.modified_count

    # Direcciones: igual que POST .../direcciones. Fechas escalonadas para que el orden sea siempre el mismo
    for minutos, (clave, direccion) in enumerate(reversed(DIRECCIONES)):
        doc = {
            "_id": id_demo(cliente_id, f"direccion-{clave}"),
            "clienteId": cliente_id,
            **direccion.model_dump(mode="json", exclude_unset=True),
            "creadoEn": momento - timedelta(minutes=minutos),
        }
        agregado["direcciones"] += int(_insertar_si_no_existe(database.coleccion_direcciones(), doc))

    # Un bloqueo de hace 10 días, levantado al día siguiente (igual que POST y PATCH .../bloqueos)
    desde = momento - timedelta(days=10)
    bloqueo = {
        "_id": id_demo(cliente_id, "bloqueo-levantado"),
        "clienteId": cliente_id,
        "motivo": BLOQUEO.motivo,
        "desde": desde,
        "creadoEn": desde,
        "creadoPor": OPERADOR_DEMO,
        "levantadoEn": desde + timedelta(days=1),
        "levantadoPor": OPERADOR_DEMO,
        "motivoLevantamiento": MOTIVO_LEVANTAMIENTO,
    }
    agregado["bloqueos"] = int(_insertar_si_no_existe(database.coleccion_bloqueos(), bloqueo))
    return agregado


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 1:
        print("Uso: python scripts/cargar_demo.py <clienteId>")
        print("El clienteId es el ID de cliente-demo en Keycloak (Users → cliente-demo → ID).")
        return 2
    try:
        agregado = cargar(argumentos[0])
    except ValueError:
        print(f"'{argumentos[0]}' no es un UUID válido.")
        return 2
    print(f"Datos de demo para {argumentos[0]}:")
    for que, cuantos in agregado.items():
        print(f"  {que}: {cuantos} nuevo(s)" if cuantos else f"  {que}: ya estaba, no se tocó")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
