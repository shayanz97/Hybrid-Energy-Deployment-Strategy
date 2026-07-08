"""Track model.

Loads the synthetic race track from ``data/track_segments.csv`` and, if that
file is missing, falls back to an equivalent built-in default track. The
returned :class:`pandas.DataFrame` is normalised and enriched with a few
derived columns (speed in m/s, cumulative distance) that the simulation and
strategies rely on.
"""

import os

import pandas as pd

import config

# Segment types the model understands.
TYPE_STRAIGHT = "straight"
TYPE_CORNER = "corner"
TYPE_BRAKE = "brake"
VALID_TYPES = {TYPE_STRAIGHT, TYPE_CORNER, TYPE_BRAKE}

# Required columns in the CSV / default track.
REQUIRED_COLUMNS = ["segment", "length_m", "type", "base_speed_kmh"]


def default_track() -> pd.DataFrame:
    """Return the built-in synthetic track.

    Used when ``data/track_segments.csv`` is not present so the project still
    runs from a fresh clone. The layout mixes fast straights, slow corners and
    braking zones so the different deployment strategies behave distinctly.
    """
    return pd.DataFrame(
        {
            "segment": [
                "Start-Finish Straight", "Turn 1 Braking", "Slow Corner 1",
                "Back Straight", "Medium Corner", "Long Straight",
                "Heavy Braking", "Hairpin", "Kink Straight",
                "Fast Sweeper", "Final Straight",
            ],
            "length_m": [1000, 140, 180, 1300, 260, 1500, 150, 110, 600, 300, 900],
            "type": [
                TYPE_STRAIGHT, TYPE_BRAKE, TYPE_CORNER,
                TYPE_STRAIGHT, TYPE_CORNER, TYPE_STRAIGHT,
                TYPE_BRAKE, TYPE_CORNER, TYPE_STRAIGHT,
                TYPE_CORNER, TYPE_STRAIGHT,
            ],
            "base_speed_kmh": [300, 120, 95, 305, 150, 310, 110, 80, 240, 175, 270],
            # Heading change per segment (degrees); used only to draw the 2-D
            # track. Straights run dead ahead; the turns sum to 360 so the lap
            # closes into a loop.
            "turn_deg": [0, 40, 70, 0, 50, 0, 25, 135, 10, 30, 0],
        }
    )


def load_track(path: str = config.DATA_PATH) -> pd.DataFrame:
    """Load, validate and enrich the track.

    Parameters
    ----------
    path:
        CSV file to read. If it does not exist, the built-in default track is
        used instead.

    Returns
    -------
    pandas.DataFrame
        One row per segment with the normalised input columns plus the derived
        columns ``base_speed_ms``, ``distance_start_m`` and ``distance_end_m``.
    """
    if os.path.exists(path):
        track = pd.read_csv(path)
    else:
        track = default_track()

    track = _validate_and_enrich(track)
    return track


def _validate_and_enrich(track: pd.DataFrame) -> pd.DataFrame:
    """Check required columns, normalise types and add derived columns."""
    missing = [column for column in REQUIRED_COLUMNS if column not in track.columns]
    if missing:
        raise ValueError(f"Track is missing required columns: {missing}")

    track = track.copy()
    track["type"] = track["type"].str.strip().str.lower()

    unknown_types = set(track["type"]) - VALID_TYPES
    if unknown_types:
        raise ValueError(f"Track contains unknown segment types: {sorted(unknown_types)}")

    if (track["length_m"] <= 0).any():
        raise ValueError("All segment lengths must be positive.")
    if (track["base_speed_kmh"] <= 0).any():
        raise ValueError("All base speeds must be positive.")

    # Optional column; default to 0.0 when the CSV does not provide it.
    if "deploy_priority" not in track.columns:
        track["deploy_priority"] = 0.0

    # Optional geometry column; if absent, fall back to a per-type default so
    # any valid track can still be drawn as a closed 2-D loop.
    if "turn_deg" not in track.columns:
        track["turn_deg"] = track["type"].map(config.DEFAULT_TURN_DEG).fillna(0.0)

    # Derived columns used throughout the simulation.
    track["base_speed_ms"] = track["base_speed_kmh"] / 3.6
    track["distance_end_m"] = track["length_m"].cumsum()
    track["distance_start_m"] = track["distance_end_m"] - track["length_m"]

    # Entry speed = base speed of the *preceding* segment. The lap is circular,
    # so the segment before the first one is the last one. This drives the
    # "slow corner exit" benefit: a straight leaving a slow section is worth
    # more per MJ deployed.
    track["entry_speed_kmh"] = track["base_speed_kmh"].shift(1)
    track.loc[track.index[0], "entry_speed_kmh"] = track["base_speed_kmh"].iloc[-1]

    return track.reset_index(drop=True)


def is_straight(track: pd.DataFrame) -> pd.Series:
    """Boolean mask selecting straight segments (the deployable ones)."""
    return track["type"] == TYPE_STRAIGHT


def is_brake(track: pd.DataFrame) -> pd.Series:
    """Boolean mask selecting braking zones (the recovery segments)."""
    return track["type"] == TYPE_BRAKE
