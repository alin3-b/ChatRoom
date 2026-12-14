# Seguridad

## Registro y derivación

Las contraseñas nunca se almacenan en texto plano. El registro genera un salt aleatorio de 16 bytes con `secrets.token_hex(16)`. Después aplica PBKDF2-HMAC-SHA256 mediante `hashlib.pbkdf2_hmac`.

PBKDF2 es preferible a SHA-256 directo porque incorpora un salt único y una cantidad configurable de iteraciones. Esto aumenta el costo de ataques por fuerza bruta y evita que una contraseña repetida tenga el mismo hash en usuarios distintos.

El login obtiene el salt e iteraciones almacenados, deriva nuevamente el hash y utiliza `hmac.compare_digest` para comparar sin una comparación temprana basada en tiempo.

## Bloqueo

Después de cinco intentos fallidos, por defecto, la cuenta se bloquea durante 60 segundos. Al expirar el bloqueo, el contador se reinicia antes de evaluar el siguiente intento; por tanto, un nuevo ciclo requiere otros cinco fallos. Un login correcto también reinicia el contador. Los límites se encuentran en `server/config.py` y pueden modificarse mediante variables de entorno.

## Enumeración de usuarios durante el login

Un error de autenticación distinto o más rápido para un usuario existente permitiría descubrir cuentas válidas. Por eso, los intentos con usuario inexistente, contraseña incorrecta, cuenta bloqueada o nombre ya reservado por otra sesión reciben la misma respuesta externa: `ERROR 101`, con el mismo mensaje y los mismos campos. Los códigos 105 y 107 se conservan en el catálogo, pero no se envían como resultado del comando `LOGIN`.

El bloqueo continúa siendo interno: se contabilizan los fallos, se rechazan intentos durante el plazo configurado y los intentos se reinician al expirar el bloqueo o tras un login correcto. Cuando una cuenta está bloqueada, el servidor todavía realiza la verificación PBKDF2 antes de responder, pero no acepta la autenticación ni altera el contador durante el bloqueo.

Para un nombre inexistente, el servidor ejecuta una derivación PBKDF2-HMAC-SHA256 ficticia con la cantidad de iteraciones configurada para nuevas cuentas y un salt fijo usado únicamente para esta operación. No se guarda una contraseña ficticia ni se modifica el hash/salt de ninguna cuenta. Cuando una cuenta ya tiene sesión activa, también se verifica el hash real o se ejecuta la derivación ficticia si el registro no está disponible, sin cambiar los intentos de login. Estas operaciones mantienen el costo criptográfico principal de las rutas comparables.

La respuesta uniforme y el trabajo PBKDF2 reducen la enumeración por contenido y diferencias grandes de tiempo. No constituyen una garantía matemática de tiempo constante: consultas SQLite, escrituras de contadores, concurrencia, carga del sistema y variaciones entre versiones antiguas de hashes pueden producir diferencias pequeñas. El bloqueo limita intentos repetidos; TLS protege el transporte, pero por sí solo no evita este canal lateral.

## Validaciones

- Usuario: 3 a 20 caracteres ASCII alfanuméricos, guion o guion bajo.
- Contraseña: mínimo 8 y máximo 64 caracteres. La validación usa la longitud de la cadena Unicode recibida; la contraseña no se trunca.
- Mensaje: máximo 500 caracteres y no vacío.
- Comandos: validados contra el estado de sesión.
- SQLite: consultas parametrizadas.

Las respuestas de validación usan códigos estables y campos descriptivos (`error`, `message`, `reason`, `details`, `solution`). El login usa la respuesta uniforme descrita arriba para no revelar si la cuenta existe, está bloqueada o ya tiene sesión activa. El cliente muestra las causas y soluciones de otros errores y, al registrar, permite corregir solo el nombre o la contraseña inválidos sin volver a introducir el otro dato.

## TLS

El modo TCP se usa únicamente para observar el contenido en Wireshark. El modo TLS utiliza `ssl.create_default_context` en ambos extremos:

- El servidor carga el certificado y clave privada.
- El cliente carga `server.crt` como autoridad de confianza y verifica el certificado y el nombre.
- Se exige TLS 1.2 como mínimo.

TLS cifra el registro, login y mensajes de aplicación. TCP sigue teniendo encabezados visibles, pero el payload cifrado no puede interpretarse directamente.
