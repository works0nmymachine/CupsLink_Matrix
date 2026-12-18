# CUPSLink 0.1.23

## Namen en standaardprinter

Open **Beheer → Printers → Naam wijzigen**. Met **Dezelfde naam gebruiken op het netwerk** volgt de naam in CUPSLink de CUPS-beschrijving. Schakel dit uit om een eigen naam voor CUPSLink te bewaren. De netwerknaam blijft de beschrijving op de CUPS-server (poort 631). Bij netwerkdetectie kan er bijvoorbeeld `@ matrix` achter staan. Controleer de aankondiging bij **Netwerkdetectie**. Een al geïnstalleerde printer kan zijn lokale beschrijving behouden.

Onder **Geavanceerd** staan het vaste IPP-adres en de optionele netwerkalias. Een bestaande alias blijft na de update werken. Een alias kan apart verschijnen bij automatisch zoeken. Verwijder deze alleen als apparaten het korte adres niet meer gebruiken. Gebruik voor nieuwe apparaten het vaste printeradres.

De update wijzigt geen bestaande standaardprinter. De kaart toont of CUPS en CUPSLink dezelfde standaard gebruiken. Kies **Ook standaard op server** of **Standaard voor beide** om ze gelijk te zetten. De keuze geldt voor nieuwe opdrachten. De standaardprinter op een laptop blijft een lokale keuze.

| Instelling | Bereik |
| --- | --- |
| Netwerknaam, locatie en delen | CUPS-server |
| Papierformaat, papiersoort, kwaliteit en kleur | CUPSLink en de CUPS-wachtrij van de Epson. Apparaten kunnen eigen opties meesturen. |
| Schaal als standaard, gasttoegang, bewaartermijn en doorsturen pauzeren | Alleen CUPSLink |
| Afdrukopties in het voorbeeld | Huidige opdracht of selectie |
| Profiel en thema | Huidige browser |

CUPSLink leest de naam, locatie, deelstatus en standaardprinter na een wijziging terug. Voor de Epson controleert de beheerfunctie de opgeslagen driverstandaarden. Bij een afwijking verschijnt een foutmelding. Controleer na een gedeeltelijke wijziging eerst de kaart voordat je opnieuw opslaat.

## Printers en opdrachten

Een actieve netwerkalias die alleen naar de gekoppelde printer verwijst, verschijnt op dezelfde kaart. De server kan beide namen blijven aankondigen. Onder Historie staan lopende opdrachten boven de afgeronde taken. Een printerfilter kan opdrachten van andere printers verbergen. Controleer bij ontbrekende opdrachten ook de wachtrij van het verzendende apparaat.

## Automatisch vinden op het lokale netwerk

Open als beheerder **Beheer → Printers → Netwerkdetectie**. Een update wijzigt de netwerktoegang en aankondigingen niet automatisch.

1. Controleer bij **Configureren** de printernaam, locatie en het delen via CUPS. De printernaam kan met een servernaam worden aangevuld. De netwerkalias is een aparte CUPS-groep. Schakel delen alleen uit als bestaande netwerkverbindingen mogen stoppen.
2. Start Avahi als dat nodig is. Deze knop schakelt de systeemdienst ook bij het opstarten in. Installeer bij een ontbrekende dienst op Ubuntu eerst `sudo apt install avahi-daemon`.
3. Controleer alle gedeelde printers en groepen voordat je **Aankondigen aanzetten** kiest. De server gebruikt DNS-SD via mDNS op de lokale netwerken waarop Avahi en CUPS actief zijn. Aan gebruikt `Browsing Yes` en `BrowseLocalProtocols dnssd`. Uit gebruikt `BrowseLocalProtocols none` en laat Avahi voor andere diensten draaien. CUPSLink wijzigt geen firewallregels en opent de CUPS-webinterface niet.
4. Kies **Opnieuw controleren** om de lokale IPP- en IPPS-aankondigingen voor de exacte wachtrij op te vragen. Test ook vanaf de laptop.

Op Fedora kun je met `sudo dnf install avahi-tools` de hulpmiddelen installeren. Voer daarna uit:

```bash
avahi-browse -rt _ipp._tcp
avahi-browse -rt _ipps._tcp
lpstat -h 192.168.2.24:631 -p -c
```

Zoek bij de juiste server naar `rp=printers/EPSON_XP-322_323_325_Series`. Werkt lpstat wel en zie je geen aankondiging, controleer dan Avahi op beide machines, de wifi-isolatie en mDNS (UDP 5353). mDNS blijft doorgaans binnen hetzelfde netwerksegment. Controleer bij een mislukte lpstat-test het serveradres, delen en TCP 631. Gebruik geen port forwarding. Een gevonden printer kan nog steeds een afdrukstoring hebben.

## Afdrukstatus

Overzicht, Printen en Beheer tonen een rode waarschuwing bij een blokkade. Bij een mislukte meting blijft de laatste fout zichtbaar met de meettijd. Controleer de printer, verhelp de fout en kies **Inkt opnieuw uitlezen**. Controleer de wachtrij voordat je een bestand opnieuw verstuurt.

## Een laptop verbinden

Gebruik op Linux het vaste adres met `/printers/` voor Connection. De lokale naam mag afwijken. Kies bij **Printer Driver** in KDE rechtsonder **Use IPP Everywhere™**. Sla geen vergelijkbaar Epson-model op. Controleer bij problemen het IPP-adres en de bereikbaarheid van de server op poort 631.

Open Overzicht → Laptop verbinden of Beheer → Printers → Laptop verbinden. Gebruik het IPP-adres van de server op poort 631. Kies Windows 11 of 10, macOS of de sectie voor Fedora, Ubuntu, Debian, Linux Mint, Arch Linux/Manjaro of openSUSE. In Windows kun je het getoonde HTTP-adres in de printerwizard plakken. Op Linux kun je een opdracht uit het venster kopiëren. Op de Mac kies je IP en IPP en neem je adres en wachtrij afzonderlijk over. Controleer eerst of de printer al bestaat. Rechtstreekse IPP-afdrukken gaan via CUPS en gebruiken de bestaande CUPS-regels voor herhalingen.

Klik in **Beheer → Printers** naast de titel op **Naam wijzigen**. Vul de printernaam en eventueel de netwerkalias in. Controleer het voorgestelde adres en klik op Opslaan. De naam van een eerder op de laptop geïnstalleerde printer kan lokaal afwijken. Een korte verbindingsnaam is optioneel. CUPSLink maakt hiervoor op de server een gedeelde CUPS-klasse met alleen die printer. Dit maakt mogelijk ook een extra naam zichtbaar via netwerkdetectie. Installeer op de laptop één adres per printer. Het oorspronkelijke adres blijft werken. Bij wijziging of verwijdering vervalt het oude korte adres. Controleer dat niemand via dat adres print. De instellingen staan in /etc/cupslink/connections.json. CUPSLink past geen systeembrede hostnaam aan.

Bij een verdwenen USB-poort zoekt CUPSLink na minimaal acht seconden opnieuw naar de XP-322. Er volgt maximaal één extra poging per aanvraag, alleen bij een vrije wachtrij. De laatste meting is geen actuele controle van de cartridges. Als de fout blijft optreden, controleer op de server tijdens de fout:

```bash
lsusb -d 04b8:08bf
ls -l /dev/usb/lp*
lpstat -t
sudo journalctl -k --since "10 minutes ago" --no-pager | grep -Ei 'usblp|usb disconnect|reset .*USB|epson'
```

Ontbreekt de Epson in lsusb, controleer dan voeding en kabel. Is de Epson zichtbaar maar ontbreekt de printerpoort, wacht tot de printopdracht is afgerond en controleer opnieuw. Herstart de printer alleen bij een vrije wachtrij.

## Printer toevoegen

Ga als beheerder naar **Beheer → Printers → Printer toevoegen**. Kies een gevonden USB- of IPP-printer of voer zelf het lokale IPv4-adres, de hostnaam of een IPP(S)-URI in. Een los adres krijgt standaard het pad `/ipp/print`. Gebruik voor een ander pad de volledige URI uit de printerhandleiding. De server accepteert particuliere IPv4-netwerken en poorten 631 en 443.

1. Klik op **Verbinding testen**. Voor USB controleert CUPSLink of CUPS het apparaat ziet. Voor IPP vraagt de app de printerkenmerken op. Dit verbruikt geen papier.
2. Geef de wachtrij een unieke naam. Wijzig de naam via **Naam wijzigen** en de locatie via **Configureren**. De technische naam blijft behouden voor de koppeling met bestaande opdrachten. Gebruik voor de oorspronkelijke Epson de bestaande wachtrij.
3. Kies IPP Everywhere bij een compatibele netwerkprinter of zoek een geïnstalleerde driver op modelnummer. Zet delen alleen aan als andere apparaten de wachtrij via CUPS mogen gebruiken. Dit staat los van gasttoegang tot het portaal.
4. Kies **Toevoegen**. Controleer de nieuwe kaart en gebruik **Testpagina** voor één echte afdruk. De ster wijzigt de standaard voor nieuwe opdrachten in CUPSLink en op de CUPS-server.

Onder **Diagnose en geavanceerde instellingen** staan de driver, het adres, de wachtrij en de optie om de wachtrij te verwijderen. Controleer voor verwijdering dat er geen actieve opdrachten zijn en voorkom dat andere apparaten tijdens de wijziging nieuwe opdrachten indienen. Opgeslagen historie blijft bestaan. Een andere printer kiezen maakt de Epson niet fysiek los van USB.

## Als het niet werkt

- **Geen knop** — Meld je aan als beheerder en vernieuw de pagina. Controleer bij Instellingen of versie 0.1.23 actief is.
- **Geen USB-apparaat** — Controleer voeding en kabel. Wacht tot de wachtrij vrij is en vergelijk `lsusb` met `sudo lpinfo --include-schemes usb -v`. Alleen USB-apparaten die CUPS herkent zijn selecteerbaar. Als de printer IPP-over-USB gebruikt, kan hij als netwerkprinter verschijnen.
- **Geen netwerkprinter** — Controleer `systemctl is-active avahi-daemon` en `ippfind -T 5`. Test het lokale adres van de fysieke printer handmatig. Controleer IPP op de printer zelf en het netwerk tussen printer en Ubuntu. Gebruik geen gastwifi met apparaatisolatie.
- **Geen driver** — Zoek met `lpinfo -m | grep -i epson` of vervang epson door het juiste merk. Installeer de bijpassende Ubuntu-driver en open het formulier opnieuw. Gebruik geen willekeurig ander model.
- **Geen afdruk** — Controleer `lpstat -t`, papier, cartridges en het printerdisplay. Kijk eerst bij Wachtrij en Historie of de opdracht nog loopt. Herhaal een onzekere afdruk niet blind.
- **Time-out bij opslaan** — Vernieuw de pagina en controleer met `lpstat -v` of CUPS de printer toch heeft aangemaakt voordat je opnieuw probeert.
- **Portal of beheerfunctie onbereikbaar** — Voer op de Ubuntu-server uit

```bash
systemctl status cupslink cupslink-admin.socket cups --no-pager
sudo journalctl -u cupslink -u 'cupslink-admin@*' -n 40 --no-pager
sudo tail -30 /var/log/cups/error_log
```

Als CUPSLink of de beheersocket gestopt is, start de ontbrekende dienst met `sudo systemctl start cupslink-admin.socket cupslink.service`. Bij een mislukte update staat het pad naar de back-up in de terminal. Controleer het versienummer en de logs. Deel geen wachtwoorden, certificaatsleutels of privé-documentnamen.

## Bijwerken vanaf 0.1.12 t/m 0.1.16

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
