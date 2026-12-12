# Arquitectura

ChatRoom separa transporte, aplicación y persistencia en módulos independientes.

- `server/server.py`: socket de escucha, aceptación de conexiones y configuración TLS.
- `server/client_handler.py`: máquina de estados, lectura JSON Lines y despacho de comandos.
- Cada manejador tiene una cola de salida acotada y un hilo escritor propio. El broadcast solo encola datos, así que un cliente lento no bloquea la lectura de comandos ni el envío a los demás. Si un cliente deja de consumir y llena su cola, se desconecta para limitar recursos.
- `server/protocol.py`: representación y validación básica del protocolo.
- `server/room_manager.py`: creación de salas y control de miembros con `threading.Lock`.
- `server/auth.py`: validación y reglas de autenticación.
- `server/database.py`: persistencia SQLite y consultas parametrizadas.
- `server/security.py`: PBKDF2-HMAC-SHA256 y comparación segura.
- `client/client.py`: transporte, TLS, búfer de tramas y hilo receptor que coloca eventos entrantes en colas sin bloquear la interfaz.
- `client/interface.py`: menú y entrada de terminal. En terminales interactivos revisa eventos mientras espera caracteres y vuelve a dibujar el prompt y el texto escrito cuando llega un mensaje.

Cada conexión usa su propio hilo de servidor. El handshake TLS también ocurre dentro del hilo de la conexión, no en el bucle de aceptación. Las estructuras compartidas se protegen mediante `threading.Lock`. Los mensajes se entregan buscando los miembros de la sala correspondiente, por lo que no atraviesan salas ajenas.

Una desconexión abrupta activa el bloque `finally` del manejador, abandona la sala, libera el nombre de usuario y cierra su socket. Cuando se detiene el servidor, se cierran las conexiones activas para que sus clientes detecten el fin de conexión.

El servidor escucha por defecto en `0.0.0.0:5000` para admitir otras interfaces. El cliente usa por defecto `127.0.0.1:5000`; en otra computadora se configura `--host` con la IP LAN real del servidor, no con `0.0.0.0`.

## Justificación del transporte

ChatRoom usa TCP (`SOCK_STREAM`) porque el chat necesita una conexión fiable y un flujo de bytes ordenado: TCP retransmite segmentos perdidos y entrega los bytes en orden, mientras JSON Lines delimita los mensajes de aplicación. UDP conserva límites de datagrama y puede reducir algunos costos, pero no garantiza entrega ni orden; la aplicación tendría que implementar confirmaciones, reintentos y reordenamiento para evitar perder o desordenar mensajes. Para este sistema de chat, TCP reduce esa complejidad y es una elección adecuada.
