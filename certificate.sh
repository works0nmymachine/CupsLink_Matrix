#!/bin/bash
# Devices that find the printer with Avahi connect to matrix.local. CUPS refuses a
# certificate without that name and pauses the queue ("Credentials are invalid").
# CUPS also refuses a new certificate that expires before the one it remembers. The
# certificate of Ubuntu's own cupsd, used before CUPSLink, is valid for 10 years.
# Usage: certificate.sh DIRECTORY ADDRESS HOSTNAME.local
set -euo pipefail
cert=$1/server.crt
key=$1/server.key
addr=$2
name=$3
[[ "$name" =~ ^[A-Za-z0-9-]+\.local$ ]] || { echo "Certificaat ongewijzigd. Onbekende hostnaam $name"; exit 0; }
names=$(openssl x509 -in "$cert" -noout -ext subjectAltName 2>/dev/null | tr -d ' ' | tr ',' '\n' || true)
if grep -Fxq "DNS:$name" <<<"$names" && grep -Fxq "IPAddress:$addr" <<<"$names" && openssl x509 -in "$cert" -noout -checkend $((900*86400)) >/dev/null; then exit 0; fi
if [[ $(openssl x509 -in "$cert" -noout -subject -nameopt RFC2253) != 'subject=CN=CUPSLink' ]]; then
    echo "Eigen certificaat ongewijzigd. Controleer of $name erin staat en of het nog geldig is."
    exit 0
fi
# Keep the key. A new file replaces the certificate only when openssl succeeds.
new=$(mktemp "$1/server.crt.XXXXXXXX")
trap 'rm -f "$new"' EXIT
openssl req -x509 -new -key "$key" -days 3700 -out "$new" -subj '/CN=CUPSLink' -addext "subjectAltName=DNS:$name,DNS:${name%.local},IP:$addr"
chmod 644 "$new"
mv "$new" "$cert"
echo "Nieuw certificaat voor $name en $addr. Browsers vragen één keer opnieuw om bevestiging."
openssl x509 -in "$cert" -noout -fingerprint -sha256
