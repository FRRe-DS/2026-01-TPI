# Hallazgos Iniciales de Semgrep (SAST)

Este documento registra los hallazgos preexistentes identificados durante la configuración inicial del escaneo SAST en el pipeline de CI/CD.

## Configuración del Escáner

- **Herramienta:** Semgrep CLI (`semgrep scan`)
- **Packs / Reglas utilizadas:**
  - `p/python`: Reglas de seguridad para código Python (incluyendo vulnerabilidades OWASP Top 10, inyecciones, deserialización insegura y manejo de excepciones).
  - `p/secrets`: Detección de credenciales, tokens y secretos expuestos en código fuente.
- **Severidad bloqueante:** `--error` (falla el pipeline solo ante hallazgos de severidad ERROR; los de severidad WARNING o INFO se reportan en el artefacto SARIF sin bloquear la integración).

## Estado Inicial del Código Base (`m2-clientes/`)

Durante la inspección estática del módulo `m2-clientes`:
1. **Credenciales y Secretos:**
   - No se encontraron claves privadas o tokens de producción hardcodeados. Las claves RSA utilizadas en tests son generadas dinámicamente en tiempo de ejecución (`rsa.generate_private_key`) en `tests/conftest.py` y `tests/unit/test_seguridad.py`.
2. **CORS:**
   - La configuración en `main.py` lee los orígenes permitidos desde `config.CORS_ORIGINS` (por defecto `http://localhost:5173`), evitando comodines permisivos (`"*"`) en producción.
3. **Manejo de Excepciones:**
   - El manejador global `manejar_inesperado` en `errores.py` enmascara excepciones internas devolviendo RFC 9457 Problem Details genérico sin filtrar stacktraces ni detalles sensibles al cliente HTTP.

## Artefactos en CI

En cada ejecución del workflow de GitHub Actions (`.github/workflows/ci.yml`), el job `sast-semgrep` genera un reporte SARIF (`semgrep.sarif`) que se almacena automáticamente como artefacto para su auditoría y análisis continuo por parte del equipo de desarrollo.
