# Änderungen

Was Benutzer bemerken, nach Version; die Regeln stehen in
[Versions and releases](docs/development/releasing.md). Englisch: [CHANGELOG.md](CHANGELOG.md).

## Unveröffentlicht

Wird als 0.8.0 veröffentlicht.

- Erste Version von SilkThread. Es ersetzt RDAccess, RD Access Orca Mod und Orca Remote, deren
  Einstellungen nicht übernommen werden. Entfernen oder deaktivieren Sie diese zuerst.
- SilkThread für Orca ist eine Erweiterung für beide Richtungen. Sein Installer ist eine
  `.run`-Datei für alle Distributionen. Er fragt, welche Funktionen Sie möchten, installiert die
  Pakete dafür und baut die eigenen Pakete von SilkThread, wo er keine fertigen hat.
- SilkThread für Orca kann eine ausgehende Sitzung nach einer Netzwerkunterbrechung
  wiederverbinden („Automatisch wiederverbinden“, standardmäßig aus). Orca meldet, wenn die
  Verbindung unterbrochen und wenn sie wieder da ist.
- NVDA: Sprache und Braille einer Remotesitzung kommen von selbst wieder, nachdem die Konfiguration
  von NVDA zurückgesetzt wurde (NVDA+Strg+R).
- NVDA: Die Einstellung „Microsoft-Remotedesktop-Unterstützung aktivieren“ entfällt. Ausgehende
  Remotesitzungen werden nur noch in der Liste oben in den SilkThread-Einstellungen ein- und
  ausgeschaltet.
- NVDA: In den SilkThread-Einstellungen verdeckt die Schaltfläche für das Protokoll der
  Verbindungskomponente nicht mehr das Kontrollfeld für den Wechsel zur Remote-Sprachausgabe.
- NVDA: Die Buchstaben für die Alt-Taste in den SilkThread-Einstellungen sind nicht mehr dieselben
  wie die des Einstellungsdialogs von NVDA. Die Seite passt ohne seitliches Scrollen in den Dialog.
- Benutzerhandbuch und Änderungen liegen beiden Produkten auf Deutsch und Englisch bei. NVDA: Hilfe
  im Store für NVDA-Erweiterungen und eine Schaltfläche auf der Einstellungsseite. Orca:
  Schaltflächen in der Liste der Remoteverbindungen.
