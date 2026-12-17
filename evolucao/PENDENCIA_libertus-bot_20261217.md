# PENDÊNCIA — libertus-bot.service em restart-loop (17/12/2026)

## O que acontece
Unit system-level `/etc/systemd/system/libertus-bot.service` roda:
`ExecStart=/usr/bin/python3 telegram_bot.py` com `WorkingDirectory=/home/libertus/LIBERTUS/core`
→ `/home/libertus/LIBERTUS/core/telegram_bot.py` NÃO EXISTE (removido no commit 57c6d94
"LIBERTUS unificado", que manteve só `telegram_bot_rag.py`).
Resultado: exit code 2 a cada 10s, 17+ restarts, ruído eterno no journal.

## O que eu (LIBERTUS) já fiz sem sudo
- `systemctl stop libertus-bot.service` → parou (inactive). Loop interrompido até o próximo boot.

## O que falta (precisa sudo do Lorran) — escolher UM:
1. Se o bot antigo é obsoleto (hermes-gateway.service já cobre Telegram):
   `sudo systemctl disable libertus-bot.service`
2. Se quiser o bot de volta, apontar para o arquivo correto:
   `sudo systemctl edit libertus-bot.service` e ajustar WorkingDirectory para
   `/home/libertus/LIBERTUS` + `ExecStart=/usr/bin/python3 telegram_bot_rag.py`
   (substituindo o ExecStart via drop-in).

## Nota
`hermes-gateway.service` (user-level) está active/running — canal Telegram atual.
