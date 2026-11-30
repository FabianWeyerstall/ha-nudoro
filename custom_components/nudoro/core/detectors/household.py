"""Detectors for household appliances: a finished run, a missing run."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re
from typing import Final

from ..models import Category, Finding
from ..snapshot import IGNORE_LABEL, EntitySnapshot, HouseSnapshot
from .base import entity_finding

# Users put this label on an appliance's power sensor (or its device).
APPLIANCE_LABEL: Final = "nudoro_appliance"
# Users put this label on a switch or sensor that should run every day.
DAILY_RUN_LABEL: Final = "nudoro_daily_run"

# Power sensors with these words in their name are appliances by default.
_APPLIANCE_WORDS: Final = re.compile(
    r"wasch|washer|washing|trockner|dryer|spül|spuel|dishwasher|geschirr"
)
_ON_STATES: Final = frozenset({"on", "open", "heat", "cool", "heat_cool", "auto"})


def _watts(entity: EntitySnapshot) -> float | None:
    value = entity.numeric
    if value is None:
        return None
    if entity.unit == "kW":
        return value * 1000
    return value


def is_appliance(entity: EntitySnapshot) -> bool:
    """Return whether a power sensor belongs to an appliance worth a "done"."""
    if entity.domain != "sensor" or entity.device_class != "power":
        return False
    if IGNORE_LABEL in entity.labels:
        return False
    if APPLIANCE_LABEL in entity.labels:
        return True
    text = f"{entity.entity_id} {entity.name} {entity.device_name or ''}".lower()
    return bool(_APPLIANCE_WORDS.search(text))


@dataclass
class _Run:
    """What the detector remembers about one appliance."""

    running_since: datetime | None = None
    below_since: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class ApplianceDoneDetector:
    """Reports when a washing machine, dryer or dishwasher has finished.

    A run starts when the power stays at or above ``run_watts`` for
    ``min_run``. It is finished once the power stays below ``idle_watts`` for
    ``settle``. The finding stays open for ``keep_open`` or until the next
    run starts, so "next moment" delivery can reach someone coming home.
    """

    id: str = "appliance_done"
    run_watts: float = 15.0
    idle_watts: float = 5.0
    min_run: timedelta = timedelta(minutes=10)
    settle: timedelta = timedelta(minutes=5)
    keep_open: timedelta = timedelta(hours=4)
    _runs: dict[str, _Run] = field(default_factory=dict, repr=False)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return a finding for every appliance that finished recently."""
        now = snapshot.now
        findings: list[Finding] = []
        seen: set[str] = set()
        for entity in snapshot.entities:
            if not is_appliance(entity):
                continue
            seen.add(entity.entity_id)
            run = self._runs.setdefault(entity.entity_id, _Run())
            self._update(run, _watts(entity), now)
            if run.finished_at is not None and now - run.finished_at < self.keep_open:
                findings.append(
                    entity_finding(
                        self.id,
                        entity,
                        category=Category.HOUSEHOLD,
                        reason=f"{entity.owner_name} is done",
                        reason_data={},
                        urgency=0.4,
                        importance=0.5,
                        detected_at=run.finished_at,
                        name=entity.owner_name,
                    )
                )
        for entity_id in set(self._runs) - seen:
            del self._runs[entity_id]
        return findings

    def _update(self, run: _Run, watts: float | None, now: datetime) -> None:
        if watts is None:
            return
        if watts >= self.run_watts:
            if run.running_since is None:
                run.running_since = now
            run.below_since = None
            if now - run.running_since >= self.min_run:
                # A new run ends the previous "done".
                run.finished_at = None
            return
        if run.running_since is None:
            return
        if watts >= self.idle_watts:
            # Pauses within a programme sit between idle and running.
            run.below_since = None
            return
        if run.below_since is None:
            run.below_since = now
        if now - run.below_since < self.settle:
            return
        if run.below_since - run.running_since >= self.min_run:
            run.finished_at = run.below_since
        run.running_since = None
        run.below_since = None


@dataclass
class ExpectedRunMissingDetector:
    """Reports labelled switches or sensors that did not run for a day.

    Put the ``nudoro_daily_run`` label on a pool pump, a circulation pump or
    anything that must switch on every day. If it has been off for longer
    than ``window``, that is a finding. Unavailable entities are left to the
    "not reporting" detector.
    """

    id: str = "expected_run_missing"
    window: timedelta = timedelta(hours=26)

    def evaluate(
        self, snapshot: HouseSnapshot, open_keys: frozenset[str]
    ) -> list[Finding]:
        """Return a finding for every labelled entity that stayed off."""
        findings: list[Finding] = []
        for entity in snapshot.entities:
            if DAILY_RUN_LABEL not in entity.labels or IGNORE_LABEL in entity.labels:
                continue
            if not entity.available or self._running(entity):
                continue
            idle = entity.unchanged_for(snapshot.now)
            if idle < self.window:
                continue
            hours = int(idle.total_seconds() // 3600)
            findings.append(
                entity_finding(
                    self.id,
                    entity,
                    category=Category.HOUSEHOLD,
                    reason=f"{entity.display_name} has not run for {hours} h",
                    reason_data={"hours": hours},
                    urgency=0.3,
                    importance=0.6,
                    detected_at=snapshot.now,
                )
            )
        return findings

    @staticmethod
    def _running(entity: EntitySnapshot) -> bool:
        if entity.state in _ON_STATES:
            return True
        value = entity.numeric
        return value is not None and value > 0
