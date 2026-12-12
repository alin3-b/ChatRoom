# Arquitectura

ChatRoom separa transporte, aplicación y persistencia en módulos independientes.

- `server/server.py`: socket de escucha, aceptación de conexiones y configuración TLS.
- `server/client_handler.py`: máquina de estados, lectura JSON Lines y despacho de comandos.
- `server/protocol.py`: representación y validación básica del protocolo.
- `server/room_manager.py`: creación de salas y control de miembros con `threading.Lock`.
- `server/auth.py`: validación y reglas de autenticación.
- `server/database.py`: persistencia SQLite y consultas parametrizadas.
- `server/security.py`: PBKDF2-HMAC-SHA256 y comparación segura.
- `client/client.py`: transporte, TLS y hilo receptor.
- `client/interface.py`: menú y presentación por terminal.

Cada conexión usa un hilo de servidor. Las estructuras compartidas se protegen mediante `threading.Lock`. Los mensajes se entregan buscando los miembros de la sala correspondiente, por lo que no atraviesan salas ajenas.

Una desconexión abrupta activa el bloque `finally` del manejador, abandona la sala y libera al usuario conectado.
