"""Texts for notifications in German and English.

The panel has the same templates in JavaScript. Detectors store a
``reason_key`` and ``reason_data``; this module turns them into a sentence.
Unknown keys fall back to the English ``reason`` the detector wrote.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from .models import Finding

_Template = Callable[[Mapping[str, Any]], str]


def _number(value: Any, language: str) -> str:
    """Format a number the way people of that language write it."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return str(value)
    text = f"{value:,.3f}".rstrip("0").rstrip(".")
    if language == "de":
        text = text.replace(",", "\u202f").replace(".", ",")
    else:
        text = text.replace(",", "\u202f")
    return text


def _amount(data: Mapping[str, Any], name: str, language: str) -> str:
    unit = data.get("unit") or ""
    return f"{_number(data.get(name), language)} {unit}".strip()


def _battery(data: Mapping[str, Any], language: str) -> str:
    if data.get("level") is None:
        return (
            f"{data['entity']}: Batterie schwach"
            if language == "de"
            else f"{data['entity']}: battery low"
        )
    if language == "de":
        return f"{data['entity']}: Batterie bei {data['level']} %"
    return f"{data['entity']}: battery at {data['level']} %"


_KINDS: Final[Mapping[str, Mapping[str, str]]] = {
    "en": {
        "moisture": "water",
        "smoke": "smoke",
        "gas": "gas",
        "carbon_monoxide": "carbon monoxide",
        "heat": "heat",
        "safety": "safety",
    },
    "de": {
        "moisture": "Wasser",
        "smoke": "Rauch",
        "gas": "Gas",
        "carbon_monoxide": "Kohlenmonoxid",
        "heat": "Hitze",
        "safety": "Sicherheit",
    },
}

_TEMPLATES: Final[Mapping[str, Mapping[str, _Template]]] = {
    "en": {
        "window_rain": lambda d: (
            f"Rain in about {d['minutes']} min and {d['entity']} is open"
        ),
        "open_too_long": lambda d: (
            f"{d['entity']} has been open for {d['minutes']} min"
            + (f", usually up to {d['usual']} min" if d.get("usual") else "")
            + (f" (opened by {d['by']})" if d.get("by") else "")
        ),
        "nobody_home_open": lambda d: f"Nobody is home and {d['entity']} is open",
        "battery_low": lambda d: _battery(d, "en"),
        "unavailable": lambda d: (
            f"{d['entity']} has not reported for {d['hours']} h"
            + (f" ({d['count']} entities)" if d.get("count") else "")
        ),
        "unavailable_group": lambda d: (
            f"{d['source']}: {d['count']} of {d['total']} devices unreachable "
            f"together for {_span(d['minutes'], 'en')}, most likely the "
            "coordinator, bridge, broker or network"
        ),
        "baseline_high": lambda d: (
            f"{d['entity']}: {d['hours']} h well above normal "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_low": lambda d: (
            f"{d['entity']}: {d['hours']} h well below normal "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_day_high": lambda d: (
            f"{d['entity']}: yesterday well above normal "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_day_low": lambda d: (
            f"{d['entity']}: yesterday well below normal "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_night_high": lambda d: (
            f"{d['entity']}: base load last night higher than usual "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "stale": lambda d: (
            f"{d['entity']} has sent no new value for {d['hours']} h"
            + (f" ({d['count']} sensors)" if d.get("count") else "")
        ),
        "baseline_season_high": lambda d: (
            f"{d['entity']}: last 7 days more than usual for this time of year "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_season_low": lambda d: (
            f"{d['entity']}: last 7 days less than usual for this time of year "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_weather_high": lambda d: (
            f"{d['entity']}: last 7 days more than usual for this weather "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "baseline_weather_low": lambda d: (
            f"{d['entity']}: last 7 days less than usual for this weather "
            f"({_amount(d, 'value', 'en')} instead of about "
            f"{_amount(d, 'expected', 'en')})"
        ),
        "heating_window": lambda d: (
            f"{d['area']}: heating while {d['window']} has been open for "
            f"{d['minutes']} min"
        ),
        "heating_ineffective": lambda d: (
            f"{d['entity']}: heating for {d['hours']} h, but the room stays at "
            f"{_number(d['current'], 'en')} °C"
        ),
        "safety_alarm": lambda d: (
            f"Alarm: {d['entity']} ({_KINDS['en'].get(d['kind'], d['kind'])})"
        ),
        "motion_away": lambda d: f"Nobody is home, but {d['entity']} saw motion",
        "cooling_continuous": lambda d: (
            f"{d['entity']} has been cooling non-stop for {d['minutes']} min"
        ),
        "appliance_done": lambda d: f"{d['entity']} is done",
        "expected_run_missing": lambda d: (
            f"{d['entity']} has not run for {d['hours']} h, it should daily"
        ),
    },
    "de": {
        "window_rain": lambda d: (
            f"Regen in etwa {d['minutes']} min und {d['entity']} ist offen"
        ),
        "open_too_long": lambda d: (
            f"{d['entity']} ist seit {d['minutes']} min offen"
            + (f", üblich sind bis {d['usual']} min" if d.get("usual") else "")
            + (f" (geöffnet von {d['by']})" if d.get("by") else "")
        ),
        "nobody_home_open": lambda d: (
            f"Niemand ist zu Hause und {d['entity']} ist offen"
        ),
        "battery_low": lambda d: _battery(d, "de"),
        "unavailable": lambda d: (
            f"{d['entity']} meldet sich seit {d['hours']} h nicht"
            + (f" ({d['count']} Entitäten)" if d.get("count") else "")
        ),
        "unavailable_group": lambda d: (
            f"{d['source']}: {d['count']} von {d['total']} Geräten seit "
            f"{_span(d['minutes'], 'de')} gleichzeitig nicht erreichbar, "
            "vermutlich Koordinator, Bridge, Broker oder Netzwerk"
        ),
        "baseline_high": lambda d: (
            f"{d['entity']}: seit {d['hours']} h deutlich über normal "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_low": lambda d: (
            f"{d['entity']}: seit {d['hours']} h deutlich unter normal "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_day_high": lambda d: (
            f"{d['entity']}: gestern deutlich über normal "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_day_low": lambda d: (
            f"{d['entity']}: gestern deutlich unter normal "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_night_high": lambda d: (
            f"{d['entity']}: Grundlast letzte Nacht höher als sonst "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "stale": lambda d: (
            f"{d['entity']} sendet seit {d['hours']} h keinen neuen Wert"
            + (f" ({d['count']} Sensoren)" if d.get("count") else "")
        ),
        "baseline_season_high": lambda d: (
            f"{d['entity']}: letzte 7 Tage mehr als für diese Jahreszeit üblich "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_season_low": lambda d: (
            f"{d['entity']}: letzte 7 Tage weniger als für diese Jahreszeit üblich "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_weather_high": lambda d: (
            f"{d['entity']}: letzte 7 Tage mehr als für dieses Wetter üblich "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "baseline_weather_low": lambda d: (
            f"{d['entity']}: letzte 7 Tage weniger als für dieses Wetter üblich "
            f"({_amount(d, 'value', 'de')} statt etwa "
            f"{_amount(d, 'expected', 'de')})"
        ),
        "heating_window": lambda d: (
            f"{d['area']}: Heizung läuft, {d['window']} ist seit "
            f"{d['minutes']} min offen"
        ),
        "heating_ineffective": lambda d: (
            f"{d['entity']}: Heizung läuft seit {d['hours']} h, der Raum bleibt "
            f"bei {_number(d['current'], 'de')} °C"
        ),
        "safety_alarm": lambda d: (
            f"Alarm: {d['entity']} ({_KINDS['de'].get(d['kind'], d['kind'])})"
        ),
        "motion_away": lambda d: (
            f"Niemand ist zu Hause, aber {d['entity']} meldet Bewegung"
        ),
        "cooling_continuous": lambda d: (
            f"{d['entity']} kühlt seit {d['minutes']} min ohne Pause, Tür offen?"
        ),
        "appliance_done": lambda d: f"{d['entity']} ist fertig",
        "expected_run_missing": lambda d: (
            f"{d['entity']} lief seit {d['hours']} h nicht, sollte täglich"
        ),
    },
}

_UI: Final[Mapping[str, Mapping[str, str]]] = {
    "en": {
        "title": "Nudoro",
        "digest_title": "Nudoro: daily brief",
        "digest_more": "and {count} more in the Nudoro panel",
        "helpful": "Helpful",
        "annoying": "Annoying",
        "acknowledge": "Got it",
        "later": "Later",
        "nothing": "Nothing notable right now.",
        "digest_nothing": "Nothing new, all is well.",
        "group_unavailable": "{count} devices not reporting: {names}",
        "group_stale": "{count} sensors sending nothing new: {names}",
        "group_battery_low": "{count} batteries low: {names}",
        "resolved_title": "All clear",
        "resolved": "{subject}: back to normal.",
        "digest_shadow": "Shadow mode is on: findings are not sent yet.",
        "open_intro": "Open findings:",
    },
    "de": {
        "title": "Nudoro",
        "digest_title": "Nudoro: Tagesbrief",
        "digest_more": "und {count} weitere im Nudoro-Panel",
        "helpful": "Hilfreich",
        "annoying": "Nervt",
        "acknowledge": "Abhaken",
        "later": "Später",
        "nothing": "Gerade gibt es nichts Bemerkenswertes.",
        "digest_nothing": "Nichts Neues, alles in Ordnung.",
        "group_unavailable": "{count} Geräte melden sich nicht: {names}",
        "group_stale": "{count} Sensoren senden nichts Neues: {names}",
        "group_battery_low": "{count} Batterien schwach: {names}",
        "resolved_title": "Entwarnung",
        "resolved": "{subject}: wieder in Ordnung.",
        "digest_shadow": "Schattenmodus ist an: Befunde werden noch nicht gesendet.",
        "open_intro": "Offene Befunde:",
    },
}


def language_of(code: str | None) -> str:
    """Return "de" for German, otherwise "en"."""
    return "de" if (code or "").lower().startswith("de") else "en"


def ui_text(key: str, language: str) -> str:
    """Return a fixed text of notifications in ``language``."""
    return _UI[language_of(language)][key]


def _span(minutes: int, _language: str) -> str:
    """Return a duration as minutes, or hours from two hours on."""
    if minutes < 120:
        return f"{minutes} min"
    return f"{minutes // 60} h"


def finding_text(finding: Finding, language: str) -> str:
    """Return the localized sentence for a finding."""
    template = _TEMPLATES[language_of(language)].get(finding.reason_key)
    if template is None:
        return finding.reason
    try:
        return template(finding.reason_data)
    except (KeyError, TypeError, ValueError):
        return finding.reason


# Detectors whose findings are listed together, one line per kind.
GROUPED_DETECTORS: Final = ("unavailable", "stale", "battery_low")


def digest_lines(findings: Sequence[Finding], language: str) -> list[str]:
    """Return the brief's lines: one per finding, silent devices together.

    Two or more silent devices, stuck sensors or weak batteries become one
    line with their names, so a long outage does not flood the brief.
    """
    groups: dict[str, list[Finding]] = {}
    for finding in findings:
        if finding.detector in GROUPED_DETECTORS:
            groups.setdefault(finding.detector, []).append(finding)
    lines: list[str] = []
    done: set[str] = set()
    for finding in findings:
        group = groups.get(finding.detector, [])
        if len(group) < 2:
            lines.append(finding_text(finding, language))
            continue
        if finding.detector in done:
            continue
        done.add(finding.detector)
        names = [
            str(f.reason_data.get("entity") or f.reason_data.get("source"))
            for f in group
        ]
        shown = ", ".join(names[:5]) + (f" +{len(names) - 5}" if len(names) > 5 else "")
        lines.append(
            ui_text(f"group_{finding.detector}", language).format(
                count=len(group), names=shown
            )
        )
    return lines
