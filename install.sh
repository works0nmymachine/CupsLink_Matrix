#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID = 0 ]] || { echo "Gebruik sudo bash install.sh LAN-IP"; exit 1; }
src=$PWD
if [[ -f /etc/systemd/system/cupslink.service ]]; then
 echo "Bestaande installatie. Gebruik sudo bash update-portal.sh"
 exit 1
fi
addr=${1:?Geef het lokale IPv4-adres op}
python3 -c 'import ipaddress,sys; ip=ipaddress.IPv4Address(sys.argv[1]); assert ip.is_private and not ip.is_unspecified' "$addr"
ip -o -4 addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fx "$addr"
lpstat -v EPSON_XP-322_323_325_Series | grep -i 'usb://EPSON/' >/dev/null || { echo 'Controleer de Epson-wachtrij'; exit 1; }
apt-get update
apt-get install -y --no-install-recommends python3-fastapi python3-uvicorn python3-cups python3-pil python3-reportlab poppler-utils openssl bubblewrap escputil cups-ipp-utils python3-dbus avahi-daemon
if [[ "${2:-}" == "--office" ]]; then
 apt-get install -y --no-install-recommends libreoffice-writer libreoffice-calc libreoffice-impress fonts-liberation
fi
if ! id cupslink >/dev/null 2>&1; then
 useradd --system --user-group --home-dir /var/lib/cupslink --shell /usr/sbin/nologin cupslink
fi
install -d -m 755 /opt/cupslink
install -d -m 750 -g cupslink /etc/cupslink
install -d -m 700 -o cupslink -g cupslink /var/lib/cupslink
install -m 644 app.py admin.py index.html /opt/cupslink/
install -m 644 cupslink-admin.socket cupslink-admin@.service /etc/systemd/system/
if [[ ! -s /etc/cupslink/server.key ]] || ! openssl x509 -in /etc/cupslink/server.crt -noout -checkend 604800 2>/dev/null || ! grep -Fxq "ADDRESS=$addr" /etc/cupslink/address; then
 openssl req -x509 -newkey rsa:3072 -nodes -days 365 -keyout /etc/cupslink/server.key -out /etc/cupslink/server.crt -subj '/CN=CUPSLink' -addext "subjectAltName=IP:$addr" 2>/dev/null
fi
echo "ADDRESS=$addr" >/etc/cupslink/address
chown root:cupslink /etc/cupslink/server.key
chmod 640 /etc/cupslink/server.key
cd /opt/cupslink
runuser -u cupslink -- env STATE_DIRECTORY=/var/lib/cupslink /usr/bin/python3 -c '
import app,getpass
with app.db() as d: configured=app.get(d,"pass")
if not configured:
    p=getpass.getpass("Kies een nieuw CUPSLink-wachtwoord (minimaal 12 tekens) ")
    if p!=getpass.getpass("Herhaal het wachtwoord "): raise SystemExit("Wachtwoorden verschillen")
    app.password(p)
print(app.connection().getPrinterAttributes(app.printer)["printer-state"])
'
systemctl daemon-reload
systemctl enable --now cupslink-admin.socket
cd "$src"
bash ./update-portal.sh --initial
systemctl enable cupslink.service
openssl x509 -in /etc/cupslink/server.crt -noout -fingerprint -sha256
echo "Open https://$addr:8631"
