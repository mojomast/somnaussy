from __future__ import annotations

import math
from datetime import datetime, timedelta
from .models import (
    CaffeineEvent,
    Chronotype,
    CurvePoint,
    MedicalRedFlags,
    NapAssessment,
    NapPlan,
    PlanWarning,
    SleepDayCard,
    SleepPlan,
)


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _hours_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600.0


class SomnaPlanner:
    """Deterministic educational planner for Process S/C sleep timing.

    Constants are intentionally simple and documented approximations. Scores are
    explanatory planning signals, not clinical measurements.
    """

    wake_rise_tau_hours = 14.0
    sleep_decay_tau_hours = 3.2

    def process_s_at(self, plan: SleepPlan, ts: datetime) -> float:
        pressure = 0.18
        if plan.last_sleep is not None:
            # Poor or interrupted sleep begins the day with residual pressure.
            slept = plan.last_sleep.duration_hours
            quality_penalty = {"good": 0.0, "fair": 0.08, "poor": 0.18}[plan.last_sleep.quality]
            interruption_penalty = min(0.16, plan.last_sleep.interruptions * 0.035)
            pressure = _clamp(0.48 * math.exp(-slept / self.sleep_decay_tau_hours) + quality_penalty + interruption_penalty, 0.08, 0.75)
        hours_awake = max(0.0, _hours_between(plan.wake_time, ts))
        pressure = _clamp(pressure + (1.0 - pressure) * (1.0 - math.exp(-hours_awake / self.wake_rise_tau_hours)))
        for nap in plan.naps:
            if ts >= nap.end:
                pressure = _clamp(pressure - self._nap_drain(nap, plan), 0.05, 1.0)
                # rebuild pressure after nap ends
                post = max(0.0, _hours_between(nap.end, ts))
                pressure = _clamp(pressure + (1.0 - pressure) * (1.0 - math.exp(-post / self.wake_rise_tau_hours)))
        return pressure

    def process_c_at(self, plan: SleepPlan, ts: datetime) -> float:
        # Positive means circadian conditions favor sleep; negative favors alertness.
        shift = {Chronotype.EARLY: -1.0, Chronotype.NEUTRAL: 0.0, Chronotype.LATE: 1.25}[plan.chronotype]
        local_hour = ts.hour + ts.minute / 60.0
        phase = ((local_hour - (22.5 + shift)) / 24.0) * 2.0 * math.pi
        sleep_tendency = math.cos(phase)
        # Evening wake-maintenance zone: 19:00-22:00 is often alerting despite pressure.
        if 19 <= local_hour < 22.25:
            sleep_tendency -= 0.45
        # Midday dip: small sleep-promoting tendency.
        if 13 <= local_hour < 16:
            sleep_tendency += 0.18
        return _clamp((sleep_tendency + 1.45) / 2.9, 0.0, 1.0)

    def caffeine_mask_at(self, events: tuple[CaffeineEvent, ...], ts: datetime) -> float:
        mask = 0.0
        for event in events:
            if ts < event.time:
                continue
            elapsed = _hours_between(event.time, ts)
            remaining = event.dose_mg * (0.5 ** (elapsed / max(1.0, event.half_life_hours)))
            # 120mg remaining produces a strong perceived masking signal.
            mask += remaining / 120.0
        return _clamp(mask)

    def bedtime_feasibility_at(self, plan: SleepPlan, ts: datetime) -> tuple[float, str]:
        s = self.process_s_at(plan, ts)
        c = self.process_c_at(plan, ts)
        mask = self.caffeine_mask_at(plan.caffeine, ts)
        recovery = max(0.0, _hours_between(ts, plan.wake_deadline))
        recovery_factor = _clamp(recovery / max(4.0, plan.preferred_sleep_hours))
        score = _clamp(0.48 * s + 0.36 * c + 0.16 * recovery_factor - 0.32 * mask)
        if mask > 0.35:
            label = "caffeine-masked"
        elif s < 0.48:
            label = "pressure-low"
        elif c < 0.42:
            label = "circadian-opposed"
        elif recovery < 5.0:
            label = "unsafe-fatigue"
        elif score >= 0.68:
            label = "aligned"
        else:
            label = "mixed"
        return score, label

    def _nap_drain(self, nap: NapPlan, plan: SleepPlan) -> float:
        duration = max(0, nap.duration_minutes)
        base = min(0.42, 0.012 * duration)
        local_hour = nap.start.hour + nap.start.minute / 60.0
        timing_bonus = 1.0 if local_hour < 15 else 1.18 if local_hour < 17 else 1.35
        existing = self.process_s_at(SleepPlan(**{**plan.__dict__, "naps": ()}), nap.start)
        return _clamp(base * timing_bonus * (0.6 + existing), 0.0, 0.55)

    def assess_nap(self, plan: SleepPlan, nap: NapPlan) -> NapAssessment:
        drain = self._nap_drain(nap, plan)
        if nap.duration_minutes >= 75:
            inertia = "high"
        elif nap.duration_minutes >= 35:
            inertia = "moderate"
        else:
            inertia = "low"
        hours_to_bed = _hours_between(nap.end, plan.target_bedtime)
        if drain > 0.28 and hours_to_bed < 8:
            impact = "likely-drains-bedtime-pressure"
        elif drain > 0.12 or hours_to_bed < 6:
            impact = "some-pressure-spent"
        else:
            impact = "preserves-pressure"
        return NapAssessment(nap, drain, inertia, impact)

    def build_curve(self, plan: SleepPlan, hours: int = 24, step_minutes: int = 60) -> tuple[CurvePoint, ...]:
        points = []
        steps = max(1, int(hours * 60 / step_minutes))
        for i in range(steps + 1):
            ts = plan.wake_time + timedelta(minutes=i * step_minutes)
            s = self.process_s_at(plan, ts)
            c = self.process_c_at(plan, ts)
            mask = self.caffeine_mask_at(plan.caffeine, ts)
            perceived = _clamp(0.65 * s + 0.35 * c - 0.55 * mask)
            feasibility, _ = self.bedtime_feasibility_at(plan, ts)
            points.append(CurvePoint(ts, round(s, 3), round(c, 3), round(mask, 3), round(perceived, 3), round(feasibility, 3)))
        return tuple(points)

    def warnings_for(self, plan: SleepPlan) -> tuple[PlanWarning, ...]:
        warnings: list[PlanWarning] = []
        active = plan.red_flags.active()
        if active:
            warnings.append(PlanWarning(
                "medical-route-away", "route-away",
                "Somna is educational only; selected red flags need clinical, occupational, or urgent safety guidance: " + ", ".join(active) + ".",
                "Pause ordinary optimization and seek appropriate professional or emergency guidance, especially before driving."
            ))
            return tuple(warnings)
        bedtime_score, bedtime_label = self.bedtime_feasibility_at(plan, plan.target_bedtime)
        if bedtime_label == "caffeine-masked":
            warnings.append(PlanWarning("caffeine-mask-overlap", "strong", "Caffeine is likely still masking pressure near the target sleep gate; feeling alert does not mean pressure is gone.", "Move caffeine earlier, reduce dose, or treat bedtime as less predictable."))
        if bedtime_label == "pressure-low":
            warnings.append(PlanWarning("low-bedtime-pressure", "watch", "Homeostatic pressure appears low for the target bedtime, often after lie-ins or pressure-draining naps.", "Protect wake consistency or shorten/move naps earlier."))
        if bedtime_label == "circadian-opposed":
            warnings.append(PlanWarning("circadian-opposition", "watch", "The target bedtime falls in a wake-promoting circadian zone for this chronotype.", "Use a more realistic sleep gate or adjust light/timing gradually."))
        if bedtime_label == "unsafe-fatigue" or _hours_between(plan.target_bedtime, plan.wake_deadline) < 5.0:
            warnings.append(PlanWarning("too-short-recovery", "strong", "The sleep opportunity before the wake deadline is very short.", "Do not compensate by pushing through risky tasks; create a safer rest or transport plan."))
        for nap_assessment in [self.assess_nap(plan, n) for n in plan.naps]:
            if nap_assessment.bedtime_impact == "likely-drains-bedtime-pressure":
                warnings.append(PlanWarning("late-nap-pressure-drain", "watch", "A late or long nap spends enough pressure that bedtime feasibility may drop.", "Prefer a shorter rescue nap earlier in the afternoon if safe and practical."))
            if nap_assessment.inertia_risk == "high":
                warnings.append(PlanWarning("sleep-inertia-risk", "info", "Long naps can create grogginess after waking even if they reduce pressure.", "Leave a buffer before demanding tasks after a long nap."))
        # second wind: high pressure but circadian not supportive in evening
        s = self.process_s_at(plan, plan.target_bedtime)
        c = self.process_c_at(plan, plan.target_bedtime)
        hour = plan.target_bedtime.hour + plan.target_bedtime.minute / 60.0
        if s > 0.65 and c < 0.65 and 19 <= hour < 23:
            warnings.append(PlanWarning("second-wind", "watch", "High pressure may coexist with an evening wake-maintenance zone, creating a misleading second wind.", "Avoid interpreting a short alert burst as evidence that sleep pressure disappeared."))
        if not warnings and bedtime_score >= 0.68:
            warnings.append(PlanWarning("aligned-window", "info", "Pressure, circadian timing, caffeine mask, and recovery opportunity are reasonably aligned.", "Keep the plan boring and consistent rather than adding heroic optimization."))
        return tuple(warnings)

    def plan(self, plan: SleepPlan, hours: int = 24) -> SleepDayCard:
        points = self.build_curve(plan, hours=hours)
        nap_assessments = tuple(self.assess_nap(plan, n) for n in plan.naps)
        score, label = self.bedtime_feasibility_at(plan, plan.target_bedtime)
        note = "Educational approximation: Process S/C curves and caffeine masking explain constraints but do not diagnose or treat sleep disorders."
        return SleepDayCard(plan, points, self.warnings_for(plan), nap_assessments, label, round(score, 3), note)


def plan_day(plan: SleepPlan, hours: int = 24) -> SleepDayCard:
    return SomnaPlanner().plan(plan, hours=hours)


def compare_nap_scenarios(base_plan: SleepPlan, nap_options: list[NapPlan | None]) -> list[SleepDayCard]:
    cards = []
    for nap in nap_options:
        new_plan = SleepPlan(**{**base_plan.__dict__, "naps": (() if nap is None else (nap,))})
        cards.append(plan_day(new_plan))
    return cards
