# ChatRoom

ChatRoom es un sistema académico de mensajería TCP multiusuario desarrollado con Python estándar para Redes de Computadoras II. Permite registrar usuarios, iniciar sesión, crear y consultar salas, entrar a salas y enviar mensajes en tiempo real. Incluye dos modalidades: TCP sin cifrado y TLS con verificación del certificado.

## Tecnologías

- Python 3
- `socket`, `threading`, `sqlite3`
- `hashlib.pbkdf2_hmac`, `secrets`, `hmac`
- `ssl` y OpenSSL
- `unittest`

No se usan frameworks web ni bibliotecas externas.

## Estructura

```text
ChatRoom/
├── server/       Servidor, protocolo, autenticación y salas
├── client/       Cliente terminal y receptor concurrente
├── database/     Base SQLite generada al iniciar
├── certificates/ Certificados TLS
├── tests/        Pruebas unitarias e integración TCP
└── docs/         Documentación técnica
```

## Requisitos

- Python 3.10 o superior
- OpenSSL para el modo TLS
- macOS, Linux o Windows

Ejecutar desde el directorio padre de `ChatRoom`:

```bash
python3 -m unittest discover -s ChatRoom/tests -v
```

## Configuración

Los valores predeterminados están en `server/config.py`. Se pueden modificar mediante variables de entorno:

- `CHATROOM_HOST`
- `CHATROOM_PORT`
- `CHATROOM_DB`
- `CHATROOM_PBKDF2_ITERATIONS`
- `CHATROOM_MAX_LOGIN_ATTEMPTS`
- `CHATROOM_LOGIN_LOCK_SECONDS`
- `CHATROOM_TLS`
- `CHATROOM_CERT`
- `CHATROOM_KEY`

## Generar certificado TLS

Desde `ChatRoom/certificates`:

```bash
openssl req -x509 -newkey rsa:2048 \
  -keyout server.key -out server.crt -days 365 -nodes \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
```

En producción debe utilizarse una autoridad certificadora. Para esta práctica, el cliente utiliza `server.crt` como autoridad de confianza.

## Ejecutar el servidor

Modo TCP:

```bash
python3 -m ChatRoom.server.server --host 127.0.0.1 --port 5000
```

Modo TLS:

```bash
python3 -m ChatRoom.server.server --host 127.0.0.1 --port 5000 --tls
```

## Ejecutar clientes

En terminales independientes:

```bash
python3 -m ChatRoom.client.client --host 127.0.0.1 --port 5000
```

TLS:

```bash
python3 -m ChatRoom.client.client --host 127.0.0.1 --port 5000 --tls
```

Los mensajes recibidos se muestran en la terminal del cliente y no salen de la sala a la que pertenece el usuario.

## Pruebas

```bash
python3 -m unittest discover -s ChatRoom/tests -v
```

Consulte `docs/pruebas.md` para las capturas Wireshark y la evidencia manual.
