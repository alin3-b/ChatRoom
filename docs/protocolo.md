# Protocolo de aplicación

## Transporte y formato

Los mensajes son objetos JSON UTF-8 separados por `\n` (JSON Lines). Cada solicitud del cliente tiene la forma:

```json
{"type":"COMMAND","command":"REGISTER","data":{"username":"aline","password":"contraseñaSegura"}}
```

El servidor responde con tipos como `SUCCESS`, `ERROR` y `ROOM_LIST`; los eventos de sala usan `MESSAGE`, `USER_JOINED` y `USER_LEFT`. Cada `ERROR` incluye `code`, categoría `error`, descripción `message`, causa `reason`, lista `details` y una recomendación `solution`.

Ejemplo de contraseña inválida:

```json
{
  "type": "ERROR",
  "code": 110,
  "error": "INVALID_PASSWORD",
  "message": "La contraseña no cumple los requisitos.",
  "reason": "La contraseña tiene 5 caracteres; el mínimo es 8.",
  "details": [
    "Debe contener entre 8 y 64 caracteres.",
    "Longitud recibida: 5 caracteres."
  ],
  "solution": "Corrige la contraseña e inténtalo nuevamente."
}
```

Ejemplo de mensaje demasiado largo:

```json
{
  "type": "ERROR",
  "code": 108,
  "error": "MESSAGE_TOO_LONG",
  "message": "El mensaje supera el límite permitido.",
  "reason": "El mensaje contiene 650 caracteres.",
  "details": [
    "Límite permitido: 500 caracteres.",
    "Longitud de tu mensaje: 650 caracteres."
  ],
  "solution": "Acorta el mensaje e inténtalo nuevamente."
}
```

TCP es un flujo de bytes: el receptor conserva un búfer entre llamadas a `recv()` y procesa cada trama únicamente al encontrar el salto de línea. El tamaño máximo de trama es 64 KiB.

## Comandos del cliente

| Comando | Datos | Estado permitido |
|---|---|---|
| `REGISTER` | `username`, `password` | `CONNECTED` |
| `LOGIN` | `username`, `password` | `CONNECTED` |
| `LOGOUT` | - | `AUTHENTICATED` o `IN_ROOM` |
| `LIST_ROOMS` | - | `AUTHENTICATED` o `IN_ROOM` |
| `CREATE_ROOM` | `name` | `AUTHENTICATED` o `IN_ROOM` |
| `JOIN_ROOM` | `name` | `AUTHENTICATED` |
| `LEAVE_ROOM` | - | `IN_ROOM` |
| `MESSAGE` | `text` | `IN_ROOM` |
| `QUIT` | - | cualquier estado |

## Tipos de respuesta

- `SUCCESS`: operación correcta.
- `ERROR`: error estructurado según el formato de arriba.
- `MESSAGE`: mensaje de sala, incluye sala, remitente y texto.
- `USER_JOINED` / `USER_LEFT`: actividad de miembros de la sala.
- `ROOM_LIST`: salas disponibles y número de integrantes.

`SERVER_NOTICE` no se emite en esta versión; los avisos de actividad de sala usan `USER_JOINED` y `USER_LEFT`.

## Códigos de error

| Código | Categoría | Cuándo ocurre | Qué hacer |
|---|---|---|---|
| 100 | `UNKNOWN_COMMAND` | El servidor recibe un comando no reconocido. | Revisa el nombre del comando disponible. |
| 101 | `INVALID_CREDENTIALS` | Login con usuario inexistente, contraseña incorrecta, cuenta bloqueada temporalmente o usuario ya conectado. En todos los casos se devuelve la misma respuesta externa. | Verifica tus datos e inténtalo nuevamente más tarde. |
| 102 | `USER_ALREADY_REGISTERED` | El nombre ya está registrado. | Elige otro nombre o inicia sesión. |
| 103 | `AUTHENTICATION_REQUIRED` | Se solicita una operación que requiere login. | Inicia sesión primero. |
| 104 | `ROOM_NOT_FOUND` | La sala solicitada no existe. | Consulta salas o crea una. |
| 105 | `USER_ALREADY_CONNECTED` | Código conservado en el catálogo para el estado interno de sesión; el comando `LOGIN` responde con 101 para no revelar que la cuenta existe o está conectada. | No se expone en la respuesta de login. |
| 106 | `NOT_IN_ROOM` | Se intenta enviar un mensaje o salir sin estar en una sala. | Entra a una sala primero. |
| 107 | `LOGIN_ATTEMPTS_EXHAUSTED` | Código conservado para representar internamente el bloqueo al agotar intentos; no se envía al cliente como respuesta de login. | La cuenta permanece bloqueada durante el plazo configurado. |
| 108 | `INVALID_MESSAGE`, `EMPTY_MESSAGE`, `MESSAGE_TOO_LONG`, `INVALID_MESSAGE_TYPE` | El texto está vacío/compuesto solo por espacios, supera 500 caracteres o no es una cadena. | Envía texto válido y respeta el límite indicado; `details` incluye el límite y la longitud recibida cuando existe. |
| 109 | `INVALID_FORMAT` | JSON, `type`, `command` o `data` no tienen el formato esperado. | Envía un objeto JSON UTF-8 delimitado por `\n`. |
| 110 | `INVALID_INPUT` / `INVALID_USERNAME` / `INVALID_PASSWORD` / `INVALID_ROOM_NAME` | Datos de registro o nombre de sala inválidos. | Corrige los campos descritos en `details`. |
| 111 | `ALREADY_IN_ROOM` | Se intenta entrar a otra sala cuando ya se pertenece a una. | Sal de la sala actual primero. |
| 112 | `ALREADY_AUTHENTICATED` | Se intenta registrar o iniciar sesión con una sesión ya abierta. | Cierra la sesión actual antes de repetir. |

`details` aporta información específica según el error, como límites y longitud recibida. `solution` indica cómo continuar. Para cualquier fallo de autenticación, incluidos usuario inexistente, contraseña incorrecta, bloqueo temporal o sesión ya activa, el servidor devuelve exactamente el mismo `ERROR 101`:

```json
{
  "type": "ERROR",
  "code": 101,
  "error": "INVALID_CREDENTIALS",
  "message": "No se pudo iniciar sesión. Las credenciales no son válidas o el acceso no está disponible temporalmente. Verifica tus datos e intenta nuevamente más tarde.",
  "reason": "Las credenciales no son válidas o el acceso no está disponible temporalmente.",
  "details": [],
  "solution": "Verifica tus datos e inténtalo nuevamente más tarde."
}
```

Para reducir la enumeración por tiempo, el servidor ejecuta PBKDF2-HMAC-SHA256 con las iteraciones configuradas cuando el usuario no existe. Una cuenta bloqueada sigue pasando por la verificación del hash, pero nunca puede autenticarse hasta que expire el bloqueo. Los intentos fallidos y su expiración se siguen administrando internamente; el código 107 no se transmite durante el login.

## Estados y transiciones

```text
CONNECTED --LOGIN correcto--> AUTHENTICATED
AUTHENTICATED --JOIN_ROOM--> IN_ROOM
IN_ROOM --LEAVE_ROOM--> AUTHENTICATED
IN_ROOM --LOGOUT--> CONNECTED
AUTHENTICATED --LOGOUT--> CONNECTED
cualquier estado --QUIT o desconexión--> desconectado
```
