from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Literal


class Chronotype(str, Enum):
    EARLY = "early"
    NEUTRAL = "neutral"
    LATE = "late"


@dataclass(frozen=True)
class SleepInterval:
    start: datetime
    end: datetime
    quality: Literal["poor", "fair", "good"] = "fair"
    interruptions: int = 0

    @property
    def duration_hours(self) -> float:
        return max(0.0, (self.end - self.start).total_seconds() / 3600.0)


@dataclass(frozen=True)
class CaffeineEvent:
    time: datetime
    dose_mg: float
    form: str = "coffee"
    half_life_hours: float = 5.0


@dataclass(frozen=True)
class NapPlan:
    start: datetime
    duration_minutes: int

    @property
    def end(self) -> datetime:
        return self.start + timedelta(minutes=self.duration_minutes)


@dataclass(frozen=True)
class MedicalRedFlags:
    suspected_sleep_apnea: bool = False
    narcolepsy_symptoms: bool = False
    mania_risk: bool = False
    severe_insomnia: bool = False
    medication_change: bool = False
    dangerous_drowsy_driving: bool = False
    rotating_night_shift: bool = False

    def active(self) -> list[str]:
        names = []
        for field_name, label in [
            ("suspected_sleep_apnea", "suspected sleep apnea"),
            ("narcolepsy_symptoms", "narcolepsy-like symptoms"),
            ("mania_risk", "mania or bipolar risk"),
            ("severe_insomnia", "severe or chronic insomnia"),
            ("medication_change", "medication change"),
            ("dangerous_drowsy_driving", "dangerous drowsy driving"),
            ("rotating_night_shift", "rotating/night-shift complexity"),
        ]:
            if getattr(self, field_name):
                names.append(label)
        return names


@dataclass(frozen=True)
class SleepPlan:
    wake_time: datetime
    target_bedtime: datetime
    wake_deadline: datetime
    usual_wake_hour: float = 7.0
    preferred_sleep_hours: float = 8.0
    chronotype: Chronotype = Chronotype.NEUTRAL
    last_sleep: SleepInterval | None = None
    caffeine: tuple[CaffeineEvent, ...] = ()
    naps: tuple[NapPlan, ...] = ()
    red_flags: MedicalRedFlags = field(default_factory=MedicalRedFlags)


@dataclass(frozen=True)
class CurvePoint:
    timestamp: datetime
    process_s: float
    process_c: float
    caffeine_mask: float
    perceived_sleepiness: float
    feasibility: float


@dataclass(frozen=True)
class PlanWarning:
    warning_type: str
    severity: Literal["info", "watch", "strong", "route-away"]
    explanation: str
    safer_adjustment: str


@dataclass(frozen=True)
class NapAssessment:
    nap: NapPlan
    pressure_drain: float
    inertia_risk: Literal["low", "moderate", "high"]
    bedtime_impact: Literal["preserves-pressure", "some-pressure-spent", "likely-drains-bedtime-pressure"]


@dataclass(frozen=True)
class SleepDayCard:
    plan: SleepPlan
    points: tuple[CurvePoint, ...]
    warnings: tuple[PlanWarning, ...]
    nap_assessments: tuple[NapAssessment, ...]
    bedtime_label: str
    bedtime_feasibility: float
    educational_note: str

    @property
    def is_route_away(self) -> bool:
        return any(w.severity == "route-away" for w in self.warnings)
