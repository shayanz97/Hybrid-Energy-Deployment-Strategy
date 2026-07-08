"""Entry point for the hybrid energy deployment demo.

Run one lap for every strategy, compute the comparison metrics, refresh the
results section of the README and print a clean summary table:

    python src/main.py

No images, dashboards or extra output files are produced: the README is the
single presentation surface for this version.
"""

import os

import config
import metrics as metrics_module
import readme_report
import simulation
import strategies as strategies_module
import track as track_module


def run_all_strategies(track) -> list:
    """Simulate every strategy and compute its metrics.

    The No Hybrid baseline is simulated first so its lap time can anchor the
    deltas of the remaining strategies.

    Returns
    -------
    list of dict
        Each entry: ``{"segments": DataFrame, "metrics": dict}``.
    """
    strategy_list = strategies_module.build_strategies()

    # Baseline first, to anchor every delta.
    baseline_strategy = strategy_list[0]
    baseline_segments = simulation.run_strategy(track, baseline_strategy)
    baseline_metrics = metrics_module.compute_metrics(baseline_segments)
    baseline_lap_time = baseline_metrics["lap_time_s"]

    results = [{"segments": baseline_segments, "metrics": baseline_metrics}]

    for strategy in strategy_list[1:]:
        segments = simulation.run_strategy(track, strategy)
        summary = metrics_module.compute_metrics(segments, baseline_lap_time)
        results.append({"segments": segments, "metrics": summary})

    return results


def validate_results(results: list) -> None:
    """Basic safeguards on the collected results."""
    assert results, "No strategy results were produced."

    names = [result["metrics"]["strategy"] for result in results]
    expected = [
        "No Hybrid",
        "Equal Deploy",
        "Slow Corner Exit",
        "Longest Straight",
        "Simple Optimizer",
    ]
    assert names == expected, f"Unexpected strategy set: {names}"

    for result in results:
        assert result["metrics"]["lap_time_s"] > 0.0, "Lap time must be positive."


def print_summary(results: list) -> None:
    """Print a compact comparison table to the terminal."""
    header = f"{'Strategy':<18}{'Lap [s]':>10}{'Delta [s]':>12}{'Deployed [MJ]':>16}"
    print(header)
    print("-" * len(header))
    for result in results:
        metric = result["metrics"]
        print(
            f"{metric['strategy']:<18}"
            f"{metric['lap_time_s']:>10.2f}"
            f"{metric['delta_vs_no_hybrid_s']:>12.2f}"
            f"{metric['energy_deployed_mj']:>16.2f}"
        )


def render_race_animation(track, results) -> None:
    """Render the strategy race GIF, skipping gracefully if matplotlib is absent."""
    try:
        import animation  # imported lazily so the core has no matplotlib dependency
    except ImportError:
        print("matplotlib not installed; skipped the race animation.")
        return

    path = animation.render_animation(track, results)
    print(f"Race animation written to {os.path.relpath(path, config.PROJECT_ROOT)}")


def main() -> None:
    """Load the track, run the demo and refresh the README and animation."""
    track = track_module.load_track()
    results = run_all_strategies(track)
    validate_results(results)

    report = readme_report.build_report(track, results)
    readme_report.update_readme(report)

    print_summary(results)
    print("\nREADME results section updated.")

    render_race_animation(track, results)


if __name__ == "__main__":
    main()
