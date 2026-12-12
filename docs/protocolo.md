# Protocolo de aplicación

## Transporte

Los mensajes son objetos JSON UTF-8 separados por `\n` (JSON Lines). TCP es un flujo de bytes; el receptor conserva un búfer entre llamadas a `recv()` y procesa únicamente hasta el delimitador.

Ejemplo:

```json
{"type":"COMMAND","command":"LOGIN","data":{"username":"aline","password":"12345678"}}
```

La longitud máxima de una trama es 64 KiB y la longitud máxima del texto de mensaje es 500 caracteres.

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

## Respuestas del servidor

- `SUCCESS`: operación correcta.
- `ERROR`: operación fallida, incluye `code` y `message`.
- `MESSAGE`: mensaje de sala.
- `USER_JOINED`: usuario entró a una sala.
- `USER_LEFT`: usuario salió de una sala.
- `ROOM_LIST`: lista de salas y número de integrantes.

`SERVER_NOTICE` no forma parte de los mensajes emitidos por esta versión: el servidor no lo utiliza. Los avisos de actividad de sala se representan con `USER_JOINED` y `USER_LEFT`.

## Códigos de error

| Código | Significado |
|---|---|
| 100 | Comando desconocido |
| 101 | Credenciales incorrectas |
| 102 | Usuario ya registrado |
| 103 | Usuario no autenticado |
| 104 | Sala inexistente |
| 105 | Usuario ya conectado |
| 106 | Usuario no pertenece a la sala |
| 107 | Límite de intentos alcanzado |
| 108 | Mensaje inválido |
| 109 | Formato de mensaje incorrecto |
| 110 | Datos inválidos |
| 111 | El usuario ya está en esa sala |
| 112 | Sesión ya autenticada |

## Estados y transiciones

```text
CONNECTED --LOGIN correcto--> AUTHENTICATED
AUTHENTICATED --JOIN_ROOM--> IN_ROOM
IN_ROOM --LEAVE_ROOM--> AUTHENTICATED
IN_ROOM --LOGOUT--> CONNECTED
AUTHENTICATED --LOGOUT--> CONNECTED
cualquier estado --QUIT o desconexión--> desconectado
```
