<p align="center">
  <img src="https://raw.githubusercontent.com/FabianWeyerstall/ha-nudoro/main/custom_components/nudoro/brand/logo@2x.png" alt="Nudoro" width="360">
</p>

<h1 align="center">Nudoro – the missing layer for Home Assistant</h1>

<p align="center"><b>Only what's notable.</b><br>English · <a href="#deutsch">Deutsch</a></p>

---

## Why Nudoro is the missing layer

Home Assistant knows everything about your home: every window, every meter,
every thermostat, every battery. What it does not know is **which of these
things you should care about right now**.

| Layer | What Home Assistant gives you | What is missing |
| --- | --- | --- |
| Sensors | The state of everything | Nothing. The data is there. |
| Automations | "If this, then that" | You have to foresee every situation and write a rule for it |
| Notifications | A channel to your phone | Nobody decides what is worth an interruption |
| Dashboards | Everything at a glance | You have to look, and know what you are looking for |
| **Nudoro** | **Decides what is notable, tells the right person at the right moment, says why, learns from your answers** | |

Most homes end up with one of two problems: too few rules, so the freezer
that stopped cooling, the window open in the rain or the heating running
against an open window go unnoticed; or too many notifications, so people
mute them all. Nudoro sits between the data and your attention:

- It **watches the whole home on its own**. No YAML, no rules, no labels: it
  reads device classes, names, areas and the long-term statistics Home
  Assistant already keeps, and works out what is normal for your home.
- It **filters**. Every finding gets a score from urgency, importance, novelty
  and your past ratings. Only the top goes out as a push; the rest waits for
  the daily brief or the panel.
- It **routes**. Each person gets only the categories unlocked for them, at a
  moment that fits: quiet hours, a daily budget, "when they get home".
- It **explains and learns**. Every hint says why. "Helpful" and "annoying"
  change how loud the same situation is next time.
- It **never acts on its own** where it matters: locks, alarms, sirens,
  valves, garage doors and gates are never switched automatically.

> **Status:** early, but complete enough to use. Nudoro starts in **shadow
> mode**: it only records what it would have said, so you can rate it before
> anyone gets a push.

## What Nudoro notices out of the box

| Area | Finding | How it knows |
| --- | --- | --- |
| Security | **Safety alarm**: water, smoke, gas, carbon monoxide or heat detector on. Always critical | Device class; rain sensors of weather stations stay out |
| Security | **Motion while away**: indoor motion while every person is away | Persons; outdoor and camera sensors stay out |
| Security | **Nobody home** and a window, door or garage door is open | Persons and contacts |
| Weather and building | **Window and rain**: a window is open and rain is due within the hour | Hourly forecast of your weather entity |
| Weather and building | **Open too long**: clearly longer than this window or door is usually open, learned from the last four weeks (until it knows: window 2 h, door or garage door 15 min; a fixed time can be set in the panel). Something an automation opened is left alone; the push says who opened it | Contacts and covers |
| Heating and energy | **Heating, window open**: a thermostat heats while a window in the same area has been open 10 min (adjustable) | Thermostats and areas |
| Heating and energy | **Heating without effect**: heating for 2 h, the room is still a degree below target and not warmer | Thermostat temperatures |
| Heating and energy | **Far from normal**: consumption or indoor climate three hours in a row, or a whole day, far off its usual values | Long-term statistics (see below) |
| Heating and energy | **Base load up**: the lowest night hour of electricity clearly above usual nights | Long-term statistics |
| Heating and energy | **Week off**: a meter's last seven days far off the same time in earlier years, or off what the weather explains | Daily statistics over up to four years, outdoor temperature |
| Household | **Appliance done**: washing machine, dryer or dishwasher has finished | Power sensor (by name or chosen in the options) |
| Household | **Cooling non-stop**: a fridge's or freezer's compressor runs three times as long as usual | Power sensor; Nudoro learns the usual run |
| Household | **Daily run missing**: something that must run every day (pool pump) stayed off for 26 h | Chosen in the options |
| Device health | **Battery low**: a replaceable battery below 15 %, one finding per device | Rechargeables (phones, home batteries) stay out |
| Device health | **Not reporting**: a contact, safety, climate sensor, cover or lock unavailable for 6 h; one finding per device, however many of its entities are gone | Availability |
| Device health | **Integration down**: many devices of one integration (Zigbee, Z-Wave, MQTT, Shelly …) unavailable together for 15 min: **one** finding naming the likely cause (coordinator, bridge, broker, network) instead of one per device | Availability and integration of every device |
| Device health | **Sensor stuck**: a battery thermometer stays available but sends nothing for 12 h | Last report time |

> **Not a certified safety system.** Nudoro passes on what your smoke, CO,
> gas and water sensors report, but it depends on Home Assistant, your
> network, the integrations and your phone. Keep certified detectors with
> their own alarm sound (smoke and CO detectors to EN 14604 / EN 50291), and
> do not rely on Nudoro alone where lives or property are at stake.

The panel's **"Watched automatically"** overview shows what Nudoro found in
your home: how many windows, detectors, thermostats, meters and so on, which
outdoor thermometer it suggests and which meters follow the weather.

**Tap a group** to see every device in it, sorted by room, with its kind
(water, smoke, window, door …). There you can:

- **take a device out** of this group only (✕), and put it back later;
- **add a device** Nudoro did not recognise, for example a leak sensor
  without a device class or a contact Nudoro should treat as a door;
- tap a device to open Home Assistant's dialog with its values and settings.

New devices are sorted in by themselves within the hour and marked **new**
for a week, in the group and in a line above the overview.

**Open longer than usual.** Every night Nudoro reads the last four weeks of
history and learns, per window, door and gate, how long it usually stays
open (90 % of the openings). It reports when one is open clearly longer:
half again as long, and at least ten minutes more. The bathroom window aired
for 5 to 12 minutes is reported after about 22 minutes; the terrace door that
stays open all afternoon in summer is left alone. *Windows, doors, gates*
shows for each device what Nudoro learned. Until a device has ten openings,
the default applies (window 2 h, door and garage door 15 min). Enter a
number there to fix the time instead; leave it empty to let Nudoro learn.
The window-while-heating time is always fixed. Changes apply at once,
without a restart or reload.

**Who opened it.** Nudoro tells a person's change (app, dashboard) from an
automation's and from the device itself. A window or gate an automation
opened, for example for night ventilation, is not reported as open too long:
it was opened on purpose. When a person opened it, the push says who.

### Normal values, seasons and weather

Home Assistant keeps hourly long-term statistics for every sensor with a state
class, for years. Nudoro builds a profile per sensor from the last eight weeks
(weekdays and weekends, each hour of the day) using the median and the median
absolute deviation, so odd hours in the past barely move it. With that history
there is no learning phase; new sensors are judged after a week.

- Watched by default: power, energy, gas and water, except generation,
  feed-in and storage (PV, inverters and their brands, batteries, grid,
  wallboxes) and helper totals such as utility meters; room temperature,
  humidity and CO₂. A thermometer counts as a room sensor when its device also
  reports humidity, runs on a battery or belongs to a thermostat (floor
  heating such as Schlüter), or when it is mains-powered, sits in an area and
  its device neither switches nor meters power. Ovens, 3D printers and boilers
  stay out, as do set points, outdoor, weather and device-internal sensors.
- A value is only reported when it is **beyond anything seen** at that hour in
  the last eight weeks, not merely rare. Devices used now and then (a lamp,
  a printer) therefore stay quiet.
- **One finding per device**: a heat pump with a power sensor and two meters
  is reported once.
- **New normal**: when a device gets a new job (the living-room lamp plug now
  runs a fan heater in the bathroom), choose *New normal* in the finding's ⋮
  menu. Nudoro acknowledges the finding and learns that device again from
  then on, quietly, until it has a week of new values.
- **Heating** (heat pumps, heating meters, and every meter that follows the
  outdoor temperature) is judged by the weekly weather check only, not by
  hours or nights: the start of the heating season is no anomaly.
- For meters, the last week is compared with the same time of year in up to
  four earlier years.
- Nudoro **suggests your outdoor thermometer** and checks for each meter
  whether its daily use follows the cold. For those meters the weekly check
  asks whether the use fits the weather of that week: a cold week is no fault,
  a mild week with a high heating bill is.
- Small absolute changes never count (for example less than 30 W or 2 °C).

## How findings reach people

| Tier | When | How |
| --- | --- | --- |
| Immediately | High score, or critical | Push with **Got it**, **Later**, **Annoying**, **Helpful** |
| Next moment | Worth knowing soon | Push as soon as the person is at home |
| Daily brief | Can wait | One message a day at the time you set |
| On request | Low score | Panel, sensor, actions and AI agents |

- **Quiet hours** hold back everything but critical findings; what is still
  open afterwards goes out then.
- A **daily budget** per person caps pushes; the rest moves to the brief.
- **Critical** findings always come through and reach every admin.
- **Silent devices, stuck sensors and weak batteries come together.** With
  two or more, the panel shows one card ("7 devices not reporting") with
  *Acknowledge all* and *All later*; *Show all* lists each device with its
  room, a button to open it and its own *Got it*. The daily brief gives them
  one line with the names.
- When the situation is over (the window is closed), the warning on the
  phone quietly turns into an **all-clear** ("Front door: back to normal.").
  It replaces the warning instead of adding a notification and makes no
  sound; in quiet hours the warning simply disappears, except for critical
  alarms. Switch it off under *Settings → Notifications* and the warning just
  disappears. *Got it* hides a finding until its situation ends; *Later*
  reminds you in an hour.

## How findings are scored

Every finding gets an **importance from 0 to 100**. In the panel, tap it to
see exactly this calculation for that finding. Four parts add up to the base:

| Part | Up to | What counts |
| --- | --- | --- |
| Urgency | 35 | How soon something should happen. Door open while nobody is home: 90 %. Weak battery: 10–30 %. |
| Significance | 25 | How bad it would be. Water alarm: 100 %. Unusual consumption: 50–60 %. |
| Category | 20 | Security 100 %, weather and building 80 %, energy and device health 60 %, household 50 %, comfort 30 %. |
| Can act | 20 | Full points when you can do something about it. |

The base is then scaled:

- **Repeats**: each repeat of the same situation within 24 hours costs
  15 %, down to half at most. A door left open twice a day still gets
  through; a window that keeps nagging slips to the daily brief.
- **Your ratings** (*Yes, helpful* / *No, annoying* in the panel, *Helpful*
  / *Annoying* on the push) for the same situation count most, those for the
  whole detector a little. Two "annoying" for the same window halve its importance,
  one "helpful" raises it by half. The factor stays between 0.4 and 1.6. Ratings
  count for as long as findings are kept (30 days).
- **Critical** findings (water, smoke, gas, CO) never drop below 80, whatever
  the ratings say.

The result decides the tier: **from 75 immediately, from 55 the next moment,
from 35 the daily brief, from 15 on request**. Below 15 Nudoro stays silent.

Two examples:

- Front door open, nobody home: 31.5 + 22.5 + 20 + 20 = **94 → immediately**.
- Remote control battery at 0 %: 10.5 + 10 + 12 + 20 = **53 → daily brief**
  (just below the next moment).

## Setup – no YAML, no developer tools

1. In HACS, add `https://github.com/FabianWeyerstall/ha-nudoro` as a custom
   repository of type *Integration*, install **Nudoro** and restart.
2. **Settings → Devices & services → Add integration → Nudoro.** Pick the
   weather entity Nudoro suggests (optional). Nudoro starts in shadow mode.
3. Open **Nudoro** in the sidebar. Under *Settings*, look at *Watched
   automatically*: **confirm the suggested outdoor thermometer** or pick
   another one. Rate what shadow mode records for a few days.
4. In the panel under **Settings → Notifications** choose **Add recipient**
   (or on the integration page). If nobody is set up yet, the note at the top
   of the panel leads straight there. Choose a phone with the Companion App
   (with buttons), a notify entity (Telegram, a display) or another notify service, optionally
   the person, and *Admin* or the categories this person should get.
   Recipients can be edited and removed there too.
5. Switch on **Send real notifications** in the same card. This switches
   shadow mode off (also possible with the switch on the Nudoro device or in
   the options).

Everything else is in the integration's **options**, in two sections:

- **Delivery**: daily brief time, quiet hours, interruptions per day.
- **Devices**: outdoor thermometer, what must run daily, appliances, fridges
  and freezers Nudoro did not recognise by name, extra sensors for normal
  values, and devices to ignore. Every list takes several devices; a new field
  appears after each pick. Easier: in the panel under *Settings → Watched
  automatically*, open the group and add or remove devices there. A device
  can also be ignored straight from a finding in the panel.

Labels (`nudoro_ignore`, `nudoro_daily_run`, `nudoro_appliance`,
`nudoro_cooling`, `nudoro_baseline`, `nudoro_outdoor`) still work for those
who prefer them, but nobody needs them.

**Updates:** every release says at the top whether Home Assistant needs a
restart. If only the panel changed, reloading the browser is enough (in the
Companion App: pull down on the panel, or close and reopen the app).

## What you get in Home Assistant

- **Nudoro panel** in the sidebar (admins): a summary at the top ("All calm"
  or what needs attention), open findings with *Got it*, *Later* and
  *Ignore this device*, the question **"Should Nudoro tell you things like
  this?"** (*Yes, helpful* / *No, annoying*: the answer is how Nudoro learns
  what to push and what to keep quiet), plus a button per device that opens Home Assistant's
  own dialog with its values, history and settings (rename it there); the
  history of the last seven days by day; hidden
  findings; under *Settings* notifications (recipients to add, edit and
  remove, the switch for real notifications, a test brief), the automatic
  overview with groups to open, the outdoor thermometer to confirm and the
  wait times, and each detector's statistics. Every finding shows its
  **importance** from 0 to 100 and its tier; tap it to see what it is made of
  (urgency, significance, category, whether you can act, repeats, your
  ratings) and from which value a push comes; see
  [How findings are scored](#how-findings-are-scored).
- **Sensors** "Open findings" and "Shadow log", **switch** "Shadow mode",
  **button** "Send daily brief now" (always sends a message, "Nothing new,
  all is well" if needed, also in shadow mode: a quick test that pushes
  arrive), **event** "New finding" (event type =
  category) and the bus event `nudoro_finding`.
- **Actions** `nudoro.get_findings`, `nudoro.feedback`, `nudoro.acknowledge`,
  `nudoro.snooze`, `nudoro.send_digest`.
- **Assist and AI agents**: an LLM API called *Nudoro*. Select it in your
  conversation agent, or in the Model Context Protocol Server integration, and
  ask "Anything notable?". Its tools only read findings and record answers;
  they cannot switch anything.
- **Diagnostics** with all stored findings.

## Principles

- **Works without AI.** Rules, your home's own normal values and templates do
  the job. An AI makes answers friendlier; MCP lets external agents ask. Both
  are optional.
- **Rather silent than annoying.** Shadow mode first, budget, bundling, quiet
  hours, ratings that dampen.
- **Every hint says why.**
- **Safety is built in.** Nudoro switches nothing today; it only reports.
  For actions it may suggest later, a fixed rule already applies: locks,
  alarm panels, sirens, valves, garage doors and gates are never switched
  automatically and can only be confirmed in the app, never by voice. Other
  dangerous devices (oven, fan heater) will get their own list in the panel
  with that feature; there is nothing to set up for it now.
- **Not a certified safety system.** Alarms are passed on as fast as
  possible, but certified detectors with their own siren stay essential.
- **Local first.** Your data stays in Home Assistant.

## Development

```bash
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

The decision logic lives in `custom_components/nudoro/core` and must not import
Home Assistant; a test enforces this. `tools/backtest.py` replays the normal
value checks over exported hourly statistics and prints how many findings each
threshold would have raised per week.

To release, set the version in `custom_components/nudoro/manifest.json`, merge
into `main`, then push a matching tag or run the *Release* workflow. HACS
offers the GitHub release as an update.

---

<a id="deutsch"></a>

## Deutsch

### Warum Nudoro die fehlende Schicht ist

Home Assistant weiß alles über dein Haus: jedes Fenster, jeden Zähler, jedes
Thermostat, jede Batterie. Was es nicht weiß: **was davon dich gerade
interessieren sollte.**

| Schicht | Was Home Assistant bietet | Was fehlt |
| --- | --- | --- |
| Sensoren | Den Zustand von allem | Nichts. Die Daten sind da. |
| Automationen | „Wenn das, dann das“ | Du musst jede Situation vorhersehen und eine Regel dafür schreiben |
| Benachrichtigungen | Einen Kanal aufs Handy | Niemand entscheidet, was eine Unterbrechung wert ist |
| Dashboards | Alles auf einen Blick | Du musst hinschauen und wissen, wonach |
| **Nudoro** | **Entscheidet, was bemerkenswert ist, sagt es der richtigen Person zur richtigen Zeit, begründet es und lernt aus deinen Antworten** | |

Die meisten Häuser haben eines von zwei Problemen: zu wenige Regeln, dann
bleiben die Gefriertruhe, die nicht mehr kühlt, das offene Fenster im Regen
oder die Heizung gegen das offene Fenster unbemerkt; oder zu viele
Benachrichtigungen, dann schaltet man alle stumm. Nudoro sitzt zwischen den
Daten und deiner Aufmerksamkeit:

- Es **beobachtet das ganze Haus von selbst**. Kein YAML, keine Regeln, keine
  Labels: Es liest Geräteklassen, Namen, Bereiche und die Langzeitstatistik,
  die Home Assistant ohnehin führt, und lernt, was bei dir normal ist.
- Es **filtert**. Jeder Befund bekommt Punkte aus Dringlichkeit, Wichtigkeit,
  Neuheit und deinen bisherigen Bewertungen. Nur das Wichtigste kommt als
  Push, der Rest im Tagesbrief oder im Panel.
- Es **verteilt**. Jede Person bekommt nur die für sie freigeschalteten
  Kategorien, zu einem passenden Moment: Ruhezeit, Tagesbudget, „wenn sie
  heimkommt“.
- Es **begründet und lernt**. Jeder Hinweis sagt, warum. „Hilfreich“ und
  „Nervt“ ändern, wie laut dieselbe Situation beim nächsten Mal ist.
- Es **schaltet nie selbst**, wo es darauf ankommt: Schlösser, Alarmanlagen,
  Sirenen, Ventile, Garagentore und Tore werden nie automatisch geschaltet.

> **Stand:** früh, aber schon gut nutzbar. Nudoro startet im
> **Schattenmodus**: Es protokolliert nur, was es gesagt hätte, damit du es
> bewerten kannst, bevor jemand einen Push bekommt.

### Was Nudoro von selbst bemerkt

| Bereich | Befund | Woran es das erkennt |
| --- | --- | --- |
| Sicherheit | **Sicherheitsalarm**: Wasser-, Rauch-, Gas-, CO- oder Hitzemelder an. Immer kritisch | Geräteklasse; Regensensoren von Wetterstationen zählen nicht |
| Sicherheit | **Bewegung bei Abwesenheit**: Bewegung im Haus, während alle weg sind | Personen; Außen- und Kamerasensoren zählen nicht |
| Sicherheit | **Niemand zu Hause** und ein Fenster, eine Tür oder das Garagentor ist offen | Personen und Kontakte |
| Wetter und Gebäude | **Fenster und Regen**: Fenster offen, Regen in der nächsten Stunde | Stündliche Vorhersage der Wetter-Entität |
| Wetter und Gebäude | **Zu lange offen**: deutlich länger, als dieses Fenster oder diese Tür sonst offen ist, gelernt aus den letzten vier Wochen (bis es das weiß: Fenster 2 h, Tür oder Garagentor 15 min; eine feste Zeit lässt sich im Panel einstellen). Was eine Automation geöffnet hat, bleibt unbeachtet; der Push sagt, wer geöffnet hat | Kontakte und Abdeckungen |
| Heizung und Energie | **Heizen bei offenem Fenster**: Thermostat heizt, ein Fenster im selben Bereich ist seit 10 min offen (einstellbar) | Thermostate und Bereiche |
| Heizung und Energie | **Heizung ohne Wirkung**: heizt seit 2 h, der Raum liegt noch 1 °C unter dem Ziel und wird nicht wärmer | Thermostat-Temperaturen |
| Heizung und Energie | **Abweichung vom Normalwert**: Verbrauch oder Raumklima drei Stunden am Stück oder einen ganzen Tag weit weg vom Üblichen | Langzeitstatistik (siehe unten) |
| Heizung und Energie | **Grundlast gestiegen**: niedrigste Nachtstunde beim Strom deutlich über den üblichen Nächten | Langzeitstatistik |
| Heizung und Energie | **Woche auffällig**: die letzten 7 Tage eines Zählers weit weg von derselben Jahreszeit früherer Jahre oder von dem, was das Wetter erklärt | Tageswerte aus bis zu vier Jahren, Außentemperatur |
| Haushalt | **Gerät fertig**: Waschmaschine, Trockner oder Spülmaschine ist durch | Leistungssensor (Name oder in den Optionen gewählt) |
| Haushalt | **Kühlt ohne Pause**: Kompressor von Kühlschrank oder Gefriertruhe läuft dreimal so lang wie sonst | Leistungssensor; Nudoro lernt die übliche Laufzeit |
| Haushalt | **Täglicher Lauf blieb aus**: was täglich laufen muss (Poolpumpe), war 26 h aus | In den Optionen gewählt |
| Gerätezustand | **Batterie schwach**: Wechselbatterie unter 15 %, ein Befund pro Gerät | Akkus (Handys, Hausspeicher) bleiben draußen |
| Gerätezustand | **Meldet sich nicht**: Kontakt-, Sicherheits-, Klimasensor, Abdeckung oder Schloss 6 h nicht erreichbar; ein Befund pro Gerät, egal wie viele seiner Entitäten fehlen | Verfügbarkeit |
| Gerätezustand | **Integration ausgefallen**: viele Geräte einer Integration (Zigbee, Z-Wave, MQTT, Shelly …) seit 15 min gleichzeitig nicht erreichbar: **ein** Befund mit der vermutlichen Ursache (Koordinator, Bridge, Broker, Netzwerk) statt einer pro Gerät | Verfügbarkeit und Integration jedes Geräts |
| Gerätezustand | **Sensor hängt**: Batterie-Thermometer ist erreichbar, sendet aber 12 h nichts | Zeit der letzten Meldung |

> **Kein zertifiziertes Sicherheitssystem.** Nudoro gibt weiter, was deine
> Rauch-, CO-, Gas- und Wassermelder melden, hängt dabei aber von Home
> Assistant, deinem Netzwerk, den Integrationen und deinem Handy ab. Behalte
> zertifizierte Melder mit eigenem Alarmton (Rauch- und CO-Melder nach
> EN 14604 / EN 50291) und verlass dich dort, wo es um Leben oder Eigentum
> geht, nicht allein auf Nudoro.

Im Panel zeigt **„Automatisch beobachtet“**, was Nudoro bei dir gefunden hat:
wie viele Fenster, Melder, Thermostate, Zähler und so weiter, welches
Außenthermometer es vorschlägt und welche Zähler dem Wetter folgen.

**Tippe auf eine Gruppe**, dann siehst du jedes Gerät darin, nach Raum
sortiert und mit seiner Art (Wasser, Rauch, Fenster, Tür …). Dort kannst du:

- **ein Gerät herausnehmen**, nur aus dieser Gruppe (✕), und später wieder
  aufnehmen;
- **ein Gerät hinzufügen**, das Nudoro nicht erkannt hat, etwa einen
  Leckagesensor ohne Geräteklasse oder einen Kontakt, der als Tür gelten soll;
- auf ein Gerät tippen, um den Home-Assistant-Dialog mit Werten und
  Einstellungen zu öffnen.

Neue Geräte ordnet Nudoro innerhalb einer Stunde selbst ein und markiert sie
eine Woche lang als **neu**, in der Gruppe und in einer Zeile über der
Übersicht.

**Länger offen als üblich.** Jede Nacht liest Nudoro die letzten vier Wochen
Verlauf und lernt je Fenster, Tür und Tor, wie lange es üblicherweise offen
ist (90 % der Öffnungen). Es meldet, wenn eines deutlich länger offen ist:
anderthalbmal so lange und mindestens zehn Minuten mehr. Das Badfenster, das
5 bis 12 Minuten gelüftet wird, kommt nach etwa 22 Minuten; die Terrassentür,
die im Sommer den ganzen Nachmittag offen steht, bleibt in Ruhe. Unter
*Fenster, Türen, Tore* steht an jedem Gerät, was Nudoro gelernt hat. Bis ein
Gerät zehn Öffnungen hat, gilt der Standard (Fenster 2 h, Tür und Garagentor
15 min). Eine Zahl dort legt die Zeit stattdessen fest; leer lassen heißt
lernen. Die Zeit für „Fenster beim Heizen“ ist immer fest. Änderungen gelten
sofort, ohne Neustart.

**Wer hat geöffnet.** Nudoro unterscheidet, ob eine Person (App, Dashboard),
eine Automation oder das Gerät selbst etwas geändert hat. Ein Fenster oder
Tor, das eine Automation geöffnet hat, etwa zum nächtlichen Lüften, gilt
nicht als zu lange offen: Es wurde mit Absicht geöffnet. Hat eine Person
geöffnet, steht im Push, wer.

### Normalwerte, Jahreszeit und Wetter

Home Assistant führt für jeden Sensor mit `state_class` eine stündliche
Langzeitstatistik, über Jahre. Nudoro baut daraus je Sensor ein Profil der
letzten acht Wochen (Werktag und Wochenende, jede Stunde) mit Median und
robuster Streuung, sodass einzelne Ausreißer es kaum verschieben. Mit dieser
Historie gibt es keine Lernphase; neue Sensoren werden nach einer Woche
beurteilt.

- Von selbst beobachtet: Leistung, Energie, Gas und Wasser, aber nicht
  Erzeugung, Einspeisung und Speicher (PV, Wechselrichter und ihre Marken,
  Batterien, Netz, Wallbox) und Hilfssummen wie Verbrauchszähler-Helfer;
  Raumtemperatur, Feuchte und CO₂. Ein Thermometer gilt als Raumsensor, wenn
  sein Gerät auch Feuchte meldet, mit Batterie läuft oder zu einem Thermostat
  gehört (Fußbodenheizung wie Schlüter), oder wenn es am Strom hängt, einem
  Bereich zugeordnet ist und sein Gerät weder schaltet noch Strom misst. So
  bleiben Backofen, 3D-Drucker und Boiler draußen, ebenso Sollwerte, Außen-,
  Wetter- und Chip-Temperaturen.
- Gemeldet wird nur, was zu dieser Stunde in den letzten acht Wochen **noch nie
  so vorkam**, nicht bloß selten. Geräte, die man ab und zu nutzt (Lampe,
  Drucker), bleiben deshalb ruhig.
- **Ein Befund pro Gerät**: Eine Wärmepumpe mit Leistungssensor und zwei
  Zählern wird nur einmal gemeldet.
- **Neuer Normalwert**: Bekommt ein Gerät eine neue Aufgabe (der Shelly der
  Wohnzimmerlampen hängt jetzt am Heizlüfter im Bad), im ⋮-Menü des Befunds
  *Neuer Normalwert* wählen. Nudoro hakt den Befund ab und lernt das Gerät ab
  dann neu, still, bis eine Woche neuer Werte da ist.
- **Heizung** (Wärmepumpen, Heizungszähler und alle Zähler, die der
  Außentemperatur folgen) wird nur im wöchentlichen Wettervergleich beurteilt,
  nicht nach Stunden oder Nächten: Der Beginn der Heizsaison ist keine
  Auffälligkeit.
- Bei Zählern wird die letzte Woche mit derselben Jahreszeit aus bis zu vier
  Vorjahren verglichen.
- Nudoro **schlägt dein Außenthermometer vor** und prüft je Zähler, ob sein
  Tagesverbrauch der Kälte folgt. Für diese Zähler zählt, ob der Verbrauch zum
  Wetter der Woche passt: Eine kalte Woche ist kein Fehler, eine milde Woche
  mit hohem Heizverbrauch schon.
- Kleine absolute Änderungen zählen nie (zum Beispiel unter 30 W oder 2 °C).

### Wie Befunde ankommen

| Stufe | Wann | Wie |
| --- | --- | --- |
| Sofort | Hohe Punkte oder kritisch | Push mit **Abhaken**, **Später**, **Nervt**, **Hilfreich** |
| Nächster Moment | Bald wissenswert | Push, sobald die Person zu Hause ist |
| Tagesbrief | Kann warten | Eine Nachricht am Tag zur eingestellten Zeit |
| Auf Nachfrage | Niedrige Punkte | Panel, Sensor, Aktionen und KI-Agenten |

- Die **Ruhezeit** hält alles außer Kritischem zurück; was danach noch offen
  ist, kommt dann.
- Ein **Tagesbudget** pro Person begrenzt die Pushes, der Rest wandert in den
  Brief.
- **Kritisches** kommt immer durch und geht an alle Admins.
- **Stille Geräte, hängende Sensoren und schwache Batterien kommen gebündelt.**
  Ab zwei zeigt das Panel eine Karte („7 Geräte melden sich nicht“) mit *Alle
  abhaken* und *Alle später*; *Alle zeigen* listet jedes Gerät mit Raum, einem
  Knopf zum Öffnen und eigenem *Abhaken*. Im Tagesbrief stehen sie in einer
  Zeile mit den Namen.
- Ist die Situation vorbei (Fenster zu), wird die Warnung auf dem Handy leise
  zur **Entwarnung** („Haustür: wieder in Ordnung.“). Sie ersetzt die Warnung,
  statt eine neue Mitteilung anzulegen, und macht keinen Ton; in der Ruhezeit
  verschwindet die Warnung einfach, außer bei kritischen Alarmen. Unter
  *Einstellungen → Benachrichtigungen* lässt sich das ausschalten, dann
  verschwindet die Warnung nur. *Abhaken* blendet einen Befund aus, bis die
  Situation vorbei ist; *Später* erinnert in einer Stunde erneut.

### Wie Befunde gewertet werden

Jeder Befund bekommt eine **Wichtigkeit von 0 bis 100**. Im Panel zeigt ein
Tippen darauf genau diese Rechnung für den Befund. Vier Teile ergeben die
Grundpunkte:

| Teil | Bis zu | Was zählt |
| --- | --- | --- |
| Dringlichkeit | 35 | Wie bald etwas passieren sollte. Tür offen, niemand zu Hause: 90 %. Schwache Batterie: 10–30 %. |
| Bedeutung | 25 | Wie schlimm es wäre. Wasseralarm: 100 %. Ungewöhnlicher Verbrauch: 50–60 %. |
| Kategorie | 20 | Sicherheit 100 %, Wetter und Gebäude 80 %, Energie und Gerätezustand 60 %, Haushalt 50 %, Komfort 30 %. |
| Man kann etwas tun | 20 | Volle Punkte, wenn du etwas dagegen tun kannst. |

Danach wird skaliert:

- **Wiederholung**: Jede Wiederholung derselben Situation innerhalb von 24
  Stunden kostet 15 %, höchstens bis zur Hälfte. Eine Tür, die zweimal am Tag
  zu lange offen steht, kommt weiter durch; ein Fenster, das ständig nervt,
  rutscht in den Tagesbrief.
- **Deine Bewertungen** (*Ja, hilfreich* / *Nein, nervt* im Panel,
  *Hilfreich* / *Nervt* am Push) für dieselbe Situation zählen am meisten,
  die für den ganzen Detektor ein wenig. Zweimal „nervt“ für dasselbe Fenster
  halbieren die Wichtigkeit, einmal „hilfreich“ hebt sie um die Hälfte. Der Faktor
  bleibt zwischen 0,4 und 1,6. Bewertungen zählen, solange die Befunde
  aufbewahrt werden (30 Tage).
- **Kritische** Befunde (Wasser, Rauch, Gas, CO) fallen nie unter 80, egal
  wie bewertet wurde.

Das Ergebnis bestimmt die Stufe: **ab 75 sofort, ab 55 im nächsten Moment,
ab 35 im Tagesbrief, ab 15 auf Nachfrage**. Unter 15 schweigt Nudoro.

Zwei Beispiele:

- Haustür offen, niemand zu Hause: 31,5 + 22,5 + 20 + 20 = **94 → sofort**.
- Batterie der Fernbedienung bei 0 %: 10,5 + 10 + 12 + 20 = **53 →
  Tagesbrief** (knapp unter dem nächsten Moment).

### Einrichtung – ohne YAML und ohne Entwicklerwerkzeuge

1. In HACS `https://github.com/FabianWeyerstall/ha-nudoro` als
   benutzerdefiniertes Repository vom Typ *Integration* hinzufügen, **Nudoro**
   installieren und neu starten.
2. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Nudoro.** Die
   vorgeschlagene Wetter-Entität übernehmen (optional). Nudoro startet im
   Schattenmodus.
3. **Nudoro** in der Seitenleiste öffnen. Unter *Einstellungen* bei *Automatisch
   beobachtet* das **vorgeschlagene Außenthermometer bestätigen** oder ein
   anderes wählen. Ein paar Tage bewerten, was der Schattenmodus protokolliert.
4. Im Panel unter **Einstellungen → Benachrichtigungen** **Empfänger
   hinzufügen** (oder auf der Seite der Integration). Ist noch niemand
   eingerichtet, führt der Hinweis oben im Panel direkt dorthin. Wähle ein Handy mit Companion App (mit Knöpfen), eine
   Benachrichtigungs-Entität (Telegram, ein Display) oder einen anderen
   notify-Dienst, optional die Person, und *Admin* oder die Kategorien für
   diese Person. Dort lassen sich Empfänger auch bearbeiten und entfernen.
5. In derselben Karte **Echte Benachrichtigungen senden** einschalten. Das
   schaltet den Schattenmodus aus (geht auch mit dem Schalter am Nudoro-Gerät
   oder in den Optionen).

Alles Weitere steht in den **Optionen** der Integration, in zwei Abschnitten:

- **Zustellung**: Uhrzeit des Tagesbriefs, Ruhezeit, Unterbrechungen pro Tag.
- **Geräte**: Außenthermometer, was täglich laufen muss, Geräte mit
  „fertig“-Meldung, Kühl- und Gefriergeräte, deren Namen Nudoro nicht erkennt,
  weitere Sensoren für Normalwerte und Geräte, die Nudoro ignorieren soll. Jede
  Liste nimmt mehrere Geräte; nach jeder Auswahl erscheint ein neues Feld.
  Bequemer: im Panel unter *Einstellungen → Automatisch beobachtet* die Gruppe
  öffnen und dort Geräte hinzufügen oder herausnehmen. Ein Gerät lässt sich
  auch direkt an einem Befund im Panel ignorieren.

Labels (`nudoro_ignore`, `nudoro_daily_run`, `nudoro_appliance`,
`nudoro_cooling`, `nudoro_baseline`, `nudoro_outdoor`) funktionieren weiter,
gebraucht werden sie nicht.

**Updates:** Jedes Release sagt ganz oben, ob Home Assistant neu starten muss.
Hat sich nur das Panel geändert, reicht es, den Browser neu zu laden (in der
Companion App: im Panel nach unten ziehen oder die App schließen und wieder
öffnen).

### Was du in Home Assistant bekommst

- **Nudoro-Panel** in der Seitenleiste (Admins): oben eine Zusammenfassung
  („Alles ruhig“ oder was Aufmerksamkeit braucht), offene Befunde mit
  *Abhaken*, *Später* und *Dieses Gerät ignorieren*, die Frage **„Soll Nudoro
  dir so etwas melden?“** (*Ja, hilfreich* / *Nein, nervt*: daraus lernt
  Nudoro, was es pusht und was es für sich behält), dazu je Gerät
  ein Knopf, der den Home-Assistant-Dialog mit Werten, Verlauf und
  Einstellungen öffnet (dort lässt es sich auch umbenennen); der Verlauf der
  letzten 7 Tage nach Tagen; ausgeblendete Befunde; die automatische Übersicht
  unter *Einstellungen* die Benachrichtigungen (Empfänger hinzufügen,
  bearbeiten, entfernen, Schalter für echte Benachrichtigungen, Test-Tagesbrief),
  die Übersicht mit aufklappbaren Gruppen, dem Außenthermometer zum Bestätigen
  und den Wartezeiten, und die Statistik je Detektor.
  Jeder Befund zeigt seine **Wichtigkeit** von 0 bis 100 und seine
  Stufe; antippen zeigt, woraus sie sich zusammensetzt (Dringlichkeit,
  Bedeutung, Kategorie, ob man etwas tun kann, Wiederholung, deine
  Bewertungen) und ab welchem Wert ein Push kommt; siehe
  [Wie Befunde gewertet werden](#wie-befunde-gewertet-werden).
- **Sensoren** „Offene Befunde“ und „Schattenprotokoll“, **Schalter**
  „Schattenmodus“, **Knopf** „Tagesbrief jetzt senden“ (schickt immer eine
  Nachricht, notfalls „Nichts Neues, alles in Ordnung“, auch im
  Schattenmodus: ein schneller Test, ob Pushes ankommen), **Ereignis** „Neuer
  Befund“ (Ereignistyp = Kategorie) und das Bus-Ereignis `nudoro_finding`.
- **Aktionen** `nudoro.get_findings`, `nudoro.feedback`, `nudoro.acknowledge`,
  `nudoro.snooze`, `nudoro.send_digest`.
- **Assist und KI-Agenten**: eine LLM-API namens *Nudoro*. Im
  Sprachassistenten oder im MCP-Server auswählen und „Gibt es was?“ fragen. Die
  Werkzeuge lesen nur Befunde und nehmen Antworten entgegen; schalten können
  sie nichts.
- **Diagnose** mit allen gespeicherten Befunden.

### Grundsätze

- **Funktioniert ohne KI.** Regeln, die Normalwerte deines Hauses und
  Vorlagen reichen. Eine KI formuliert freundlicher, über MCP können externe
  Agenten fragen. Beides ist optional.
- **Lieber schweigen als nerven.** Erst Schattenmodus, dann Budget, Bündeln,
  Ruhezeit und Bewertungen, die dämpfen.
- **Jeder Hinweis sagt, warum.**
- **Sicherheit ist eingebaut.** Nudoro schaltet heute gar nichts, es meldet
  nur. Für Aktionen, die es später vorschlagen darf, gilt schon jetzt eine
  feste Regel: Schlösser, Alarmanlagen, Sirenen, Ventile, Garagentore und Tore
  werden nie automatisch geschaltet und nur in der App bestätigt, nie per
  Sprache. Weitere gefährliche Geräte (Backofen, Heizlüfter) bekommen mit
  dieser Funktion eine eigene Liste im Panel; jetzt ist dafür nichts
  einzurichten.
- **Kein zertifiziertes Sicherheitssystem.** Alarme gibt Nudoro so schnell
  wie möglich weiter, zertifizierte Melder mit eigener Sirene bleiben trotzdem
  unverzichtbar.
- **Lokal zuerst.** Deine Daten bleiben in Home Assistant.

## License

[Apache-2.0](LICENSE)
