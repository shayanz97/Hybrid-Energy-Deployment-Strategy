"""Build a 2-D drawing of the track from its 1-D segment list.

The simulation only needs segment lengths and speeds, but to *animate* the
strategies as moving points we need an (x, y) shape to move along. This module
traces a centerline by integrating each segment's heading change over its
length, then nudges the polyline so it closes into a clean loop. It also
exposes, for any distance along the lap, the point on the centerline and the
sideways (normal) direction used to place the strategies in separate lanes.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

import config


@dataclass
class Centerline:
    """A closed 2-D centerline sampled along its arc length."""

    s: np.ndarray            # arc length of each sample, 0 .. lap_length
    x: np.ndarray            # x coordinate of each sample
    y: np.ndarray            # y coordinate of each sample
    normal_x: np.ndarray     # unit sideways direction (x component)
    normal_y: np.ndarray     # unit sideways direction (y component)
    segment_index: np.ndarray  # which track segment each sample belongs to
    lap_length: float        # total centerline length (== lap distance)
    scale: float             # bounding-box size, for lane spacing / marker size

    def position(self, distance: float):
        """Return the (x, y) point at ``distance`` along the lap."""
        return float(np.interp(distance, self.s, self.x)), float(
            np.interp(distance, self.s, self.y)
        )

    def normal(self, distance: float):
        """Return the unit sideways direction at ``distance`` along the lap."""
        return float(np.interp(distance, self.s, self.normal_x)), float(
            np.interp(distance, self.s, self.normal_y)
        )


def build_centerline(track: pd.DataFrame, step_m: float = config.CENTERLINE_STEP_M) -> Centerline:
    """Trace and close the 2-D centerline for ``track``."""
    lengths = track["length_m"].to_numpy(dtype=float)
    turns_rad = np.deg2rad(track["turn_deg"].to_numpy(dtype=float))

    xs, ys, ss, seg = [0.0], [0.0], [0.0], [0]
    heading = 0.0
    x = y = s = 0.0

    for index, (length, turn) in enumerate(zip(lengths, turns_rad)):
        steps = max(1, int(round(length / step_m)))
        step_length = length / steps
        step_turn = turn / steps
        for _ in range(steps):
            # Spread the heading change across the step for a smooth curve.
            heading += step_turn / 2.0
            x += step_length * np.cos(heading)
            y += step_length * np.sin(heading)
            heading += step_turn / 2.0
            s += step_length
            xs.append(x)
            ys.append(y)
            ss.append(s)
            seg.append(index)

    xs = np.array(xs)
    ys = np.array(ys)
    ss = np.array(ss)
    seg = np.array(seg)

    # Close the loop: distribute the start/end gap linearly along the lap so the
    # last sample lands exactly on the first without distorting the overall shape.
    fraction = ss / ss[-1]
    xs = xs - (xs[-1] - xs[0]) * fraction
    ys = ys - (ys[-1] - ys[0]) * fraction

    # Sideways (normal) direction from a periodic central difference of the tangent.
    tangent_x = np.roll(xs, -1) - np.roll(xs, 1)
    tangent_y = np.roll(ys, -1) - np.roll(ys, 1)
    magnitude = np.hypot(tangent_x, tangent_y)
    magnitude[magnitude == 0.0] = 1.0
    tangent_x /= magnitude
    tangent_y /= magnitude
    normal_x, normal_y = -tangent_y, tangent_x

    scale = max(xs.max() - xs.min(), ys.max() - ys.min())

    return Centerline(ss, xs, ys, normal_x, normal_y, seg, float(ss[-1]), float(scale))
