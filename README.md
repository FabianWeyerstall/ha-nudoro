# Nudoro

**Only what's notable.** Nudoro is a proactive attention layer for
[Home Assistant](https://www.home-assistant.io/). It notices what matters in
your home right now, tells the right person at the right moment, explains
why, and learns from your feedback.

> **Status: early development.** Nudoro watches your home and records what it
> would tell you (shadow mode). It does not notify anyone yet: delivery comes
> in a later version.

## Principles

- **Works without AI.** Rules, your home's own normal values and templates do
  the job. An AI configured in Home Assistant makes it friendlier, and external
  agents can connect over MCP, but neither is required.
- **Rather silent than annoying.** Shadow mode first, a daily interruption
  budget, bundling, quiet hours.
- **Every hint says why.**
- **Safety is built in.** Locks, alarm panels, sirens, valves, garage doors,
  gates and anything labelled `nudoro_danger` are never switched
  automatically and can only be confirmed in the app, not by voice.
- **Local first.** Your data stays in Home Assistant.

## Installation (HACS)

1. In HACS, add `https://github.com/FabianWeyerstall/ha-nudoro` as a custom
   repository of type *Integration*.
2. Install **Nudoro** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Nudoro**.

Nudoro starts in shadow mode. Pick a weather entity with an hourly forecast
during setup if you want warnings about open windows before rain.

## What Nudoro watches

| Detector | Finds | Category |
| --- | --- | --- |
| Window and rain | An open window while rain is expected within the hour | Weather and building |
| Open too long | A window (2 h), door (15 min) or garage door/gate (15 min) left open | Security / weather and building |
| Nobody home | Everybody away while a window, door or garage door is open | Security |
| Battery low | A replaceable battery below 15 %, or a low-battery flag, one finding per device | Device health |
| Not reporting | A contact, leak, smoke, gas, temperature or humidity sensor, cover or lock unavailable for 6 h | Device health |

Batteries that get charged rather than replaced are left out: phones and
watches (Companion App), home batteries ("SOC" in the name or a power/energy
sensor on the same device) and anything with a charging sensor.

Windows, doors and garage doors are binary sensors with the device class
`window`, `door` or `garage_door`, or covers with the device class `window`,
`door`, `garage` or `gate`. Put the label **`nudoro_ignore`** on any entity or
device Nudoro should never look at. Detectors can be switched off in the
integration's options.

## What you get

- **The Nudoro panel** in the sidebar (admins only): open findings with
  buttons to rate them (helpful / annoying), tick them off ("Got it": hidden
  until the situation ends) or put them off for an hour; the log of the last
  seven days to rate what shadow mode recorded; hidden findings; and how each
  detector is doing.
- **Sensor "Open findings"**: how many situations are open right now, with the
  list (reason, score, delivery tier) as attribute.
- **Sensor "Shadow log"**: how many findings shadow mode recorded in the last
  seven days, counted by tier and detector, with the latest entries. Use it to
  see whether Nudoro would have been helpful or annoying before switching
  shadow mode off.
- **Event `nudoro_finding`** on the event bus for every new finding, for your
  own automations.
- **Diagnostics** with all stored findings, under the integration's menu.

## Development

```bash
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

The decision logic lives in `custom_components/nudoro/core` and must not import
Home Assistant. A test enforces this.

To release, set the new version in `custom_components/nudoro/manifest.json`
and merge it into `main`. Then either push a matching tag (`v0.3.0`, or
`v0.3.0-beta.1` for a pre-release) or run the *Release* workflow by hand. It
publishes the GitHub release that HACS offers as an update.

---

## Deutsch

**Nur, was zählt.** Nudoro ist eine Filterschicht für Home Assistant: Sie
erkennt, was im Haus gerade wichtig ist, sagt es der richtigen Person zum
richtigen Zeitpunkt, begründet es und lernt aus Rückmeldungen.

> **Stand: frühe Entwicklung.** Nudoro beobachtet das Haus und protokolliert,
> was es dir sagen würde (Schattenmodus). Benachrichtigungen kommen in einer
> späteren Version.

Grundsätze: funktioniert ohne KI, lieber schweigen als nerven, jeder Hinweis
mit Begründung, eingebaute Sicherheit (Schlösser, Alarm, Sirenen, Ventile,
Garagentore, Tore und alles mit dem Label `nudoro_danger` werden nie automatisch
geschaltet und nur in der App bestätigt, nie per Sprache), lokal zuerst.

Installation über HACS als benutzerdefiniertes Repository vom Typ
*Integration*, danach unter **Einstellungen → Geräte & Dienste** hinzufügen.

Das **Nudoro-Panel** in der Seitenleiste (nur Admins) zeigt offene Befunde mit
Knöpfen zum Bewerten (hilfreich/nervt), Abhaken und auf später Verschieben,
dazu das Protokoll der letzten 7 Tage und den Stand jedes Detektors.

Detektoren: Fenster offen bei Regen, zu lange offen, niemand zu Hause und etwas
offen, Batterie schwach, Gerät meldet sich seit Stunden nicht. Das Label
`nudoro_ignore` blendet Entitäten oder Geräte aus. Die Sensoren „Offene Befunde“
und „Schattenprotokoll“ zeigen, was Nudoro gemeldet hätte.

## License

[Apache-2.0](LICENSE)
