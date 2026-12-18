# CUPSLink 0.1.14

## Bijwerken vanaf 0.1.12 of 0.1.13

Voer in de projectmap `git pull --ff-only && sudo bash update-portal.sh` uit wanneer er geen actieve afdruk is. Het script stopt alleen CUPSLink, maakt een afgeschermde back-up en voegt de printer aan de lokale opdrachten toe. Er is geen nieuwe historie-import nodig. Bestaande opdrachten krijgen de gekoppelde archiefprinter of, als die ontbreekt, de tot nu toe ingestelde printer.

Kies onder Beheer → Printers de standaardprinter voor nieuwe opdrachten. Onder Printen en in de printopties kun je een andere geïnstalleerde CUPS-wachtrij kiezen. De keuze wordt per opdracht bewaard. Een gast met printtoegang kan ook deze wachtrijen gebruiken. Voor andere printers gebruikt CUPSLink de printerstandaarden voor papier en kleur. Het Epson-inktniveau en de USB-controle horen bij de XP-322. Filter Wachtrij en Historie op printer.

Via Overzicht of Beheer → Printers kan de beheerder de Epson opnieuw uitlezen. Bij een eerdere time-out mag dit ook zonder de printer uit te schakelen. De knop wacht maximaal twee minuten op een vrije wachtrij. De getoonde tijd hoort bij de laatste ontvangen status. Er wordt geen USB-reset uitgevoerd.

Lokaal Nederlandstalig printportaal voor Ubuntu Server 24.04 met een bestaande CUPS-wachtrij EPSON_XP-322_323_325_Series en USB-apparaat 04b8:08bf. De app gebruikt FastAPI, SQLite en pycups. CUPS blijft zelfstandig werken. De installatie verandert de printer en cupsd.conf niet.

## Bestaande installatie bijwerken vanaf 0.1.10 of 0.1.11

Voer in de projectmap `git pull --ff-only` en daarna `sudo bash update-history.sh` uit als de wachtrij rustig is. Het script stopt alleen CUPSLink, bewaart de appbestanden en de lokale gegevens in een afgeschermde map onder /var/backups en controleert de zichtbare afgesloten nummers van de geselecteerde printer. De back-up bevat vertrouwelijke documenten en moet je zelf beheren.

De beheerder ziet één lijst op datum. De nieuwe tabel cups_archive bewaart beschikbare metadata van afgesloten CUPS-taken, ook na opschoning bij CUPS. De sleutel bestaat uit wachtrij, CUPS-nummer en aanmaaktijd. Een lokaal ticket heeft voorrang. De originele lokale status en herdrukknop blijven behouden. De synchronisatie draait ongeveer iedere 30 seconden. Bestaande CUPS-privacyregels blijven gelden. Niet meer beschikbare documenten en afgeschermde velden kunnen ontbreken. Er worden geen spoolbestanden geïmporteerd. De metadata in cups_archive blijven voor onbepaalde tijd bewaard, ook als een lokaal document verloopt.

Controleer de aantallen, de laatste opdrachten en een testafdruk. Alleen als je de standaard webpagina op poort 631 wilt uitschakelen, gebruik daarna `sudo cupsctl WebInterface=No`. Herstel met `sudo cupsctl WebInterface=Yes`. Laat cupsd en de IPP-poort beschikbaar.

## Installatie

Gebruik een vertrouwd thuisnetwerk. Kies het vaste LAN-adres van de server. Open geen poort naar internet. De installer installeert Ubuntu-pakketten, maakt de systeemgebruiker cupslink en start twee systemd-units. Controleer het script voor installatie.

```bash
git clone https://github.com/works0nmymachine/CupsLink_Matrix.git
cd CupsLink_Matrix
sudo bash install.sh LAN-IP
```

Vervang LAN-IP door het IPv4-adres. Voeg desgewenst --office toe als tweede argument voor LibreOffice. Kies een eigen CUPSLink-wachtwoord van minimaal twaalf tekens. Open de getoonde HTTPS-URL op poort 8631. Controleer de SHA-256-vingerafdruk van het zelfondertekende certificaat via een vertrouwd kanaal voordat je inlogt. Het certificaat is een jaar geldig. Herhaal de installatie in de laatste week voor vernieuwing. Het script wijzigt geen firewallregels.

Standaard is aanmelden verplicht. Gastmodus geeft alle bereikbare gasten toegang tot elkaars documenten, historie en lokale wachtrij. Systeemlogs, serverherstel en instellingen blijven voor de beheerder. Gebruik deze modus alleen op een afgeschermd netwerk. De bestaande CUPS-interface heeft eigen toegangsregels.

## Eerste afdruk controleren

1. Laat de Epson uit. Kies Printen, upload een kleine PDF en bekijk de pagina's. Kies één exemplaar en plaats het in de wachtrij.
2. Controleer of de status Wacht op printer verschijnt. Een concept vervalt na 24 uur. Bevestigde wachtende taken blijven bewaard.
3. Schakel de Epson in. CUPSLink controleert USB en CUPS elke vijf seconden en stuurt één taak tegelijk door zodra CUPS gereed is. Controleer op papier dat de pagina precies één keer verschijnt.
4. Bij Controle blokkeert doorsturen. Kijk eerst in CUPS en bij de printer. Bij herkenning van het unieke ticket koppelt de app de opdracht automatisch. Sluit de controle alleen af als je weet wat er is gebeurd. Opnieuw maakt een nieuw concept.

CUPSLink vraagt de printerstatus en inktniveaus op met escputil, alleen als CUPS niets verstuurt. Dat gebeurt 40 seconden na het aanzetten (maximaal drie pogingen) en één keer na elke CUPSLink-opdracht, niet in een lus: de Epson stopt na een paar uitlezingen met antwoorden. Geeft hij geen antwoord, dan laat CUPSLink hem met rust tot hij uit en weer aan is gezet. De dienst zit daarvoor in de groep lp. Bij een melding zoals een lege cartridge of papier op verschijnt een waarschuwing en wachten nieuwe opdrachten. Voltooid betekent dat CUPS klaar is en de printer daarna geen fout meldt. Niet geprint betekent dat de printer na verzending een fout meldt. Zo'n opdracht kan na herstel alsnog uit de printer komen. Verstuurd betekent dat de printer geen eindstatus gaf. Met de knop Niet geprint corrigeer je een opdracht zelf. De uitvoer op papier wordt niet gemeten. CUPS kan zelf een fout opnieuw proberen. Rechtstreeks via IPP verzonden taken gebruiken de bestaande CUPS-wachtrij en vallen buiten de lokale uitstelregeling. Via Historie ziet de beheerder ook de gearchiveerde CUPS-opdrachten. Een taak die de server nooit bereikt is alleen op het verzendende apparaat te onderzoeken.

## Bestanden en beheer

PDF, JPEG, PNG, WebP en eenvoudige tekst tot 50 MiB per bestand, tekst tot 500.000 bytes. Het voorbeeld toont het document voor printerinstellingen. Formaat, papiersoort met kwaliteit en kleur gebruiken de namen uit de Epson ESC/P-R-driver. Randloos werkt niet op gewoon papier of enveloppen. Is alleen een kleur leeg, dan biedt een wachtende opdracht Toch in zwart-wit. Dat gebruikt de tijdelijke zwarte modus van Epson op gewoon papier met rand. De printer moet dit zelf toestaan. Beheerders bewaren een standaard met de knop Als standaard. DOCX, XLSX, PPTX en OpenDocument zijn experimenteel en gebruiken LibreOffice in bubblewrap. Bij beperkingen op gebruikersnaamruimten of conversiefouten kun je zelf een PDF exporteren. Schakel systeembeveiliging niet uit. Gebruik alleen vertrouwde bestanden.

Documenten en database staan in /var/lib/cupslink. Bewaar afgedrukte documenten 0, 1, 7 of 30 dagen. Mislukte documenten blijven 30 dagen, historie een jaar en gebeurtenissen 30 dagen. Opruiming loopt elke vijf minuten. Maak een beveiligde back-up als de dienst is gestopt. CUPS heeft eigen bewaartermijnen.

Diagnose toont verbindingswisselingen, CUPS-verzoeken en fouten. De lokale systeemhelper accepteert uitsluitend vaste opdrachten via een Unix-socket. Configuratieherstel verwijdert uitsluitend de losse slotregel JobPrivateValues none na controle en maakt een back-up in /etc/cups. De wijziging wordt bij de volgende CUPS-herstart geladen. De knop voor USB-slaap past power/control van de Epson aan en bewaart de keuze in /etc/udev/rules.d/99-cupslink-usb.rules. Zet USB-slaap uit als de printer verbindingen verliest. Dit is niet de slaapstand van de printer zelf. Herstart Avahi alleen indien nodig omdat andere netwerkdiensten die ook gebruiken.

```bash
systemctl status cupslink cupslink-admin.socket
sudo journalctl -u cupslink -n 50 --no-pager
sudo systemctl disable --now cupslink.service cupslink-admin.socket
```

De laatste opdracht schakelt CUPSLink uit en laat de data staan. Voor updates gebruik je git pull --ff-only en herhaal je de installatie. Eén proces vereist voor de wachtrij.

## Ontwikkeling

Met de dependencies uit install.sh, python3-httpx, curl en Node.js kun je lokaal testen zonder een fysieke printer.

```bash
python3 test_app.py
node test_ui.js
bash smoke.sh
```

De JavaScript-test controleert de HTML-opbouw van alle pagina's zonder browser. De HTTPS-test gebruikt tijdelijke gegevens. De hardware, systeemhelper, interface op echte apparaten en Office-conversie vereisen aanvullende praktijktests. Het Android-deelmenu is uitgesteld.
