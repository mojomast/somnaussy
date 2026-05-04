"""Somna: deterministic educational two-process sleep planning.

Somna is not a medical device and does not diagnose or treat sleep disorders.
It provides explainable approximations for ordinary nap, caffeine, and bedtime
planning.
"""
from .models import (
    Chronotype,
    CaffeineEvent,
    NapPlan,
    MedicalRedFlags,
    SleepInterval,
    SleepPlan,
    SleepDayCard,
    PlanWarning,
)
from .engine import SomnaPlanner, plan_day, compare_nap_scenarios
from .render import render_markdown, render_jsonable

__all__ = [
    "Chronotype",
    "CaffeineEvent",
    "NapPlan",
    "MedicalRedFlags",
    "SleepInterval",
    "SleepPlan",
    "SleepDayCard",
    "PlanWarning",
    "SomnaPlanner",
    "plan_day",
    "compare_nap_scenarios",
    "render_markdown",
    "render_jsonable",
]
__version__ = "0.1.0"
