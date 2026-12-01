# CI, calidad de código y pruebas automáticas — M2 Clientes

**TPI Intercátedra DevOps / Desarrollo de Software · UTN FRRe 2026** · Requisito técnico 3 · Hito 2
**Módulo:** M2 Clientes (API FastAPI + MongoDB) y frontend (React + Vite) · **Grupo:** 1
**Rama:** `devops/ci-calidad` → PR a `desarrollo-m2` (rama de integración del equipo)

---

## 1. Alcance y criterios

- **Cambios solo aditivos.** No se tocó la lógica de negocio, los endpoints ni el contrato `contratos/m2_clientes/openapi.yml`. Se agregaron pruebas, configuración de pruebas, el workflow de CI y documentación.
- **Las pruebas del equipo de Desarrollo siguen corriendo.** El CI ejecuta `tests/test_*.py` (de Desarrollo) junto con `tests/unit/` (de DevOps), igual que el CI original. Una versión anterior de esta rama corría solo `tests/unit` y las dejaba afuera; eso se corrigió.
- **Las pruebas se validan contra el contrato.** Toda respuesta se valida contra los esquemas del OpenAPI (`tests/contrato.py`).

## 2. Relevamiento

| Componente | Detalle | En pruebas |
|---|---|---|
| API | Python 3.13, FastAPI 0.143, Pydantic 2.13, uvicorn | `TestClient` en proceso / imagen Docker en E2E |
| Persistencia | MongoDB 7.0 (PyMongo) | `mongomock` en proceso / `mongo:7.0` real en E2E |
| Identidad (M1) | JWT RS256 validado contra el JWKS de Keycloak | Clave de prueba parcheada / **JWKS real servido por un M1 simulado** en E2E |
| M6 Viajes | HTTP (`integraciones/m6.py`) | Simulado con `monkeypatch`; fuera del flujo E2E |
| Front | React 19 + Vite 8, Node 22 | `npm run build` |
| CI previo | `pytest -q` + `npm run build` | Reemplazado por el pipeline de la sección 4 |

## 3. Estrategia de pruebas

| Nivel | Ubicación | Qué prueba | Dependencias |
|---|---|---|---|
| Unitarias (DevOps) | `tests/unit/` | Modelos Pydantic, vigencia de bloqueos y filtros Mongo, roles/scopes/regla de dueño, formato RFC 9457 | Ninguna |
| API + contrato (Desarrollo) | `tests/test_*.py` | Cada endpoint: códigos, errores, permisos y esquemas del contrato | mongomock, tokens de prueba |
| E2E en proceso | `tests/e2e/test_flujo_cliente.py` | Flujos completos (perfil, direcciones, bloqueos, preferencias, reglas transversales) | mongomock |
| **E2E de sistema** | `tests/e2e/test_sistema_docker.py` | El flujo crítico contra la **imagen real** por HTTP: registro → 409 por duplicado → consulta → edición → dirección → bloqueo por operador → estado `BLOQUEADO` → levantamiento → `ACTIVO`. También que se rechace un token firmado con otra clave (401), el acceso a un perfil ajeno (403) y que se propague `X-Request-Id` | `docker-compose.test.yml` |

### 3.1 Entorno E2E controlado (`m2-clientes/docker-compose.test.yml`)

| Servicio | Imagen | Rol |
|---|---|---|
| `mongodb` | `mongo:7.0` sobre `tmpfs` | Base descartable: se borra al bajar el entorno |
| `m1-jwks` | `python:3.13-slim` (`http.server`) | M1 simulado: publica solo la clave pública (`jwks.json`) |
| `api` | Build del `Dockerfile` de M2 (misma imagen que se publica en GHCR) | Expuesta en `localhost:18000` |

`tests/e2e/preparar_claves.py` genera en cada corrida un par RSA descartable en `tests/e2e/.claves/`. Esa carpeta está ignorada por git y no entra en la imagen, porque `.dockerignore` excluye `tests/`. No hay credenciales versionadas.

Si `E2E_BASE_URL` no está definida, el E2E de sistema se saltea. Así `python -m pytest` sigue funcionando sin Docker, como lo usa el equipo de Desarrollo.

### 3.2 Comandos locales (PowerShell, desde `m2-clientes/`)

```powershell
pip install -r requirements.txt -r requirements-dev.txt

# Unitarios + contrato, con cobertura y el mismo gate del CI
python -m pytest --ignore=tests/e2e --cov --cov-report=term-missing --cov-report=xml --cov-fail-under=90

# E2E en proceso (sin Docker)
python -m pytest tests/e2e

# E2E de sistema (Docker Desktop abierto)
python tests/e2e/preparar_claves.py
docker compose -f docker-compose.test.yml up -d --build --wait
$env:E2E_BASE_URL = "http://localhost:18000"; python -m pytest tests/e2e -v
docker compose -f docker-compose.test.yml down -v
Remove-Item Env:E2E_BASE_URL
```

## 4. Pipeline (`.github/workflows/ci.yml`)

Se dispara con `push` y `pull_request` hacia `main` y `desarrollo-m2`, y también manualmente (`workflow_dispatch`).

```mermaid
flowchart LR
    T[push / PR] --> B[build] --> U[unit-tests<br/>gate cobertura ≥ 90 %] --> E[e2e-tests<br/>docker compose]
    U --> C[codacy-coverage]
    T --> F[front]
    T --> S[sast-semgrep]
```

| Job | Qué hace | Evidencia que deja |
|---|---|---|
| `build` | `pip install`, `pip check`, `compileall`, importa la app | Log |
| `unit-tests` | `pytest` en proceso con `--cov-fail-under=90` | Artifact `reportes-unit` (JUnit `unit.xml`, `coverage.xml`, HTML), tabla de tests y de cobertura en el resumen |
| `e2e-tests` | Claves → `compose up --wait` → `pytest tests/e2e` → logs → `compose down -v` (siempre) | Artifact `reportes-e2e` (JUnit `e2e.xml`, `compose-logs.txt`, `compose-ps.txt`), tabla en el resumen |
| `codacy-coverage` | Ajusta las rutas a la raíz del repo y sube `coverage.xml` con `codacy-coverage-reporter` (secreto `CODACY_PROJECT_TOKEN`, commit real del PR) | Cobertura visible en Codacy y en el PR |
| `front` | `npm ci` + `npm run build` | Log |
| `sast-semgrep` | `p/python` + `p/secrets`, falla con severidad ERROR | Artifact `semgrep-sarif` |

Si falta el secreto de Codacy (por ejemplo, en un PR desde un fork), el job emite un aviso y no rompe el pipeline. `publicar.yml` sigue publicando la imagen solo cuando el workflow `CI` termina en verde.

## 5. Codacy y Quality Gates propuestos

`.codacy.yml` (en la raíz) excluye del análisis los tests, los entornos virtuales, los artefactos generados, `node_modules`/`dist`, el realm de Keycloak (que es de terceros), los contratos de la cátedra y la documentación. Así los hallazgos se concentran en el código propio del módulo. Las herramientas se activan en la UI de Codacy: Bandit, Semgrep, Prospector/Pylint (Python), ESLint (front) y Trivy (dependencias y secretos).

**Propuesta para acordar con Desarrollo** (configuración en Codacy → *Settings → Gates*):

| Gate | Umbral propuesto | Dónde se controla | Justificación |
|---|---|---|---|
| Issues de seguridad nuevos | **0** con severidad *Critical* o *High*, que bloquean el PR | Codacy (PR gate) + Semgrep `--error` | Una vulnerabilidad nueva no se integra; los falsos positivos se marcan con justificación en el PR |
| Issues nuevos en total | ≤ **5** de severidad *Medium* o inferior por PR | Codacy (PR gate) | Evita acumular deuda sin bloquear por estilo |
| Cobertura total | ≥ **90 %**, que hace fallar el CI | `pytest --cov-fail-under=90` | Hoy medimos 97,3 %; el margen absorbe código nuevo sin tests de inmediato |
| Cobertura del diff | ≥ **80 %** de las líneas nuevas o modificadas | Codacy (*diff coverage*) | Obliga a testear lo nuevo sin exigir 100 % |
| Variación de cobertura | No baja más de **1 %** por PR | Codacy (*coverage variation*) | Detecta PR que borran tests |
| Complejidad / duplicación | Sin funciones nuevas con complejidad ciclomática > 10; duplicación ≤ 5 % | Codacy (repo gate, informativo al principio) | Mantenibilidad; se endurece después del Hito 3 |
| E2E | 100 % verde | Job `e2e-tests` | El flujo crítico (registro → bloqueo → estado de cuenta) es lo que consultan M5 y M9 |

Recomendación: configurar `main` y `desarrollo-m2` con *branch protection* para que exijan los checks `Tests unitarios y de contrato`, `Tests E2E (Docker Compose)`, `SAST (Semgrep)`, `Build del front` y el estado de Codacy.

## 6. Resultados medidos (local, 28/11/2026, Python 3.12)

| Suite | Resultado |
|---|---|
| Unitarios + API/contrato (`--ignore=tests/e2e`) | **508 passed**; cobertura **97,28 %** (773 sentencias, 21 sin cubrir) |
| E2E en proceso + sistema (contra `mongod` real, JWKS real y uvicorn) | **16 passed** |
| `python -m pytest` sin Docker | 519 passed, 5 skipped (los de sistema) |

Sin cubrir: `database.py` (61 %, que son las ramas de conexión real a Mongo) y unas pocas líneas de `security.py`, `main.py` e `integraciones/m6.py`. El E2E de sistema ejerce `database.py` contra un Mongo real, pero esa cobertura no se suma, porque corre dentro del contenedor.

## 7. Archivos

| Estado | Archivo |
|---|---|
| Nuevo | `.codacy.yml` |
| Nuevo | `.github/scripts/resumen_junit.py` |
| Nuevo | `m2-clientes/docker-compose.test.yml` |
| Nuevo | `m2-clientes/pyproject.toml` |
| Nuevo | `m2-clientes/tests/unit/` (4 archivos) |
| Nuevo | `m2-clientes/tests/e2e/test_flujo_cliente.py`, `test_sistema_docker.py`, `preparar_claves.py` |
| Nuevo | `docs/bitacora-devops.md`, `docs/semgrep-hallazgos-iniciales.md`, este documento |
| Modificado | `.github/workflows/ci.yml`, `.gitignore`, `m2-clientes/requirements-dev.txt` (+`pytest-cov`), `AGENTS.md` (fila de CI) |
