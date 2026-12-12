# Seguridad

## Registro y derivación

Las contraseñas nunca se almacenan en texto plano. El registro genera un salt aleatorio de 16 bytes con `secrets.token_hex(16)`. Después aplica PBKDF2-HMAC-SHA256 mediante `hashlib.pbkdf2_hmac`.

PBKDF2 es preferible a SHA-256 directo porque incorpora un salt único y una cantidad configurable de iteraciones. Esto aumenta el costo de ataques por fuerza bruta y evita que una contraseña repetida tenga el mismo hash en usuarios distintos.

El login obtiene el salt e iteraciones almacenados, deriva nuevamente el hash y utiliza `hmac.compare_digest` para comparar sin una comparación temprana basada en tiempo.

## Bloqueo

Después de cinco intentos fallidos, por defecto, la cuenta se bloquea durante 60 segundos. Al expirar el bloqueo, el contador se reinicia antes de evaluar el siguiente intento; por tanto, un nuevo ciclo requiere otros cinco fallos. Un login correcto también reinicia el contador. Los límites se encuentran en `server/config.py` y pueden modificarse mediante variables de entorno.

## Validaciones

- Usuario: 3 a 20 caracteres ASCII alfanuméricos, guion o guion bajo.
- Contraseña: mínimo 8 caracteres.
- Mensaje: máximo 500 caracteres y no vacío.
- Comandos: validados contra el estado de sesión.
- SQLite: consultas parametrizadas.

## TLS

El modo TCP se usa únicamente para observar el contenido en Wireshark. El modo TLS utiliza `ssl.create_default_context` en ambos extremos:

- El servidor carga el certificado y clave privada.
- El cliente carga `server.crt` como autoridad de confianza y verifica el certificado y el nombre.
- Se exige TLS 1.2 como mínimo.

TLS cifra el registro, login y mensajes de aplicación. TCP sigue teniendo encabezados visibles, pero el payload cifrado no puede interpretarse directamente.
