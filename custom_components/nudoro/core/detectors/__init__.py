"""Detectors: each one turns a snapshot of the home into candidate findings."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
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
from .openings import NobodyHomeOpenDetector, OpenTooLongDetector, WindowRainDetector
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


def build_detectors(enabled: Iterable[str]) -> list[Detector]:
    """Create the enabled detectors with their default settings."""
    wanted = set(enabled)
    return [
        factory()
        for detector_id, factory in _FACTORIES.items()
        if detector_id in wanted
    ]


__all__ = ["DETECTOR_IDS", "Detector", "build_detectors"]
