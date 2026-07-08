"""Summary metrics for a simulated lap.

Turns the per-segment DataFrame produced by :func:`simulation.run_strategy`
into a compact dictionary of headline numbers used by the terminal summary and
the README report.
"""

import pandas as pd

import config


def compute_metrics(segments: pd.DataFrame, baseline_lap_time_s: float = None) -> dict:
    """Compute headline metrics for one strategy's lap.

    Parameters
    ----------
    segments:
        Per-segment DataFrame for a single strategy.
    baseline_lap_time_s:
        Lap time of the No Hybrid baseline. When provided, the deltas versus
        the baseline are filled in; for the baseline itself they are zero.

    Returns
    -------
    dict
        Metric name -> value.
    """
    lap_time = float(segments["segment_time_s"].sum())
    assert lap_time > 0.0, "Lap time must be positive."

    deploy_segments = segments[segments["energy_deployed_mj"] > config.SOC_TOLERANCE_MJ]
    deploy_powers = deploy_segments["deploy_power_kw"]

    # SOC extremes across the lap (consider both before- and after-segment SOC).
    soc_values = pd.concat([segments["soc_before_mj"], segments["soc_after_mj"]])

    if baseline_lap_time_s is None:
        delta_s = 0.0
        delta_percent = 0.0
    else:
        delta_s = lap_time - baseline_lap_time_s
        delta_percent = (delta_s / baseline_lap_time_s * 100.0) if baseline_lap_time_s else 0.0

    return {
        "strategy": segments["strategy"].iloc[0],
        "lap_time_s": lap_time,
        "delta_vs_no_hybrid_s": delta_s,
        "delta_vs_no_hybrid_percent": delta_percent,
        "energy_deployed_mj": float(segments["energy_deployed_mj"].sum()),
        "energy_recovered_mj": float(segments["energy_recovered_mj"].sum()),
        "final_soc_mj": float(segments["soc_after_mj"].iloc[-1]),
        "min_soc_mj": float(soc_values.min()),
        "max_soc_mj": float(soc_values.max()),
        "average_deploy_power_kw": float(deploy_powers.mean()) if not deploy_powers.empty else 0.0,
        "max_deploy_power_kw": float(deploy_powers.max()) if not deploy_powers.empty else 0.0,
        "number_of_deploy_segments": int(len(deploy_segments)),
    }
