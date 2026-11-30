# tests/unit/test_modelos.py
# Pruebas de las reglas de validación de los modelos Pydantic (models.py).
# No usan la API, el servidor ni la base: sólo instancian los modelos y verifican que
# acepten o rechacen los datos según el contrato.
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from models import (
    BloqueoNuevo,
    CalificacionNueva,
    ClienteCambios,
    ClienteNuevo,
    Coordenadas,
    DireccionCambios,
    DireccionNueva,
    Preferencias,
    TipoDireccion,
    TipoVehiculo,
    CanalComunicacion,
    NecesidadAccesibilidad,
)


# ------------------------------------------------------------------ ClienteNuevo

class TestClienteNuevo:
    def test_datos_minimos_validos(self):
        c = ClienteNuevo(nombre="Ana", apellido="Gómez", telefono="+5493624000000")
        assert c.nombre == "Ana"
        assert c.fechaNacimiento is None

    def test_con_fecha_de_nacimiento(self):
        c = ClienteNuevo(nombre="Ana", apellido="Gómez", telefono="+5493624000000", fechaNacimiento="1990-03-15")
        assert str(c.fechaNacimiento) == "1990-03-15"

    @pytest.mark.parametrize("telefono", [
        "+5493624000000",   # Argentina, 13 dígitos
        "+1234567",         # mínimo 7 dígitos tras el +
        "+19999999999",     # EEUU
    ])
    def test_telefono_e164_valido(self, telefono):
        ClienteNuevo(nombre="A", apellido="B", telefono=telefono)  # no debe lanzar

    @pytest.mark.parametrize("telefono,razon", [
        ("5493624000000",  "sin +"),
        ("+0123456789",   "primer dígito 0"),
        ("+54 362 400",   "con espacios"),
        ("+123456",       "menos de 7 dígitos"),
        ("",              "vacío"),
    ])
    def test_telefono_e164_invalido(self, telefono, razon):
        with pytest.raises(ValidationError, match="telefono"):
            ClienteNuevo(nombre="A", apellido="B", telefono=telefono)

    def test_nombre_vacio_rechazado(self):
        with pytest.raises(ValidationError):
            ClienteNuevo(nombre="", apellido="Gómez", telefono="+5493624000000")

    def test_nombre_mas_de_100_chars_rechazado(self):
        with pytest.raises(ValidationError):
            ClienteNuevo(nombre="A" * 101, apellido="B", telefono="+5493624000000")

    def test_campo_extra_rechazado(self):
        with pytest.raises(ValidationError):
            ClienteNuevo(nombre="A", apellido="B", telefono="+5493624000000", email="a@b.com")

    def test_fecha_nacimiento_null_explicito_rechazado(self):
        """Si se manda fechaNacimiento=null en el body, el contrato lo rechaza."""
        with pytest.raises(ValidationError):
            ClienteNuevo(nombre="A", apellido="B", telefono="+5493624000000", fechaNacimiento=None)


# ------------------------------------------------------------------ ClienteCambios

class TestClienteCambios:
    def test_patch_solo_nombre(self):
        c = ClienteCambios(nombre="Beatriz")
        assert c.model_dump(exclude_unset=True) == {"nombre": "Beatriz"}

    def test_patch_vacio_rechazado(self):
        with pytest.raises(ValidationError):
            ClienteCambios()

    def test_patch_null_explicito_rechazado(self):
        with pytest.raises(ValidationError):
            ClienteCambios(nombre=None)

    def test_campo_extra_rechazado(self):
        with pytest.raises(ValidationError):
            ClienteCambios(email="a@b.com")


# ------------------------------------------------------------------ Coordenadas

class TestCoordenadas:
    @pytest.mark.parametrize("lat,lon", [
        (-27.45, -58.98),  # Chaco
        (90.0, 180.0),     # límites exactos
        (-90.0, -180.0),   # límites exactos
        (0.0, 0.0),
    ])
    def test_coordenadas_validas(self, lat, lon):
        c = Coordenadas(latitud=lat, longitud=lon)
        assert c.latitud == lat

    @pytest.mark.parametrize("lat,lon", [
        (91.0, 0.0),
        (-91.0, 0.0),
        (0.0, 181.0),
        (0.0, -181.0),
    ])
    def test_coordenadas_fuera_de_rango(self, lat, lon):
        with pytest.raises(ValidationError):
            Coordenadas(latitud=lat, longitud=lon)


# ------------------------------------------------------------------ DireccionNueva

class TestDireccionNueva:
    def test_minimo_valido(self):
        d = DireccionNueva(tipo=TipoDireccion.FAVORITA, texto="Av. Mitre 100")
        assert d.tipo == TipoDireccion.FAVORITA
        assert d.alias is None
        assert d.coordenadas is None

    def test_completo_valido(self):
        d = DireccionNueva(
            tipo="RECIENTE",
            alias="Trabajo",
            texto="Ruta 11 km 4",
            coordenadas={"latitud": -27.0, "longitud": -58.0},
        )
        assert d.alias == "Trabajo"
        assert d.coordenadas.latitud == -27.0

    def test_texto_vacio_rechazado(self):
        with pytest.raises(ValidationError):
            DireccionNueva(tipo="FAVORITA", texto="")

    def test_campo_extra_rechazado(self):
        with pytest.raises(ValidationError):
            DireccionNueva(tipo="FAVORITA", texto="Casa", idM4="123")

    def test_alias_null_explicito_rechazado(self):
        with pytest.raises(ValidationError):
            DireccionNueva(tipo="FAVORITA", texto="Casa", alias=None)


# ------------------------------------------------------------------ DireccionCambios

class TestDireccionCambios:
    def test_patch_solo_alias(self):
        d = DireccionCambios(alias="Nuevo alias")
        assert d.model_dump(exclude_unset=True) == {"alias": "Nuevo alias"}

    def test_patch_vacio_rechazado(self):
        with pytest.raises(ValidationError):
            DireccionCambios()

    def test_patch_null_rechazado(self):
        with pytest.raises(ValidationError):
            DireccionCambios(alias=None)


# ------------------------------------------------------------------ Preferencias

class TestPreferencias:
    def test_por_defecto_listas_vacias(self):
        p = Preferencias.por_defecto()
        assert p.tiposVehiculo == []
        assert p.canales == []
        assert p.accesibilidad == []

    def test_valores_completos_validos(self):
        p = Preferencias(
            tiposVehiculo=[TipoVehiculo.AUTO],
            canales=[CanalComunicacion.EMAIL, CanalComunicacion.PUSH],
            accesibilidad=[NecesidadAccesibilidad.SILLA_DE_RUEDAS],
        )
        assert TipoVehiculo.AUTO in p.tiposVehiculo

    def test_tipos_vehiculo_repetidos_rechazado(self):
        with pytest.raises(ValidationError, match="tiposVehiculo"):
            Preferencias(tiposVehiculo=["AUTO", "AUTO"], canales=[], accesibilidad=[])

    def test_canales_repetidos_rechazado(self):
        with pytest.raises(ValidationError, match="canales"):
            Preferencias(tiposVehiculo=[], canales=["EMAIL", "EMAIL"], accesibilidad=[])

    def test_accesibilidad_repetida_rechazada(self):
        with pytest.raises(ValidationError, match="accesibilidad"):
            Preferencias(
                tiposVehiculo=[],
                canales=[],
                accesibilidad=["SILLA_DE_RUEDAS", "SILLA_DE_RUEDAS"],
            )

    def test_null_en_campo_obligatorio_rechazado(self):
        with pytest.raises(ValidationError):
            Preferencias(tiposVehiculo=None, canales=[], accesibilidad=[])


# ------------------------------------------------------------------ BloqueoNuevo

class TestBloqueoNuevo:
    def test_sin_hasta(self):
        b = BloqueoNuevo(motivo="Deuda pendiente")
        assert b.hasta is None

    def test_con_hasta_utc(self):
        b = BloqueoNuevo(motivo="Fraude", hasta="2030-01-01T10:00:00Z")
        assert b.hasta is not None

    def test_hasta_sin_zona_horaria_rechazado(self):
        with pytest.raises(ValidationError):
            BloqueoNuevo(motivo="Fraude", hasta="2030-01-01T10:00:00")

    def test_hasta_null_explicito_rechazado(self):
        with pytest.raises(ValidationError):
            BloqueoNuevo(motivo="Fraude", hasta=None)

    def test_motivo_vacio_rechazado(self):
        with pytest.raises(ValidationError):
            BloqueoNuevo(motivo="")

    def test_motivo_demasiado_largo_rechazado(self):
        with pytest.raises(ValidationError):
            BloqueoNuevo(motivo="X" * 501)


# ------------------------------------------------------------------ CalificacionNueva

class TestCalificacionNueva:
    def test_puntaje_valido(self):
        import uuid
        c = CalificacionNueva(viajeId=uuid.uuid4(), puntaje=5)
        assert c.puntaje == 5

    @pytest.mark.parametrize("puntaje", [0, 6, -1])
    def test_puntaje_fuera_de_rango(self, puntaje):
        import uuid
        with pytest.raises(ValidationError):
            CalificacionNueva(viajeId=uuid.uuid4(), puntaje=puntaje)

    def test_puntaje_no_entero_rechazado(self):
        """strict=True en Puntaje: 5.0 no puede pasarse como entero."""
        import uuid
        with pytest.raises(ValidationError):
            CalificacionNueva(viajeId=uuid.uuid4(), puntaje=4.5)

    def test_comentario_null_explicito_rechazado(self):
        import uuid
        with pytest.raises(ValidationError):
            CalificacionNueva(viajeId=uuid.uuid4(), puntaje=3, comentario=None)

    def test_comentario_demasiado_largo_rechazado(self):
        import uuid
        with pytest.raises(ValidationError):
            CalificacionNueva(viajeId=uuid.uuid4(), puntaje=3, comentario="X" * 501)
