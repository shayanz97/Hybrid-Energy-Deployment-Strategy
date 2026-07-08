"""Render the dynamic results section of the README.

Everything in this module produces plain GitHub-flavoured Markdown: tables,
fenced ``text`` blocks with Unicode bar charts, and no images, JavaScript or
external files. :func:`update_readme` then splices the generated block between
the two markers defined in :mod:`config`.
"""

import pandas as pd

import config
import track as track_module

# Characters used for the Unicode bar charts.
BAR_FILLED = "█"   # full block
BAR_EMPTY = "░"    # light shade
BAR_WIDTH = 20

# Column width for the strategy labels in the fenced bar charts.
LABEL_WIDTH = 18

# Strategies shown in the deployment / energy views (the baseline is excluded).
BASELINE_NAME = "No Hybrid"


def unicode_bar(fraction: float, width: int = BAR_WIDTH) -> str:
    """Return a ``width``-character bar for ``fraction`` in ``[0, 1]``."""
    fraction = max(0.0, min(1.0, fraction))
    filled = int(round(fraction * width))
    return BAR_FILLED * filled + BAR_EMPTY * (width - filled)


def _deploy_strategy_results(results: list) -> list:
    """Results excluding the No Hybrid baseline, preserving order."""
    return [result for result in results if result["metrics"]["strategy"] != BASELINE_NAME]


def _results_table(results: list) -> str:
    """Section D: the headline results summary table (all strategies)."""
    header = (
        "| Strategy | Lap Time [s] | Delta vs No Hybrid [s] | Delta [%] "
        "| Energy Deployed [MJ] | Energy Recovered [MJ] | Final SOC [MJ] |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |\n"
    )
    lines = []
    for result in results:
        metric = result["metrics"]
        is_baseline = metric["strategy"] == BASELINE_NAME
        delta = "0.00" if is_baseline else f"{metric['delta_vs_no_hybrid_s']:+.2f}"
        delta_pct = "0.00" if is_baseline else f"{metric['delta_vs_no_hybrid_percent']:+.2f}"
        lines.append(
            f"| {metric['strategy']} "
            f"| {metric['lap_time_s']:.2f} "
            f"| {delta} "
            f"| {delta_pct} "
            f"| {metric['energy_deployed_mj']:.2f} "
            f"| {metric['energy_recovered_mj']:.2f} "
            f"| {metric['final_soc_mj']:.2f} |"
        )
    return header + "\n".join(lines)


def _lap_time_chart(results: list) -> str:
    """Section E: Unicode bar chart of lap-time improvement vs No Hybrid."""
    deploy_results = _deploy_strategy_results(results)
    improvements = [abs(r["metrics"]["delta_vs_no_hybrid_s"]) for r in deploy_results]
    best = max(improvements) if improvements else 0.0

    lines = ["Lap Time Improvement vs No Hybrid", ""]
    for result, improvement in zip(deploy_results, improvements):
        fraction = improvement / best if best > 0 else 0.0
        label = result["metrics"]["strategy"].ljust(LABEL_WIDTH)
        delta = result["metrics"]["delta_vs_no_hybrid_s"]
        lines.append(f"{label}{unicode_bar(fraction)}  {delta:+.2f} s")
    return "```text\n" + "\n".join(lines) + "\n```"


def _energy_chart(results: list) -> str:
    """Section F: Unicode bar chart of energy deployed per strategy."""
    deploy_results = _deploy_strategy_results(results)
    energies = [r["metrics"]["energy_deployed_mj"] for r in deploy_results]
    best = max(energies) if energies else 0.0

    lines = ["Energy Deployed", ""]
    for result, energy in zip(deploy_results, energies):
        fraction = energy / best if best > 0 else 0.0
        label = result["metrics"]["strategy"].ljust(LABEL_WIDTH)
        lines.append(f"{label}{unicode_bar(fraction)}  {energy:.2f} MJ")
    return "```text\n" + "\n".join(lines) + "\n```"


def _intensity_label(segment_type: str, deploy_power_kw: float) -> str:
    """Map a segment's deployment power to a qualitative intensity label."""
    if segment_type == track_module.TYPE_BRAKE:
        return "Harvest"
    if segment_type != track_module.TYPE_STRAIGHT:
        return "Off"

    fraction = deploy_power_kw / config.MAX_DEPLOY_POWER_KW
    if fraction <= config.INTENSITY_LOW_THRESHOLD:
        return "Off"
    if fraction <= config.INTENSITY_MEDIUM_THRESHOLD:
        return "Low"
    if fraction <= config.INTENSITY_HIGH_THRESHOLD:
        return "Medium"
    return "High"


def _deployment_matrix(track: pd.DataFrame, results: list) -> str:
    """Section G: qualitative deployment intensity per segment and strategy."""
    deploy_results = _deploy_strategy_results(results)
    names = [r["metrics"]["strategy"] for r in deploy_results]

    header = "| Segment | Type | " + " | ".join(names) + " |\n"
    header += "| --- | --- | " + " | ".join([":---:"] * len(names)) + " |\n"

    # Fast lookup of deploy power by (strategy, segment).
    power_lookup = {}
    for result in deploy_results:
        name = result["metrics"]["strategy"]
        for _, row in result["segments"].iterrows():
            power_lookup[(name, row["segment"])] = row["deploy_power_kw"]

    lines = []
    for _, segment in track.iterrows():
        cells = [segment["segment"], segment["type"].capitalize()]
        for name in names:
            power = power_lookup.get((name, segment["segment"]), 0.0)
            cells.append(_intensity_label(segment["type"], power))
        lines.append("| " + " | ".join(str(cell) for cell in cells) + " |")
    return header + "\n".join(lines)


def _soc_table(results: list) -> str:
    """Section H: compact battery SOC summary (all strategies)."""
    header = (
        "| Strategy | Start SOC [MJ] | Min SOC [MJ] | Final SOC [MJ] | SOC Used [MJ] |\n"
        "| --- | ---: | ---: | ---: | ---: |\n"
    )
    lines = []
    for result in results:
        metric = result["metrics"]
        start = config.START_SOC_MJ
        used = start - metric["final_soc_mj"]
        lines.append(
            f"| {metric['strategy']} "
            f"| {start:.2f} "
            f"| {metric['min_soc_mj']:.2f} "
            f"| {metric['final_soc_mj']:.2f} "
            f"| {used:.2f} |"
        )
    return header + "\n".join(lines)


def build_report(track: pd.DataFrame, results: list) -> str:
    """Assemble the full dynamic Markdown block (sections D-H)."""
    parts = [
        "> Auto-generated by `python src/main.py`. Do not edit by hand.",
        "",
        "### Results Summary",
        "",
        _results_table(results),
        "",
        "### Lap-Time Improvement",
        "",
        _lap_time_chart(results),
        "",
        "### Energy Deployed",
        "",
        _energy_chart(results),
        "",
        "### Deployment Matrix by Segment",
        "",
        _deployment_matrix(track, results),
        "",
        "### Battery State of Charge",
        "",
        _soc_table(results),
    ]
    return "\n".join(parts)


def update_readme(report: str, readme_path: str = config.README_PATH) -> None:
    """Write ``report`` between the report markers in the README.

    If the markers are missing they are appended to the end of the file first,
    so the update always has a place to write to.
    """
    with open(readme_path, "r", encoding="utf-8") as handle:
        content = handle.read()

    start = config.REPORT_START_MARKER
    end = config.REPORT_END_MARKER

    if start not in content or end not in content:
        content = content.rstrip() + f"\n\n{start}\n{end}\n"

    before = content.split(start)[0]
    after = content.split(end)[1]
    new_content = f"{before}{start}\n{report}\n{end}{after}"

    with open(readme_path, "w", encoding="utf-8") as handle:
        handle.write(new_content)
