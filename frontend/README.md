# Front de M2 · Clientes

Página web para que un cliente inicie sesión con Keycloak y cree, vea y edite su perfil, sus direcciones frecuentes y sus preferencias usando la API de M2, según el contrato común (contratos/m2_clientes/openapi.yml). También le permite consultar su historial de viajes y calificar a los conductores de viajes completados. Si un operador bloqueó su cuenta, la página le avisa por qué y hasta cuándo.

Un usuario con rol `OPERADOR` ve un panel para buscar un cliente por id, ver su estado de cuenta, bloquearlo y levantar bloqueos.

**Tecnologías:** React 19 + Vite (proyecto y servidor de desarrollo) + Mantine (componentes visuales) + keycloak-js (login).

## Requisitos

- **Node.js LTS** (22 o 24): https://nodejs.org. Trae `npm`, el instalador de librerías de JavaScript.
- Keycloak, MongoDB y la API de M2 corriendo (ver el README principal).

## Configuración de Keycloak (una sola vez)

El front necesita su propio cliente **público** en Keycloak: un cliente público no tiene secreto, porque todo lo que está en el navegador lo puede ver cualquiera.

1. Entrar a http://localhost:8080 → Administration Console (`admin` / `ds2026`) → realm **ds-2026-realm**.
2. **Clients → Create client**
   - Client ID: `m2-frontend` → Next
   - Client authentication: **Off** · Standard flow: **On** → Next
   - Valid redirect URIs: `http://localhost:5173/*`
   - Valid post logout redirect URIs: `http://localhost:5173/*`
   - Web origins: `http://localhost:5173` → Save
3. Usuario para probar: **Users → cliente-demo → Credentials → Reset password**, poner una contraseña y desmarcar *Temporary*.

## Correrlo

```powershell
cd C:\Proyectos\2026-01-TPI\frontend
npm install      # solo la primera vez, o cuando cambie package.json
npm run dev
```

Abrir http://localhost:5173: si no hay sesión, muestra la pantalla de bienvenida con dos botones, **Crear cuenta** e **Ingresar**, que llevan a la pantalla de Keycloak. Al terminar, vuelve a la app ya con sesión.

**Crear cuenta** necesita el registro activado en Keycloak: *Realm settings → Login → User registration*, y el rol `CLIENTE` en *Realm settings → User registration → Default roles* (si no, el usuario nuevo recibe 403 de la API).

## Estructura

```
frontend/
├── index.html                 # página base
├── vite.config.js             # configuración de Vite (puerto 5173)
├── .env.example               # URLs y scopes configurables (RNF-06)
├── Dockerfile                 # imagen: compila con Node y sirve dist/ con nginx
├── nginx.conf                 # nginx: index.html para cualquier ruta y caché larga de assets/
└── src/
    ├── main.jsx               # se fija si hay sesión: muestra la bienvenida o la app
    ├── keycloak.js            # conexión con Keycloak
    ├── api.js                 # llamadas a la API de M2 con el token (rutas del contrato)
    ├── App.jsx                # pantalla principal: carga el perfil por el sub del token, lo crea o lo edita (PATCH)
    └── components/
        ├── Bienvenida.jsx     # pantalla de inicio sin sesión: Crear cuenta / Ingresar
        ├── ClienteForm.jsx    # formulario de datos personales
        ├── DireccionesCard.jsx  # tarjeta de direcciones frecuentes
        ├── EstadoCuentaAviso.jsx # aviso de cuenta bloqueada, con los motivos
        ├── HistorialCard.jsx  # historial de viajes y modal para calificar al conductor
        └── PreferenciasCard.jsx # tarjeta de preferencias de viaje
        
```
