# Pruebas y validación

Ejecute todas las pruebas:

```bash
python3 -m unittest discover -s ChatRoom/tests -v
```

Pruebas previstas:

- registro e inicio de sesión;
- contraseña incorrecta;
- usuario duplicado;
- bloqueo por intentos;
- creación y unión a salas;
- aislamiento entre salas;
- concurrencia de al menos cuatro clientes;
- desconexión abrupta;
- validación de formatos y estados;
- comunicación TLS.

Las pruebas de integración crean un servidor en un puerto libre y clientes de sockets, sin necesitar entrada manual. La suite comprueba cuatro conexiones simultáneas, entrega de mensajes usando el hilo receptor de `ChatClient` sin vaciar la cola desde una interacción de usuario, aislamiento por sala, un reset TCP abrupto, liberación de sesión, continuidad de los otros clientes y reconexión. También prueba framing JSON fragmentado y coalescido, comandos y estados. La prueba TLS genera certificados temporales con OpenSSL, valida login y mensajería cifrada, y comprueba que un certificado no confiable sea rechazado; se omite si OpenSSL no está instalado.

Para comprobar la interfaz real, abra dos terminales, entre a la misma sala con dos cuentas y escriba desde una de ellas mientras deja el prompt del otro cliente en espera. El mensaje debe aparecer sin pulsar Enter en el receptor.

## Conexión en la LAN

Arranque el servidor con `python3 -m ChatRoom.server.server --host 0.0.0.0 --port 5000`. Consulte en el README los comandos para obtener la IP local del servidor en macOS, Windows o Linux. En el firewall del servidor permita TCP/5000 y, desde el otro equipo de la misma red, ejecute `python3 -m ChatRoom.client.client --host <IP_LOCAL_DEL_SERVIDOR> --port 5000`. `0.0.0.0` es solo para el bind; no se usa como dirección destino. Si los equipos están en una red Wi-Fi con aislamiento de clientes, la conexión entre ellos puede estar bloqueada por la configuración del punto de acceso.

La suite automatizada enlaza `0.0.0.0` pero se conecta desde la misma computadora por loopback. Esto verifica el bind, no una ruta LAN ni el firewall. La conexión desde una segunda computadora permanece como prueba manual: registre el IP/puerto del servidor, el comando usado en el cliente y el resultado de conexión.

## Procedimiento TCP sin cifrado

1. Inicie Wireshark y capture la interfaz Loopback.
2. Filtre `tcp.port == 5000`.
3. Inicie el servidor en modo TCP.
4. Conecte al menos dos clientes.
5. Cree o seleccione una sala, entre ambos y envíe mensajes.
6. Observe el handshake y el contenido JSON en Follow TCP Stream.

Documente aquí la captura real:

- Dirección IP origen:
- Dirección IP destino:
- Puerto origen:
- Puerto destino:
- Captura:

## Procedimiento TLS

1. Genere el certificado según README, incluyendo en SAN el DNS/IP que utilizarán los clientes.
2. Configure el servidor con certificado y clave privada, e inicie con `--tls`.
3. Configure los clientes para confiar en el certificado público y conéctelos con `--tls`.
4. Compruebe registro, login, entrada a la sala y envío de mensajes entre dos clientes.
5. Repita desde un cliente que confíe en otro certificado: debe fallar la verificación TLS.
6. Capture el puerto 5000 en Wireshark y examine el handshake y el payload cifrado.

No espere ver las credenciales ni el texto JSON en `Application Data`; anote solamente el resultado observado en la captura real.

- Dirección IP origen:
- Dirección IP destino:
- Puerto origen:
- Puerto destino:
- Captura:
