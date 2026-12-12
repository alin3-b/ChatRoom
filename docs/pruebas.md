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

1. Genere el certificado según README.
2. Inicie el servidor con `--tls`.
3. Inicie los clientes con `--tls`.
4. Capture el puerto 5000 en Wireshark.
5. Examine el handshake y el payload cifrado.

No espere ver las credenciales ni el texto JSON en `Application Data`; anote solamente el resultado observado en la captura real.

- Dirección IP origen:
- Dirección IP destino:
- Puerto origen:
- Puerto destino:
- Captura:
