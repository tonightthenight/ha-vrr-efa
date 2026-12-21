<img src="custom_components/vrr_efa/brand/icon.png" alt="Icon" width="96" align="right">

# VRR Fahrplanauskunft für Home Assistant

Custom Integration (HACS) für die offene EFA-Schnittstelle des Verkehrsverbunds Rhein-Ruhr (VRR, `openservice.vrr.de`, rapidJSON).

* **Abfahrtsmonitor** für eine Haltestelle: nächste Abfahrten mit Linie, Richtung, Gleis/Steig, Echtzeit-Verspätung, Ausfällen und Störungsmeldungen.
* **Verbindung** von Start nach Ziel, z. B. für Pendler: nächste Verbindungen mit Abfahrt, Ankunft, Dauer, Umstiegen, Linien und Verspätung.
* **Losgehen in X Minuten:** wann du los musst, um die nächste erreichbare Abfahrt zu bekommen (Fußweg einstellbar, zählt minütlich herunter).
* **Störungsmeldungen** als eigene Entität (Anzahl plus Texte), z. B. für Push-Meldungen.
* **Eigene Lovelace-Karte** „VRR Abfahrtstafel“, wird von der Integration mitgeliefert und automatisch geladen.
* Einrichtung komplett über die Oberfläche mit **Haltestellensuche**, Oberfläche auf Deutsch und Englisch.
* Kein API-Schlüssel nötig.

## Installation

**HACS:** HACS → Integrationen → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/tonightthenight/ha-vrr-efa`, Kategorie *Integration* → „VRR Fahrplanauskunft“ installieren → Home Assistant neu starten.

**Manuell:** Ordner `custom_components/vrr_efa` nach `<config>/custom_components/vrr_efa` kopieren und Home Assistant neu starten.

Danach: *Einstellungen → Geräte & Dienste → Integration hinzufügen → VRR Fahrplanauskunft*. Die Integration kann beliebig oft hinzugefügt werden (je Haltestelle bzw. Strecke ein Eintrag).

## Einstellungen

| Option | Abfahrtsmonitor | Verbindung |
|---|---|---|
| Anzahl | Abfahrten (1–40, Standard 10) | Verbindungen (1–6, Standard 3) |
| Vorlaufzeit | Abfahrten, die früher fahren, werden ausgeblendet (z. B. Fußweg) | Frühester Abfahrtszeitpunkt ab jetzt |
| Fußweg zur Haltestelle | Minuten für „Losgehen in“ (0–60; ohne Angabe gilt die Vorlaufzeit) | wie links |
| Linien | Nur diese Linien, kommagetrennt (`302, U11, S2`) | – |
| Verkehrsmittel | Zug, S-Bahn, U-/Stadtbahn, Straßenbahn, Bus, Sonstige | – |
| Maximale Umstiege | – | 0–9 (9 = unbegrenzt) |
| Aktualisierung | Standard 120 s (min. 60 s) | Standard 300 s (min. 60 s) |

Alle Optionen lassen sich später über *Konfigurieren* ändern.

## Entitäten

**Abfahrtsmonitor**

* `sensor.<haltestelle>_nachste_abfahrt` (Zeitstempel, inkl. Echtzeit). Attribute: `line`, `direction`, `platform`, `delay`, `cancelled`, `realtime`, `planned` und `departures` (Liste aller angezeigten Abfahrten).
* `sensor.<haltestelle>_verspatung_nachste_abfahrt` (Minuten)

**Verbindung**

* `sensor.<strecke>_nachste_verbindung` (Abfahrtszeit). Attribute: `arrival`, `duration`, `interchanges`, `lines`, `platform`, `delay`, `arrival_delay`, `cancelled` und `connections` (mit allen Teilstrecken in `legs`).
* `sensor.<strecke>_ankunft` (Zeitstempel), `sensor.<strecke>_verspatung` (Minuten), `sensor.<strecke>_fahrtdauer` (Minuten)

**Bei beiden Typen zusätzlich**

* `sensor.<name>_losgehen_in` (Minuten): Zeit bis zum Losgehen für die erste Abfahrt bzw. Verbindung, die du mit deinem Fußweg noch erreichst. Ausgefallene Fahrten werden übersprungen. Der Wert zählt jede Minute herunter, auch zwischen zwei Abfragen. Attribute: `leave_at`, `departure`, `line`/`lines`, `direction`, `platform`, `delay`, `walk_time`.
* `sensor.<name>_losgehen_um` (Zeitstempel): derselbe Zeitpunkt als Uhrzeit, praktisch als Zeit-Auslöser in Automationen.
* `sensor.<name>_storungsmeldungen` (Anzahl): Hinweise des VRR zu den angezeigten Abfahrten bzw. Verbindungen (Umleitungen, Streckenstörungen, defekte Aufzüge …), ohne Dubletten. Attribute: `titles` (nur die Überschriften), `messages` (je Meldung `title`, `text`, `type`, `lines`, `valid_from`, `valid_until`, `url`) und `cancelled` (Anzahl ausgefallener Fahrten in der Liste).

Die Entitäts-IDs hängen vom Namen und der Sprache ab; die genauen IDs stehen beim Gerät.

## Lovelace-Karte „VRR Abfahrtstafel“

![Abfahrtstafel und Verbindungskarte](docs/card.png)

Die Karte wird mit der Integration installiert und automatisch in alle Dashboards geladen; eine Ressource musst du nicht anlegen (nach dem Update einmal den Browser neu laden). Im Dashboard: *Karte hinzufügen → VRR Abfahrtstafel*, die Einstellungen gehen auch im visuellen Editor.

```yaml
type: custom:vrr-efa-card
entity: sensor.essen_hauptbahnhof_nachste_abfahrt   # oder ein „Nächste Verbindung“-Sensor
title: Essen Hbf          # optional
max_rows: 8               # optional, Standard 8
show_platform: true       # Gleis/Steig
show_leave: true          # „Losgehen in X min“ oben rechts
show_messages: true       # aufklappbare Störungsmeldungen
```

Die Karte zeigt Uhrzeit mit Verspätung, Linie (farbig nach Verkehrsmittel), Richtung, Countdown und Gleis; Ausfälle sind durchgestrichen, Gleiswechsel orange. Bei Verbindungen stehen Ankunft, Dauer, Umstiege und alle Linien in der Zeile. „Losgehen in“ und Störungsmeldungen findet die Karte selbst über das Gerät; mit `leave_entity` und `disruptions_entity` lassen sie sich auch fest angeben.

## Beispiel: Abfahrtstafel als Markdown-Karte

```yaml
type: markdown
title: Abfahrten
content: >
  | Zeit | Linie | Richtung | Gleis |
  |---|---|---|---|
  {% for d in state_attr('sensor.essen_hauptbahnhof_nachste_abfahrt', 'departures') or [] -%}
  | {{ as_timestamp(d.estimated or d.planned) | timestamp_custom('%H:%M') }}{% if d.delay %} **+{{ d.delay }}**{% endif %}{% if d.cancelled %} ❌{% endif %} | {{ d.line }} | {{ d.direction }} | {{ d.platform or '' }} |
  {% endfor %}
```

## Beispiel: Losgeh-Erinnerung

```yaml
automation:
  - alias: "Pendler: Gleich losgehen"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.essen_hauptbahnhof_gelsenkirchen_hbf_losgehen_in
        below: 3
    conditions:
      - condition: time
        after: "06:30:00"
        before: "08:30:00"
        weekday: [mon, tue, wed, thu, fri]
    actions:
      - action: notify.notify
        data:
          message: >
            In {{ states('sensor.essen_hauptbahnhof_gelsenkirchen_hbf_losgehen_in') }} min losgehen:
            {{ state_attr('sensor.essen_hauptbahnhof_gelsenkirchen_hbf_losgehen_in', 'lines') | join(' / ') }}
            um {{ as_timestamp(state_attr('sensor.essen_hauptbahnhof_gelsenkirchen_hbf_losgehen_in', 'departure')) | timestamp_custom('%H:%M') }}.
```

## Beispiel: Neue Störungsmeldung

```yaml
automation:
  - alias: "VRR: Störung auf meiner Strecke"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.essen_hauptbahnhof_gelsenkirchen_hbf_storungsmeldungen
        above: 0
    actions:
      - action: notify.notify
        data:
          title: VRR-Störung
          message: >
            {{ state_attr('sensor.essen_hauptbahnhof_gelsenkirchen_hbf_storungsmeldungen', 'titles') | join('\n') }}
```

## Beispiel: Pendler-Benachrichtigung

```yaml
automation:
  - alias: "Pendler: Verspätung melden"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.essen_hauptbahnhof_gelsenkirchen_hbf_verspatung
        above: 4
    conditions:
      - condition: time
        after: "06:00:00"
        before: "09:00:00"
        weekday: [mon, tue, wed, thu, fri]
    actions:
      - action: notify.notify
        data:
          message: >
            Deine Verbindung um
            {{ as_timestamp(state_attr('sensor.essen_hauptbahnhof_gelsenkirchen_hbf_nachste_verbindung', 'planned')) | timestamp_custom('%H:%M') }}
            hat {{ states('sensor.essen_hauptbahnhof_gelsenkirchen_hbf_verspatung') }} min Verspätung.
```

## Nutzungsbedingungen der Daten

Für die Schnittstelle gilt die [Nutzungsvereinbarung API](https://www.opendata-oepnv.de/ht/de/standards/nutzungsvereinbarung-api) von opendata-oepnv.de. Die Sensoren tragen den dort geforderten Hinweis als Attribution: *„Fahrplanauskünfte werden durch den Verkehrsverbund Rhein-Ruhr (VRR) zur Verfügung gestellt. Alle Angaben ohne Gewähr.“* Bitte die Aktualisierungsintervalle nicht unnötig kurz einstellen; die Vereinbarung erlaubt Abfragen nur im Rahmen der Nutzung, keine systematischen Massenabfragen.

## Entwicklung

```bash
pip install pytest-homeassistant-custom-component
pytest -q                                   # Tests mit aufgezeichneten Antworten
python scripts/live_check.py "Essen Hbf" "Gelsenkirchen Hbf"   # Live-Abfrage
```

Lizenz: MIT (siehe `LICENSE`). Dieses Projekt steht in keiner Verbindung zum VRR.

## Icon

Das Icon liegt unter `custom_components/vrr_efa/brand/` und wird ab Home Assistant 2026.3 automatisch angezeigt. Die Vektorquelle ist `assets/icon.svg`. Es ist ein eigenes Motiv und enthält kein Logo des VRR.
