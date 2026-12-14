# ChatRoom

ChatRoom es un sistema de chat multiusuario de terminal implementado con sockets TCP y Python estándar. Usa JSON Lines, hilos independientes para conexiones y recepción, salas con aislamiento, SQLite y autenticación mediante PBKDF2. Opcionalmente, cifra el transporte con TLS.

## Requisitos e instalación

- Python 3.10 o posterior.
- OpenSSL solamente para generar el certificado del modo TLS.
- No hay dependencias externas: todos los módulos de ejecución pertenecen a la biblioteca estándar.

Desde el directorio que contiene `ChatRoom`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r ChatRoom/requirements.txt
```

En Windows PowerShell, active el entorno con:

```powershell
.venv\Scripts\Activate.ps1
```

`requirements.txt` no instala paquetes externos. También se puede ejecutar el proyecto sin crear el entorno virtual.

## Iniciar el servidor

Desde el directorio que contiene `ChatRoom`:

```bash
python3 -m ChatRoom.server.server
```

Por defecto escucha en todas las interfaces IPv4 (`0.0.0.0`) en el puerto TCP `5000`. Para seleccionar dirección y puerto:

```bash
python3 -m ChatRoom.server.server --host 0.0.0.0 --port 5000
```

Use `--host 127.0.0.1` si quiere limitar las conexiones a la misma computadora. El puerto se puede cambiar con `--port`; debe coincidir con el valor usado por los clientes y permitido en el firewall.

## Iniciar varios clientes

En terminales diferentes, en la computadora del servidor:

```bash
python3 -m ChatRoom.client.client
```

Cada cliente tiene un hilo que sigue leyendo el socket mientras se escribe. Los mensajes y avisos entrantes se muestran durante la entrada y la línea escrita se conserva. Dentro de una sala, use `/salir` para abandonarla o `/desconectar` para cerrar el cliente.

Los errores muestran una categoría, la causa, detalles y una sugerencia. Por ejemplo, una contraseña de 5 caracteres se rechaza indicando el rango de 8 a 64; un mensaje de más de 500 caracteres informa tanto el límite como la longitud recibida. Al registrar, el cliente vuelve a solicitar únicamente el campo inválido y conserva el otro.

Otros errores frecuentes:

- **Usuario ya registrado:** elige otro nombre o vuelve al menú para iniciar sesión.
- **Credenciales incorrectas:** revisa usuario y contraseña; el mensaje no revela cuál de los dos falló.
- **Sala inexistente:** consulta la lista o crea la sala.
- **Intentos agotados:** espera los 60 segundos indicados antes de reintentar.
- **No autenticado / no estás en una sala:** inicia sesión o entra a una sala antes de ejecutar la operación.
- **Conexión cerrada:** comprueba que el servidor siga activo y revisa IP, puerto y firewall.

Los códigos y sus respuestas JSON completas están en [docs/protocolo.md](docs/protocolo.md).

Para especificar dirección y puerto explícitamente:

```bash
python3 -m ChatRoom.client.client --host 127.0.0.1 --port 5000
```

## Conexión desde otra computadora en la red local

1. Conecte ambas computadoras a la misma red local y arranque el servidor escuchando en `0.0.0.0` (el valor predeterminado).
2. Averigüe la IP local de la computadora donde corre el servidor:

   - **macOS (Wi-Fi):** `ipconfig getifaddr en0`. Si no devuelve una dirección, consulte `ifconfig` y busque `inet` en la interfaz activa que no sea `lo0`.
   - **Windows:** ejecute `ipconfig` y busque la dirección **IPv4** del adaptador Wi-Fi o Ethernet activo.
   - **Linux:** ejecute `hostname -I`; si no está disponible, consulte `ip -4 addr show` y use la dirección IPv4 de la interfaz activa.

3. En el firewall del servidor, permita conexiones entrantes **TCP** al puerto `5000` (o al puerto configurado).
4. Desde el otro equipo, indique la IP local real del servidor:

   ```bash
   python3 -m ChatRoom.client.client --host 192.168.1.25 --port 5000
   ```

   Sustituya `192.168.1.25` por la dirección que obtuvo en el paso 2. **No use `0.0.0.0` como destino del cliente**: es una dirección de escucha que significa “todas las interfaces”, no la IP del servidor.

Si no conecta, compruebe que ambos equipos estén en la misma red/subred, que el firewall permita el puerto y que el punto de acceso no tenga aislamiento entre clientes. No es necesario ni recomendable configurar redirección de puertos del router para una demostración en la LAN.

## Modo TLS

Genere un certificado confiable por los clientes y una clave privada. Para probar en la misma computadora:

```bash
cd ChatRoom/certificates
openssl req -x509 -newkey rsa:2048 \
  -keyout server.key -out server.crt -days 365 -nodes \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
```

Inicie el servidor con `--tls` y conecte clientes con `--tls`:

```bash
python3 -m ChatRoom.server.server --host 0.0.0.0 --port 5000 --tls
python3 -m ChatRoom.client.client --host 127.0.0.1 --port 5000 --tls
```

Para TLS desde otros equipos, el certificado debe incluir en `subjectAltName` la IP local del servidor (por ejemplo, `IP:192.168.1.25`), y los clientes deben confiar en ese certificado. El servidor escucha en `0.0.0.0`, pero el cliente debe seguir conectándose a la IP local real. El certificado autofirmado es para la práctica, no para producción.

Para generar un certificado utilizable tanto localmente como desde la LAN, sustituya `192.168.1.25` por la IP local real del servidor en la extensión SAN:

```bash
openssl req -x509 -newkey rsa:2048 \
  -keyout server.key -out server.crt -days 365 -nodes \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:192.168.1.25"
```

El servidor necesita `server.crt` y `server.key`. Copie únicamente `server.crt` a los clientes y configúrelo como certificado de confianza, por ejemplo con `CHATROOM_CERT=/ruta/server.crt`; no distribuya la clave privada. El certificado debe contener la IP exacta que el cliente usa en `--host`.

## Base de datos y configuración

La base SQLite se crea en `ChatRoom/database/chatroom.db`. Para cambiar los valores predeterminados se pueden establecer `CHATROOM_HOST`, `CHATROOM_PORT`, `CHATROOM_DB`, `CHATROOM_SERVER`, `CHATROOM_TLS`, `CHATROOM_CERT` y `CHATROOM_KEY`. `CHATROOM_HOST` configura el bind del servidor; `CHATROOM_SERVER` configura el destino predeterminado del cliente.

## Pruebas

Ejecute toda la suite automatizada desde el directorio que contiene `ChatRoom`:

```bash
python3 -m unittest discover -s ChatRoom/tests -v
```

Incluye autenticación, protocolo, salas, cuatro clientes simultáneos, aislamiento, recepción de mensajes sin interacción de entrada, desconexión abrupta, reconexión, cierre del servidor y handshake TLS (si OpenSSL está instalado). Consulte [docs/pruebas.md](docs/pruebas.md) para el procedimiento Wireshark.
