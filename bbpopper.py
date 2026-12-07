"""BBPopper: the Bach coordination store (BLPy server) used by Bach4Popper.

It accepts TCP connections from the learning server (srvpopper.py) and from
the clients (clipopper.py), parses each request (tell, ask, get, nask, in,
reset, close) and executes it on a shared store of si-terms.

Usage:
    python3 bbpopper.py [--host 127.0.0.1] [--port 8000] [--verbose]
"""

import argparse
import socket
import threading

from store import STORE
from parser import Parser
from interpreter import Interpreter

BUFSIZE = 65536

BANNER = r"""
 ____  ____    ____
| __ )| __ )  |  _ \ ___  _ __  _ __   ___ _ __
|  _ \|  _ \  | |_) / _ \| '_ \| '_ \ / _ \ '__|
| |_) | |_) | |  __/ (_) | |_) | |_) |  __/ |
|____/|____/  |_|   \___/| .__/| .__/ \___|_|
                         |_|   |_|
"""

VERBOSE = False


def log(msg):
    if VERBOSE:
        print(msg, flush=True)


def handle_client(client_socket, addr, myparser, myinterpreter):
    try:
        while True:
            request = client_socket.recv(BUFSIZE)
            if not request:
                break
            request = request.decode("utf-8").strip()
            log(f"[store] <- {request}")
            ast = myparser.parse(request)
            _, str_res = myinterpreter.eval(ast, client_socket)
            log(f"[store] -> {str_res}")
            if str_res == "close":
                break
    except Exception as e:
        print(f"[store] error while handling client {addr}: {e}", flush=True)
    finally:
        client_socket.close()
        log(f"[store] connection to {addr[0]}:{addr[1]} closed")


def run_server(host, port):
    print(BANNER, flush=True)
    mystore = STORE()
    myparser = Parser()
    myinterpreter = Interpreter(mystore)

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind((host, port))
        server.listen()
        print(f"[store] listening on {host}:{port}", flush=True)
        while True:
            client_socket, addr = server.accept()
            log(f"[store] accepted connection from {addr[0]}:{addr[1]}")
            thread = threading.Thread(
                target=handle_client,
                args=(client_socket, addr, myparser, myinterpreter),
                daemon=True,
            )
            thread.start()
    except KeyboardInterrupt:
        print("\n[store] stopped", flush=True)
    finally:
        server.close()


def main():
    global VERBOSE
    ap = argparse.ArgumentParser(description="Bach coordination store for Bach4Popper")
    ap.add_argument("--host", default="127.0.0.1",
                    help="interface to listen on (use 0.0.0.0 to accept remote clients)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--verbose", action="store_true", help="print every request")
    args = ap.parse_args()
    VERBOSE = args.verbose
    run_server(args.host, args.port)


if __name__ == "__main__":
    main()
