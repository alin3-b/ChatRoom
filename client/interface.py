from getpass import getpass

from .client import ChatClient


def print_message(message):
    message_type = message.get("type")
    if message_type == "SUCCESS":
        print(f"\n[OK] {message.get('message', '')}")
    elif message_type == "ERROR":
        print(f"\n[ERROR {message.get('code')}] {message.get('message', '')}")
    elif message_type == "ROOM_LIST":
        print("\nSalas disponibles:")
        rooms = message.get("rooms", [])
        if not rooms:
            print("  (ninguna)")
        for room in rooms:
            print(f"  - {room['name']} ({room['members']} miembros)")
    elif message_type == "MESSAGE":
        print(f"\n[{message.get('room')}] {message.get('username')}: {message.get('text')}")
    elif message_type == "USER_JOINED":
        print(f"\n[+] {message.get('username')} entró a {message.get('room')}")
    elif message_type == "USER_LEFT":
        print(f"\n[-] {message.get('username')} salió de {message.get('room')}")
    elif message_type == "SERVER_NOTICE":
        print(f"\n[SERVIDOR] {message.get('message', '')}")
    elif message_type == "CONNECTION_CLOSED":
        print("\nConexión cerrada por el servidor.")


def wait_response(client, timeout=5):
    response = client.receive_one(timeout)
    if response:
        print_message(response)
        return response
    print("\nEl servidor no respondió a tiempo.")
    return None


def initial_menu(client):
    while True:
        print("\nCHATROOM")
        print("1. Registrarse")
        print("2. Iniciar sesión")
        print("3. Salir")
        option = input("Seleccione una opción: ").strip()
        if option == "1":
            username = input("Usuario: ").strip()
            password = getpass("Contraseña: ")
            client.send_command("REGISTER", {"username": username, "password": password})
            wait_response(client)
        elif option == "2":
            username = input("Usuario: ").strip()
            password = getpass("Contraseña: ")
            client.send_command("LOGIN", {"username": username, "password": password})
            response = wait_response(client)
            if response and response.get("type") == "SUCCESS":
                return True
        elif option == "3":
            try:
                client.send_command("QUIT")
                wait_response(client)
            except OSError:
                pass
            return False


def room_menu(client, room_name):
    print(f"\nDentro de la sala: {room_name}")
    print("Escriba /salir para abandonar la sala o /desconectar para salir.")
    while True:
        text = input(f"[{room_name}] > ").strip()
        if text == "/salir":
            client.send_command("LEAVE_ROOM")
            wait_response(client)
            return
        if text == "/desconectar":
            client.send_command("QUIT")
            wait_response(client)
            return "disconnect"
        if text:
            client.send_command("MESSAGE", {"text": text})
        for message in client.drain_incoming():
            print_message(message)


def authenticated_menu(client):
    while True:
        print("\n1. Consultar salas.")
        print("2. Crear sala.")
        print("3. Entrar a una sala.")
        print("4. Salir de la sala actual.")
        print("5. Cerrar sesión.")
        print("6. Desconectarse.")
        option = input("Seleccione una opción: ").strip()
        if option == "1":
            client.send_command("LIST_ROOMS")
            wait_response(client)
        elif option == "2":
            name = input("Nombre de la sala: ").strip()
            client.send_command("CREATE_ROOM", {"name": name})
            wait_response(client)
        elif option == "3":
            name = input("Nombre de la sala: ").strip()
            client.send_command("JOIN_ROOM", {"name": name})
            response = wait_response(client)
            if response and response.get("type") == "SUCCESS":
                result = room_menu(client, name)
                if result == "disconnect":
                    return False
        elif option == "4":
            client.send_command("LEAVE_ROOM")
            wait_response(client)
        elif option == "5":
            client.send_command("LOGOUT")
            response = wait_response(client)
            if response and response.get("type") == "SUCCESS":
                return True
        elif option == "6":
            client.send_command("QUIT")
            wait_response(client)
            return False


def run_interface(host, port, tls):
    client = ChatClient(host, port, tls)
    try:
        client.connect()
        print(f"\nConectado mediante {'TLS' if tls else 'TCP'}.")
        if not initial_menu(client):
            return
        authenticated_menu(client)
    except (ConnectionRefusedError, TimeoutError):
        print("No fue posible conectar al servidor.")
    except ssl.SSLError as error:
        print(f"Error de verificación TLS: {error}")
    finally:
        client.close()
