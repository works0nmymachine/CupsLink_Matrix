#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
backup=${1:-$(readlink -f /var/backups/cupslink-before-8631)}
[[ "$backup" =~ ^/var/backups/cupslink-[a-zA-Z0-9]{8}$ && -f "$backup/cupsd.conf" && -O "$backup" && ! -L "$backup" ]] || { echo "Geen geldige back-up"; exit 1; }
systemctl stop cupslink.service || true
if [[ ${2:-yes} == yes ]]; then cp -a "$backup/cupsd.conf" /etc/cups/cupsd.conf; fi
for file in app.py admin.py index.html unified.py ipp_bridge.py; do
    if [[ -f "$backup/$file" ]]; then cp -a "$backup/$file" /opt/cupslink/; fi
done
if [[ -f "$backup/lan" ]]; then cp -a "$backup/lan" /etc/cupslink/lan; fi
if [[ -f "$backup/server.crt" ]]; then cp -a "$backup/server.crt" /etc/cupslink/server.crt; fi
if [[ -f "$backup/cupslink.service" ]]; then
    cp -a "$backup/cupslink.service" /etc/systemd/system/
elif [[ -f "$backup/initial" && -f /etc/systemd/system/cupslink.service ]]; then
    systemctl disable cupslink.service
    mv /etc/systemd/system/cupslink.service "$backup/inactive.service"
fi
systemctl daemon-reload
if [[ ${2:-yes} == yes ]]; then systemctl restart cups.service; fi
if [[ -f "$backup/old-group.json" ]]; then
    /usr/bin/python3 "$(dirname "$0")/retire_alias.py" restore "$backup" || echo "Controleer de oude groep met lpstat -c."
fi
if [[ -f "$backup/cupslink.service" ]]; then systemctl start cupslink.service; fi
echo "Vorige diensten en configuratie hersteld. Wachtrij en actuele database behouden."
