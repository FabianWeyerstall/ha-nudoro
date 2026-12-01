"""Normal values: what a sensor usually reads, and how far off it is now.

The Home Assistant layer reads hourly long-term statistics from the recorder.
This module turns them into a profile per sensor and judges recent hours and
the last day against it. Profiles are split into weekdays and weekends and
into the 24 hours of the day, all in the home's local time.

The normal range uses the median and the median absolute deviation, so a few
odd hours in the past barely move it. Small absolute changes never count:
a lamp drawing 4 W instead of 2 W is not worth anyone's attention.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from enum import StrEnum
from itertools import pairwise
import re
from statistics import median
from typing import Any, Final

from .snapshot import IGNORE_LABEL, EntitySnapshot, HouseSnapshot, is_excluded

# How much history a profile is built from. Eight weeks give about 40
# weekday and 16 weekend samples per hour and follow the seasons.
LOOKBACK: Final = timedelta(days=56)
# A profile judges nothing before it has seen this much history.
MIN_HISTORY: Final = timedelta(days=7)
MIN_HOURLY_SAMPLES: Final = 6
MIN_DAILY_SAMPLES: Final = 4
# A day counts only if most of its hours were recorded.
MIN_HOURS_PER_DAY: Final = 20
# The base load is the lowest hour between midnight and five in the morning,
# when hardly anything runs on purpose.
NIGHT_HOURS: Final = range(5)
MIN_NIGHT_HOURS: Final = 4

# 1.4826 * MAD estimates the standard deviation of normally spread data.
_MAD_SCALE: Final = 1.4826
# The spread is never taken as smaller than this share of the median.
_RELATIVE_FLOOR: Final = 0.10

# Users put this label on any sensor with statistics to watch its normal values.
BASELINE_LABEL: Final = "nudoro_baseline"
# Users put this label on the outdoor thermometer if Nudoro does not find it.
OUTDOOR_LABEL: Final = "nudoro_outdoor"
# Sensors watched without a label: consumption of power, energy, gas, water.
BASELINE_DEVICE_CLASSES: Final = frozenset({"power", "energy", "gas", "water"})
# Indoor climate is watched without a label too. Outdoor sensors follow the
# weather and stay out.
CLIMATE_DEVICE_CLASSES: Final = frozenset({"temperature", "humidity", "carbon_dioxide"})
# Words that put a sensor outside the living space.
_OUTSIDE_PARTS: Final = (
    "aussen",
    "außen",
    "outdoor",
    "outside",
    "draussen",
    "draußen",
    "garten",
    "garden",
    "terrasse",
    "terrace",
    "balkon",
    "balcony",
    "wetter",
    "weather",
    "dach",
    "roof",
    "carport",
    "einfahrt",
    "driveway",
    "garage",
    "pool",
)
# Words for readings that are not room climate.
_NOT_ROOM_PARTS: Final = (
    "soil",
    "erdreich",
    "taupunkt",
    "dew",
    "gefühlt",
    "feels",
    "cpu",
    "chip",
    "processor",
    "prozessor",
    "intern",
)
# Integrations that only bring weather data.
_WEATHER_PLATFORMS: Final = frozenset(
    {
        "accuweather",
        "brightsky",
        "buienradar",
        "dwd_weather_warnings",
        "met",
        "met_eireann",
        "metoffice",
        "open_meteo",
        "openweathermap",
        "pirateweather",
        "smhi",
        "tomorrowio",
        "weatherflow",
        "weatherflow_cloud",
        "weatherkit",
        "deutscher_wetterdienst",
        "dwd",
    }
)

# Generation, feed-in and storage follow the weather and the battery, not the
# household. Their swings are normal and stay out unless labelled.
_GENERATION_PARTS: Final = (
    "solar",
    "photovolt",
    "einspeis",
    "erzeug",
    "ertrag",
    "produc",
    "produktion",
    "generat",
    "yield",
    "inverter",
    "wechselrichter",
    "batter",
    "akku",
    "speicher",
    "storage",
    "charg",
    "entlad",
    "ladeleistung",
    "wallbox",
    "netzbezug",
    "export",
    "import",
    "feed",
    # Inverter and battery brands and their integrations.
    "sungrow",
    "fronius",
    "solaredge",
    "growatt",
    "kostal",
    "plenticore",
    "enphase",
    "envoy",
    "victron",
    "goodwe",
    "solax",
    "sonnen",
    "e3dc",
    "senec",
    "solarman",
    "deye",
    "hoymiles",
    "opendtu",
    "ahoy",
    "fusionsolar",
    "huawei_solar",
    "solis",
    "sofar",
    "powerwall",
    "ecoflow",
    "anker",
    "zendure",
)
# Integrations that repeat another sensor (daily, monthly totals).
_DUPLICATING_PLATFORMS: Final = frozenset({"utility_meter", "statistics"})
# Room sensors are recognised by their device: a room thermometer reports
# humidity, runs on a battery or belongs to a thermostat. A mains-powered
# thermometer in a room counts too, unless its device switches or meters
# power, like ovens, printers and boilers do.
_ROOM_SIBLING_CLASSES: Final = frozenset({"humidity", "battery"})
_APPLIANCE_SIBLING_CLASSES: Final = frozenset({"power", "energy"})
_APPLIANCE_SIBLING_DOMAINS: Final = frozenset({"switch", "fan"})
_NOT_ROOM_PARTS_TEMPERATURE: Final = (
    "drucker",
    "printer",
    "bambu",
    "prusa",
    "nozzle",
    "düse",
    "duese",
    "druckbett",
    "bed_temp",
    "backofen",
    "oven",
    "garraum",
    "herd",
    "kochfeld",
    "boiler",
    "warmwasser",
    "hot_water",
    "vorlauf",
    "rücklauf",
    "ruecklauf",
    "flow_temp",
    "return_temp",
    "kessel",
    "abgas",
    "kamin",
    "sauna",
)
_SETPOINT_PARTS: Final = ("ziel", "target", "soll", "setpoint", "set_point", "sollwert")
_GENERATION_WORDS: Final = re.compile(r"(?<![a-z0-9])(pv|soc|grid|ev)(?![a-z])")
_STORAGE_DEVICE_CLASSES: Final = frozenset({"energy_storage", "battery_charging"})

# The smallest difference worth mentioning, per unit. For meters this is per
# hour; a day must differ by four times as much.
_MATERIAL: Final[Mapping[str, float]] = {
    "W": 30.0,
    "kW": 0.03,
    "Wh": 30.0,
    "kWh": 0.03,
    "MWh": 0.00003,
    "°C": 2.0,
    "°F": 3.6,
    "K": 2.0,
    "%": 10.0,
    "m³": 0.02,
    "L": 20.0,
    "ft³": 0.7,
    "gal": 5.0,
    "CCF": 0.007,
    "ppm": 300.0,
}
_DAILY_MATERIAL_FACTOR: Final = 4.0


class Aggregation(StrEnum):
    """How an hour of statistics becomes one value."""

    # Measurements such as power or temperature: the hourly mean.
    MEAN = "mean"
    # Meters such as energy or water: how much they counted in the hour.
    CHANGE = "change"


@dataclass(frozen=True)
class HourValue:
    """One hour of statistics, starting at ``start``."""

    start: datetime
    value: float


@dataclass(frozen=True)
class Spread:
    """The normal range of a slot: median and a robust standard deviation."""

    median: float
    sigma: float
    count: int
    # The lowest and highest value seen in this slot. A value inside this
    # range happened before and is not reported, however rare it is.
    low: float = float("-inf")
    high: float = float("inf")

    def outside(self, value: float, direction: int) -> bool:
        """Return whether ``value`` is beyond anything seen in this slot."""
        return value > self.high if direction > 0 else value < self.low

    def z(self, value: float) -> float:
        """Return how many spreads ``value`` is away from the median."""
        return (value - self.median) / self.sigma


@dataclass(frozen=True)
class Profile:
    """What is normal for one sensor, by day type and hour."""

    # Keyed by (weekend, hour of day).
    hourly: Mapping[tuple[bool, int], Spread] = field(default_factory=dict, hash=False)
    # Keyed by weekend: the daily total (meters) or daily mean (measurements).
    daily: Mapping[bool, Spread] = field(default_factory=dict, hash=False)
    # The usual base load: the lowest night hour of each night.
    night: Spread | None = None
    first_seen: datetime | None = None
    last_seen: datetime | None = None

    @property
    def history(self) -> timedelta:
        """Return how much history the profile is built from."""
        if self.first_seen is None or self.last_seen is None:
            return timedelta(0)
        return self.last_seen - self.first_seen + timedelta(hours=1)

    @property
    def ready(self) -> bool:
        """Return whether the profile has seen enough history to judge."""
        return self.history >= MIN_HISTORY


@dataclass(frozen=True)
class BaselineReading:
    """Everything the baseline detector needs about one sensor."""

    entity_id: str
    aggregation: Aggregation
    unit: str | None
    profile: Profile
    # Completed hours, oldest first, covering at least yesterday and today.
    recent: tuple[HourValue, ...] = ()
    # Daily values (local days) over several years, for meters.
    days: Mapping[date, float] = field(default_factory=dict, hash=False)
    # Set when the meter's daily use clearly follows the outdoor temperature.
    weather_model: Any = None


@dataclass(frozen=True)
class Deviation:
    """A sensor that is clearly off its normal range."""

    # +1 above normal, -1 below.
    direction: int
    # The weakest deviation among the hours, in spreads: all were at least this.
    z: float
    # Average reading over the hours, or the day's value.
    value: float
    # What would have been normal for the same hours or day.
    expected: float
    # How many hours were off (0 for a daily or night deviation).
    hours: int = 0
    # "hours", "day" or "night".
    kind: str = "hours"


def material(unit: str | None) -> float:
    """Return the smallest difference worth mentioning for ``unit``."""
    return _MATERIAL.get(unit or "", 0.0)


def is_weekend(day: date) -> bool:
    """Return whether ``day`` is a Saturday or Sunday."""
    return day.weekday() >= 5


def spread_of(values: Sequence[float], floor: float) -> Spread | None:
    """Return the robust normal range of ``values``, or None if there are none."""
    if not values:
        return None
    mid = median(values)
    mad = median(abs(value - mid) for value in values)
    sigma = max(_MAD_SCALE * mad, _RELATIVE_FLOOR * abs(mid), floor, 1e-9)
    return Spread(
        median=mid,
        sigma=sigma,
        count=len(values),
        low=min(values),
        high=max(values),
    )


def daily_values(
    values: Iterable[HourValue], tz: tzinfo, aggregation: Aggregation
) -> dict[date, float]:
    """Return one value per local day that has enough recorded hours.

    Meters are summed (and scaled up for a few missing hours), measurements
    are averaged.
    """
    by_day: dict[date, list[float]] = defaultdict(list)
    for item in values:
        by_day[item.start.astimezone(tz).date()].append(item.value)
    result: dict[date, float] = {}
    for day, hours in by_day.items():
        if len(hours) < MIN_HOURS_PER_DAY:
            continue
        if aggregation is Aggregation.CHANGE:
            result[day] = sum(hours) * 24 / len(hours)
        else:
            result[day] = sum(hours) / len(hours)
    return result


def night_minima(values: Iterable[HourValue], tz: tzinfo) -> dict[date, float]:
    """Return the lowest night hour of every night with enough recorded hours."""
    by_night: dict[date, list[float]] = defaultdict(list)
    for item in values:
        local = item.start.astimezone(tz)
        if local.hour in NIGHT_HOURS:
            by_night[local.date()].append(item.value)
    return {
        night: min(hours)
        for night, hours in by_night.items()
        if len(hours) >= MIN_NIGHT_HOURS
    }


def build_profile(
    values: Iterable[HourValue],
    tz: tzinfo,
    unit: str | None,
    aggregation: Aggregation,
) -> Profile:
    """Build a profile from hourly values."""
    items = sorted(values, key=lambda item: item.start)
    if not items:
        return Profile()
    by_slot: dict[tuple[bool, int], list[float]] = defaultdict(list)
    for item in items:
        local = item.start.astimezone(tz)
        by_slot[(is_weekend(local.date()), local.hour)].append(item.value)
    hourly_floor = material(unit) / 2
    hourly = {
        slot: spread
        for slot, slot_values in by_slot.items()
        if len(slot_values) >= MIN_HOURLY_SAMPLES
        and (spread := spread_of(slot_values, hourly_floor)) is not None
    }
    by_type: dict[bool, list[float]] = defaultdict(list)
    for day, value in daily_values(items, tz, aggregation).items():
        by_type[is_weekend(day)].append(value)
    daily_floor = _daily_material(unit, aggregation) / 2
    daily = {
        weekend: spread
        for weekend, day_values in by_type.items()
        if len(day_values) >= MIN_DAILY_SAMPLES
        and (spread := spread_of(day_values, daily_floor)) is not None
    }
    nights = list(night_minima(items, tz).values())
    night = (
        spread_of(nights, hourly_floor) if len(nights) >= MIN_DAILY_SAMPLES else None
    )
    return Profile(
        hourly=hourly,
        daily=daily,
        night=night,
        first_seen=items[0].start,
        last_seen=items[-1].start,
    )


def _daily_material(unit: str | None, aggregation: Aggregation) -> float:
    if aggregation is Aggregation.CHANGE:
        return material(unit) * _DAILY_MATERIAL_FACTOR
    return material(unit)


def hourly_deviation(
    reading: BaselineReading,
    now: datetime,
    tz: tzinfo,
    *,
    hours: int,
    threshold: float,
) -> Deviation | None:
    """Return a deviation if each of the last ``hours`` hours was clearly off.

    All hours must be off in the same direction by at least ``threshold``
    spreads, and the average difference must be material. Stale data (the
    last hour ended more than two hours ago) never counts.
    """
    profile = reading.profile
    if not profile.ready or len(reading.recent) < hours:
        return None
    window = reading.recent[-hours:]
    if now - window[-1].start > timedelta(hours=3):
        return None
    for earlier, later in pairwise(window):
        if later.start - earlier.start != timedelta(hours=1):
            return None
    z_values: list[float] = []
    expected: list[float] = []
    spreads: list[Spread] = []
    for item in window:
        local = item.start.astimezone(tz)
        spread = profile.hourly.get((is_weekend(local.date()), local.hour))
        if spread is None:
            return None
        z_values.append(spread.z(item.value))
        expected.append(spread.median)
        spreads.append(spread)
    direction = 1 if z_values[0] > 0 else -1
    if any(z * direction < threshold for z in z_values):
        return None
    if not all(
        spread.outside(item.value, direction)
        for spread, item in zip(spreads, window, strict=True)
    ):
        return None
    value = sum(item.value for item in window) / hours
    normal = sum(expected) / hours
    if abs(value - normal) < material(reading.unit):
        return None
    return Deviation(
        direction=direction,
        z=min(abs(z) for z in z_values),
        value=value,
        expected=normal,
        hours=hours,
    )


def daily_deviation(
    reading: BaselineReading,
    now: datetime,
    tz: tzinfo,
    *,
    threshold: float,
) -> Deviation | None:
    """Return a deviation if yesterday as a whole was clearly off."""
    profile = reading.profile
    if not profile.ready:
        return None
    yesterday = now.astimezone(tz).date() - timedelta(days=1)
    day_value = daily_values(reading.recent, tz, reading.aggregation).get(yesterday)
    spread = profile.daily.get(is_weekend(yesterday))
    if day_value is None or spread is None:
        return None
    z = spread.z(day_value)
    if abs(z) < threshold or not spread.outside(day_value, 1 if z > 0 else -1):
        return None
    if abs(day_value - spread.median) < _daily_material(
        reading.unit, reading.aggregation
    ):
        return None
    return Deviation(
        direction=1 if z > 0 else -1,
        z=abs(z),
        value=day_value,
        expected=spread.median,
        kind="day",
    )


def night_deviation(
    reading: BaselineReading,
    now: datetime,
    tz: tzinfo,
    *,
    threshold: float,
) -> Deviation | None:
    """Return a deviation if the last night's base load was clearly higher.

    Only a rise counts: a lower base load is good news. Before six in the
    morning the night is not over, so the night before is judged.
    """
    profile = reading.profile
    spread = profile.night
    if not profile.ready or spread is None:
        return None
    local = now.astimezone(tz)
    night = local.date() if local.hour >= 6 else local.date() - timedelta(days=1)
    value = night_minima(reading.recent, tz).get(night)
    if value is None:
        return None
    z = spread.z(value)
    if z < threshold or not spread.outside(value, 1):
        return None
    if value - spread.median < material(reading.unit):
        return None
    return Deviation(
        direction=1, z=z, value=value, expected=spread.median, kind="night"
    )


def baseline_aggregation(
    entity: EntitySnapshot, snapshot: HouseSnapshot
) -> Aggregation | None:
    """Return how to watch an entity's normal values, or None to leave it out.

    Watched by default: consumption (power, energy, gas, water) except
    generation, feed-in and storage, and indoor climate (temperature,
    humidity, CO2) except outdoor, weather and device-internal sensors. Any
    other sensor with statistics is watched when it carries the
    ``nudoro_baseline`` label.
    """
    if entity.domain != "sensor" or IGNORE_LABEL in entity.labels:
        return None
    if entity.state_class == "measurement":
        aggregation = Aggregation.MEAN
    elif entity.state_class in ("total", "total_increasing"):
        aggregation = Aggregation.CHANGE
    else:
        return None
    group = (
        "climate" if entity.device_class in CLIMATE_DEVICE_CLASSES else "consumption"
    )
    if is_excluded(entity, group):
        return None
    if BASELINE_LABEL in entity.labels:
        return aggregation
    if entity.entity_category is not None:
        return None
    if entity.platform in _DUPLICATING_PLATFORMS:
        return None
    if entity.device_class in CLIMATE_DEVICE_CLASSES:
        if aggregation is not Aggregation.MEAN or is_outdoor(entity):
            return None
        if not is_room_sensor(entity, snapshot):
            return None
        return aggregation
    if entity.device_class not in BASELINE_DEVICE_CLASSES:
        return None
    if _is_generation_or_storage(entity, snapshot):
        return None
    return aggregation


def is_room_sensor(entity: EntitySnapshot, snapshot: HouseSnapshot) -> bool:
    """Return whether a climate sensor measures a room, not an appliance."""
    text = _text(entity)
    if any(part in text for part in _SETPOINT_PARTS):
        return False
    if entity.device_class != "temperature":
        return True
    if any(part in text for part in _NOT_ROOM_PARTS_TEMPERATURE):
        return False
    if entity.device_id is None:
        return False
    siblings = [
        other
        for other in snapshot.device_entities(entity.device_id)
        if other.entity_id != entity.entity_id
    ]
    if any(
        other.device_class in _ROOM_SIBLING_CLASSES or other.domain == "climate"
        for other in siblings
    ):
        return True
    appliance = any(
        other.device_class in _APPLIANCE_SIBLING_CLASSES
        or other.domain in _APPLIANCE_SIBLING_DOMAINS
        for other in siblings
    )
    return entity.area is not None and not appliance


_OUTDOOR_THERMOMETER_PARTS: Final = (
    "aussen",
    "außen",
    "outdoor",
    "outside",
    "draussen",
    "draußen",
    "wetterstation",
    "weather_station",
    "weather station",
)
_NOT_AIR_PARTS: Final = (
    "pool",
    "boden",
    "soil",
    "taupunkt",
    "dew",
    "gefühlt",
    "feels",
    "cpu",
    "chip",
    "intern",
    "wasser",
    "water",
    "min",
    "max",
)


def is_outdoor_thermometer(entity: EntitySnapshot) -> bool:
    """Return whether a sensor measures the outdoor air temperature."""
    if entity.domain != "sensor" or entity.device_class != "temperature":
        return False
    if entity.state_class != "measurement" or IGNORE_LABEL in entity.labels:
        return False
    if OUTDOOR_LABEL in entity.labels:
        return True
    text = " ".join(
        part
        for part in (entity.entity_id, entity.name, entity.device_name or "")
        if part
    ).lower()
    return any(part in text for part in _OUTDOOR_THERMOMETER_PARTS) and not any(
        part in text for part in _NOT_AIR_PARTS
    )


def _text(entity: EntitySnapshot) -> str:
    return " ".join(
        part
        for part in (
            entity.entity_id,
            entity.name,
            entity.device_name or "",
            entity.area or "",
        )
        if part
    ).lower()


def is_outside(entity: EntitySnapshot) -> bool:
    """Return whether a sensor sits outside the living space (name or area)."""
    return any(part in _text(entity) for part in _OUTSIDE_PARTS)


def is_outdoor(entity: EntitySnapshot) -> bool:
    """Return whether a sensor measures outdoors, the weather or a device."""
    if entity.platform in _WEATHER_PLATFORMS:
        return True
    text = _text(entity)
    if any(part in text for part in (*_OUTSIDE_PARTS, *_NOT_ROOM_PARTS)):
        return True
    # "Boden" is soil in a weather station, but a floor (Fußboden) inside.
    return "boden" in text and "fußboden" not in text and "fussboden" not in text


def _is_generation_or_storage(entity: EntitySnapshot, snapshot: HouseSnapshot) -> bool:
    text = " ".join(
        part
        for part in (entity.entity_id, entity.name, entity.device_name or "")
        if part
    ).lower()
    if any(part in text for part in _GENERATION_PARTS):
        return True
    if _GENERATION_WORDS.search(text):
        return True
    return any(
        other.device_class in _STORAGE_DEVICE_CLASSES
        for other in snapshot.device_entities(entity.device_id)
    )
