# tests/unit/test_errores.py
# Pruebas unitarias de errores.py:
# - _texto_validacion: formato del detalle de un 400
# - TITULOS: que el diccionario cubre todos los códigos del contrato
# No usa HTTP ni base de datos.
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from errores import TITULOS, ErrorDominio, _texto_validacion


class TestTitulos:
    @pytest.mark.parametrize("codigo", [400, 401, 403, 404, 405, 413, 415, 500, 503])
    def test_codigo_tiene_titulo(self, codigo):
        assert codigo in TITULOS
        assert isinstance(TITULOS[codigo], str)
        assert TITULOS[codigo]  # no vacío

    def test_titulo_400(self):
        assert TITULOS[400] == "Solicitud inválida"

    def test_titulo_404(self):
        assert TITULOS[404] == "No encontrado"

    def test_titulo_500(self):
        assert TITULOS[500] == "Error interno"


class TestErrorDominio:
    def test_atributos_basicos(self):
        e = ErrorDominio(409, "/errores/cliente-existente", "Ya existe", "Detalle")
        assert e.status == 409
        assert e.tipo == "/errores/cliente-existente"
        assert e.titulo == "Ya existe"
        assert e.detalle == "Detalle"

    def test_sin_detalle(self):
        e = ErrorDominio(422, "/errores/fin-pasado", "Fin pasado")
        assert e.detalle is None
        assert e.headers is None

    def test_con_headers(self):
        e = ErrorDominio(503, "about:blank", "No disponible", headers={"Retry-After": "5"})
        assert e.headers == {"Retry-After": "5"}


class TestTextoValidacion:
    def _make_exc(self, errors: list) -> MagicMock:
        exc = MagicMock()
        exc.errors.return_value = errors
        return exc

    def test_campo_en_body(self):
        exc = self._make_exc([{"loc": ("body", "nombre"), "msg": "field required"}])
        texto = _texto_validacion(exc)
        assert "nombre" in texto
        assert "field required" in texto

    def test_multiples_errores_separados_por_punto_coma(self):
        exc = self._make_exc([
            {"loc": ("body", "nombre"), "msg": "too short"},
            {"loc": ("body", "telefono"), "msg": "invalid format"},
        ])
        texto = _texto_validacion(exc)
        assert "; " in texto
        assert "nombre" in texto
        assert "telefono" in texto

    def test_sin_loc_usa_cuerpo(self):
        exc = self._make_exc([{"loc": ("body",), "msg": "invalid"}])
        texto = _texto_validacion(exc)
        assert "cuerpo" in texto

    def test_campo_anidado(self):
        exc = self._make_exc([{"loc": ("body", "coordenadas", "latitud"), "msg": "out of range"}])
        texto = _texto_validacion(exc)
        assert "coordenadas.latitud" in texto
