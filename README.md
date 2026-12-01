<p align="center">
  <img src="https://raw.githubusercontent.com/FabianWeyerstall/ha-nudoro/main/custom_components/nudoro/brand/logo@2x.png" alt="Nudoro" width="360">
</p>

# Nudoro

**Only what's notable.** Nudoro is a proactive attention layer for
[Home Assistant](https://www.home-assistant.io/). It notices what matters in
your home right now, tells the right person at the right moment, explains
why, and learns from your feedback.

> **Status: early development.** Nudoro starts in shadow mode and only records
> what it would tell you. Once you add recipients and switch shadow mode off,
> it sends pushes with buttons and a daily brief.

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

### Going live

1. On the Nudoro integration page, choose **Add recipient**: a name, the
   phone's notification service (`mobile_app_…` from the Companion App; only
   there do the buttons work), optionally the person, and either *Admin*
   (gets every category) or the categories this person should get.
2. Switch off **Shadow mode** (switch on the Nudoro device, or in the options).
3. In the options, set the time of the daily brief, the quiet hours and how
   many interruptions per person and day are fine.

How findings reach people:

- **Immediately** (high score): a push with the buttons *Got it*, *Later*,
  *Annoying* and *Helpful* (Android shows the first three). *Got it* hides the
  finding until the situation is over; *Later* reminds you again in an hour.
- **Next moment**: a push as soon as the linked person is at home.
- **Daily brief**: everything that could wait, in one message at the set time.
- **On request**: only in the panel, the sensor and the actions.
- **Quiet hours** hold back everything but critical findings; what is still
  open afterwards goes out then. Above the daily budget, findings move to the
  brief. Critical findings always come through.
- When the situation ends (the window is closed), the push disappears from
  the phone.

## What Nudoro watches

| Detector | Finds | Category |
| --- | --- | --- |
| Window and rain | An open window while rain is expected within the hour | Weather and building |
| Open too long | A window (2 h), door (15 min) or garage door/gate (15 min) left open | Security / weather and building |
| Nobody home | Everybody away while a window, door or garage door is open | Security |
| Battery low | A replaceable battery below 15 %, or a low-battery flag, one finding per device | Device health |
| Not reporting | A contact, leak, smoke, gas, temperature or humidity sensor, cover or lock unavailable for 6 h | Device health |
| Far from normal | Consumption or indoor climate three hours in a row, or a whole day, far off its usual values for that weekday type and hour; for electricity also a base load (lowest night hour) clearly above usual; for meters the last week against earlier years or against the weather | Energy / comfort |
| Appliance done | A washing machine, dryer or dishwasher has finished (power sensor with such a name, or the label `nudoro_appliance`) | Household |
| Daily run missing | A switch or sensor labelled `nudoro_daily_run` (pool pump, circulation pump) stayed off for 26 h | Household |
| Sensor stuck | A battery temperature or humidity sensor that stays available but sends no value for 12 h | Device health |
| Safety alarm | A water, smoke, gas, carbon monoxide or heat sensor is on. Always critical | Security |
| Motion while away | Indoor motion while every person is away (outdoor and camera sensors stay out) | Security |
| Cooling non-stop | A fridge's or freezer's compressor (power sensor named so, or label `nudoro_cooling`) runs three times as long as usual, at least 90 min | Household |
| Heating, window open | A thermostat heats while a window in the same area has been open for 10 min | Energy |
| Heating without effect | A thermostat has heated for 2 h, the room is still a degree below target and not warmer | Household |

**Ratings count.** Every "helpful" or "annoying" changes how loud the same
situation is next time: two "annoying" for the same window halve its score, so
it moves from a push to the daily brief or the panel. Ratings of the whole
detector count a little too. Critical findings keep their minimum score.

**Normal values** come from Home Assistant's long-term statistics, which the
recorder keeps for every sensor with a state class. Nudoro builds a profile
per sensor from the last eight weeks (weekdays and weekends, each hour of the
day) using the median and the median absolute deviation, so odd hours in the
past barely move it. If your home has that history, there is no learning
phase; new sensors are judged after a week. Profiles are rebuilt every night,
recent hours are read a few minutes after each hour. Power, energy, gas and
water sensors are watched by default, except generation, feed-in and storage
(PV, inverters, batteries, grid export, wallboxes), and so are indoor
temperature, humidity and CO2 (outdoor, weather and device-internal sensors
stay out). Put the label **`nudoro_baseline`** on any other sensor with
statistics to watch it too.

**Seasons and weather.** For meters Nudoro also reads daily values from up to
four earlier years and compares the last seven days with the same time of
year. It looks for your outdoor thermometer by itself (or the one labelled
`nudoro_outdoor`) and checks which meters follow the cold. For those, the
weekly check compares the use with what the weather of that week explains, so
a cold week is not a fault, but a mild week with a high heating bill is. Small absolute changes never count (for example
less than 30 W or 2 °C).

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
  seven days to rate what shadow mode recorded; hidden findings; how each
  detector is doing, how many sensors the baseline watches, and who gets what.
- **Sensor "Open findings"**: how many situations are open right now, with the
  list (reason, score, delivery tier) as attribute.
- **Sensor "Shadow log"**: how many findings shadow mode recorded in the last
  seven days, counted by tier and detector, with the latest entries. Use it to
  see whether Nudoro would have been helpful or annoying before switching
  shadow mode off.
- **Event entity "New finding"** and the bus event `nudoro_finding` for every
  new finding, for your own automations. The event type is the category.
- **Switch "Shadow mode"** and **button "Send daily brief now"**.
- **Actions** `nudoro.get_findings` (returns the open findings),
  `nudoro.feedback`, `nudoro.acknowledge`, `nudoro.snooze` and
  `nudoro.send_digest`.
- **Assist and AI agents**: Nudoro registers an LLM API named *Nudoro*.
  Select it in your conversation agent (or in the Model Context Protocol
  Server integration for external agents) and ask "Anything notable?". The
  tools only read findings and record answers (helpful, annoying, seen,
  later); they can never switch a device.
- **Diagnostics** with all stored findings, under the integration's menu.

## Development

```bash
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

The decision logic lives in `custom_components/nudoro/core` and must not import
Home Assistant. A test enforces this.

To tune the baseline before trusting it, replay it over your own history:
export hourly statistics (WebSocket command `recorder/statistics_during_period`
with `period: hour`, or through an MCP client) to JSON and run
`python tools/backtest.py statistics.json --tz Europe/Berlin --unit W`. It
prints how many findings each threshold would have raised per week, with
examples. No Home Assistant installation is needed.

To release, set the new version in `custom_components/nudoro/manifest.json`
and merge it into `main`. Then either push a matching tag (`v0.3.0`, or
`v0.3.0-beta.1` for a pre-release) or run the *Release* workflow by hand. It
publishes the GitHub release that HACS offers as an update.

---

## Deutsch

**Nur, was zählt.** Nudoro ist eine Filterschicht für Home Assistant: Sie
erkennt, was im Haus gerade wichtig ist, sagt es der richtigen Person zum
richtigen Zeitpunkt, begründet es und lernt aus Rückmeldungen.

> **Stand: frühe Entwicklung.** Nudoro startet im Schattenmodus und
> protokolliert nur, was es dir sagen würde. Mit Empfängern und
> ausgeschaltetem Schattenmodus schickt es Pushes mit Knöpfen und einen
> Tagesbrief.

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
offen, Batterie schwach, Gerät meldet sich seit Stunden nicht, Abweichung vom
Normalwert (auch eine gestiegene nächtliche Grundlast), Gerät fertig
(Waschmaschine, Trockner, Spülmaschine über den Leistungssensor oder das Label
`nudoro_appliance`), täglicher Lauf blieb aus (Label `nudoro_daily_run`, etwa an
der Poolpumpe) und Sensor hängt (Batterie-Thermometer, das 12 h nichts sendet).
Bewertungen wirken: Zweimal „nervt“ für dieselbe Situation halbiert ihre
Punkte, sie landet dann im Tagesbrief statt als Push.

Ohne Einrichtung kommen dazu: Sicherheitsalarm (Wasser, Rauch, Gas, CO, Hitze –
immer kritisch), Bewegung im Haus, während alle weg sind, Kühl- oder
Gefriergerät kühlt ohne Pause (Nudoro lernt die übliche Laufzeit), Normalwerte für Raumtemperatur, Feuchte und CO₂
(Außen- und Wettersensoren bleiben draußen), Heizen bei offenem Fenster im
selben Bereich, Heizung ohne Wirkung, und für Zähler der Wochenvergleich mit
den Vorjahren. Nudoro sucht sich das Außenthermometer selbst und erkennt,
welche Zähler dem Wetter folgen; für die zählt, ob der Verbrauch zum Wetter
der Woche passt. Im Panel zeigt „Automatisch beobachtet“, was Nudoro gefunden
hat. Das Label `nudoro_ignore` blendet Entitäten oder Geräte aus.
Die Sensoren „Offene Befunde“ und „Schattenprotokoll“ zeigen, was Nudoro
gemeldet hätte.

**Normalwerte** kommen aus der Langzeitstatistik von Home Assistant: acht
Wochen, getrennt nach Werktag und Wochenende und nach Stunde, mit Median und
Streuung. Wer diese Historie hat, braucht keine Lernphase. Beobachtet werden
Leistung, Energie, Gas und Wasser, aber nicht Erzeugung, Einspeisung und
Speicher (PV, Wechselrichter, Batterien, Netzeinspeisung, Wallbox). Mit dem
Label `nudoro_baseline` kommt jeder andere Sensor mit Statistik dazu, etwa das
Thermometer der Gefriertruhe. Gemeldet wird, wenn ein Sensor drei Stunden am
Stück oder einen ganzen Tag deutlich vom Üblichen abweicht.

**Scharf schalten:** Auf der Seite der Integration **Empfänger hinzufügen**
(Benachrichtigungsdienst `mobile_app_…`, optional die Person, Admin oder
freigeschaltete Kategorien), dann den Schalter **Schattenmodus** ausschalten.
In den Optionen stellst du Tagesbrief, Ruhezeit und Unterbrechungen pro Tag
ein. Sofort-Hinweise kommen als Push mit *Abhaken*, *Später*, *Nervt* und
*Hilfreich*, alles andere im Tagesbrief. Kritische Befunde kommen immer durch.
Ist die Situation vorbei, verschwindet der Push vom Handy.

**Assist und KI:** Nudoro meldet sich als LLM-API „Nudoro“ an. Im
Sprachassistenten oder im MCP-Server ausgewählt, beantwortet sie „Gibt es
was?“. Die Werkzeuge lesen nur Befunde und nehmen Antworten entgegen; schalten
können sie nichts.

## License

[Apache-2.0](LICENSE)
