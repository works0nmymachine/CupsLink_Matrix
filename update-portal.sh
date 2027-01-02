#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Gebruik sudo bash update-portal.sh'; exit 1; }
exec 9>/run/cupslink-migration.lock
flock -n 9 || exit 1
state=/var/lib/cupslink
addr=$(sed -n 's/^ADDRESS=//p' /etc/cupslink/address)
queue=EPSON_XP-322_323_325_Series
[[ -s $state/jobs.db && -s /etc/cupslink/server.crt && -s /etc/cupslink/server.key ]]
if [[ ${1:-} != --initial ]]; then systemctl is-active --quiet cupslink.service; fi
if ! /usr/bin/python3 -c 'import dbus' || [[ ! -x /usr/bin/ippfind || ! -x /usr/sbin/avahi-daemon ]]; then
    apt-get update
    apt-get install -y --no-install-recommends cups-ipp-utils python3-dbus avahi-daemon
fi
/usr/bin/python3 -c 'import cups,dbus,uvicorn,fastapi; from uvicorn.protocols.http.h11_impl import H11Protocol'
systemctl is-active --quiet avahi-daemon.service || { echo 'Start eerst Avahi met sudo systemctl enable --now avahi-daemon'; exit 1; }
umask 077
backup=$(mktemp -d /var/backups/cupslink-XXXXXXXX)
echo "Back-up in $backup"
if [[ ${1:-} == --initial ]]; then touch "$backup/initial"; fi
cp -a /etc/cups/cupsd.conf "$backup/"
cp -a "$backup/cupsd.conf" "$backup/candidate"
/usr/bin/python3 switch_port.py prepare "$addr" "$backup/candidate" >"$backup/new-lan"
candidate=$(mktemp /etc/cups/cupsd.conf.XXXXXXXX)
trap 'rm -f "$candidate"' EXIT
cp "$backup/candidate" "$candidate"
/usr/sbin/cupsd -t -c "$candidate"
rm -f "$candidate"
trap - EXIT
if [[ -f /etc/cupslink/lan ]] && grep -q unified.py /etc/systemd/system/cupslink.service 2>/dev/null; then
    grep '^PRINT_ANNOUNCE=[01]$' /etc/cupslink/lan >>"$backup/new-lan"
else
    /usr/bin/python3 -c 'import admin; print("PRINT_ANNOUNCE="+str(int(admin.broadcast_settings(admin.conf.read_text())["enabled"])))' >>"$backup/new-lan"
fi
for f in /opt/cupslink/{app.py,admin.py,index.html,unified.py,ipp_bridge.py} /etc/systemd/system/cupslink.service /etc/cupslink/{lan,server.crt}; do
    if [[ -f "$f" ]]; then cp -a "$f" "$backup/"; fi
done
portal_only=no
if [[ -f "$backup/unified.py" && -f "$backup/lan" ]] &&
   grep -q unified.py "$backup/cupslink.service" &&
   cmp -s "$backup/cupsd.conf" "$backup/candidate" &&
   cmp -s "$backup/lan" "$backup/new-lan" &&
   /usr/bin/python3 -c 'from admin import aliases; from retire_alias import QUEUE,ALIAS; import sys; sys.exit(int(aliases().get(QUEUE)==ALIAS))'; then
    portal_only=yes
    echo "Alleen CUPSLink bijwerken. CUPS blijft actief."
fi
check_queue(){
/usr/bin/python3 - "$state/jobs.db" "$queue" "$backup/waiting.json" "$portal_only" <<'PY'
import sqlite3,sys,cups,json
from pathlib import Path
d=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True)
if d.execute("PRAGMA quick_check").fetchone()[0]!='ok': sys.exit('Databasecontrole mislukt.')
c=cups.Connection(host='/run/cups/cups.sock')
from switch_port import check_jobs
waiting=check_jobs(c,sys.argv[2],portal_only=sys.argv[4]=='yes')
record=Path(sys.argv[3])
previous=set(json.loads(record.read_text())) if record.exists() else set()
record.write_text(json.dumps(sorted(waiting|previous)))
active=[(i,state) for i,state,cid,q in d.execute("SELECT id,state,cid,queue FROM jobs WHERE state IN ('Overdracht','Bij CUPS','Controle')")
        if not (state=='Bij CUPS' and cid in waiting and q==sys.argv[2])]
if active: sys.exit('Controleer in CUPSLink → Wachtrij → Actief · '+', '.join(f'#{i} {state}' for i,state in active))
q=c.getPrinters().get(sys.argv[2],{})
if not q.get('printer-is-shared') or not q.get('device-uri','').startswith('usb://EPSON/'):
    sys.exit('Controleer eerst de gedeelde USB-wachtrij van de Epson.')
print('Historische CUPS-records behouden:',d.execute('SELECT count(*) FROM cups_archive').fetchone()[0])
PY
}
check_queue
cups_changed=no
rollback(){
    result=$?
    trap - EXIT
    echo "Update afgebroken. Terugzetten van $backup"
    bash ./restore-631.sh "$backup" "$cups_changed"
    exit "$result"
}
trap rollback EXIT
systemctl stop cupslink.service 2>/dev/null || [[ ${1:-} == --initial ]]
cp -a "$state" "$backup/"
check_queue
cmp /etc/cups/cupsd.conf "$backup/cupsd.conf"
install -m 644 app.py admin.py index.html ipp_bridge.py unified.py /opt/cupslink/
install -m 644 cupslink.service /etc/systemd/system/cupslink.service
install -m 640 -g cupslink "$backup/new-lan" /etc/cupslink/lan
name=$(/usr/bin/python3 -c 'import dbus; print(dbus.Interface(dbus.SystemBus().get_object("org.freedesktop.Avahi","/"),"org.freedesktop.Avahi.Server").GetHostNameFqdn())')
bash ./certificate.sh /etc/cupslink "$addr" "$name"
(cd /opt/cupslink && runuser -u cupslink -- env STATE_DIRECTORY="$state" /usr/bin/python3 -c 'import unified,dbus; print(list(unified.app.connection().getPrinters()))')
systemctl daemon-reload
if [[ $portal_only == yes ]]; then
    cmp "$backup/candidate" /etc/cups/cupsd.conf
elif ! cmp -s "$backup/candidate" /etc/cups/cupsd.conf; then
    cmp /etc/cups/cupsd.conf "$backup/cupsd.conf"
    check_queue
    cups_changed=yes
    cp -a "$backup/candidate" /etc/cups/cupsd.conf
    systemctl restart cups.service
fi
/usr/bin/python3 - "$queue" "$backup/waiting.json" <<'PYTHON'
import cups,json,sys
from switch_port import verify_jobs
from pathlib import Path
verify_jobs(cups.Connection(host='/run/cups/cups.sock'),sys.argv[1],json.loads(Path(sys.argv[2]).read_text()))
PYTHON
/usr/bin/python3 -c 'import admin,sys; admin.draft(sys.argv[1])' "$queue" || echo 'Concept niet toegevoegd. De rest van de update gaat door.'
systemctl start cupslink.service
/usr/bin/python3 switch_port.py check "$addr" "$queue"
systemctl is-active --quiet cupslink.service
if (cd /opt/cupslink && runuser -u cupslink -- env STATE_DIRECTORY="$state" PRINT_ANNOUNCE="$(sed -n 's/^PRINT_ANNOUNCE=//p' /etc/cupslink/lan)" /usr/bin/python3 -c '
import app,os,sys
with app.db() as d: sys.exit(0 if app.get(d,"announce",os.environ["PRINT_ANNOUNCE"])=="1" else 42)
'); then
    found=no
    for attempt in 1 2 3; do
        entries=$(timeout 8 ippfind -T 3 _ipp._tcp _ipps._tcp --local --print || true)
        matches=$(grep -F ":8631/printers/$queue" <<<"$entries" || true)
        if grep -q '^ipp://' <<<"$matches" && grep -q '^ipps://' <<<"$matches"; then
            echo "$matches"
            found=yes
            break
        fi
        sleep 2
    done
    [[ $found == yes ]] || { echo "Lokale DNS-SD-controle mislukt. Controleer Avahi."; journalctl -u cupslink -n 10 --no-pager; exit 1; }
else
    [[ $? == 42 ]] || exit 1
    echo "Automatische detectie blijft uit."
fi
if [[ $portal_only == no ]]; then /usr/bin/python3 retire_alias.py retire "$backup"; fi
/usr/bin/python3 - "$state/jobs.db" <<'PY'
import sqlite3,sys
with sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True) as db:
    db.execute('SELECT queue,cid,created,title,priority FROM ipp_titles LIMIT 0')
    db.execute('SELECT queue,cid,created,ip,hostname,custom_title,custom_device FROM ipp_sources LIMIT 0')
print('Registratie van documentnamen en apparaten beschikbaar voor nieuwe IPP-opdrachten.')
PY
if ! grep -q unified.py "$backup/cupslink.service" 2>/dev/null || [[ ! -e /var/backups/cupslink-before-8631 ]]; then
    ln -sfn "$backup" /var/backups/cupslink-before-8631
fi
trap - EXIT
echo "CUPSLink 0.2.16 actief · https://$addr:8631 · ipp://$addr:8631/printers/$queue"
echo "Herstel van deze update met sudo bash restore-631.sh $backup"
