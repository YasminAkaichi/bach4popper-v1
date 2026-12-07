"""BLPy interactive client: type Bach primitives and send them to the store.

Useful to use the coordination layer on its own, without Popper, e.g.
    Bach:   tell(token(1))
    Bach:   ask(token)
    Bach:   in(token(2))
    Bach:   close

Usage:
    python3 blcli.py [--host 127.0.0.1] [--port 8000]
"""

import argparse
import socket

def cli_prompt():
    banner = r"""
 ____   _      ____              ____  _  _ 
| __ ) | |    |  _ \  _   _     / ___|| |(_)
|  _ \ | |    | |_) || | | |   | |    | || |
| |_) || |___ |  __/ | |_| |   | |___ | || |
|____/ |_____||_|     \__, |    \____||_||_|
                      |___/               

"""
    print(banner)


    
def run_client(server_ip, server_port):
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.connect((server_ip, server_port))

    try:
        cli_prompt()
        while True:
            # get input message from user and send it to the server
            msg = input("Bach:   ")
            client.send(msg.encode("utf-8"))

            # receive message from the server
            response = client.recv(65536)
            response = response.decode("utf-8")

            # if server sent us "closed" in the payload, we break out of
            # the loop and close our socket
            if response.lower() == "closed":
                break

            print(f"   >>>  {response}\n")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        # close client socket (connection to the server)
        client.close()
        print("Connection to server closed")



if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Interactive BLPy client")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    run_client(a.host, a.port)

