"""Single-lap hybrid simulation.

The simulation is deliberately transparent. Given a per-segment *energy plan*
produced by a strategy, it walks the track once, segment by segment, and:

* deploys the requested energy on straights (bounded by battery SOC and by the
  maximum deployment power),
* recovers energy in braking zones (bounded by the maximum harvest power and by
  the remaining battery capacity),
* converts deployed energy into a small, diminishing-returns lap-time gain.

It returns a tidy per-segment DataFrame that the metrics and README modules
consume. There is no randomness anywhere, so the results are reproducible.
"""

import math

import pandas as pd

import config
import track as track_module


def segment_base_time_s(length_m: float, base_speed_ms: float) -> float:
    """Baseline time to cover a segment at its base speed (seconds)."""
    return length_m / base_speed_ms


def max_deploy_energy_mj(base_time_s: float) -> float:
    """Most energy that can be drawn on a segment given the power limit.

    Deploying at ``MAX_DEPLOY_POWER_KW`` for the whole segment sets the upper
    bound on how much battery energy a single straight can use.
    """
    return config.MAX_DEPLOY_POWER_KW * base_time_s / 1000.0


def time_saved_s(length_m: float, entry_speed_kmh: float, useful_energy_mj: float) -> float:
    """Lap-time saved on a straight for a given amount of *useful* energy.

    ``useful_energy_mj`` is battery energy already multiplied by the deployment
    efficiency. The gain is concave (diminishing returns) and scales with both
    the straight length and how slow the preceding section is; see
    :mod:`config` for the model rationale.
    """
    if useful_energy_mj <= 0.0:
        return 0.0
    length_factor = length_m / config.REFERENCE_STRAIGHT_LENGTH_M
    exit_factor = (config.ENTRY_SPEED_REFERENCE_KMH / entry_speed_kmh) ** config.EXIT_SPEED_SENSITIVITY
    saturation = 1.0 - math.exp(-useful_energy_mj / config.ENERGY_CHARACTERISTIC_MJ)
    return config.TIME_GAIN_COEFFICIENT_S * length_factor * exit_factor * saturation


def estimate_recoverable_energy_mj(track: pd.DataFrame) -> float:
    """Rough estimate of the energy recoverable over one lap.

    Strategies use this together with the starting SOC to size their energy
    budget. It is only an estimate: the simulation still enforces the real,
    instantaneous SOC and capacity limits.
    """
    brake_zones = track[track_module.is_brake(track)]
    total = 0.0
    for _, segment in brake_zones.iterrows():
        base_time = segment_base_time_s(segment["length_m"], segment["base_speed_ms"])
        recovered = config.MAX_HARVEST_POWER_KW * base_time / 1000.0 * config.HARVEST_EFFICIENCY
        total += min(recovered, config.BATTERY_MAX_MJ)
    return total


def planning_budget_mj(track: pd.DataFrame) -> float:
    """Total energy a strategy may plan to deploy over one lap."""
    return config.START_SOC_MJ + estimate_recoverable_energy_mj(track)


def _deploy_on_straight(length_m, entry_speed_kmh, base_time_s, requested_energy_mj, soc_mj):
    """Resolve deployment on a single straight.

    Returns ``(deploy_power_kw, energy_used_mj, effective_time_s)`` after
    clamping the request to the available SOC and the power limit.
    """
    energy_cap = min(soc_mj, max_deploy_energy_mj(base_time_s))
    energy_used = max(0.0, min(requested_energy_mj, energy_cap))

    deploy_power_kw = energy_used / base_time_s * 1000.0 if base_time_s > 0 else 0.0

    useful_energy = energy_used * config.DEPLOY_EFFICIENCY
    saved = time_saved_s(length_m, entry_speed_kmh, useful_energy)
    saved = min(saved, base_time_s * config.MAX_TIME_SAVING_FRACTION)
    effective_time = base_time_s - saved

    return deploy_power_kw, energy_used, effective_time


def _harvest_in_brake(base_time_s, soc_mj):
    """Resolve energy recovery in a single braking zone.

    Returns ``(harvest_power_kw, energy_recovered_mj)`` after clamping to the
    remaining battery capacity.
    """
    recoverable = config.MAX_HARVEST_POWER_KW * base_time_s / 1000.0 * config.HARVEST_EFFICIENCY
    room = config.BATTERY_MAX_MJ - soc_mj
    energy_recovered = max(0.0, min(recoverable, room))

    # Report the electrical power that produced the recovered energy.
    if base_time_s > 0 and config.HARVEST_EFFICIENCY > 0:
        harvest_power_kw = energy_recovered / config.HARVEST_EFFICIENCY / base_time_s * 1000.0
    else:
        harvest_power_kw = 0.0

    return harvest_power_kw, energy_recovered


def run_strategy(track: pd.DataFrame, strategy) -> pd.DataFrame:
    """Simulate one lap for a single strategy.

    Parameters
    ----------
    track:
        Enriched track DataFrame from :func:`track.load_track`.
    strategy:
        Any object exposing ``name`` and ``plan(track)`` (see
        :mod:`strategies`). ``plan`` returns a :class:`~strategies.DeploymentPlan`.

    Returns
    -------
    pandas.DataFrame
        One row per segment with the full per-segment record.
    """
    plan = strategy.plan(track)
    energy_plan = plan.energy_per_segment_mj
    harvest_enabled = plan.harvest_enabled

    soc = config.START_SOC_MJ
    rows = []

    for index, segment in track.iterrows():
        length_m = segment["length_m"]
        base_speed_ms = segment["base_speed_ms"]
        segment_type = segment["type"]
        base_time = segment_base_time_s(length_m, base_speed_ms)

        soc_before = soc
        deploy_power_kw = 0.0
        harvest_power_kw = 0.0
        energy_deployed = 0.0
        energy_recovered = 0.0
        effective_time = base_time

        if segment_type == track_module.TYPE_STRAIGHT:
            deploy_power_kw, energy_deployed, effective_time = _deploy_on_straight(
                length_m, segment["entry_speed_kmh"], base_time, energy_plan[index], soc
            )
            soc -= energy_deployed
        elif segment_type == track_module.TYPE_BRAKE and harvest_enabled:
            harvest_power_kw, energy_recovered = _harvest_in_brake(base_time, soc)
            soc += energy_recovered

        # Safety clamp + assertion: SOC must stay within the physical limits.
        soc = min(max(soc, 0.0), config.BATTERY_MAX_MJ)
        assert -config.SOC_TOLERANCE_MJ <= soc <= config.BATTERY_MAX_MJ + config.SOC_TOLERANCE_MJ, (
            f"SOC {soc:.4f} MJ out of bounds on segment '{segment['segment']}'"
        )

        effective_speed_ms = length_m / effective_time if effective_time > 0 else base_speed_ms

        rows.append(
            {
                "strategy": strategy.name,
                "segment": segment["segment"],
                "type": segment_type,
                "length_m": length_m,
                "base_speed_kmh": segment["base_speed_kmh"],
                "effective_speed_kmh": effective_speed_ms * 3.6,
                "deploy_power_kw": deploy_power_kw,
                "harvest_power_kw": harvest_power_kw,
                "soc_before_mj": soc_before,
                "soc_after_mj": soc,
                "energy_deployed_mj": energy_deployed,
                "energy_recovered_mj": energy_recovered,
                "segment_time_s": effective_time,
            }
        )

    segments = pd.DataFrame(rows)

    # Deployment power must never exceed the configured limit.
    assert (segments["deploy_power_kw"] <= config.MAX_DEPLOY_POWER_KW + 1e-6).all(), (
        "Deployment power exceeded the configured maximum."
    )
    assert (segments["harvest_power_kw"] <= config.MAX_HARVEST_POWER_KW + 1e-6).all(), (
        "Harvest power exceeded the configured maximum."
    )
    return segments
