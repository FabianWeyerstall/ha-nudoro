# Nudoro

**Only what's notable.** Nudoro is a proactive attention layer for
[Home Assistant](https://www.home-assistant.io/). It notices what matters in
your home right now, tells the right person at the right moment, explains
why, and learns from your feedback.

> **Status: early development.** This version sets up the integration and the
> decision core. It does not notify anyone yet.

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

Nudoro starts in shadow mode. You can switch it off in the integration's
options once later versions deliver findings.

## Development

```bash
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

The decision logic lives in `custom_components/nudoro/core` and must not import
Home Assistant. A test enforces this.

---

## Deutsch

**Nur, was zählt.** Nudoro ist eine Filterschicht für Home Assistant: Sie
erkennt, was im Haus gerade wichtig ist, sagt es der richtigen Person zum
richtigen Zeitpunkt, begründet es und lernt aus Rückmeldungen.

> **Stand: frühe Entwicklung.** Diese Version richtet die Integration und den
> Entscheidungskern ein. Sie benachrichtigt noch niemanden.

Grundsätze: funktioniert ohne KI, lieber schweigen als nerven, jeder Hinweis
mit Begründung, eingebaute Sicherheit (Schlösser, Alarm, Sirenen, Ventile,
Garagentore, Tore und alles mit dem Label `nudoro_danger` werden nie automatisch
geschaltet und nur in der App bestätigt, nie per Sprache), lokal zuerst.

Installation über HACS als benutzerdefiniertes Repository vom Typ
*Integration*, danach unter **Einstellungen → Geräte & Dienste** hinzufügen.

## License

[Apache-2.0](LICENSE)
