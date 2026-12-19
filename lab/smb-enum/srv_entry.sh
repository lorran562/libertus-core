#!/bin/sh
set -e
PROFILE="${1:-legacy}"
cp "/etc/samba/smb-${PROFILE}.conf" /etc/samba/smb.conf
echo "[entrypoint] profile=$PROFILE"
grep -E "min protocol|max protocol|restrict anonymous|signing|map to guest" /etc/samba/smb.conf || true
exec smbd -F --no-process-group --debug-stdout -s /etc/samba/smb.conf
