#!/bin/bash
# LIBERTUS Autostart — inicia terminal com Hermes pronto pra usar

sleep 5  # aguarda desktop e rede carregarem

cd ~/LIBERTUS

# Atualiza o repositório silenciosamente
git pull origin main --quiet 2>/dev/null

# Abre terminal com Hermes
gnome-terminal \
  --title="LIBERTUS" \
  --geometry=120x35 \
  --working-directory="$HOME/LIBERTUS" \
  -- bash -c "
    echo ''
    echo '╔══════════════════════════════════════════════════════════════╗'
    echo '║                    L I B E R T U S                           ║'
    echo '║              Seu escudo digital — SHIELD                     ║'
    echo '║                                                              ║'
    echo '║  Lorran, estou online e pronto.                              ║'
    echo '╚══════════════════════════════════════════════════════════════╝'
    echo ''
    
    # Inicia Hermes
    exec hermes
  "
