<img src="custom_components/vrr_efa/brand/icon.png" alt="Icon" width="96" align="right">

# VRR Fahrplanauskunft für Home Assistant

Custom Integration (HACS) für die offene EFA-Schnittstelle des Verkehrsverbunds Rhein-Ruhr (VRR, `openservice.vrr.de`, rapidJSON).

* **Abfahrtsmonitor** für eine Haltestelle: nächste Abfahrten mit Linie, Richtung, Gleis/Steig, Echtzeit-Verspätung, Ausfällen und Störungsmeldungen.
* **Verbindung** von Start nach Ziel, z. B. für Pendler: nächste Verbindungen mit Abfahrt, Ankunft, Dauer, Umstiegen, Linien und Verspätung.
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

Die Entitäts-IDs hängen vom Namen ab; die genauen IDs stehen beim Gerät.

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
