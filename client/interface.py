import codecs
import os
import select
import socket
import ssl
import sys
import time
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


def read_line(client, prompt):
    if not sys.stdin.isatty():
        return input(prompt)

    characters = []
    print(prompt, end="", flush=True)

    def show_events():
        received_event = False
        while True:
            message = client.receive_event()
            if not message:
                break
            received_event = True
            print("\r\033[K", end="")
            print_message(message)
            if message.get("type") == "CONNECTION_CLOSED":
                return False
        if received_event:
            print(f"\r\033[K{prompt}{''.join(characters)}", end="", flush=True)
        return True

    if os.name == "nt":
        import msvcrt

        while True:
            if not show_events():
                print()
                return None
            if not msvcrt.kbhit():
                time.sleep(0.05)
                continue
            character = msvcrt.getwch()
            if character in ("\r", "\n"):
                print()
                return "".join(characters)
            if character == "\x03":
                raise KeyboardInterrupt
            if character in ("\b", "\x7f"):
                if characters:
                    characters.pop()
                    print("\b \b", end="", flush=True)
            elif character and character not in ("\x00", "\xe0"):
                characters.append(character)
                print(character, end="", flush=True)

    import termios
    import tty

    descriptor = sys.stdin.fileno()
    previous_settings = termios.tcgetattr(descriptor)
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        tty.setraw(descriptor)
        while True:
            if not show_events():
                print()
                return None
            ready, _, _ = select.select([descriptor], [], [], 0.05)
            if not ready:
                continue
            character = os.read(descriptor, 1)
            if character in (b"\r", b"\n"):
                print()
                return "".join(characters)
            if character == b"\x03":
                raise KeyboardInterrupt
            if character in (b"\x08", b"\x7f"):
                if characters:
                    characters.pop()
                    print("\b \b", end="", flush=True)
            elif character == b"\x04":
                print()
                return None
            elif character and character[0] >= 32:
                decoded = decoder.decode(character)
                if decoded:
                    characters.append(decoded)
                    print(decoded, end="", flush=True)
    finally:
        termios.tcsetattr(descriptor, termios.TCSADRAIN, previous_settings)


def read_text(client, prompt):
    text = read_line(client, prompt)
    return text.strip() if text is not None else None


def initial_menu(client):
    while True:
        print("\nCHATROOM")
        print("1. Registrarse")
        print("2. Iniciar sesión")
        print("3. Salir")
        option = read_line(client, "Seleccione una opción: ")
        if option is None:
            return False
        option = option.strip()
        if option == "1":
            username = read_text(client, "Usuario: ")
            if username is None:
                return False
            password = getpass("Contraseña: ")
            client.send_command("REGISTER", {"username": username, "password": password})
            wait_response(client)
        elif option == "2":
            username = read_text(client, "Usuario: ")
            if username is None:
                return False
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
        text = read_line(client, f"[{room_name}] > ")
        if text is None:
            return "disconnect"
        text = text.strip()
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


def authenticated_menu(client):
    while True:
        print("\n1. Consultar salas.")
        print("2. Crear sala.")
        print("3. Entrar a una sala.")
        print("4. Salir de la sala actual.")
        print("5. Cerrar sesión.")
        print("6. Desconectarse.")
        option = read_line(client, "Seleccione una opción: ")
        if option is None:
            return False
        option = option.strip()
        if option == "1":
            client.send_command("LIST_ROOMS")
            wait_response(client)
        elif option == "2":
            name = read_text(client, "Nombre de la sala: ")
            if name is None:
                return False
            client.send_command("CREATE_ROOM", {"name": name})
            wait_response(client)
        elif option == "3":
            name = read_text(client, "Nombre de la sala: ")
            if name is None:
                return False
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
    except (ConnectionRefusedError, TimeoutError, socket.gaierror) as error:
        print(f"No fue posible conectar al servidor en {host}:{port}: {error}")
    except ssl.SSLError as error:
        print(f"Error de verificación TLS: {error}")
    except OSError as error:
        print(f"Se perdió la conexión con el servidor: {error}")
    finally:
        client.close()
