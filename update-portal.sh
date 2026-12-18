#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Gebruik sudo bash update-portal.sh'; exit 1; }
systemctl is-active --quiet cupslink.service
if [[ ! -x /usr/bin/ippfind || ! -x /usr/bin/ipptool || ! -r /usr/share/cups/ipptool/get-printer-attributes.test ]]; then
    apt-get update
    apt-get install -y --no-install-recommends cups-ipp-utils
fi
state=/var/lib/cupslink
[[ -s $state/jobs.db && -f /opt/cupslink/app.py ]]
umask 077
backup=$(mktemp -d /var/backups/cupslink-XXXXXXXX)
echo "Back-up in $backup"
systemctl stop cupslink.service
trap 'systemctl start cupslink.service' EXIT
cp -a "$state" /opt/cupslink/app.py /opt/cupslink/index.html /opt/cupslink/admin.py "$backup/"
python3 - "$state/jobs.db" <<'PY'
import sqlite3,sys
d=sqlite3.connect(sys.argv[1])
if d.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('Overdracht','Bij CUPS','Controle')").fetchone()[0]:
    sys.exit("Controleer eerst de actieve CUPSLink-opdracht en probeer dan opnieuw.")
PY
rollback(){
    cp -a "$backup/app.py" "$backup/index.html" "$backup/admin.py" /opt/cupslink/
    echo 'Vorige appbestanden teruggezet. De bestaande wachtrij is behouden.'
}
trap rollback ERR
install -m 644 app.py admin.py index.html /opt/cupslink/
cd /opt/cupslink
runuser -u cupslink -- env STATE_DIRECTORY="$state" /usr/bin/python3 - <<'PY'
import app,admin
with app.db() as d:
    if 'queue' not in {r[1] for r in d.execute('PRAGMA table_info(jobs)')}:
        raise SystemExit('Printerveld ontbreekt.')
    if d.execute('PRAGMA quick_check').fetchone()[0]!='ok':
        raise SystemExit('Databasecontrole mislukt.')
    print('Historische CUPS-records behouden:',d.execute('SELECT count(*) FROM cups_archive').fetchone()[0])
print('Beschikbare printers:',', '.join(app.connection().getPrinters()))

PY
trap - ERR
trap - EXIT
if ! systemctl start cupslink.service || ! sleep 3 || ! systemctl is-active --quiet cupslink.service; then
    systemctl stop cupslink.service
    rollback
    systemctl start cupslink.service
    exit 1
fi
echo 'CUPSLink 0.1.20 actief. Vernieuw de pagina.'
