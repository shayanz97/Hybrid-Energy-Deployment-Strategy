"""Render the strategy comparison as an animated GIF.

Each strategy is drawn as a coloured dot lapping a 2-D schematic of the track,
in its own lane so the pack stays readable even though the lap times are close.
A dot glows while its strategy is deploying energy, and a live running order
shows the gaps. The physics is untouched: this module only visualises results
that :mod:`simulation` already produced.

The figure is split into a left information panel (running order + legend) and a
right track panel, so the moving cars can never overlap the text.

Matplotlib is only needed for this file; the rest of the project runs on numpy
and pandas alone.
"""

import os

import matplotlib

matplotlib.use("Agg")  # headless, file-only rendering

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.lines import Line2D

import config
import track as track_module
import track_geometry
import trajectory

# Lane order (back to front) and colour for each strategy.
STRATEGY_ORDER = [
    "No Hybrid",
    "Equal Deploy",
    "Slow Corner Exit",
    "Longest Straight",
    "Simple Optimizer",
]
STRATEGY_COLOR = {
    "No Hybrid": "#8a8f96",
    "Equal Deploy": "#1f77b4",
    "Slow Corner Exit": "#ff8c1a",
    "Longest Straight": "#2ca02c",
    "Simple Optimizer": "#d62728",
}
# Short labels so a full stats row fits the info panel.
DISPLAY_NAME = {
    "No Hybrid": "No Hybrid",
    "Equal Deploy": "Equal",
    "Slow Corner Exit": "Slow Exit",
    "Longest Straight": "Longest",
    "Simple Optimizer": "Optimizer",
}

# Track zone colours.
COLOR_BASE = "#3a3f45"       # corners / asphalt
COLOR_DEPLOY = "#57b968"     # straights: deployment allowed
COLOR_BRAKE = "#e2564d"      # braking zones: energy recovered
COLOR_HALO_DEPLOY = "#ffd23f"
COLOR_HALO_HARVEST = "#38bdf8"

# SOC state colours in the info list.
COLOR_SOC_NORMAL = "#333333"
COLOR_SOC_CHARGING = "#1e90ff"   # harvesting -> blue
COLOR_SOC_EMPTY = "#d62728"      # battery empty -> red

# Info-panel column x-positions (axes fraction of the left panel).
COLUMN_X = {"name": 0.0, "time": 0.40, "soc": 0.54, "leader": 0.68, "interval": 0.84}


def render_animation(track, results, path: str = config.ANIMATION_PATH) -> str:
    """Build the GIF and return the path it was written to."""
    centerline = track_geometry.build_centerline(track)
    by_name = {result["metrics"]["strategy"]: result for result in results}

    # A shared time grid up to the slowest finisher, plus a short hold so the
    # final classification is readable.
    lap_times = {name: by_name[name]["metrics"]["lap_time_s"] for name in STRATEGY_ORDER}
    max_lap = max(lap_times.values())
    race_times = np.linspace(0.0, max_lap, config.ANIMATION_TARGET_FRAMES)
    times = np.concatenate([race_times, np.full(12, max_lap)])

    # Pre-sample every strategy's distance/SOC-over-time and segment bounds.
    # ``time_bounds`` (cumulative segment times) lets us invert distance -> time
    # to express the running gaps in seconds.
    distances, socs, bounds, time_bounds = {}, {}, {}, {}
    for name in STRATEGY_ORDER:
        segments = by_name[name]["segments"]
        dist, _, _, dist_bounds = trajectory.distance_over_time(segments, times)
        distances[name] = dist
        socs[name] = trajectory.soc_over_time(segments, times)
        bounds[name] = dist_bounds
        time_bounds[name] = np.concatenate(
            [[0.0], np.cumsum(segments["segment_time_s"].to_numpy(dtype=float))]
        )
    lane_width = config.LANE_WIDTH_FRACTION * centerline.scale

    fig, ax_info, ax_track = _setup_figure(centerline)
    _draw_track(ax_track, track, centerline)
    _draw_start_finish(ax_track, centerline)
    rows, clock_text = _build_info_panel(ax_info)

    halos, markers = _build_car_artists(ax_track)

    def update(frame):
        now = times[frame]
        snapshot = []
        for lane, name in enumerate(STRATEGY_ORDER):
            distance = distances[name][frame]
            base_x, base_y = centerline.position(distance)
            normal_x, normal_y = centerline.normal(distance)
            offset = (lane - (len(STRATEGY_ORDER) - 1) / 2.0) * lane_width
            x = base_x + normal_x * offset
            y = base_y + normal_y * offset
            markers[name].set_data([x], [y])

            deploying, harvesting = trajectory.segment_state_at(
                by_name[name]["segments"], distance, bounds[name]
            )
            _update_halo(halos[name], x, y, deploying, harvesting)
            snapshot.append((name, distance, socs[name][frame], harvesting))

        _update_order(rows, snapshot, lap_times, now, bounds, time_bounds)
        clock_text.set_text(f"t = {now:5.1f} s")
        return []

    anim = FuncAnimation(fig, update, frames=len(times),
                         interval=1000 / config.ANIMATION_FPS, blit=False)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    anim.save(path, writer=PillowWriter(fps=config.ANIMATION_FPS))
    plt.close(fig)
    return path


def _setup_figure(centerline):
    fig, (ax_info, ax_track) = plt.subplots(
        1, 2, figsize=config.ANIMATION_FIGSIZE, dpi=config.ANIMATION_DPI,
        gridspec_kw={"width_ratios": [1.15, 2.0]},
    )
    fig.suptitle("Hybrid Strategy Race — one synthetic lap", fontsize=13, fontweight="bold")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.90, bottom=0.03, wspace=0.02)

    ax_info.axis("off")

    margin = 0.10 * centerline.scale + 3 * config.LANE_WIDTH_FRACTION * centerline.scale
    ax_track.set_xlim(centerline.x.min() - margin, centerline.x.max() + margin)
    ax_track.set_ylim(centerline.y.min() - margin, centerline.y.max() + margin)
    ax_track.set_aspect("equal")
    ax_track.axis("off")
    return fig, ax_info, ax_track


def _segment_slice(centerline, index):
    """Contiguous sample indices for a segment, extended to bridge to the next."""
    where = np.flatnonzero(centerline.segment_index == index)
    start, stop = where[0], where[-1]
    return slice(start, min(stop + 2, len(centerline.x)))


def _draw_track(ax, track, centerline):
    # Dark base loop first, then overlay deploy zones (straights) and braking zones.
    ax.plot(
        np.append(centerline.x, centerline.x[0]),
        np.append(centerline.y, centerline.y[0]),
        color=COLOR_BASE, linewidth=11, solid_capstyle="round", solid_joinstyle="round", zorder=1,
    )
    for index, segment_type in enumerate(track["type"]):
        if segment_type == track_module.TYPE_STRAIGHT:
            color = COLOR_DEPLOY
        elif segment_type == track_module.TYPE_BRAKE:
            color = COLOR_BRAKE
        else:
            continue
        sl = _segment_slice(centerline, index)
        ax.plot(centerline.x[sl], centerline.y[sl], color=color, linewidth=7.5,
                solid_capstyle="round", zorder=2)


def _draw_start_finish(ax, centerline):
    x0, y0 = centerline.position(0.0)
    nx, ny = centerline.normal(0.0)
    length = 0.03 * centerline.scale
    ax.plot([x0 - nx * length, x0 + nx * length], [y0 - ny * length, y0 + ny * length],
            color="white", linewidth=3, zorder=3)
    ax.annotate("S/F", (x0, y0), textcoords="offset points", xytext=(7, 7),
                fontsize=9, fontweight="bold", color="#111", zorder=6)


def _build_car_artists(ax):
    halos, markers = {}, {}
    for name in STRATEGY_ORDER:
        color = STRATEGY_COLOR[name]
        is_ghost = name == "No Hybrid"
        (halo,) = ax.plot([], [], marker="o", markersize=20, alpha=0.0,
                          markerfacecolor=COLOR_HALO_DEPLOY, markeredgecolor="none", zorder=8)
        (marker,) = ax.plot([], [], marker="o", markersize=9 if is_ghost else 11,
                            markerfacecolor=color, markeredgecolor="white",
                            markeredgewidth=1.3, alpha=0.55 if is_ghost else 1.0, zorder=9)
        halos[name] = halo
        markers[name] = marker
    return halos, markers


def _update_halo(halo, x, y, deploying, harvesting):
    if deploying:
        halo.set_data([x], [y])
        halo.set_markerfacecolor(COLOR_HALO_DEPLOY)
        halo.set_alpha(0.45)
    elif harvesting:
        halo.set_data([x], [y])
        halo.set_markerfacecolor(COLOR_HALO_HARVEST)
        halo.set_alpha(0.40)
    else:
        halo.set_alpha(0.0)


def _build_info_panel(ax_info):
    """Static labels + the per-row artists that update every frame.

    Each row is drawn as four independently-coloured columns so the strategy
    name keeps its colour while the SOC cell can turn blue (charging) or red
    (empty). Returns ``(rows, clock_text)`` where each row is a dict of the
    four column ``Text`` artists.
    """
    clock_text = ax_info.text(0.0, 0.99, "", fontsize=11, fontweight="bold", va="top", color="#222")

    header_y = 0.90
    ax_info.text(COLUMN_X["name"], header_y, "RUNNING ORDER", fontsize=9.5,
                 fontweight="bold", va="top", color="#333")
    for label, key in [("t[s]", "time"), ("SOC", "soc"), ("Leader", "leader"),
                       ("Interval", "interval")]:
        ax_info.text(COLUMN_X[key], header_y, label, fontsize=7.5, fontweight="bold",
                     va="top", color="#777", family="monospace")

    rows = []
    for row in range(len(STRATEGY_ORDER)):
        y = 0.835 - row * 0.060
        cells = {
            "name": ax_info.text(COLUMN_X["name"], y, "", fontsize=9, family="monospace", va="top"),
            "time": ax_info.text(COLUMN_X["time"], y, "", fontsize=9, family="monospace",
                                 va="top", color="#333"),
            "soc": ax_info.text(COLUMN_X["soc"], y, "", fontsize=9, family="monospace",
                                va="top", fontweight="bold"),
            "leader": ax_info.text(COLUMN_X["leader"], y, "", fontsize=9, family="monospace",
                                   va="top", color="#333"),
            "interval": ax_info.text(COLUMN_X["interval"], y, "", fontsize=9, family="monospace",
                                     va="top", color="#333"),
        }
        rows.append(cells)

    ax_info.text(0.0, 0.42, "TRACK", fontsize=9.5, fontweight="bold", va="top", color="#333")
    handles = [
        Line2D([0], [0], color=COLOR_DEPLOY, lw=7, label="Deploy zone (straight)"),
        Line2D([0], [0], color=COLOR_BRAKE, lw=7, label="Braking zone (harvest)"),
        Line2D([0], [0], color=COLOR_BASE, lw=7, label="Corner"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=COLOR_HALO_HARVEST,
               markeredgecolor=COLOR_HALO_DEPLOY, markeredgewidth=3, markersize=9,
               label="Glow: deploy / harvest"),
    ]
    ax_info.legend(handles=handles, loc="upper left", bbox_to_anchor=(-0.02, 0.37),
                   fontsize=8.5, frameon=False, handlelength=1.6, borderpad=0.2)
    return rows, clock_text


def _time_at_distance(name, distance, bounds, time_bounds):
    """Time (s) at which a car reached ``distance`` — inverts distance(time)."""
    return float(np.interp(distance, bounds[name], time_bounds[name]))


def _update_order(rows, snapshot, lap_times, now, bounds, time_bounds):
    # Rank by distance (desc), breaking ties by the faster lap so the finish
    # order settles correctly during the hold frames.
    ranking = sorted(snapshot, key=lambda item: (-item[1], lap_times[item[0]]))
    leader_name = ranking[0][0]
    for row, (name, distance, soc, harvesting) in enumerate(ranking):
        cells = rows[row]

        cells["name"].set_text(f"{row + 1}. {DISPLAY_NAME[name]}")
        cells["name"].set_color(STRATEGY_COLOR[name])
        cells["time"].set_text(f"{min(now, lap_times[name]):4.1f}")

        percent = 100.0 * soc / config.BATTERY_MAX_MJ
        cells["soc"].set_text(f"{percent:3.0f}%")
        if harvesting:
            cells["soc"].set_color(COLOR_SOC_CHARGING)
        elif soc <= config.ANIMATION_SOC_EMPTY_MJ:
            cells["soc"].set_color(COLOR_SOC_EMPTY)
        else:
            cells["soc"].set_color(COLOR_SOC_NORMAL)

        # Time gaps in seconds: how long ago the leader / car ahead passed this
        # car's current track position.
        if row == 0:
            cells["leader"].set_text("  —")
            cells["interval"].set_text("  —")
        else:
            reached = _time_at_distance(name, distance, bounds, time_bounds)
            ahead_name = ranking[row - 1][0]
            leader_gap = reached - _time_at_distance(leader_name, distance, bounds, time_bounds)
            interval = reached - _time_at_distance(ahead_name, distance, bounds, time_bounds)
            cells["leader"].set_text(f"+{max(0.0, leader_gap):.2f}")
            cells["interval"].set_text(f"+{max(0.0, interval):.2f}")
