#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Gebruik sudo bash update-history.sh'; exit 1; }
systemctl is-active --quiet cupslink.service
state=/var/lib/cupslink
[[ -s $state/jobs.db && -f /opt/cupslink/app.py ]]
umask 077
backup=$(mktemp -d /var/backups/cupslink-XXXXXXXX)
echo "Back-up in $backup"
systemctl stop cupslink.service
trap 'systemctl start cupslink.service' EXIT
cp -a "$state" /opt/cupslink/app.py /opt/cupslink/index.html "$backup/"
python3 - "$state/jobs.db" <<'PY'
import sqlite3,sys
d=sqlite3.connect(sys.argv[1])
if d.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('Overdracht','Bij CUPS','Controle')").fetchone()[0]:
    sys.exit("Controleer eerst de actieve CUPSLink-opdracht en probeer dan opnieuw.")
PY
rollback(){
    cp -a "$backup/app.py" "$backup/index.html" /opt/cupslink/
    echo 'Vorige appbestanden teruggezet. De bestaande wachtrij is behouden.'
}
trap rollback ERR
install -m 644 app.py index.html /opt/cupslink/
cd /opt/cupslink
runuser -u cupslink -- env STATE_DIRECTORY="$state" /usr/bin/python3 - <<'PY'
import app,subprocess
with app.db() as d:
    app.printer=app.get(d,'queue') or app.printer
queue=app.printer
lines=subprocess.check_output(['lpstat','-W','completed','-o',queue],text=True).splitlines()
expected={int(s.split()[0].rsplit('-',1)[1]) for s in lines if s.startswith(queue+'-')}
if not expected: raise SystemExit('Geen afgesloten opdrachten gevonden via lpstat.')
jobs=app.migration_jobs(app.connection(),expected)
n=app.archive_jobs(jobs)
with app.db() as d:
    found={r[0] for r in d.execute('SELECT cid FROM cups_archive WHERE queue=?',(queue,))}
    matched=d.execute('SELECT COUNT(*) FROM cups_archive a JOIN jobs j ON j.id=a.local_id WHERE a.queue=?',(queue,)).fetchone()[0]
    print('CUPS-historie:',n,'| gekoppeld aan CUPSLink:',matched,'| apart in archief:',len(app.archived(d)))
    if n!=len(expected) or expected-found:
        raise SystemExit('Controle mislukt. Ontbrekende nummers: '+str(sorted(expected-found)))
    print('Alle',len(expected),'zichtbare nummers gecontroleerd.')
PY
trap - ERR
trap - EXIT
if ! systemctl start cupslink.service || ! sleep 3 || ! systemctl is-active --quiet cupslink.service; then
    systemctl stop cupslink.service
    rollback
    systemctl start cupslink.service
    exit 1
fi
echo 'Controleer Historie en maak een testafdruk. De instelling van de CUPS-webinterface is ongewijzigd.'
