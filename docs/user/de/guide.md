# SilkThread – Benutzerhandbuch

> **Entwurf.** SilkThread ist noch nicht veröffentlicht. 0.7 ist die Entwicklungsversion; die erste
> Veröffentlichung wird 0.8.0.

SilkThread verbindet die Bildschirmleser NVDA und Orca über Remotedesktop. Sprache und
Braille der Remotesitzung kommen über den Bildschirmleser des Computers, vor dem Sie
sitzen, mit Ihren Stimmen und Ihrer Braillezeile. Die Tastatur geht an die Sitzung.

Der Remotecomputer heißt hier auch **Server**, der Computer vor Ihnen **Client**.

## Was wo installiert wird

| Sie sitzen vor | Remotecomputer | Auf Ihrem Computer | Auf dem Remotecomputer |
| --- | --- | --- | --- |
| Windows mit NVDA | Windows mit NVDA | SilkThread für NVDA | SilkThread für NVDA |
| Windows mit NVDA | Linux mit Orca | SilkThread für NVDA | SilkThread für Orca, eingehende Sitzungen |
| Linux mit Orca | Windows mit NVDA | SilkThread für Orca, ausgehende Sitzungen | SilkThread für NVDA |
| Linux mit Orca | Linux mit Orca | SilkThread für Orca, ausgehende Sitzungen | SilkThread für Orca, eingehende Sitzungen |

„Ausgehende“ und „eingehende Sitzungen“ sind Funktionen, nach denen der Installer für Orca
fragt. Voraussetzungen: NVDA 2026.3 oder neuer; Orca 52 und Python 3.11 oder neuer. Aktualisieren Sie beide
Seiten gemeinsam: Passen die Versionen nicht zusammen, kommt keine Sprache aus der
Sitzung, und die Ansage nennt beide Versionen.

## SilkThread für NVDA installieren

1. RDAccess und RD Access Orca Mod im Add-on Store von NVDA entfernen oder
   deaktivieren. Von diesen Erweiterungen und SilkThread darf nur eine aktiv sein;
   sonst sagt SilkThread das und bleibt untätig. Einstellungen der alten Erweiterungen
   werden nicht übernommen.
2. `SilkThread-NVDA-<version>.nvda-addon` mit NVDA öffnen und bestätigen.
3. NVDA neu starten.

Die Einstellungsseite von SilkThread nennt die genaue Version. Sagt NVDA beim Installieren eines
Entwicklungsstands, die Version sei anscheinend bereits installiert, antworten Sie mit Ja.

## Orca 52

`orca --version` sagt, welches Orca Sie haben. SilkThread benötigt 52 oder neuer, das noch nicht
veröffentlicht ist. Sobald Ihre Distribution es anbietet, aktualisieren Sie das System. Bis dahin muss
Orca aus dem [Quelltext](https://gitlab.gnome.org/GNOME/orca) gebaut werden.

## SilkThread für Orca installieren

1. Falls Sie Orca Remote haben, entfernen Sie es zuerst: dessen Installer mit `--uninstall`
   ausführen. Einstellungen und Verbindungen werden nicht übernommen.
2. Das System vorbereiten. Debian und Ubuntu: `sudo apt update`. Arch Linux: `sudo pacman -Syu`. RHEL
   und Verwandte: `sudo dnf config-manager --set-enabled crb`. openSUSE und Fedora brauchen nichts.
3. Im grafischen Desktop als der Benutzer, der Orca verwendet, ein Terminal öffnen. Dieser Benutzer
   muss `sudo` verwenden dürfen. In den Ordner mit dem Installer wechseln, zum Beispiel mit
   `cd ~/Downloads`, und ihn ohne `sudo` starten:
   `python3 SilkThread-Orca-<version>.run`

4. Er installiert SilkThread. Dann nennt er zu jeder Funktion, für die etwas fehlt, die Pakete, die er
   installieren würde, und fragt. Antworten Sie mit `j` oder `n` und Eingabe; Eingabe allein bedeutet
   Nein.

   | Funktion | Braucht |
   | --- | --- |
   | Sprache in eingehenden Sitzungen (von einem anderen Computer zu diesem) | Speech Dispatcher 0.12, xrdp |
   | Braille in eingehenden Sitzungen | außerdem BRLTTY mit seinem AT-SPI2-Treiber, die Python-Anbindung von BrlAPI, `silkthread-brltty` |
   | Ausgehende Sitzungen (von diesem Computer zu einem anderen) | FreeRDP 3, `silkthread-freerdp` |

   `sudo` fragt nach Ihrem Passwort, unter openSUSE nach dem von root, wenn nichts anderes eingerichtet ist. Jeder Befehl, der Administratorrechte braucht, wird vor dem Start
   angezeigt, und die Paketverwaltung fragt noch einmal, bevor sie etwas ändert. Die Pakete
   `silkthread-freerdp` und `silkthread-brltty` gehören zu SilkThread. Für openSUSE liegen sie fertig im
   Installer; für andere Systeme baut er sie. Das dauert einige Minuten und installiert einen Compiler
   und weitere Werkzeuge.

5. Am Ende sagt der Installer zu jeder Funktion, ob sie verfügbar ist.
6. Sollen sich andere mit diesem Computer verbinden, muss xrdp eingeschaltet sein. Unter Debian und
   Ubuntu ist es das, sobald es installiert ist, und nimmt an Port 3389 Verbindungen an;
   `sudo systemctl disable --now xrdp` schaltet es aus. Auf anderen Systemen schalten Sie es selbst
   ein: `sudo systemctl enable --now xrdp`. Eine Firewall muss Port 3389 durchlassen.
7. Ab- und wieder anmelden.

Schlägt ein Schritt fehl, nennt der Installer ihn, macht mit den anderen Funktionen weiter und endet mit
einem Fehler. Beheben Sie den Grund und starten Sie `~/.local/bin/silkthread-setup`; es macht mit dem
weiter, was fehlt.

Der Installer legt eine Kopie von sich ab. Damit lässt sich später eine Funktion ergänzen oder
reparieren:

| Befehl | Wirkung |
| --- | --- |
| `~/.local/bin/silkthread-setup` | wie der Installer: fragt nach dem, was noch fehlt |
| … `--check` | sagt nur, was in welcher Version installiert ist, was funktioniert und welche Befehle den Rest ergänzen; ändert nichts |
| … `--uninstall` | entfernt SilkThread und stellt Ihre Spracheinstellungen wieder her; fragt, ob auch die Pakete entfernt werden sollen |
| … `--orca PROGRAMM` | installiert SilkThread auch für ein Orca mit eigenem Programmnamen |
| … `--help` | alle Optionen |

Eine neuere Version wird wie die erste installiert.

**Arch Linux** hat xrdp nur im AUR. Für eingehende Sitzungen bauen Sie es zuerst und starten dann den
Installer:

```sh
sudo pacman -S --needed base-devel git
git clone https://aur.archlinux.org/xrdp.git
git clone https://aur.archlinux.org/xorgxrdp.git
(cd xrdp && makepkg -si)
(cd xorgxrdp && makepkg -si)
```

**RHEL 10** und Verwandte haben kein Paket von xrdp und nur Speech Dispatcher 0.11: Dieser Computer kann
sich mit anderen verbinden, aber nicht umgekehrt.

**Debian und Ubuntu**: Der Brailletreiber wird mit dem Quelltext von BRLTTY gebaut. Der Installer nimmt ihn
aus der Distribution, wenn deren Quellpakete eingeschaltet sind, sonst von brltty.app. Debian 12,
Ubuntu 24.04 und ältere Ausgaben werden nicht unterstützt.

**Andere Distributionen**: Der Installer nennt die fehlenden Programme, die Sie mit Ihrer
Paketverwaltung installieren, und wie die beiden Teile von SilkThread gebaut werden. Paketnamen
können sich seit der Veröffentlichung geändert haben; wird eines nicht gefunden, suchen Sie es mit der
Paketverwaltung. Systeme mit schreibgeschütztem `/usr` wie MicroOS oder Silverblue werden nicht
unterstützt.

SilkThread ist mit openSUSE Leap 16.1 und Tumbleweed getestet. Unter Fedora 44, Debian 13, Ubuntu
26.10, RHEL 10 (Rocky Linux) und Arch Linux wurde nur die Installation erprobt.

## Dieses Handbuch und die Änderungen

Beides liegt auf Ihrem Computer, auf Deutsch, wenn Ihr Screenreader oder Ihre Sitzung deutsch ist,
sonst auf Englisch:

- **NVDA:** NVDA-Menü, Werkzeuge, Store für NVDA-Erweiterungen, installierte Pakete,
  SilkThread für NVDA, Aktionen, Hilfe öffnet dieses Handbuch. „Änderungen öffnen“ auf der
  Einstellungsseite von SilkThread öffnet die Änderungen.
- **Orca:** Die Liste der Remoteverbindungen (Orca+Strg+R) hat die Schaltflächen „Benutzerhandbuch“
  und „Änderungen“.

## Die vier Richtungen

### NVDA zu NVDA, NVDA zu Orca (von Windows aus)

1. In den NVDA-Einstellungen, Kategorie SilkThread, ist „Ausgehende Remotesitzungen“
   eingeschaltet (Standard).
2. Mit der Remotedesktopverbindung (mstsc) wie gewohnt verbinden.
3. Sobald der Bildschirmleser in der Sitzung bereit ist, spricht er über NVDA, und
   Braille erscheint auf der Braillezeile von NVDA. NVDA meldet die Verbindung, wenn
   Benachrichtigungen eingeschaltet sind. Ohne Braillezeile zeigt der Braille-Betrachter
   von NVDA die Ausgabe, auch bei der Einstellung „Keine Braillezeile“. Seine Punkte sind
   die der Sitzung; die Textzeile darunter enthält weiterhin den letzten Text dieses
   Computers.
4. Tasten gehen an die Sitzung, solange das Fenster von mstsc den Fokus hat. Läuft in
   der Sitzung Orca, schaltet Orca+Umschalt+F12 dort auf die lokale Sprache zurück.

Auf einem Windows-Remotecomputer müssen „Eingehende Remotesitzungen“ eingeschaltet
sein; NVDA wechselt dort von selbst zur Remote-Sprachausgabe, wenn „Automatisch zur
Remote-Sprachausgabe wechseln, sobald verfügbar“ eingeschaltet ist.

### Orca zu NVDA, Orca zu Orca (von Linux aus)

1. **Orca+Strg+R** öffnet die Liste der Remoteverbindungen.
2. Eine Verbindung hinzufügen (Name, Computer, Port, Benutzer, Domäne, auf Wunsch „In
   einem Fenster starten“, Passwort). „Zertifikat prüfen“ holt den Fingerabdruck des
   Computers und fragt, ob er übernommen werden soll.
3. Verbindung wählen und Eingabe drücken.
4. Orca sagt den Namen der Sitzung und die Tasten zum Verlassen und Beenden. Danach
   schweigt Orca im Sitzungsfenster, und der Bildschirmleser des Remotecomputers
   spricht über Ihr Orca.

| Taste | Wirkung |
| --- | --- |
| Umschalt+Alt+Bild ab | Sitzung verlassen: das Fenster wird minimiert, Orca spricht wieder lokal. Alt+Tab führt zurück. |
| Umschalt+Alt+Rücktaste | Sitzung beenden. Wirkt in jedem Zustand, auch ohne Sprache. Die Sitzung auf dem Remotecomputer bleibt bestehen wie nach einem Trennen. |
| Umschalt+Alt+Eingabe | Vollbild und Fenster umschalten; bei „Kein Bild“ das Bild ein- oder ausblenden |
| Umschalt+Alt+S | Zustand der Sitzung ansagen |
| Rechte Strg-Taste allein | Tastatur freigeben |

Alle übrigen Tasten gehen an die Sitzung, auch die Bildschirmleser-Taste (Einfügen oder
Feststelltaste). Die ersten vier lassen sich in Orcas Tastenbefehlen ändern.

Eine Sitzung ohne Sprache endet von selbst: bei unpassenden Versionen nach wenigen
Sekunden, sonst nach einer Warnung, wenn der Remotecomputer eine Minute lang keine
Sprache gesendet hat.

## Stimme in der Sitzung

Die Sitzung klingt wie Ihr eigener Bildschirmleser, mit Ihren Stimmen und Werten je
Sprache. Geschwindigkeit, Tonhöhe und Lautstärke auf dem Remotecomputer zählen nur als
Unterschied zu seiner globalen Stimmeinstellung; Orcas Tasten für schneller und langsamer
wirken dort also ebenfalls. Läuft auf dem Remotecomputer NVDA, wirken die Tasten für die
Geschwindigkeit nur mit NVDA auf diesem Computer und nur, wenn Sie hier *Dem Remotecomputer
erlauben, Sprach- und Brailleeinstellungen einschließlich der Stimme zu ändern* einschalten
(ab Werk aus); sie ändern dann die Einstellungen dieses Computers. Satzzeichen und
Großbuchstaben bestimmt der Bildschirmleser des Remotecomputers.

## Einstellungen

### SilkThread für NVDA

NVDA-Menü, Optionen, Einstellungen, Kategorie **SilkThread**.

- **SilkThread aktivieren für**: eingehende Remotesitzungen (dieser Computer ist der
  Remotecomputer), ausgehende Remotesitzungen (dieser Computer verbindet sich).
- **Feststelltaste mit dem Remotecomputer synchronisieren.** Zwischen zwei NVDA wird
  der Zustand in beide Richtungen abgeglichen. Eine Sitzung mit NVDA meldet ihn auch
  einem Orca-Client, der ihm im Fenster folgt und beim Verlassen seinen eigenen Zustand
  wiederherstellt. Bei einer Orca-Sitzung übernimmt NVDA den Zustand
  der Sitzung, wenn Sie ihr Fenster verlassen und wenn sie endet.
- **Eingehend**: *Automatisch zur Remote-Sprachausgabe wechseln, sobald verfügbar*.
- **Ausgehend**:
   - *Dem Remotecomputer erlauben, Sprach- und Brailleeinstellungen einschließlich der
     Stimme zu ändern.* Ein Orca-Server wählt dann unter den Stimmen von NVDA; ohne die
     Erlaubnis spricht die aktuelle Stimme alles.
   - *Unterstützung für ausgehende Remotesitzungen nach dem Beenden von NVDA
     beibehalten.*
   - *Microsoft-Remotedesktop-Unterstützung aktivieren.*
   - *Benachrichtigung über Verbindungsänderungen mit*: aus, Meldungen, Klänge oder
     beides.
   - *Tonhöhenänderung für Sprache vom Remotecomputer (Prozent)*: unterscheidet entfernte
     von lokaler Sprache.
   - *Protokollstufe der Verbindungskomponente*, ihr Protokoll und der Diagnosebericht.

### SilkThread für Orca

In den Orca-Einstellungen bei den Erweiterungen, auf einer Seite:

- **Eingehende Sitzungen** (dieser Computer ist der Remotecomputer): Sprachausgabe des
  verbundenen Computers automatisch verwenden; seine Braillezeile automatisch verwenden;
  Verbindungsänderungen ansagen.
- **Ausgehende Sitzungen** (dieser Computer verbindet sich): was zum Öffnen von Sitzungen
  fehlt, die Bildqualität und ob automatisch wiederverbunden wird.

Die Tasten stehen in Orcas Tastenbefehlen unter SilkThread. Für eingehende Sitzungen gibt es
dort auch Befehle, um die Sprachausgabe des verbundenen Computers zu verwenden, seine
Braillezeile ein- oder auszuschalten und beides anzusagen; von Anfang an hat nur
Orca+Umschalt+F12 (zur lokalen Sprachausgabe wechseln) eine Taste.

Auch Orcas eigene Einstellung für Braille gilt für die Braillezeile des verbundenen
Computers: In einer Sitzung ausgeschaltet, bleibt die Zeile leer; wieder eingeschaltet, zeigt
sie die Sitzung wieder an. Der Befehl für die Braillezeile gibt sie dagegen dem verbundenen
Computer zurück, und SilkThread merkt sich das für spätere Sitzungen. Wer ihn öfter
braucht, gibt ihm eine Taste.

#### Bild der Remotesitzung

Gilt für alle Verbindungen ab der nächsten Sitzung. Sprache, Braille und Tasten ändern
sich nicht.

| Stufe | Wirkung |
| --- | --- |
| Voll (Vorgabe) | Bild wie gewohnt |
| Niedrigste | gröbere Farben, für eine sehende Hilfe lesbar; Windows lässt Hintergrundbild, Designs, Schriftglättung und Animationen weg |
| Kein Bild (nur Linux) | das Bild ist ausgeblendet; ein Remotecomputer mit Linux sendet es nicht mehr, sobald seine Sprache verbunden ist |

„Nur Linux“ bezieht sich auf die eingesparten Daten: Ein Windows-Computer wird nicht
gebeten, das Bild anzuhalten, denn er würde seine Oberfläche nicht mehr aktualisieren
und NVDA verstummte; er sendet das Bild wie bei „Niedrigste“. In beiden Fällen ist auf
Ihrem Computer nichts vom entfernten Bildschirm zu sehen, auch nicht in
Bildschirmfotos. Umschalt+Alt+Eingabe blendet es für die laufende Sitzung ein und aus.
Der Remotecomputer selbst zeigt seinen Bildschirm weiter an.

#### Wiederverbinden nach einer Unterbrechung

Mit *Automatisch wiederverbinden* (standardmäßig aus) übersteht eine Sitzung von diesem
Computer aus eine Unterbrechung des Netzwerks; das gilt ab der nächsten Sitzung. Der andere
Computer braucht keine Einstellung. Ohne die Option endet die Sitzung, wenn die Verbindung
verloren geht.

- Orca sagt etwa zehn Sekunden nach dem Ausfall des Netzwerks „Verbindung zum
  Remotecomputer unterbrochen, wird wiederhergestellt.“ und „Verbindung zum Remotecomputer
  wiederhergestellt.“, sobald die Sprache der Sitzung wieder da ist. Was Sie dazwischen
  tippen, geht verloren.
- Die Tasten zum Verlassen und Beenden der Sitzung und für ihren Zustand funktionieren
  währenddessen.
- Nach fünf Minuten ohne Erfolg endet die Sitzung.

Wurde der Remotecomputer neu gestartet, erhalten Sie dort eine neue Sitzung.

## Fehlerbehebung

| Beobachtung | Was zu tun ist |
| --- | --- |
| Keine Sprache aus der Sitzung | Prüfen, ob beide Seiten SilkThread in derselben Version haben und es für diese Richtung eingeschaltet ist. Eine Ablehnung wird mit beiden Versionen angesagt. RDAccess, RD Access Orca Mod und Orca Remote arbeiten nicht mit SilkThread zusammen: auf beiden Seiten SilkThread installieren. |
| Die Einstellungskategorie SilkThread fehlt | Eine alte Erweiterung ist aktiv; NVDA hat sie in einer Meldung genannt. Deaktivieren und NVDA neu starten. |
| NVDA in der Sitzung wechselt nicht zur Remote-Sprachausgabe | In NVDA als Synthesizer „SilkThread-Remote-Sprachausgabe“ und als Braillezeile „SilkThread-Remote-Braillezeile“ wählen oder den automatischen Wechsel einschalten. |
| Von Windows aus kommt keine Verbindung zustande | In den SilkThread-Einstellungen ausgehende Sitzungen und die Unterstützung für Microsoft Remotedesktop einschalten; dann mstsc schließen und neu verbinden. Diagnosebericht öffnen. |
| Die Stimme klingt falsch | Dem Befehl „Sprache und Braille des verbundenen Computers ansagen“ in Orca eine Taste geben und ihn in der Sitzung ausführen; er nennt jeden wirkenden Unterschied. |
| SilkThread für Orca sagt, dass etwas fehlt | `~/.local/bin/silkthread-setup` in einem Terminal starten und bei der Funktion mit Ja antworten. Alles andere funktioniert auch ohne. |
| „FreeRDP kann das SilkThread-Plugin nicht laden“ | Das Paket `silkthread-freerdp` entfernen und das System aktualisieren, dann `~/.local/bin/silkthread-setup` starten. |
| Das Bauen eines Pakets ist fehlgeschlagen | Der Grund steht am Ende von `build.log` in `~/.cache/silkthread`; der Installer nennt den ganzen Pfad. Legen Sie die Datei einer Meldung bei. |
| Die Paketverwaltung hält BRLTTY zurück oder will `silkthread-brltty` entfernen | Der Treiber passt nur zu einer Version von BRLTTY. `silkthread-brltty` entfernen lassen, aktualisieren, dann `~/.local/bin/silkthread-setup` starten. |
| Kein Braille in einer Sitzung unter Linux | `~/.local/bin/silkthread-setup --check` aufrufen; es nennt, was fehlt. |
| Feststelltaste ist nach dem Verlassen einer Sitzung eingeschaltet | Beide Bildschirmleser, die Richtung und die Verwendung der Taste als Bildschirmleser-Taste notieren und melden. |

## Grenzen

- Anmeldebildschirm und geschützter Desktop von Windows werden nicht übertragen.
- Verbindungen von Linux aus sind unter X11 geprüft, nicht unter Wayland.
- Ändert sich die Größe der Braillezeile während einer Sitzung von Linux aus, gilt sie
  erst in der nächsten Sitzung.
