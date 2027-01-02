"""Research-only guardrails and synthetic cases; never called by live forecast."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from blackice.model import SURFACES, Settings, State, advance, FUSION

HOUR = timedelta(hours=1)
PHASES = {"rain", "snow", "active"}


@dataclass(frozen=True)
class HourWeight:
    start: datetime
    end: datetime
    amount: object
    source: str
    initialization: datetime
    available: datetime | None
    reference: str
    units: str
    grid: str
    location: str


@dataclass(frozen=True)
class OfficialBin:
    start: datetime
    end: datetime
    amount: object
    issued: datetime
    available: datetime | None
    reference: str
    units: str
    location: str


def _amount(raw):
    if raw is None or type(raw) is bool:
        return None
    try:
        value = Fraction(str(raw))
        return value if value >= 0 else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _aware(t):
    return isinstance(t, datetime) and t.utcoffset() is not None


def redistribute(official, hours, as_of):
    """Allocate one full official 6-h amount to exact-hour CAM timing weights.

    Returns exact rational mm amounts or None (candidate unavailable). Caller
    retains original source records and unmodified official forcing. No
    cross-cycle, incomplete-window, unit, or unverified-clock substitution.
    """
    total, start = _amount(official.amount), official.start
    if total is None or len(hours) != 6 or not all(_aware(t) for t in (
            start, official.end, official.issued, official.available, as_of)):
        return None
    if (start.minute or start.second or start.microsecond or official.end != start + 6*HOUR
            or not official.issued <= official.available <= as_of <= start
            or not official.reference or official.units != "mm" or not official.location):
        return None
    values = []
    for i, hour in enumerate(hours):
        if not all(_aware(t) for t in (hour.start, hour.end, hour.initialization, hour.available)):
            return None
        if (hour.start != start + i * HOUR or hour.end != hour.start + HOUR
                or hour.initialization > hour.available or hour.available > as_of
                or hour.initialization > hour.start or hour.source != hours[0].source
                or hour.initialization != hours[0].initialization or not hour.reference
                or not hour.grid or hour.grid != hours[0].grid
                or hour.location != official.location
                or hour.units != "mm"):
            return None
        value = _amount(hour.amount)
        if value is None:
            return None
        values.append(value)
    denominator = sum(values)
    if not total and not denominator:
        return [Fraction(0)] * 6
    if not total or not denominator:
        return None  # Conflict, not evidence to revise official total.
    return [total * v / denominator for v in values]


def reconcile_phase(amount, ndfd_phase, instantaneous_cam_categories):
    """CAM endpoint categories veto conflict; never invent within-hour phase."""
    amount = _amount(amount)
    if amount is None or instantaneous_cam_categories is None:
        return None
    if amount == 0:
        return "none" if ndfd_phase == "none" and not instantaneous_cam_categories else None
    if ndfd_phase in PHASES and set(instantaneous_cam_categories) == {ndfd_phase}:
        return ndfd_phase
    return None


def synthetic_sensitivity():
    """Identical fixed forcing, illustrative alternative film caps, no fitting."""
    start = datetime(2027, 1, 2, tzinfo=timezone.utc)
    loc = {"lat": 30.4, "lon": -90.1}
    # Synthetic six-hour rain total 3 mm followed by colder dry conditions;
    # temperatures below/above 0 and timing chosen as a stress test, not observed.
    temperatures = [3, 2, 1, -1, -2, -3] + [-3]*6 + [4]*9
    weights_by_scenario = {"early_rain": [3,0,0,0,0,0],
                           "uniform_rain": [0.5]*6,
                           "late_rain": [0,0,0,0,0,3]}
    results = []
    for name, weights in weights_by_scenario.items():
        for surface, config in SURFACES.items():
            for cap in (0.2, 0.8, 1.6):  # illustrative, not calibrated/archetype claims
                state = State(4, 4, thermal_hours=24, moisture_uncertain=False)
                ice = []
                for hour, air in enumerate(temperatures):
                    qpf = weights[hour] if hour < 6 else 0
                    forcing = dict(air_c=air, dew_c=air-2, wind_ms=4, cloud=0.9,
                                   qpf_mm=qpf, phase="rain" if qpf else "none",
                                   flags=[])
                    state, result = advance(state, forcing, start + hour*HOUR, loc,
                                            config, replace(Settings(), film_capacity_mm=cap))
                    ice.append(result["ice_mm"])
                positive = [i+1 for i,v in enumerate(ice) if v is not None and v >= 0.002]
                results.append(dict(scenario=name, surface=surface, film_cap_mm=cap,
                                    peak_mm=max(ice), first_end_hour=min(positive, default=None),
                                    last_end_hour=max(positive, default=None)))
    return results


if __name__ == "__main__":
    import json
    print(json.dumps({"disclaimer": "Synthetic conditional sensitivity, not observed or scored",
                      "results": synthetic_sensitivity(),
                      "radiation_energy_50Wm2_over_3h_Jm2": 50*3*3600,
                      "equivalent_freeze_melt_mm": 50*3*3600/FUSION}, indent=2))
