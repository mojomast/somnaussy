from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any
from .models import SleepDayCard


def _iso(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, tuple):
        return [_iso(x) for x in obj]
    if isinstance(obj, list):
        return [_iso(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _iso(v) for k, v in obj.items()}
    if hasattr(obj, "value"):
        return obj.value
    return obj


def render_jsonable(card: SleepDayCard) -> dict[str, Any]:
    return _iso(asdict(card))


def render_markdown(card: SleepDayCard) -> str:
    plan = card.plan
    lines = [
        "# Somna Sleep-Pressure Day Card",
        "",
        f"Target bedtime: **{plan.target_bedtime.strftime('%Y-%m-%d %H:%M')}**",
        f"Wake deadline: **{plan.wake_deadline.strftime('%Y-%m-%d %H:%M')}**",
        f"Bedtime label: **{card.bedtime_label}** ({card.bedtime_feasibility:.2f})",
        "",
        "## Warnings and adjustments",
    ]
    for w in card.warnings:
        lines.append(f"- **{w.severity} / {w.warning_type}**: {w.explanation} _Adjustment:_ {w.safer_adjustment}")
    if card.nap_assessments:
        lines.extend(["", "## Nap tradeoffs"])
        for n in card.nap_assessments:
            lines.append(
                f"- {n.nap.start.strftime('%H:%M')} for {n.nap.duration_minutes} min: "
                f"pressure drain {n.pressure_drain:.2f}, inertia {n.inertia_risk}, impact {n.bedtime_impact}."
            )
    lines.extend(["", "## Caffeine mask reminder"])
    if plan.caffeine:
        for c in plan.caffeine:
            lines.append(f"- {c.dose_mg:.0f} mg {c.form} at {c.time.strftime('%H:%M')} masks pressure; it does not drain Process S.")
    else:
        lines.append("- No caffeine events entered.")
    lines.extend(["", "## Educational boundary", card.educational_note])
    return "\n".join(lines) + "\n"
