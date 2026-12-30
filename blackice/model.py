"""Hourly experimental surface model. Forcing is SI and each hour starts at validTime."""
from dataclasses import dataclass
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
    glaze_capacity_mm: float = 5.0
    glaze_high_reference_mm: float = 0.30
    moderate_index: int = 35
    high_index: int = 65
    initial_thermal_hours: int = 12


@dataclass
class State:
    pavement: float
    substrate: float
    liquid: float = 0
    snow: float = 0
    refreezing: float = 0
    active: float = 0
    frost: float = 0
    thermal_hours: int = 0
    moisture_uncertain: bool = True
    warm_dry_hours: int = 0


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
                flags=list(dict.fromkeys([*forcing["flags"], reason])), drivers=[reason])


def assess(state, forcing, config):
    reservoirs = {"Active icing": state.active, "Residual moisture refreezing": state.refreezing,
                  "Frost or vapor deposition": state.frost}
    ice = sum(reservoirs.values())
    index = min(100, round(100 * ice / config.glaze_high_reference_mm))
    flags = list(forcing["flags"])
    if state.snow >= 0.1:
        flags.append("Snow is present in the model but snow and compacted-snow traction are outside this glaze index")
    if state.moisture_uncertain:
        flags.append("Antecedent moisture or ice is uncertain")
    if state.thermal_hours < config.initial_thermal_hours:
        flags.append("Thermal spin-up incomplete")
    incomplete = (forcing["qpf_mm"] is None or forcing["phase"] is None
                  or state.snow >= 0.1 or state.moisture_uncertain or state.thermal_hours < config.initial_thermal_hours)
    if incomplete and index == 0:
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
                flags=list(dict.fromkeys(flags)), drivers=drivers)


def advance(state, forcing, when, location, surface, config=Settings()):
    air, dew, wind, cloud = (forcing[key] for key in ("air_c", "dew_c", "wind_ms", "cloud"))
    if air is None or dew is None or wind is None or cloud is None:
        if state:
            state.moisture_uncertain = True
            state.thermal_hours = state.warm_dry_hours = 0
        return state, unknown(forcing, "Required thermal forcing missing or stale")
    if state is None:
        state = State(air, air)

    amount, phase = forcing["qpf_mm"], forcing["phase"]
    if amount is None or phase is None:
        state.moisture_uncertain = True
    vapor_air = vapor_pressure(min(air, dew))
    kelvin = air + 273.15
    emissivity_clear = min(1, 1.24 * (vapor_air / (100 * kelvin)) ** (1 / 7))
    down_longwave = SIGMA * kelvin**4 * (emissivity_clear + (1 - emissivity_clear) * cloud**2)
    wind_exchange = 5 + 4 * wind
    shortwave = sunlight(when.replace(minute=30), location["lat"], location["lon"], cloud)
    albedo = 0.6 if state.snow > 1 else config.albedo
    step_precip = (amount or 0) * STEP / 3600

    for _ in range(3600 // STEP):
        glaze = state.active + state.frost + state.refreezing
        cold = state.pavement <= 0
        saturation = vapor_pressure(state.pavement, over_ice=cold)
        # Lewis analogy at 100 kPa, with 1 kg m^-2 equivalent to 1 mm water.
        vapor = wind_exchange / 1005 * 0.622 * (vapor_air - saturation) / 100_000 * STEP
        latent_heat = SUBLIMATION if cold else VAPORIZATION
        if vapor < 0:
            vapor = max(vapor, -(state.liquid + glaze + state.snow))
        net = ((1 - albedo) * shortwave
               + config.pavement_emissivity * (down_longwave - SIGMA * (state.pavement + 273.15)**4)
               + wind_exchange * (1 + surface.underside) * (air - state.pavement)
               + surface.coupling * (state.substrate - state.pavement))
        state.substrate += surface.coupling * (state.pavement - state.substrate) * STEP / config.ground_capacity
        energy = net * STEP + vapor * latent_heat
        trial = state.pavement + energy / surface.heat_capacity

        active_liquid = 0
        if phase == "snow":
            state.snow += step_precip
        elif phase == "active":
            active_liquid = step_precip
            # Freezing fog/drizzle may occur with no measurable NDFD QPF. Only fog
            # with simultaneous modeled vapor deposition adds a mass-based signal.
            if forcing.get("freezing_fog") and cold and vapor > 0:
                state.active += vapor
                vapor = 0
        elif phase == "rain":
            state.liquid += step_precip
        if vapor > 0:
            if cold:
                state.frost += vapor
            else:
                state.liquid += vapor
        else:
            remaining = -vapor
            for key in ("liquid", "frost", "snow", "refreezing", "active"):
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
        else:
            state.liquid += active_liquid
            for key in ("frost", "active", "refreezing", "snow"):
                melt = min(getattr(state, key), trial * surface.heat_capacity / FUSION)
                setattr(state, key, getattr(state, key) - melt)
                state.liquid += melt
                trial = max(0, trial - melt * FUSION / surface.heat_capacity)
        state.pavement = trial
        state.liquid = min(config.film_capacity_mm, state.liquid)
        total_glaze = state.frost + state.refreezing + state.active
        if total_glaze > config.glaze_capacity_mm:
            for key in ("frost", "refreezing", "active"):
                setattr(state, key, getattr(state, key) * config.glaze_capacity_mm / total_glaze)

    state.thermal_hours += 1
    # Explicit conditional reset of an unknown initial film after sustained warm drying.
    warm_dry = (amount == 0 and phase == "none" and state.pavement > 5
                and state.liquid + state.snow + state.frost + state.refreezing + state.active < 0.001)
    state.warm_dry_hours = state.warm_dry_hours + 1 if warm_dry else 0
    if state.warm_dry_hours >= 8:
        state.moisture_uncertain = False
    result = assess(state, forcing, config)
    if phase == "active" and result["index"] in (None, 0) and state.pavement < 0.5:
        result["flags"].append("Freezing weather indicated with unresolved accretion")
        result["index"], result["category"], result["confidence"] = None, "Unknown", "Unavailable"
    return state, result
