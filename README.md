# Somna

Somna is a deterministic Python library for educational sleep-pressure planning. It translates a simplified two-process sleep model into practical day cards for naps, caffeine timing, and bedtime feasibility.

Somna is **not** a medical device, insomnia treatment, sleep-apnea tool, medication adviser, or mental-health intervention. It is a local-first planning aid that explains why a proposed bedtime may be difficult when Process S pressure, Process C circadian timing, naps, caffeine masking, and sleep opportunity collide.

## Install

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Example

```python
from datetime import datetime, timedelta
from somna import SleepPlan, SleepInterval, CaffeineEvent, NapPlan, Chronotype, plan_day, render_markdown

wake = datetime(2026, 5, 4, 7, 0)
plan = SleepPlan(
    wake_time=wake,
    target_bedtime=datetime(2026, 5, 4, 22, 30),
    wake_deadline=datetime(2026, 5, 5, 6, 30),
    chronotype=Chronotype.NEUTRAL,
    last_sleep=SleepInterval(datetime(2026, 5, 3, 23, 30), wake, quality="fair", interruptions=1),
    caffeine=(CaffeineEvent(wake + timedelta(hours=8), 160),),
    naps=(NapPlan(wake + timedelta(hours=9, minutes=30), 60),),
)
card = plan_day(plan)
print(card.bedtime_label, card.bedtime_feasibility)
print(render_markdown(card))
```

## What it models

- **Process S**: homeostatic pressure rises while awake and drains during sleep or naps.
- **Process C**: a coarse circadian sleep/wake tendency anchored by time of day and chronotype.
- **Caffeine masking**: caffeine changes perceived sleepiness but does not drain sleep pressure.
- **Nap tradeoffs**: short early naps preserve more bedtime pressure than late long naps.
- **Safety route-aways**: selected medical or urgent drowsiness red flags stop ordinary optimization.

## Test

```bash
pip install -e '.[dev]'
pytest tests/
```

## Architecture

- `somna.models`: immutable dataclasses for plans, events, curve points, warnings, and day cards.
- `somna.engine`: deterministic Process S/C, caffeine, nap, warning, and scenario comparison logic.
- `somna.render`: Markdown and JSON-friendly rendering.

All computation is local and deterministic. There are no network calls, wearables, cloud accounts, LLMs, or medical APIs.
