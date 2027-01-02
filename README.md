# CUPSLink 0.2.20

## Eén netwerkpoort voor Matrix

Open [CUPSLink](http://192.168.2.24:8631/). Via HTTP gaan je wachtwoord en documenten onversleuteld over het lokale netwerk. HTTPS blijft werken op hetzelfde adres met `https://`. Gebruik voor de Epson `ipp://192.168.2.24:8631/printers/EPSON_XP-322_323_325_Series`. IPPS gebruikt hetzelfde pad met `ipps://` en vereist vertrouwen in het servercertificaat. Het meegeleverde zelfondertekende certificaat geldt voor het ingestelde IP-adres en voor `matrix.local`. `update-portal.sh` vernieuwt het als de naam ontbreekt of als het binnen 900 dagen verloopt. Het geldt ruim 10 jaar, want een laptop weigert een certificaat dat eerder verloopt dan het oude certificaat van CUPS dat hij heeft onthouden. Apple-apparaten kunnen zo'n lange geldigheid weigeren. Gebruik daar `http://` en `ipp://`. Een eigen certificaat blijft staan.

Staat de wachtrij op een laptop op pauze met **Credentials are invalid**? Dan miste de naam in het certificaat. Werk CUPSLink bij en hervat de wachtrij op de laptop.

CUPSLink neemt HTTP, HTTPS, IPP, IPPS en DNS-SD over. De Ubuntu-versie van CUPS blijft als interne dienst draaien via `/run/cups/cups.sock`. Zo blijven de bestaande wachtrijen, filters, ESC/P-R-driver en USB-aansturing in gebruik. De integratie volgt de afhandeling in [OpenPrinting CUPS 2.4.7](https://github.com/OpenPrinting/cups/tree/v2.4.7/scheduler) in client.c, ipp.c, listen.c en dirsvc.c. Ubuntu blijft verantwoordelijk voor updates van het CUPS-pakket.

## Bestaande installatie op Matrix bijwerken

Als CUPS en het LAN al op de geïntegreerde versie staan en de oude alias is opgeruimd, kan de update alleen CUPSLink herstarten. Een Epson-opdracht die CUPS al verwerkt met job-printing mag daarbij doorlopen. Tijdens die korte onderbreking is de webpagina offline en kan een laptop de status van een bestaande netwerkopdracht kwijtraken. Controleer de wachtrij voordat je opnieuw afdrukt. Bij een wijziging van de CUPS-configuratie blijft een lopende afdruk de overstap blokkeren.

Plan een rustig moment. Controleer met `lpstat -o` op de server of er nog opdrachten openstaan. Zorg dat niemand print tijdens de overstap. Voer op **conductor@matrix** uit

```bash
cd ~/docker/cupslink
git pull --ff-only && sudo bash update-portal.sh
```

Het script verwacht een gedeelde USB-wachtrij EPSON_XP-322_323_325_Series en een bestaande CUPSLink-database met cups_archive. Wachtende taken op de fysieke Epson blijven in CUPS. Na de overstap controleert het script hun oorspronkelijke taaknummers en de inhoud van de geserveerde webpagina. Het bewaart de configuratie, app en data onder /var/backups, controleert de nieuwe configuratie en herstart beide diensten. TCP 631 gaat uit. De firewallregels blijven ongewijzigd. Het script test HTTPS en vraagt de printereigenschappen op via IPP en IPPS zonder papier te verbruiken. Bij actieve detectie controleert het ook de lokale IPP-aankondiging. Bij mislukte controles tijdens de omschakeling probeert het de vorige configuratie terug te zetten.

Controleer **Beheer → Printers → Netwerkdetectie** en maak vanaf één apparaat één afdruk. Verander bestaande vaste adressen van 631 naar 8631. Installeer geen extra wachtrij als je het adres kunt aanpassen. Een apparaat dat uitsluitend poort 631 ondersteunt kan de nieuwe ingang niet gebruiken. Werkt de overstap niet, voer dan vanuit dezelfde map op Matrix uit

```bash
sudo bash restore-631.sh
```

Dit herstelt de configuratie en programmabestanden van vóór de overstap en behoudt de actuele database. Gebruik voor het terugdraaien van één specifieke update het back-uppad dat het script afdrukt. Controleer vervolgens `lpstat -t` en de oude adressen. Het herstel wijzigt geen laptopinstellingen.

### Toegang en grenzen

Gebruik uitsluitend op een vertrouwd privé-IPv4-subnet. Elk apparaat op dat subnet kan zonder webaccount naar gedeelde printers printen. Gewoon IPP verzendt documenten onversleuteld. De eerdere CUPS-netwerkregels zien een lokale verbinding en beperken afzonderlijke netwerkgebruikers niet meer. Deel alleen printers die voor het hele subnet bestemd zijn. Laat TCP 8631 alleen vanaf het thuisnetwerk toe. Publiceer de dienst nooit op internet.

De IPP-ingang accepteert Print-Job, Validate-Job, Create-Job, Send-Document, Cancel-Job, Get-Job-Attributes en Get-Printer-Attributes. Maximaal vier gelijktijdige verzoeken van elk 128 MiB. Vervolgacties vereisen hetzelfde bron-IP en een recente taak in het procesgeheugen (maximaal 24 uur, vervalt bij herstart). Gebruik voor volledig wachtrijbeheer de webinterface of lokaal lpstat op de server. Deze versie ondersteunt geen externe CUPS-beheeropdrachten, Get-Jobs, HTTP Upgrade naar TLS of algemene CUPS-serverdetectie via lpstat -h. Sommige clients kunnen daardoor beperkingen hebben.

Onder **Beheer → Printers → Diagnose en geavanceerde instellingen** staan de kopieerbare IPP-, IPPS- en Windows-adressen per gedeelde printer. **Delen wijzigen** opent de bestaande printerconfiguratie. Bij een afgebroken migratie blijft de oude interface met poort 631 actief. Controleer de gemelde taaknummers op Matrix, laat de opdrachten afronden en start de update opnieuw.

## Namen en standaardprinter

Open **Beheer → Printers → Naam wijzigen**. De printernaam in CUPS geldt ook voor CUPSLink en netwerkdetectie. Een eerder ingestelde lokale CUPSLink-naam wordt genegeerd. Fedora kan de servernaam toevoegen, bijvoorbeeld `@ matrix`. Bestaande lokale wachtrijen op laptops behouden hun eigen naam. De technische wachtrijnaam en het vaste IPP-pad blijven gelijk.

De update verwijdert na de verbindingscontroles de oude CUPS-groep `EPSON_XP-322_TheoMajoWifi` als connections.json deze aan de USB-Epson koppelt, de Epson het enige lid is, de groep gereed is en geen serverstandaard is. Tijdens de oorspronkelijke migratie blokkeren lopende afdrukken, onvolledige overdrachten en openstaande taken op de groep de overstap. De back-up bevat de oorspronkelijke koppeling en gegevens om de groep opnieuw aan te maken. Oudere historie wordt onder de Epson getoond. Gebruik voor apparaten die nog naar `/classes/EPSON_XP-322_TheoMajoWifi` verwijzen het vaste printeradres bovenaan. Via CUPSLink kun je geen nieuwe aliassen aanmaken.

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

Onder Historie staan lopende opdrachten boven de afgeronde taken. De afgeronde taken staan per dag in een tabel. De printernaam staat er alleen bij als er meer dan één printer is. Een printerfilter kan opdrachten van andere printers verbergen. Controleer bij ontbrekende opdrachten ook de wachtrij van het verzendende apparaat.

## Testpagina en afdrukkwaliteit

Kies als beheerder **Printen → Testpagina printen**. De pagina gaat direct naar CUPS met de standaardinstellingen van de gekozen printer.

De Epson-driver kent bij gewoon papier, mat papier, ultraglanzend fotopapier en enveloppen twee kwaliteiten. Glanzend en halfglanzend fotopapier hebben er drie. CUPSLink biedt ze allemaal aan bij Printopties.

Voor gewoon papier voegt CUPSLink daar **Concept (snelst)** aan toe. Epson laat die stand weg uit het PPD-bestand van de XP-322, maar de driver kent hem wel. Opdrachten uit CUPSLink sturen Concept direct mee. Om Concept als standaard voor de wachtrij te kunnen kiezen, zet `update-portal.sh` één regel in het PPD-bestand. Na een update van `printer-driver-escpr` kan die regel weg zijn. Draai dan `sudo bash update-portal.sh` opnieuw.

Kies voor grote documenten Concept bij Printopties. Kies Concept bij de standaardinstellingen om ook telefoons en laptops sneller te laten printen.

## Automatisch vinden op het lokale netwerk

Open **Beheer → Printers → Netwerkdetectie**. Zet aankondigen aan en controleer na 15 seconden opnieuw. Avahi gebruikt UDP 5353 op de gekozen LAN-interface. Controleer op Matrix met `ippfind -T 5 _ipp._tcp --local --print` of het printerpad op 8631 staat. Controleer op Fedora met `avahi-browse -rt _ipp._tcp` en `getent hosts matrix.local` of de laptop de aankondiging ontvangt en de naam kan opzoeken. Gebruik bij een time-out het vaste adres hierboven. Gastwifi of geblokkeerd multicastverkeer kan de detectie verhinderen.

### Dezelfde printer meermaals in Fedora

CUPSLink vermeldt op IPP en IPPS hetzelfde printerpad, de UUID indien beschikbaar en het CUPS-veld `printer-type`. De [driverless-backend](https://github.com/OpenPrinting/cups-filters/blob/master/utils/driverless.c) kan daarmee een gedeelde wachtrij herkennen. Controleer met `avahi-browse -rt _ipp._tcp` en `avahi-browse -rt _ipps._tcp` op de laptop. Meerdere regels voor wifi, ethernet en beide protocollen zijn normaal. Een oude naam met een time-out kan uit de lokale cache komen. Sluit de printerinstellingen en herstart zo nodig Avahi op de laptop met `sudo systemctl restart avahi-daemon`. Dit onderbreekt lokale netwerkdetectie kort. Controleer met `lpstat -v` welke wachtrijen lokaal zijn opgeslagen. Controleer lopende taken met `lpstat -o` en test eerst de gewenste wachtrij voordat je duplicaten verwijdert.

## Netwerkopdrachten beheren

**Wachtrij → Actief** haalt de actuele CUPS-lijst elke zes seconden automatisch op zolang de pagina zichtbaar is. Het getal achter Wachtrij in het menu telt alle actieve opdrachten van alle printers. Gebruik **Verversen** bij Netwerkopdrachten, Actief of Historie om de lijst direct op te vragen. De knop verstuurt geen documenten en vraagt geen inktmeting aan. Als beheerder kun je bij een actieve netwerkopdracht **Annuleren** kiezen. Controleer het CUPS-nummer en de printer voordat je bevestigt. Reeds verstuurde pagina’s kunnen nog uit de printer komen. De volgende opdracht kan direct starten. Wil je beide opdrachten stoppen, annuleer dan eerst de wachtende taak. De historie blijft beschikbaar. Wacht bij een inktstoring tot de printer vrij is en kies daarna **Inkt opnieuw uitlezen**.

## Documentnamen bij netwerkopdrachten

CUPSLink leest bij nieuwe netwerkopdrachten op 8631 de meegestuurde documentnaam of opdrachttitel. Zonder bruikbare titel ziet de beheerder **Documentnaam onbekend**. CUPSLink slaat het bron-IP op en vraagt op de achtergrond de hostnaam op. Die kan afwijken van de naam op de telefoon. Bij een printserver als tussenstation zie je dat tussenstation. De naam is geen identiteitsbewijs.

Je kunt in **Historie** zoeken op naam of IP-adres. Het log bij **Gebeurtenissen** kan documentnamen, apparaatnamen en IP-adressen bevatten. Controleer het voordat je het deelt. Deze gegevens zijn alleen voor beheerders zichtbaar en worden een jaar bewaard, waarvan 30 dagen in Gebeurtenissen. CUPSLink bewaart hiervoor geen tweede exemplaar van het document. Namen die je in 0.2.10 of 0.2.11 zelf hebt ingevuld blijven zichtbaar.

## Afdrukstatus

CUPSLink controleert de printer automatisch. Overzicht en Beheer tonen wanneer de Epson voor het laatst is gecontroleerd en voor het laatst via USB verbonden was. Is alleen de USB-verbinding van de Epson weg, dan staat hij waarschijnlijk uit en verschijnt een rustige melding. Rood blijft voor fouten zoals vastgelopen papier, een lege cartridge of een gestopte wachtrij. Een mislukte inktmeting blokkeert het printen niet en geeft een neutrale melding. Tijdens het printen kan de Epson niet worden uitgelezen en blijft die melding weg.

Overzicht, Printen en Beheer tonen een rode waarschuwing bij een blokkade. Bij een mislukte meting blijft de laatste fout zichtbaar met de meettijd. Controleer de printer, verhelp de fout en kies **Inkt opnieuw uitlezen**. Controleer de wachtrij voordat je een bestand opnieuw verstuurt.

## Android

Open Afdrukken in de telefooninstellingen en activeer de standaard afdrukservice. Laat alternatieve Epson-printservices tijdelijk uit tijdens de test. Bij handmatig toevoegen gebruik je bij voorkeur het volledige adres uit **Apparaat verbinden → Android**. Als je telefoon alleen host en poort vraagt, probeer dan `192.168.2.24:8631`. De server ondersteunt ook `/ipp/print` zodra de USB-Epson de enige gedeelde printer is. Dit is een extra pad naar dezelfde wachtrij en heeft geen eigen aankondiging. Een veld dat alleen een IP-adres accepteert kan een andere poort proberen.

Bij **Blocked · Not encrypted** laat je de beveiliging aan. Gebruik indien mogelijk `ipps://192.168.2.24:8631/printers/EPSON_XP-322_323_325_Series`. Bij een gewone IPP-opvraag biedt CUPSLink eerst IPPS aan. Een IPPS-opvraag geeft alleen het beveiligde adres terug. De telefoon bepaalt welke verbinding hij kiest. Sommige toestellen weigeren een zelfondertekend certificaat. Controleer de SHA-256-vingerafdruk op Matrix met `sudo openssl x509 -in /etc/cupslink/server.crt -noout -fingerprint -sha256`. Controleer de wachtrij voordat je opnieuw afdrukt.

Open als beheerder **Netwerkdetectie → Opnieuw controleren** om de laatste acht IPP-verzoeken van andere apparaten binnen tien minuten te bekijken. Deze diagnose bewaart in het werkgeheugen maximaal 32 meldingen met tijdstip, IP-adres, protocol, printerpad, bewerking en resultaat. Een afgebroken TLS-verbinding kan van de browser of de afdrukservice komen. Printergegevens ophalen is nog geen afdruk. Een lege lijst betekent dat er geen geregistreerd verzoek is, ook mogelijk bij een afgebroken TLS-verbinding. Controleer wifi, de ingeschakelde afdrukservice en het adres. De diagnose registreert geen mDNS-verkeer of documentinhoud.

## Een laptop verbinden

Gebruik op Linux het vaste adres met `/printers/` voor Connection. De lokale naam mag afwijken. Kies bij **Printer Driver** in KDE rechtsonder **Use IPP Everywhere™**. Sla geen vergelijkbaar Epson-model op. Controleer bij problemen het IPP-adres en de bereikbaarheid van de server op poort 8631.

Open Overzicht → Apparaat verbinden of Beheer → Printers → Apparaat verbinden. Gebruik het IPP-adres van de server op poort 8631. Kies Windows 11 of 10, macOS of de sectie voor Fedora, Ubuntu, Debian, Linux Mint, Arch Linux/Manjaro of openSUSE. In Windows kun je het getoonde HTTP-adres in de printerwizard plakken. Op Linux kun je een opdracht uit het venster kopiëren. Op de Mac kies je IP en IPP en neem je adres en wachtrij afzonderlijk over. Controleer eerst of de printer al bestaat. Rechtstreekse IPP-afdrukken gaan via CUPS en gebruiken de bestaande CUPS-regels voor herhalingen.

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

- **Geen knop** — Meld je aan als beheerder en vernieuw de pagina. Controleer bij Instellingen of versie 0.2.20 actief is.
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

## Installatie

Gebruik een vertrouwd thuisnetwerk. Kies het vaste LAN-adres van de server. Open geen poort naar internet. De installer installeert Ubuntu-pakketten, maakt de systeemgebruiker cupslink en start twee systemd-units. Controleer het script voor installatie.

```bash
git clone https://github.com/works0nmymachine/CupsLink_Matrix.git
cd CupsLink_Matrix
sudo bash install.sh LAN-IP
```

Vervang LAN-IP door het IPv4-adres. Voeg desgewenst --office toe als tweede argument voor LibreOffice. Kies een eigen CUPSLink-wachtwoord van minimaal twaalf tekens. Open de getoonde URL op poort 8631. Controleer de SHA-256-vingerafdruk van het zelfondertekende certificaat via een vertrouwd kanaal voordat je inlogt. Het certificaat is een jaar geldig. Vernieuw het certificaat voor de vervaldatum en controleer de nieuwe vingerafdruk. Het script wijzigt geen firewallregels.

Standaard is aanmelden verplicht. Gastmodus geeft alle bereikbare gasten toegang tot elkaars documenten, historie en lokale wachtrij. Systeemlogs, serverherstel en instellingen blijven voor de beheerder. Gebruik deze modus alleen op een afgeschermd netwerk. De gastmodus heeft geen invloed op rechtstreeks IPP-printen.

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

De laatste opdracht schakelt CUPSLink uit en laat de data staan. Gebruik voor updates update-portal.sh. Eén proces vereist voor de wachtrij.

## Ontwikkeling

Met de dependencies uit install.sh, python3-httpx, curl en Node.js kun je lokaal testen zonder een fysieke printer.

```bash
python3 -m unittest test_app test_unified
node test_ui.js
bash smoke.sh
```

De JavaScript-test controleert de HTML-opbouw van alle pagina's zonder browser. De HTTPS-test gebruikt tijdelijke gegevens. De hardware, systeemhelper, interface op echte apparaten en Office-conversie vereisen aanvullende praktijktests. Het Android-deelmenu is uitgesteld.
