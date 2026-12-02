# Guion de la demo de M2 Clientes

La demo muestra, en unos 8 minutos, todo lo que hace M2: un cliente que ve su perfil y sus viajes y califica uno, un operador que lo bloquea, y el cliente que ve el aviso. Todo corre en una sola PC, levantado con un comando.

Completen la columna **Quién** antes del ensayo. Lo ideal es que cada parte la muestre quien hizo esa tarea.

## Antes de presentar (15 minutos antes)

En la PC que se va a usar, con Docker Desktop abierto:

1. **Apagar lo que use los mismos puertos:** otros proyectos en el 8080, y los composes de `keycloak/` y `m2-clientes/` si estaban levantados (`docker compose down` en cada carpeta).
2. **Levantar todo**, desde la raíz del repo:
   ```powershell
   cd C:\Proyectos\2026-01-TPI
   git switch main
   git pull
   docker compose up -d --build
   docker compose ps        # esperar a que todo esté "healthy"
   ```
3. **Cargar los datos de demo** de `cliente-demo` (perfil, 4 direcciones, preferencias y un bloqueo viejo ya levantado):
   ```powershell
   docker compose exec api python scripts/cargar_demo.py b55573fa-60ed-4a01-a218-8adcfa18384e
   ```
   Se puede correr las veces que haga falta: no duplica nada.
4. **Crear dos viajes en M6** para `cliente-demo`:
   ```powershell
   $cliente = "b55573fa-60ed-4a01-a218-8adcfa18384e"
   1..2 | ForEach-Object { Invoke-RestMethod -Method Post -Uri "http://localhost:3006/api/trips" -ContentType "application/json" -Body (@{ clientId = $cliente } | ConvertTo-Json) }
   ```
   En el panel de M6 (http://localhost:3006/), llevar **uno solo** hasta `COMPLETED` (Llegó → Validar QR e Iniciar → Finalizar Viaje). El otro queda en curso, así en la demo se ve la diferencia.
5. **Abrir las pestañas** en el navegador:
   - http://localhost:5173 (front), sin sesión iniciada;
   - http://localhost:8000/docs (Swagger), por si preguntan por la API;
   - http://localhost:3006/ (panel de M6).
6. **Cerrar sesiones viejas** de Keycloak: usar una ventana de incógnito para el cliente y otra para el operador evita mezclar los usuarios.

Usuarios (contraseña `ds2026` en los dos): `cliente-demo` y `operador-demo`.

## La demo

| # | Qué se muestra | Cómo | Qué decir | Quién |
|---|---|---|---|---|
| 1 | Todo se levanta con un comando | Terminal con `docker compose ps`: Keycloak, MongoDB, Redis, RabbitMQ, M6, API, publicador y front corriendo | Es el compose único de T07. Usa la misma imagen de M6 que el despliegue en Azure | |
| 2 | Login como cliente | En el front, **Ya tengo cuenta, ingresar** con `cliente-demo` | El login es de Keycloak (M1); M2 solo valida el token y el rol | |
| 3 | Perfil, direcciones y preferencias | Mostrar el perfil, las 4 direcciones (Casa, Facultad, Trabajo, la reciente) y las preferencias. Editar algo, por ejemplo el teléfono | Etapas 1 y 2 del contrato | |
| 4 | Historial de viajes | Tarjeta **Mis viajes**: un viaje completado y uno en curso | M2 le pide los viajes a M6 y les agrega si ya se calificaron | |
| 5 | Calificar | **Calificar** en el viaje completado → estrellas y comentario → **Enviar**. El viaje pasa a "Ya calificaste" | M2 le pregunta a M6 si el viaje terminó, toma el conductor de M6 y la base garantiza una sola calificación por viaje. Opcional: mostrar en http://localhost:15672 (m2/m2) el mensaje en la cola `m3.calificaciones` (RabbitMQ con outbox) | |
| 6 | Login como operador | En la otra ventana, `operador-demo` → **Panel del operador** | El mismo front muestra otra pantalla según el rol del token | |
| 7 | Bloquear | Buscar `b55573fa-60ed-4a01-a218-8adcfa18384e` → ver el historial (el bloqueo viejo levantado) → **Bloquear cuenta** con un motivo | Los bloqueos nunca se borran; "vigente" se calcula en cada consulta | |
| 8 | El cliente ve el aviso | Volver a la ventana del cliente y recargar: aparece el aviso de cuenta bloqueada con el motivo | Es lo mismo que consultan M5 y M9 antes de aceptar un viaje o una reserva. Se guarda en Redis 60 s y se borra al bloquear, por eso el cambio se ve al instante | |
| 9 | Levantar el bloqueo | En el panel del operador, **Levantar** con un motivo. El cliente recarga y el aviso desaparece | | |
| 10 | (Si sobra tiempo) Idempotencia | En Swagger, repetir un `POST` de dirección con la misma `Idempotency-Key`: devuelve la misma dirección y no crea otra | Etapa 5: un reintento no duplica | |

## Si algo falla

| Síntoma | Qué hacer |
|---|---|
| El front no carga o Keycloak no responde | `docker compose ps`: si algo no está `healthy`, `docker compose restart <servicio>` y esperar un minuto |
| "El servicio de viajes no responde" en Mis viajes | M6 no está listo o rechaza el token. Mostrarlo como ejemplo del manejo de errores (503) y seguir con el paso 6 |
| El login vuelve siempre a la pantalla de Keycloak | Cerrar la ventana de incógnito y abrir otra |
| No aparecen viajes | Repetir el paso 4 de "Antes de presentar" |

## Ensayo

Hacer la demo entera al menos una vez **en la PC que se va a usar**, con el guion en la mano y cronometrando. Anotar acá lo que haya que cambiar:

- Fecha del ensayo:
- Duración:
- Cambios:
