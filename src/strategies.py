"""Hybrid deployment strategies.

Every strategy shares one small interface: given the track it returns a
:class:`DeploymentPlan`, i.e. how much battery energy to *request* on each
segment. The simulation then enforces the physical limits (SOC, power,
capacity), so the strategies stay simple and easy to inspect.

Four of the strategies express a *preference* as a per-straight weight and hand
the actual budget split to a shared, capped proportional allocator
(:func:`allocate_by_weights`). The Simple Optimizer instead fills the budget
greedily by estimated lap-time gain per MJ. A No Hybrid baseline is included
for comparison.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

import config
import simulation
import track as track_module


@dataclass
class DeploymentPlan:
    """A strategy's planned energy request for one lap.

    Attributes
    ----------
    strategy_name:
        Human-readable strategy name.
    energy_per_segment_mj:
        Array aligned with the track rows; the requested battery energy (MJ)
        for each segment. Non-straight segments are always ``0``.
    harvest_enabled:
        Whether braking zones recover energy. Only the No Hybrid baseline
        disables it.
    """

    strategy_name: str
    energy_per_segment_mj: np.ndarray
    harvest_enabled: bool = True


def allocate_by_weights(weights: np.ndarray, caps: np.ndarray, budget: float) -> np.ndarray:
    """Split ``budget`` across segments in proportion to ``weights``.

    Respects a per-segment cap (the most energy a straight can use at full
    deployment power). Any energy that would overflow a capped segment is
    redistributed to the remaining segments, so the whole affordable budget is
    used without ever exceeding a cap.
    """
    allocation = np.zeros_like(weights, dtype=float)
    active = weights > 0.0
    remaining_budget = min(budget, caps[active].sum()) if active.any() else 0.0

    # At most one pass per segment is needed: each pass caps at least one
    # segment or places all remaining energy.
    for _ in range(len(weights) + 1):
        active_weight = np.where(active, weights, 0.0)
        total_weight = active_weight.sum()
        if remaining_budget <= config.SOC_TOLERANCE_MJ or total_weight <= 0.0:
            break

        proposed = remaining_budget * active_weight / total_weight
        room = caps - allocation
        overflow = active & (proposed > room + config.SOC_TOLERANCE_MJ)

        if not overflow.any():
            allocation += proposed
            remaining_budget = 0.0
            break

        # Fill the overflowing segments to their cap and retry with the rest.
        remaining_budget -= room[overflow].sum()
        allocation[overflow] = caps[overflow]
        active[overflow] = False

    return allocation


def _straight_caps(track: pd.DataFrame) -> np.ndarray:
    """Per-segment maximum deployable energy (0 for non-straights)."""
    caps = np.zeros(len(track), dtype=float)
    for index, segment in track.iterrows():
        if segment["type"] == track_module.TYPE_STRAIGHT:
            base_time = simulation.segment_base_time_s(
                segment["length_m"], segment["base_speed_ms"]
            )
            caps[index] = simulation.max_deploy_energy_mj(base_time)
    return caps


class Strategy:
    """Common base class. Subclasses implement :meth:`plan`."""

    name = "Strategy"
    description = ""

    def plan(self, track: pd.DataFrame) -> DeploymentPlan:  # pragma: no cover - interface
        raise NotImplementedError


class WeightedStrategy(Strategy):
    """Base for strategies that express a per-straight preference weight."""

    def straight_weights(self, track: pd.DataFrame) -> np.ndarray:
        """Return a non-negative weight per segment (0 for non-straights)."""
        raise NotImplementedError

    def plan(self, track: pd.DataFrame) -> DeploymentPlan:
        weights = self.straight_weights(track)
        caps = _straight_caps(track)
        budget = simulation.planning_budget_mj(track)
        energy = allocate_by_weights(weights, caps, budget)
        return DeploymentPlan(self.name, energy)


class NoHybrid(Strategy):
    """Baseline: the hybrid system is switched off entirely.

    No energy is deployed and no energy is recovered, so every segment runs at
    its base speed. This is the reference all deltas are measured against.
    """

    name = "No Hybrid"
    description = "Hybrid system off; pure baseline lap."

    def plan(self, track: pd.DataFrame) -> DeploymentPlan:
        energy = np.zeros(len(track), dtype=float)
        return DeploymentPlan(self.name, energy, harvest_enabled=False)


class EqualDeploy(WeightedStrategy):
    """Deploy energy evenly across every straight.

    Each straight receives an equal share of the energy budget (subject to the
    power cap). Simple and predictable, but it ignores how much each straight
    actually benefits from the energy.
    """

    name = "Equal Deploy"
    description = "Split the energy budget equally across all straights."

    def straight_weights(self, track: pd.DataFrame) -> np.ndarray:
        return track_module.is_straight(track).to_numpy(dtype=float)


class SlowCornerExit(WeightedStrategy):
    """Prioritise straights that follow slow corners or braking zones.

    The slower the *preceding* segment, the higher the deployment priority,
    mimicking the idea of using electrical power to accelerate hard out of slow
    sections. Preference is proportional to ``1 / preceding_base_speed``.
    """

    name = "Slow Corner Exit"
    description = "Favour straights exiting the slowest preceding sections."

    def straight_weights(self, track: pd.DataFrame) -> np.ndarray:
        weights = np.zeros(len(track), dtype=float)
        for index, segment in track.iterrows():
            if segment["type"] == track_module.TYPE_STRAIGHT:
                # Slower preceding section -> higher priority.
                weights[index] = 1.0 / segment["entry_speed_kmh"]
        return weights


class LongestStraight(WeightedStrategy):
    """Prioritise the longest straights.

    Deployment preference is proportional to straight length, so the longest
    straights receive the most energy. This matches the intuition that a long
    straight offers the most room to convert energy into time.
    """

    name = "Longest Straight"
    description = "Allocate more energy to longer straights."

    def straight_weights(self, track: pd.DataFrame) -> np.ndarray:
        weights = np.zeros(len(track), dtype=float)
        for index, segment in track.iterrows():
            if segment["type"] == track_module.TYPE_STRAIGHT:
                weights[index] = segment["length_m"]
        return weights


class SimpleOptimizer(Strategy):
    """Greedy optimiser over estimated lap-time gain per MJ.

    The budget is poured out in small energy steps. At each step the step is
    added to the straight whose *next* increment saves the most lap time,
    until the budget runs out or every straight is at its power cap. This is a
    transparent greedy heuristic, not a numerical optimiser.
    """

    name = "Simple Optimizer"
    description = "Greedily fund the segments with the best time gain per MJ."

    def plan(self, track: pd.DataFrame) -> DeploymentPlan:
        caps = _straight_caps(track)
        straight_indices = [i for i in range(len(track)) if caps[i] > 0.0]
        lengths = track["length_m"].to_numpy(dtype=float)
        entry_speeds = track["entry_speed_kmh"].to_numpy(dtype=float)

        energy = np.zeros(len(track), dtype=float)
        budget = simulation.planning_budget_mj(track)
        step = config.OPTIMIZER_ENERGY_STEP_MJ

        remaining = budget
        while remaining > config.SOC_TOLERANCE_MJ:
            best_index = -1
            best_gain = 0.0
            for index in straight_indices:
                room = caps[index] - energy[index]
                if room <= config.SOC_TOLERANCE_MJ:
                    continue
                increment = min(step, room, remaining)
                gain = self._marginal_time_gain(
                    lengths[index], entry_speeds[index], energy[index], increment
                )
                if gain > best_gain:
                    best_gain = gain
                    best_index = index

            if best_index < 0:
                break  # nothing left worth funding

            room = caps[best_index] - energy[best_index]
            increment = min(step, room, remaining)
            energy[best_index] += increment
            remaining -= increment

        return DeploymentPlan(self.name, energy)

    @staticmethod
    def _marginal_time_gain(
        length_m: float, entry_speed_kmh: float, current_energy_mj: float, increment_mj: float
    ) -> float:
        """Extra lap time saved by adding ``increment_mj`` to a straight."""
        useful_before = current_energy_mj * config.DEPLOY_EFFICIENCY
        useful_after = (current_energy_mj + increment_mj) * config.DEPLOY_EFFICIENCY
        return simulation.time_saved_s(
            length_m, entry_speed_kmh, useful_after
        ) - simulation.time_saved_s(length_m, entry_speed_kmh, useful_before)


# Order matters: the No Hybrid baseline is first, followed by the four
# requested strategies. The README and metrics rely on this order.
def build_strategies() -> list:
    """Return the ordered list of strategy instances used by the demo."""
    return [
        NoHybrid(),
        EqualDeploy(),
        SlowCornerExit(),
        LongestStraight(),
        SimpleOptimizer(),
    ]
