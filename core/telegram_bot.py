#!/usr/bin/env python3
"""
SHIM / SUPERVISOR — core/telegram_bot.py
========================================
O bot legado `core/telegram_bot.py` foi removido no refactor de unificacao
(commit 57c6d94: "3 bots duplicados deletados, mantido so telegram_bot_rag.py").
O unit `/etc/systemd/system/libertus-bot.service` continuou apontando para ele:
`ExecStart=/usr/bin/python3 telegram_bot.py` com WorkingDirectory=core/.
Resultado: `can't open file ... No such file or directory` a cada 10s —
restart-loop eterno (NRestarts chegou a 18+) que poluia a saude do LIBERTUS
com um "problema" falso de sistema.

Por que nao simplesmente rodar telegram_bot_rag.py aqui: o token do Telegram
ja e consumido pelo Hermes gateway (`hermes-gateway.service`, canal oficial).
Dois getUpdates no mesmo token = `telegram.error.Conflict` (confirmado em
teste em 17/12/2026).

Por que nao desabilitar o unit: `systemctl disable` exige root (Access denied).
Correcao definitiva, para Lorran rodar uma vez:
    sudo systemctl disable --now libertus-bot.service

Enquanto isso, este shim vira um supervisor silencioso:
  - gateway Hermes ativo  -> fica parado em sono longo (servico ACTIVE, sem
    restart-loop, ~0% CPU). Registra uma linha de log so na troca de estado.
  - gateway Hermes inativo -> sobe o bot legado real (telegram_bot_rag.py) como
    subprocesso; se ele cair, espera e tenta de novo.

Assim o servico deixa de ser ruido: ou e standby util, ou e fallback real.
"""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOG = RAIZ / "logs" / "telegram_shim.log"
ALVO = RAIZ / "telegram_bot_rag.py"
RUNTIME_DIR = f"/run/user/{os.getuid()}"
DBUS = f"unix:path={RUNTIME_DIR}/bus"
PARAR = False


def _log(msg: str) -> None:
    linha = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [shim-bot] {msg}"
    print(linha, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a") as f:
            f.write(linha + "\n")
    except OSError:
        pass


def gateway_hermes_ativo() -> bool:
    """Pergunta ao systemd --user se o gateway Hermes esta ativo.

    O servico roda em contexto de sistema (sem XDG_RUNTIME_DIR), entao o
    ambiente do usuario e reconstruido na mao — sem isso o systemctl --user
    falha e o shim acharia que o gateway esta morto no boot.
    """
    env = dict(os.environ)
    env["XDG_RUNTIME_DIR"] = RUNTIME_DIR
    env["DBUS_SESSION_BUS_ADDRESS"] = DBUS
    try:
        r = subprocess.run(
            ["systemctl", "--user", "is-active", "hermes-gateway.service"],
            capture_output=True, text=True, timeout=10, env=env,
        )
        return r.stdout.strip() == "active"
    except Exception:
        return False


def _sair(*_a):
    global PARAR
    PARAR = True


def main() -> int:
    signal.signal(signal.SIGTERM, _sair)
    signal.signal(signal.SIGINT, _sair)

    estado = None
    _log("iniciado (shim do unit libertus-bot.service)")
    while not PARAR:
        gw = gateway_hermes_ativo()
        if gw != estado:
            if gw:
                _log("hermes-gateway ativo: Telegram servido pelo gateway Hermes; "
                     "bot legado em STANDBY (sem restart-loop). "
                     "Fix definitivo: sudo systemctl disable --now libertus-bot.service")
            else:
                _log("hermes-gateway inativo: assumindo o Telegram com "
                     "telegram_bot_rag.py (fallback)")
            estado = gw

        if gw:
            for _ in range(300):   # 300 x 1s = 5 min de standby, resposta rapida a SIGTERM
                if PARAR:
                    break
                time.sleep(1)
            continue

        if not ALVO.exists():
            _log(f"bot legado ausente: {ALVO} — dormindo 60s")
            time.sleep(60)
            continue

        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        try:
            p = subprocess.Popen(
                [sys.executable, str(ALVO)],
                cwd=str(RAIZ), env=env,
            )
            while p.poll() is None and not PARAR:
                time.sleep(5)
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
            else:
                _log(f"bot legado saiu com codigo {p.returncode}")
        except Exception as ex:
            _log(f"erro subindo bot legado: {ex}")
            time.sleep(30)
        if not PARAR:
            time.sleep(15)

    _log("encerrado por sinal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
