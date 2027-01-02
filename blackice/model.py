"""Hourly experimental surface model. Forcing is SI and each hour starts at validTime."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import asin, cos, exp, pi, radians, sin
from typing import NamedTuple

SIGMA = 5.670374419e-8
FUSION = 334_000
VAPORIZATION = 2_500_000
SUBLIMATION = VAPORIZATION + FUSION
STEP = 300


class Surface(NamedTuple):
    heat_capacity: float  # J m^-2 K^-1
    coupling: float       # W m^-2 K^-1
    underside: float     # multiplier of top air exchange


SURFACES = {
    "bridge": Surface(180_000, 0, 0.55),
    "road": Surface(240_000, 9, 0),
}


@dataclass(frozen=True)
class Settings:
    # Provisional regional research parameters, shared by synthetic tests and live runs.
    albedo: float = 0.16
    pavement_emissivity: float = 0.95
    ground_capacity: float = 1_200_000
    film_capacity_mm: float = 0.8
    glaze_high_reference_mm: float = 0.30
    moderate_index: int = 35
    high_index: int = 65
    initial_thermal_hours: int = 12
    snow_notice_swe_mm: float = 0.1
    # Above this pavement temperature unresolved water would be liquid at the
    # sample time, so moisture/amount/phase uncertainty is recorded but does
    # not suppress a zero glaze index. Matches the warm-dry reset threshold.
    moisture_gate_pavement_c: float = 5.0


@dataclass
class State:
    pavement: float
    substrate: float
    liquid: float = 0
    snow: float = 0
    refreezing: float = 0
    active: float = 0
    thermal_hours: int = 0
    moisture_uncertain: bool = True
    warm_dry_hours: int = 0
    thermal_gap: bool = False
    thermal_interpolation: dict | None = None


def vapor_pressure(temp, over_ice=False):
    # Bolton (liquid) and a Magnus form (ice), both in Pa.
    a, b = (22.46, 272.62) if over_ice else (17.67, 243.5)
    return 611.2 * exp(a * temp / (temp + b))


def sunlight(when, lat, lon, cloud):
    """Approximate horizontal shortwave from solar geometry and cloud fraction."""
    fraction = (when.timetuple().tm_yday - 1 + (when.hour - 12) / 24) * 2 * pi / 365
    declination = (0.006918 - 0.399912 * cos(fraction) + 0.070257 * sin(fraction)
                   - 0.006758 * cos(2 * fraction) + 0.000907 * sin(2 * fraction)
                   - 0.002697 * cos(3 * fraction) + 0.00148 * sin(3 * fraction))
    equation = 229.18 * (0.000075 + 0.001868 * cos(fraction) - 0.032077 * sin(fraction)
                         - 0.014615 * cos(2 * fraction) - 0.040849 * sin(2 * fraction))
    hour_angle = radians((when.hour * 60 + when.minute + equation + 4 * lon) / 4 - 180)
    altitude = asin(sin(radians(lat)) * sin(declination)
                    + cos(radians(lat)) * cos(declination) * cos(hour_angle))
    return 1000 * max(0, sin(altitude)) ** 1.15 * (1 - 0.75 * cloud ** 3)


def unknown(forcing, reason):
    return dict(index=None, category="Unknown", pavement_c=None, liquid_mm=None,
                ice_mm=None, snow_swe_mm=None, mechanism=None, confidence="Unavailable",
                flags=list(dict.fromkeys([*forcing["flags"], reason])), drivers=[reason],
                snow_status="unknown", budget=None, uncertainty=["thermal_forcing"])


def assess(state, forcing, config):
    reservoirs = {"Active icing": state.active, "Residual moisture refreezing": state.refreezing}
    ice = sum(reservoirs.values())
    index = min(100, round(100 * ice / config.glaze_high_reference_mm))
    flags = list(forcing["flags"])
    if state.snow >= config.snow_notice_swe_mm:
        flags.append("Snow is present in the model but snow and compacted-snow traction are outside this glaze index")
    if state.moisture_uncertain:
        flags.append("Antecedent moisture or ice is uncertain")
    if state.thermal_hours < config.initial_thermal_hours:
        flags.append("Thermal spin-up incomplete")
    if state.thermal_interpolation:
        interpolation = state.thermal_interpolation
        flags.append(f"Surface history depends on interpolated {interpolation['source']} thermal forcing at "
                     f"{interpolation['interval_start']}")
    uncertainty = []
    for condition, code in (
        (forcing["qpf_mm"] is None, "precipitation_amount"),
        (forcing["qpf_mm"] != 0 and forcing["phase"] is None, "precipitation_phase"),
        (state.snow >= config.snow_notice_swe_mm, "snow_outside_index"),
        (state.moisture_uncertain, "antecedent_moisture"),
        (state.thermal_hours < config.initial_thermal_hours, "thermal_spinup"),
    ):
        if condition:
            uncertainty.append(code)
    incomplete = bool(uncertainty)
    if state.thermal_interpolation:
        uncertainty.append("thermal_interpolation")
    # Moisture, amount and phase uncertainty suppress a zero index only when
    # the modeled surface is cold enough for the unresolved water to be ice
    # at this sample. Warmer than the gate, the uncertainty remains recorded
    # above (and in flags/confidence) and the moisture state stays latched
    # for later cold hours, but a warm zero is a measured zero, not a gap.
    moisture_codes = {"precipitation_amount", "precipitation_phase", "antecedent_moisture"}
    warm = state.pavement > config.moisture_gate_pavement_c
    blocking = [code for code in uncertainty if not (warm and code in moisture_codes)]
    if incomplete and blocking and index == 0:
        index = None
    category = ("Unknown" if index is None else "High" if index >= config.high_index
                else "Moderate" if index >= config.moderate_index else "Low" if index else "Minimal")
    drivers = []
    if state.pavement <= 0:
        drivers.append("Estimated surface at or below freezing")
    if state.liquid >= 0.01:
        drivers.append("Liquid film available for refreezing")
    if state.snow >= 0.01:
        drivers.append("Estimated snow available for melt or compaction")
    if index is None:
        drivers.append("Available inputs cannot establish minimal icing risk")
    elif ice > 0:
        drivers.append("Ice can persist until melt or sublimation")
    elif not drivers:
        drivers.append("No glaze estimated with available inputs")
    return dict(index=index, category=category, pavement_c=round(state.pavement, 2),
                liquid_mm=round(state.liquid, 3), ice_mm=round(ice, 3),
                snow_swe_mm=round(state.snow, 3),
                mechanism=max(reservoirs, key=reservoirs.get) if ice >= 0.001 else None,
                confidence="Unavailable" if index is None else "Low" if incomplete or flags else "Limited",
                flags=list(dict.fromkeys(flags)), drivers=drivers, uncertainty=uncertainty,
                snow_status="unassessed" if state.snow >= config.snow_notice_swe_mm else "below_indicator")


def stored_water(state):
    return state.liquid + state.snow + state.refreezing + state.active


def advance(state, forcing, when, location, surface, config=Settings()):
    air, dew, wind, cloud = (forcing[key] for key in ("air_c", "dew_c", "wind_ms", "cloud"))
    if air is None or dew is None or wind is None or cloud is None:
        if state:
            state.moisture_uncertain = True
            state.thermal_gap = True
            state.thermal_hours = state.warm_dry_hours = 0
        return state, unknown(forcing, "Required thermal forcing missing or stale")
    if state is None:
        state = State(air, air)

    if forcing.get("thermal_interpolation"):
        state.thermal_interpolation = forcing["thermal_interpolation"]
    amount, phase = forcing["qpf_mm"], forcing["phase"]
    if amount == 0 and phase in ("rain", "snow", "active"):
        amount = None
        forcing = dict(forcing, qpf_mm=None, flags=[*forcing["flags"], "Precipitation indicated with zero amount"])
    # A missing amount latches moisture uncertainty unless the phase evidence
    # positively resolves to no precipitation (e.g. a same-station METAR
    # reporting none for an hour whose QPE product is unavailable). The amount
    # itself stays missing in the record; only the latch is skipped.
    if amount is None:
        if phase != "none":
            state.moisture_uncertain = True
    elif amount > 0 and phase is None:
        state.moisture_uncertain = True
    vapor_air = vapor_pressure(min(air, dew))
    kelvin = air + 273.15
    emissivity_clear = min(1, 1.24 * (vapor_air / (100 * kelvin)) ** (1 / 7))
    down_longwave = SIGMA * kelvin**4 * (emissivity_clear + (1 - emissivity_clear) * cloud**2)
    wind_exchange = 5 + 4 * wind
    shortwave = sunlight(when.replace(minute=30), location["lat"], location["lon"], cloud)
    albedo = 0.6 if state.snow > 1 else config.albedo
    allocated = (amount or 0) if phase in ("snow", "rain", "active") else 0
    step_precip = allocated * STEP / 3600
    initial_mass = stored_water(state)
    initial_energy = surface.heat_capacity * state.pavement + config.ground_capacity * state.substrate
    vapor_total = runoff = forcing_energy = phase_energy = 0

    for _ in range(3600 // STEP):
        glaze = state.active + state.refreezing
        cold = state.pavement <= 0
        saturation = vapor_pressure(state.pavement, over_ice=cold)
        # Scope: precipitation-derived ice only. The Lewis analogy permits
        # evaporation/sublimation from stored precipitation but no gain by
        # deposition, condensation (including dew), or fog-vapor accretion.
        # This also omits the latent heating associated with excluded gains.
        vapor = min(0.0, wind_exchange / 1005 * 0.622 * (vapor_air - saturation) / 100_000 * STEP)
        latent_heat = SUBLIMATION if cold else VAPORIZATION
        vapor = max(vapor, -(state.liquid + glaze + state.snow))
        vapor_total += vapor
        net = ((1 - albedo) * shortwave
               + config.pavement_emissivity * (down_longwave - SIGMA * (state.pavement + 273.15)**4)
               + wind_exchange * (1 + surface.underside) * (air - state.pavement)
               + surface.coupling * (state.substrate - state.pavement))
        ground_flow = surface.coupling * (state.substrate - state.pavement) * STEP
        state.substrate -= ground_flow / config.ground_capacity
        energy = net * STEP + vapor * latent_heat
        forcing_energy += energy - ground_flow
        trial = state.pavement + energy / surface.heat_capacity

        active_liquid = 0
        if phase == "snow":
            state.snow += step_precip
        elif phase == "active":
            active_liquid = step_precip
        elif phase == "rain":
            state.liquid += step_precip
        remaining = -vapor
        for key in ("liquid", "snow", "refreezing", "active"):
            loss = min(remaining, getattr(state, key))
            setattr(state, key, getattr(state, key) - loss)
            remaining -= loss

        if trial < 0:
            freeze = min(state.liquid + active_liquid, -trial * surface.heat_capacity / FUSION)
            active_frozen = min(freeze, active_liquid)
            state.active += active_frozen
            state.refreezing += freeze - active_frozen
            state.liquid += active_liquid - freeze
            trial += freeze * FUSION / surface.heat_capacity
            phase_energy += freeze * FUSION
        else:
            state.liquid += active_liquid
            for key in ("active", "refreezing", "snow"):
                melt = min(getattr(state, key), trial * surface.heat_capacity / FUSION)
                setattr(state, key, getattr(state, key) - melt)
                state.liquid += melt
                trial = max(0, trial - melt * FUSION / surface.heat_capacity)
                phase_energy -= melt * FUSION
        state.pavement = trial
        drainage = max(0, state.liquid - config.film_capacity_mm)
        state.liquid -= drainage
        runoff += drainage

    state.thermal_hours += 1
    # Explicit conditional reset of an unknown initial film after sustained warm drying.
    warm_dry = (amount == 0 and phase in ("none", None) and not forcing.get("freezing_fog") and state.pavement > 5
                and state.liquid + state.snow + state.refreezing + state.active < 0.001)
    state.warm_dry_hours = state.warm_dry_hours + 1 if warm_dry else 0
    if state.warm_dry_hours >= 8:
        state.moisture_uncertain = False
    if state.thermal_gap and state.warm_dry_hours >= 8 and state.thermal_hours >= config.initial_thermal_hours:
        state.thermal_gap = False
    if state.thermal_interpolation and state.warm_dry_hours >= 8:
        interpolated = datetime.fromisoformat(state.thermal_interpolation["interval_start"])
        if when - interpolated >= timedelta(hours=config.initial_thermal_hours):
            state.thermal_interpolation = None
    result = assess(state, forcing, config)
    final_mass = stored_water(state)
    final_energy = surface.heat_capacity * state.pavement + config.ground_capacity * state.substrate
    result["budget"] = dict(initial_water_mm=initial_mass, final_water_mm=final_mass,
                            allocated_precip_mm=allocated,
                            unresolved_precip_mm=None if amount is None else max(0, amount - allocated),
                            vapor_exchange_mm=vapor_total, liquid_runoff_mm=runoff,
                            mass_residual_mm=final_mass - initial_mass - allocated - vapor_total + runoff,
                            initial_energy_j_m2=initial_energy, final_energy_j_m2=final_energy,
                            external_energy_j_m2=forcing_energy, phase_energy_j_m2=phase_energy,
                            energy_residual_j_m2=final_energy - initial_energy - forcing_energy - phase_energy)
    if ((phase == "active" or forcing.get("freezing_fog"))
            and result["index"] in (None, 0) and state.pavement < 0.5):
        result["flags"].append("Freezing fog accretion is outside model scope; no reliable precipitation-ice estimate" if forcing.get("freezing_fog") else "Freezing weather indicated with unresolved accretion")
        result["uncertainty"].append("accretion_unresolved")
        result["index"], result["category"], result["confidence"] = None, "Unknown", "Unavailable"
    if state.thermal_gap:
        censored = unknown(forcing, "Surface state unresolved after a thermal forcing gap")
        # Budgets are conditional on the retained state and do not verify persistence.
        censored["budget"] = result["budget"]
        return state, censored
    return state, result
