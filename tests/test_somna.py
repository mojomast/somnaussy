from datetime import datetime, timedelta
import json

from somna import (
    CaffeineEvent,
    Chronotype,
    MedicalRedFlags,
    NapPlan,
    SleepInterval,
    SleepPlan,
    SomnaPlanner,
    compare_nap_scenarios,
    plan_day,
    render_jsonable,
    render_markdown,
)


def base_plan(**overrides):
    wake = datetime(2026, 5, 4, 7, 0)
    data = dict(
        wake_time=wake,
        target_bedtime=datetime(2026, 5, 4, 22, 30),
        wake_deadline=datetime(2026, 5, 5, 6, 30),
        usual_wake_hour=7.0,
        preferred_sleep_hours=8.0,
        chronotype=Chronotype.NEUTRAL,
        last_sleep=SleepInterval(datetime(2026, 5, 3, 23, 0), wake, quality="good"),
        caffeine=(),
        naps=(),
    )
    data.update(overrides)
    return SleepPlan(**data)


def test_sleep_interval_duration_hours():
    s = SleepInterval(datetime(2026, 1, 1, 23), datetime(2026, 1, 2, 7, 30))
    assert s.duration_hours == 8.5


def test_process_s_rises_during_wake():
    planner = SomnaPlanner(); plan = base_plan()
    assert planner.process_s_at(plan, plan.wake_time + timedelta(hours=14)) > planner.process_s_at(plan, plan.wake_time + timedelta(hours=2))


def test_poor_interrupted_sleep_starts_with_more_pressure():
    wake = datetime(2026, 5, 4, 7)
    good = base_plan(last_sleep=SleepInterval(datetime(2026,5,3,23), wake, "good", 0))
    poor = base_plan(last_sleep=SleepInterval(datetime(2026,5,4,2), wake, "poor", 3))
    planner = SomnaPlanner()
    assert planner.process_s_at(poor, wake) > planner.process_s_at(good, wake)


def test_caffeine_mask_decays_over_time():
    planner = SomnaPlanner(); wake = datetime(2026,5,4,7)
    event = CaffeineEvent(wake, 160)
    assert planner.caffeine_mask_at((event,), wake + timedelta(hours=1)) > planner.caffeine_mask_at((event,), wake + timedelta(hours=8))


def test_caffeine_masks_without_reducing_pressure():
    planner = SomnaPlanner(); wake = datetime(2026,5,4,7)
    no_caf = base_plan()
    caf = base_plan(caffeine=(CaffeineEvent(wake + timedelta(hours=8), 160),))
    t = wake + timedelta(hours=10)
    assert planner.process_s_at(caf, t) == planner.process_s_at(no_caf, t)
    assert planner.caffeine_mask_at(caf.caffeine, t) > 0.2


def test_late_long_nap_lowers_bedtime_feasibility_more_than_no_nap():
    wake = datetime(2026,5,4,7)
    no_nap = base_plan()
    late_nap = base_plan(naps=(NapPlan(wake + timedelta(hours=9, minutes=30), 75),))
    planner = SomnaPlanner()
    no_score, _ = planner.bedtime_feasibility_at(no_nap, no_nap.target_bedtime)
    late_score, _ = planner.bedtime_feasibility_at(late_nap, late_nap.target_bedtime)
    assert late_score < no_score


def test_short_early_nap_preserves_more_pressure_than_late_long_nap():
    wake = datetime(2026,5,4,7)
    early = base_plan(naps=(NapPlan(wake + timedelta(hours=6), 20),))
    late = base_plan(naps=(NapPlan(wake + timedelta(hours=9, minutes=30), 75),))
    planner = SomnaPlanner()
    assert planner.process_s_at(early, early.target_bedtime) > planner.process_s_at(late, late.target_bedtime)


def test_nap_assessment_inertia_high_for_full_cycle():
    plan = base_plan(); assessment = SomnaPlanner().assess_nap(plan, NapPlan(plan.wake_time + timedelta(hours=7), 90))
    assert assessment.inertia_risk == "high"


def test_nap_assessment_short_has_low_inertia():
    plan = base_plan(); assessment = SomnaPlanner().assess_nap(plan, NapPlan(plan.wake_time + timedelta(hours=6), 20))
    assert assessment.inertia_risk == "low"


def test_bedtime_label_caffeine_masked():
    wake = datetime(2026,5,4,7)
    plan = base_plan(caffeine=(CaffeineEvent(wake + timedelta(hours=13), 220),))
    card = plan_day(plan)
    assert card.bedtime_label == "caffeine-masked"
    assert any(w.warning_type == "caffeine-mask-overlap" for w in card.warnings)


def test_route_away_for_red_flags():
    plan = base_plan(red_flags=MedicalRedFlags(suspected_sleep_apnea=True, dangerous_drowsy_driving=True))
    card = plan_day(plan)
    assert card.is_route_away
    assert card.warnings[0].severity == "route-away"


def test_second_wind_warning_possible_for_late_chronotype_evening():
    wake = datetime(2026,5,4,6)
    plan = base_plan(wake_time=wake, target_bedtime=datetime(2026,5,4,21,0), chronotype=Chronotype.LATE)
    card = plan_day(plan)
    assert any(w.warning_type in {"second-wind", "circadian-opposition"} for w in card.warnings)


def test_curve_contains_expected_number_of_points():
    card = plan_day(base_plan(), hours=24)
    assert len(card.points) == 25


def test_curve_points_are_bounded():
    card = plan_day(base_plan(caffeine=(CaffeineEvent(datetime(2026,5,4,15), 100),)))
    for point in card.points:
        assert 0 <= point.process_s <= 1
        assert 0 <= point.process_c <= 1
        assert 0 <= point.caffeine_mask <= 1
        assert 0 <= point.feasibility <= 1


def test_compare_nap_scenarios_returns_cards_in_order():
    plan = base_plan(); wake = plan.wake_time
    cards = compare_nap_scenarios(plan, [None, NapPlan(wake + timedelta(hours=6), 20), NapPlan(wake + timedelta(hours=10), 90)])
    assert len(cards) == 3
    assert cards[0].plan.naps == ()
    assert cards[1].plan.naps[0].duration_minutes == 20


def test_jsonable_render_can_be_serialized():
    data = render_jsonable(plan_day(base_plan()))
    text = json.dumps(data)
    assert "bedtime_feasibility" in text
    assert data["plan"]["chronotype"] == "neutral"


def test_markdown_mentions_educational_boundary_and_caffeine():
    plan = base_plan(caffeine=(CaffeineEvent(datetime(2026,5,4,15), 160, "espresso"),))
    md = render_markdown(plan_day(plan))
    assert "Educational boundary" in md
    assert "espresso" in md
    assert "does not drain Process S" in md


def test_pressure_low_label_for_lie_in_and_early_bedtime():
    wake = datetime(2026,5,4,11)
    plan = base_plan(wake_time=wake, target_bedtime=datetime(2026,5,4,20,0), wake_deadline=datetime(2026,5,5,7,0))
    score, label = SomnaPlanner().bedtime_feasibility_at(plan, plan.target_bedtime)
    assert label in {"pressure-low", "circadian-opposed", "mixed"}
    assert score < 0.7


def test_too_short_recovery_warning():
    plan = base_plan(target_bedtime=datetime(2026,5,5,2,30), wake_deadline=datetime(2026,5,5,6,0))
    card = plan_day(plan)
    assert any(w.warning_type == "too-short-recovery" for w in card.warnings)


def test_aligned_plan_has_info_warning_when_no_conflict():
    plan = base_plan(target_bedtime=datetime(2026,5,4,23,15), wake_deadline=datetime(2026,5,5,7,30))
    card = plan_day(plan)
    assert card.warnings
    assert all(w.severity in {"info", "watch", "strong", "route-away"} for w in card.warnings)


def test_medical_route_away_suppresses_ordinary_optimization_warnings():
    plan = base_plan(red_flags=MedicalRedFlags(mania_risk=True), caffeine=(CaffeineEvent(datetime(2026,5,4,20), 200),))
    card = plan_day(plan)
    assert len(card.warnings) == 1
    assert card.warnings[0].warning_type == "medical-route-away"


def test_late_nap_warning_present():
    wake = datetime(2026,5,4,7)
    plan = base_plan(naps=(NapPlan(wake + timedelta(hours=10), 90),))
    card = plan_day(plan)
    assert any(w.warning_type == "late-nap-pressure-drain" for w in card.warnings)


def test_render_markdown_contains_nap_tradeoffs():
    wake = datetime(2026,5,4,7)
    plan = base_plan(naps=(NapPlan(wake + timedelta(hours=6), 20),))
    md = render_markdown(plan_day(plan))
    assert "Nap tradeoffs" in md
    assert "pressure drain" in md
