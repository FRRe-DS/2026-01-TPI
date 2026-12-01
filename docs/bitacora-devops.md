# Bitácora DevOps - TPI DS 2026 (UTN FRRe)

Formato de registro:
`Fecha · responsables · módulo · objetivo · tarea ejecutada · decisiones/acuerdos · repositorio/PR · evidencia (URL o reporte) · resultado · bloqueo · siguiente acción`

---

### Entrada 1 · Relevamiento y diagnóstico inicial
- **Fecha:** 26/11/2026
- **Responsables:** Equipo DevOps / Joaquin
- **Módulo:** `m2-clientes` y `frontend`
- **Objetivo:** Identificar stack tecnológico, estado de tests y flujo de ejecución para diseñar la estrategia de CI/CD sin dependencias externas bloqueantes.
- **Tarea ejecutada:** Inspección de estructura de directorios, `requirements.txt`, `Dockerfile`, `package.json`, rutas de FastAPI y endpoints de salud (`/health`).
- **Decisiones/acuerdos:**
  - Descartar Codacy como quality gate debido a la falta de permisos de admin a nivel organización para autorizar la GitHub App de terceros.
  - Utilizar Semgrep para SAST nativo y `pytest-cov` con umbral mínimo (`--cov-fail-under`) para el quality gate de cobertura.
- **Repositorio/PR:** Rama `devops/ci-calidad`
- **Evidencia:** Relevamiento técnico: Python 3.12/3.13 con FastAPI, mongomock y TestClient; frontend con Vite + React; endpoint `/health` operativo.
- **Resultado:** Stack y arquitectura relevados exitosamente.
- **Bloqueo:** Permisos de organización impiden instalar la GitHub App de Codacy (mitigado con Semgrep y pytest-cov nativos).
- **Siguiente acción:** Configurar dependencias de desarrollo y pyproject.toml.

---

### Entrada 2 · Configuración de entorno y testing (Unitarios y E2E)
- **Fecha:** 26/11/2026
- **Responsables:** Equipo DevOps / Joaquin
- **Módulo:** `m2-clientes`
- **Objetivo:** Estructurar pruebas unitarias puras y pruebas funcionales de ciclo de vida (E2E), configurando reporte y umbral de cobertura.
- **Tarea ejecutada:**
  - Creación de `m2-clientes/pyproject.toml` con configuración para pytest y coverage.
  - Adición de `pytest-cov` y `pytest-playwright` en `requirements-dev.txt`.
  - Creación de suite unitaria en `tests/unit/` (modelos Pydantic, vigencia de bloqueos, seguridad/tokens, formateo de errores RFC 9457).
  - Creación de suite E2E en `tests/e2e/` (ciclo completo de cliente POST→GET→PATCH, gestión de direcciones, bloqueos administrativos y reglas transversales con TestClient y base aislada).
- **Decisiones/acuerdos:**
  - Los tests unitarios no interactúan con HTTP ni base de datos, testeando lógica pura.
  - Los tests E2E ejercitan la pila completa de la API FastAPI simulando peticiones HTTP reales de punta a punta.
- **Repositorio/PR:** Rama `devops/ci-calidad`
- **Evidencia:**
  - Tests unitarios: 125 pruebas pasadas.
  - Cobertura medida en unitarios: **65.85%** de líneas cubiertas.
  - Tests E2E: 11 pruebas funcionales completas pasadas en 3.33s.
- **Resultado:** Suite de tests validada localmente con 100% de éxito.
- **Bloqueo:** Ninguno.
- **Siguiente acción:** Implementar workflow de GitHub Actions y verificar cumplimiento de checks.

---

### Entrada 3 · Workflow de Integración Continua (CI)
- **Fecha:** 26/11/2026
- **Responsables:** Equipo DevOps / Joaquin
- **Módulo:** `.github/workflows/ci.yml`
- **Objetivo:** Automatizar la validación de calidad en PRs y pushes a ramas principales.
- **Tarea ejecutada:**
  - Configuración de 4 jobs en GitHub Actions: `unit-tests`, `e2e-tests` (dependiente de unitarios), `front` (build Vite), y `sast-semgrep` (escaneo estático con reglas `p/python` y `p/secrets`).
  - Fijación de umbral de cobertura en `unit-tests` con `--cov-fail-under=60` (redondeado a partir del 65.85% medido).
  - Publicación del resumen de cobertura en `$GITHUB_STEP_SUMMARY` y almacenamiento de artefactos `coverage.xml` y `semgrep.sarif`.
- **Decisiones/acuerdos:**
  - Concurrencia con `cancel-in-progress: true` para optimizar minutos de Actions.
  - Permisos estrictos de sólo lectura (`permissions: contents: read`).
  - Sin uso de secrets de terceros ni dependencias externas.
- **Repositorio/PR:** Rama `devops/ci-calidad`
- **Evidencia:** `.github/workflows/ci.yml` configurado y validado sintácticamente.
- **Resultado:** Pipeline listo para ejecutar en GitHub Actions.
- **Bloqueo:** Ninguno.
- **Siguiente acción:** Preparar Pull Request hacia `main`.

---

### Entrada 4 · E2E en entorno controlado, Codacy y corrección del alcance del CI
- **Fecha:** 28/11/2026
- **Responsables:** Equipo DevOps / Joaquin
- **Módulo:** `m2-clientes`, `.github/workflows/ci.yml`
- **Objetivo:** Completar el requisito 3 del TP: E2E sobre un entorno controlado y reproducible, integración con Codacy (SAST + cobertura) y Quality Gates propuestos.
- **Tarea ejecutada:**
  - `m2-clientes/docker-compose.test.yml`: la API (misma imagen que se publica) con `mongo:7.0` sobre tmpfs y un M1 simulado que solo sirve el JWKS. Las claves RSA son descartables y se generan por corrida (`tests/e2e/preparar_claves.py`), ignoradas por git y fuera de la imagen.
  - `tests/e2e/test_sistema_docker.py`: flujo crítico por HTTP (registro → 409 duplicado → consulta → edición → dirección → bloqueo → `BLOQUEADO` → levantamiento → `ACTIVO`) y además firma ajena (401), perfil ajeno (403) y propagación de `X-Request-Id`. Se saltea sin `E2E_BASE_URL`.
  - CI reestructurado: `build → unit-tests → e2e-tests`, `codacy-coverage` después de los unitarios, y `front` y `sast-semgrep` en paralelo. Reportes JUnit, cobertura y logs de contenedores como artifacts, con una tabla de resultados en el resumen de cada corrida.
  - `.codacy.yml` con exclusiones (tests, artefactos, terceros, contratos, docs) y subida de cobertura con `codacy-coverage-reporter` (secreto `CODACY_PROJECT_TOKEN`).
- **Decisiones/acuerdos:**
  - **Se retoma Codacy** (en la Entrada 1 se había descartado). Semgrep se mantiene como gate propio dentro del pipeline, así que el SAST no depende de que Codacy esté habilitado. Si falta el secreto, el job de Codacy avisa y no rompe el CI.
  - **Corrección:** la versión anterior del CI corría solo `tests/unit` y dejaba afuera las pruebas de API y contrato del equipo de Desarrollo (`tests/test_*.py`). Ahora corren todas. Con eso la cobertura pasa de 65,85 % a 97,28 % y el umbral sube de 60 % a 90 %.
  - Se quitó `pytest-playwright` de `requirements-dev.txt`, porque ningún test lo usaba.
  - Quality Gates propuestos (docs/implementacion-ci-calidad.md §5): 0 issues de seguridad Critical o High nuevos, cobertura ≥ 90 %, cobertura del diff ≥ 80 % y E2E en verde. **Pendiente de acordar con Desarrollo.**
- **Repositorio/PR:** Rama `devops/ci-calidad` → PR a `desarrollo-m2` _(completar link del PR)_
- **Evidencia:** Local, 28/11: 508 unitarios y de contrato pasan (97,28 %); 16 E2E pasan contra `mongod` real, JWKS real y uvicorn. _(Completar con el link a la primera corrida de Actions y al dashboard de Codacy.)_
- **Resultado:** Suite y pipeline listos para el PR.
- **Bloqueo:** Habilitar el repo en Codacy requiere autorizar la GitHub App en la organización `FRRe-DS` y cargar `CODACY_PROJECT_TOKEN` en *Settings → Secrets → Actions*. Docker Compose no se pudo correr localmente (Docker Desktop apagado); la primera validación del compose va a ser la corrida en Actions.
- **Siguiente acción:** Abrir el PR, pedir a la cátedra o a un admin de la org que habilite Codacy, acordar los Quality Gates con Desarrollo y activar *branch protection* con los checks requeridos.
