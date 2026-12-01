"""Detectors: each one turns a snapshot of the home into candidate findings."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Final

from .base import Detector
from .baseline import BaselineDetector
from .device_health import BatteryLowDetector, StaleDetector, UnavailableDetector
from .heating import HeatingIneffectiveDetector, HeatingWindowDetector
from .household import (
    ApplianceDoneDetector,
    CoolingContinuousDetector,
    ExpectedRunMissingDetector,
)
from .openings import (
    NobodyHomeOpenDetector,
    OpenTooLongDetector,
    WindowRainDetector,
    _default_open_limits,
)
from .security import MotionWhileAwayDetector, SafetyAlarmDetector

_FACTORIES: Final[Mapping[str, Callable[[], Detector]]] = MappingProxyType(
    {
        "window_rain": WindowRainDetector,
        "open_too_long": OpenTooLongDetector,
        "nobody_home_open": NobodyHomeOpenDetector,
        "battery_low": BatteryLowDetector,
        "unavailable": UnavailableDetector,
        "baseline": BaselineDetector,
        "appliance_done": ApplianceDoneDetector,
        "expected_run_missing": ExpectedRunMissingDetector,
        "stale": StaleDetector,
        "heating_window": HeatingWindowDetector,
        "heating_ineffective": HeatingIneffectiveDetector,
        "safety_alarm": SafetyAlarmDetector,
        "motion_away": MotionWhileAwayDetector,
        "cooling_continuous": CoolingContinuousDetector,
    }
)

# All detector IDs in a stable order, for settings and translations.
DETECTOR_IDS: Final = tuple(_FACTORIES)


def build_detectors(
    enabled: Iterable[str],
    wait_minutes: Mapping[str, int] | None = None,
    fixed_kinds: Iterable[str] = (),
) -> list[Detector]:
    """Create the enabled detectors.

    ``wait_minutes`` says how long a window, door or garage door may stay
    open (``window``, ``door``, ``garage``) and how long a window may be open
    while the heating runs (``heating_window``) before Nudoro says so.
    Kinds in ``fixed_kinds`` keep that time; the others learn how long each
    window and door usually stays open and use the time until they know.
    """
    wanted = set(enabled)
    waits = wait_minutes or {}
    special: dict[str, Callable[[], Detector]] = {}
    if any(kind in waits for kind in ("window", "door", "garage")):
        limits = {
            kind: timedelta(minutes=waits[kind])
            for kind in ("window", "door", "garage")
            if kind in waits
        }
        special["open_too_long"] = lambda: OpenTooLongDetector(
            limits=MappingProxyType({**_default_open_limits(), **limits}),
            fixed=frozenset(fixed_kinds),
        )
    if "heating_window" in waits:
        special["heating_window"] = lambda: HeatingWindowDetector(
            open_for=timedelta(minutes=waits["heating_window"])
        )
    return [
        special.get(detector_id, factory)()
        for detector_id, factory in _FACTORIES.items()
        if detector_id in wanted
    ]


__all__ = ["DETECTOR_IDS", "Detector", "build_detectors"]
