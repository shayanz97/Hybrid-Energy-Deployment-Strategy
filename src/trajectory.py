"""Turn per-segment lap results into position-over-time trajectories.

The simulation reports each segment's effective time and length. Within a
segment the model assumes constant speed, so distance advances linearly in
time. That makes the whole lap a piecewise-linear ``distance(time)`` curve,
which :func:`numpy.interp` samples exactly. This module builds those samples so
the animation can place each strategy at the right point on every frame.
"""

import numpy as np
import pandas as pd


def distance_over_time(segments: pd.DataFrame, times: np.ndarray):
    """Sample distance travelled at each time in ``times``.

    Returns ``(distance, lap_time_s, lap_length_m, distance_bounds)``. Times
    after the strategy has finished the lap clamp to the full lap length, so a
    finished car simply holds on the start/finish line.
    """
    segment_times = segments["segment_time_s"].to_numpy(dtype=float)
    segment_lengths = segments["length_m"].to_numpy(dtype=float)

    time_bounds = np.concatenate([[0.0], np.cumsum(segment_times)])
    distance_bounds = np.concatenate([[0.0], np.cumsum(segment_lengths)])

    distance = np.interp(times, time_bounds, distance_bounds)
    return distance, float(time_bounds[-1]), float(distance_bounds[-1]), distance_bounds


def soc_over_time(segments: pd.DataFrame, times: np.ndarray) -> np.ndarray:
    """Sample battery state of charge (MJ) at each time in ``times``.

    Within a segment the power is constant, so SOC moves linearly between its
    start and end value; :func:`numpy.interp` reproduces that exactly.
    """
    segment_times = segments["segment_time_s"].to_numpy(dtype=float)
    time_bounds = np.concatenate([[0.0], np.cumsum(segment_times)])
    node_soc = np.concatenate(
        [[segments["soc_before_mj"].iloc[0]], segments["soc_after_mj"].to_numpy(dtype=float)]
    )
    return np.interp(times, time_bounds, node_soc)


def segment_state_at(segments: pd.DataFrame, distance: float, distance_bounds: np.ndarray):
    """Return ``(is_deploying, is_harvesting)`` for the segment at ``distance``."""
    index = int(np.clip(np.searchsorted(distance_bounds, distance, side="right") - 1, 0, len(segments) - 1))
    row = segments.iloc[index]
    is_deploying = row["deploy_power_kw"] > 1e-6
    is_harvesting = row["harvest_power_kw"] > 1e-6
    return bool(is_deploying), bool(is_harvesting)
