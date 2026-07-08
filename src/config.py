"""Central configuration for the hybrid energy deployment demo.

All physical constants and tuning parameters live here so the rest of the
code contains no hidden magic numbers. The values are deliberately
conceptual: they are chosen to produce clear, comparable strategy behaviour,
not to reproduce a real Formula 1 power unit.
"""

import os

# --------------------------------------------------------------------------
# Paths (resolved relative to the project root, independent of the CWD)
# --------------------------------------------------------------------------
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DATA_PATH = os.path.join(PROJECT_ROOT, "data", "track_segments.csv")
README_PATH = os.path.join(PROJECT_ROOT, "README.md")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")
ANIMATION_PATH = os.path.join(RESULTS_DIR, "strategy_race.gif")

# --------------------------------------------------------------------------
# Battery / state of charge (SOC), all energies in mega-joule (MJ)
# --------------------------------------------------------------------------
BATTERY_MAX_MJ = 4.0        # maximum usable battery energy
START_SOC_MJ = 4.0          # battery starts a lap fully charged

# --------------------------------------------------------------------------
# Power limits (kW)
# --------------------------------------------------------------------------
MAX_DEPLOY_POWER_KW = 120.0     # electrical power the MGU can deploy
MAX_HARVEST_POWER_KW = 80.0     # electrical power the MGU can recover

# --------------------------------------------------------------------------
# Conversion efficiencies (fraction, 0..1)
# --------------------------------------------------------------------------
DEPLOY_EFFICIENCY = 0.92        # battery energy -> useful propulsion energy
HARVEST_EFFICIENCY = 0.70       # braking energy -> stored battery energy

# --------------------------------------------------------------------------
# Conceptual speed / lap-time model
#
# Time saved on a straight is modelled as a concave (diminishing-returns)
# function of the useful deployed energy, scaled by two geometric factors:
#
#   length_factor = length / REFERENCE_STRAIGHT_LENGTH_M
#   exit_factor   = (ENTRY_SPEED_REFERENCE_KMH / entry_speed) ** EXIT_SPEED_SENSITIVITY
#   time_saved    = TIME_GAIN_COEFFICIENT_S * length_factor * exit_factor
#                   * (1 - exp(-useful_energy / ENERGY_CHARACTERISTIC_MJ))
#
# This keeps three intuitive properties:
#   * longer straights benefit more from a given amount of energy
#   * straights exiting a slower section benefit more (more time is spent at
#     low speed, where extra power converts into more lap time)
#   * each additional MJ on the same straight helps less than the previous one
# --------------------------------------------------------------------------
REFERENCE_STRAIGHT_LENGTH_M = 1000.0    # normalising length for the gain term
ENTRY_SPEED_REFERENCE_KMH = 150.0       # normalising speed for the exit term
EXIT_SPEED_SENSITIVITY = 1.20           # how strongly a slow exit is rewarded
TIME_GAIN_COEFFICIENT_S = 0.60          # overall strength of the time gain
ENERGY_CHARACTERISTIC_MJ = 2.50         # diminishing-returns scale
MAX_TIME_SAVING_FRACTION = 0.20         # cap on time saved per segment

# --------------------------------------------------------------------------
# Simple greedy optimiser
# --------------------------------------------------------------------------
OPTIMIZER_ENERGY_STEP_MJ = 0.05         # energy granularity of the greedy fill

# --------------------------------------------------------------------------
# Deployment-intensity buckets, as a fraction of MAX_DEPLOY_POWER_KW.
# Used only for the qualitative deployment matrix in the README.
# --------------------------------------------------------------------------
INTENSITY_LOW_THRESHOLD = 0.01          # above this counts as "Low"
INTENSITY_MEDIUM_THRESHOLD = 0.34       # above this counts as "Medium"
INTENSITY_HIGH_THRESHOLD = 0.67         # above this counts as "High"

# --------------------------------------------------------------------------
# Numerical tolerance for SOC / energy safety assertions
# --------------------------------------------------------------------------
SOC_TOLERANCE_MJ = 1e-6

# --------------------------------------------------------------------------
# README auto-update markers. The dynamic results section is written between
# these two lines; everything else in the README is hand-written and static.
# --------------------------------------------------------------------------
REPORT_START_MARKER = "<!-- SIMULATION_REPORT_START -->"
REPORT_END_MARKER = "<!-- SIMULATION_REPORT_END -->"

# --------------------------------------------------------------------------
# Race animation (GIF). Each run redraws the strategies as points lapping a
# 2-D schematic of the track. These control size and playback only; they do
# not affect the physics.
# --------------------------------------------------------------------------
ANIMATION_TARGET_FRAMES = 170       # approximate number of frames in the GIF
ANIMATION_FPS = 24                  # playback frames per second
ANIMATION_FIGSIZE = (9.2, 5.0)      # inches
ANIMATION_DPI = 92                  # keeps the GIF a sensible size
CENTERLINE_STEP_M = 6.0             # resolution when tracing the 2-D track
LANE_WIDTH_FRACTION = 0.018         # lane spacing as a fraction of track size
ANIMATION_SOC_EMPTY_MJ = 0.05       # SOC below this reads as "empty" in the panel

# Default heading change (degrees) applied when a track has no ``turn_deg``
# column, so any track still produces a closed 2-D shape.
DEFAULT_TURN_DEG = {"straight": 0.0, "corner": 60.0, "brake": 30.0}
