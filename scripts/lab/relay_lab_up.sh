#!/bin/bash
# Bancada de relay NTLM SMB->SMB (medida 19/dez/2026).
# Um alvo por estado de signing, um relay (atacante) e uma vitima na rede smblab.
#
#   up    sobe/recria smb-modern(.12) smb-relayable(.50) smb-legacy(.11)
#         relay(.99) vitima(.60) e copia os scripts pros containers
#   down  derruba a bancada (setup: relay, vitima e smb-relayable; para os smbs)
#
# Depois de up:
#   bash scripts/lab/relay_probe.sh 172.28.77.12 modern      # requer signing
#   bash scripts/lab/relay_probe.sh 172.28.77.50 relayable   # signing default
#   bash scripts/lab/relay_probe.sh 172.28.77.11 legacy      # SMB1
set -eu

CONF="$HOME/LIBERTUS/lab/smb-enum/smb-relayable.conf"
SCRIPTS="$HOME/LIBERTUS/scripts"

up() {
  docker start smb-modern smb-legacy >/dev/null
  docker rm -f smb-relayable >/dev/null 2>&1 || true
  # config montada read-only: smbd le direto, sem cp para /etc dentro do container
  docker run -d --name smb-relayable --network smblab --ip 172.28.77.50 \
    -v "$CONF:/srv/smb-relayable.conf:ro" --entrypoint smbd libertus-smb-srv \
    -F --no-process-group --debug-stdout --debuglevel=1 -s /srv/smb-relayable.conf >/dev/null

  docker rm -f relay victim >/dev/null 2>&1 || true
  docker run -d --name relay --network smblab --ip 172.28.77.99 libertus-smb-cli sleep infinity >/dev/null
  docker run -d --name victim --network smblab --ip 172.28.77.60 libertus-smb-cli sleep infinity >/dev/null
  docker cp "$SCRIPTS/lab/relay_victim.py" victim:/tmp/relay_victim.py >/dev/null
  docker cp "$SCRIPTS/lab/relay_shell_client.py" relay:/tmp/relay_shell_client.py >/dev/null

  sleep 2
  echo "bancada up:"
  echo "  172.28.77.12 smb-modern     signing mandatory (0x0003)"
  echo "  172.28.77.50 smb-relayable  signing default   (0x0001)"
  echo "  172.28.77.11 smb-legacy     SMB1 signing off"
  echo "  172.28.77.99 relay | 172.28.77.60 vitima"
}

down() {
  docker rm -f relay victim smb-relayable >/dev/null 2>&1 || true
  docker stop smb-modern smb-legacy >/dev/null 2>&1 || true
  echo "bancada down"
}

case "${1:-up}" in
  up) up ;;
  down) down ;;
  *) echo "uso: $0 up|down"; exit 1 ;;
esac
