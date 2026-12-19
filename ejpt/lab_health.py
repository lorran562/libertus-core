#!/usr/bin/env python3
"""lab_health.py — checa e CONSERTA o lab eJPT do LIBERTUS (sem root).

Uso:  python3 ~/LIBERTUS/ejpt/lab_health.py          # checa e repara
      python3 ~/LIBERTUS/ejpt/lab_health.py --check  # só diagnostica

Conserta (o que já quebrou de verdade em 19/dez):
  1. MariaDB dentro do container DVWA morto  -> docker exec service mysql start
  2. Banco do DVWA nunca criado (redirect setup.php) -> POST create_db com token
"""
import http.cookiejar
import re
import socket
import subprocess
import sys
import urllib.parse
import urllib.request

BASE = "http://localhost:8080"
CHECK_ONLY = "--check" in sys.argv


def sh(cmd, t=30):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)


def port_open(host, port, t=2):
    try:
        with socket.create_connection((host, port), timeout=t):
            return True
    except OSError:
        return False


def opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def fetch(op, path, data=None, t=15):
    if data is not None:
        req = urllib.request.Request(BASE + path, urllib.parse.urlencode(data).encode())
    else:
        req = BASE + path
    return op.open(req, timeout=t).read().decode("utf-8", "replace")


def dvwa_state(op):
    """-> 'ok' | 'setup' | 'down'"""
    try:
        html = fetch(op, "/login.php")
    except Exception:
        return "down"
    if "create_db" in html or "setup.php" in html:
        return "setup"
    return "ok" if "user_token" in html or "name='username'" in html else "down"


def fix_mysql():
    r = sh("docker exec libertus-dvwa sh -c 'service mysql status >/dev/null 2>&1 || service mysql start'", 90)
    return (r.returncode == 0, (r.stdout + r.stderr).strip()[-140:])


def init_dvwa_db(op):
    html = fetch(op, "/setup.php")
    tok = re.search(r"name='user_token' value='([^']+)'", html)
    if not tok:
        return False, "sem user_token em setup.php"
    r = fetch(op, "/setup.php", {"create_db": "Create / Reset Database",
                                 "user_token": tok.group(1)}, t=60)
    ok = "Database has been created" in r
    return ok, "database criado" if ok else "setup falhou (veja /setup.php no browser)"


def main():
    op = opener()
    print("== LAB eJPT — estado real ==")

    st = dvwa_state(op)
    print(f"DVWA       : {st}")
    if st == "setup" and not CHECK_ONLY:
        ok, msg = fix_mysql()
        print(f"  -> mysql no container: {'start OK' if ok else 'falhou'} {msg}")
        st = dvwa_state(op)
        if st == "setup":
            ok, msg = init_dvwa_db(op)
            print(f"  -> init banco: {msg}")
            st = dvwa_state(op)
    print(f"DVWA final : {st}  {'(OK)' if st == 'ok' else '-> ABRIR http://localhost:8080/setup.php'}")

    for nome, host, port in [("Juice Shop", "127.0.0.1", 3000),
                             ("SSH lab", "127.0.0.1", 2222),
                             ("FTP lab", "127.0.0.1", 2121)]:
        print(f"{nome:11}: {'ABERTO' if port_open(host, port) else 'FECHADO -> bash lab_up.sh'}")

    for c in ("smb-legacy", "smb-modern", "smb-relayable"):
        ip = sh(f"docker inspect {c} --format '{{{{range .NetworkSettings.Networks}}}}{{{{.IPAddress}}}}{{{{end}}}}'").stdout.strip()
        info = sh(f"docker inspect {c} --format '{{{{.State.Status}}}}'").stdout.strip()
        print(f"{c:11}: {info or 'ausente'} {ip}")

    try:
        disk = sh("df -h / | tail -1").stdout.split()
        print(f"Disco      : {disk[4]} usado, {disk[3]} livres")
    except Exception:
        pass


if __name__ == "__main__":
    main()
