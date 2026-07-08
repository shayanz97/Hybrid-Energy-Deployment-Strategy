import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

BATTERY_MAX_MJ = 4.0
DEPLOY_POWER_KW = 120
HARVEST_POWER_KW = 80
DEPLOY_EFFICIENCY = 0.92
HARVEST_EFFICIENCY = 0.70

track = pd.DataFrame({
    "segment": [
        "Start-Finish Straight", "Turn 1 Braking", "Slow Corner 1",
        "Short Straight", "Medium Corner", "Back Straight",
        "Heavy Braking", "Technical Section", "Final Straight"
    ],
    "length_m": [850, 120, 180, 420, 260, 1100, 140, 500, 700],
    "type": [
        "straight", "brake", "corner",
        "straight", "corner", "straight",
        "brake", "corner", "straight"
    ],
    "base_speed_kmh": [255, 120, 95, 210, 145, 275, 110, 130, 245],
    "deploy_priority": [1.0, 0.0, 0.0, 0.6, 0.0, 1.0, 0.0, 0.0, 0.8]
})

def simulate(strategy="smart"):
    battery_mj = BATTERY_MAX_MJ
    distance = []
    speed = []
    hybrid_power = []
    soc = []
    lap_time = 0.0
    current_distance = 0.0

    for _, row in track.iterrows():
        length = row["length_m"]
        base_speed = row["base_speed_kmh"] / 3.6
        segment_type = row["type"]
        priority = row["deploy_priority"]

        if segment_type == "brake":
            power_kw = -HARVEST_POWER_KW
        elif segment_type == "straight":
            if strategy == "smart":
                power_kw = DEPLOY_POWER_KW * priority
            elif strategy == "simple":
                power_kw = DEPLOY_POWER_KW * 0.6
            else:
                power_kw = 0
        else:
            power_kw = 0

        segment_time = length / base_speed

        if power_kw > 0:
            energy_needed_mj = power_kw * segment_time / 1000 / DEPLOY_EFFICIENCY
            energy_used_mj = min(energy_needed_mj, battery_mj)
            battery_mj -= energy_used_mj
            deploy_factor = energy_used_mj / max(energy_needed_mj, 1e-6)
            effective_speed = base_speed * (1 + 0.04 * priority * deploy_factor)
        elif power_kw < 0:
            energy_recovered_mj = abs(power_kw) * segment_time / 1000 * HARVEST_EFFICIENCY
            battery_mj = min(BATTERY_MAX_MJ, battery_mj + energy_recovered_mj)
            effective_speed = base_speed
        else:
            effective_speed = base_speed

        segment_time = length / effective_speed
        lap_time += segment_time

        n_points = max(5, int(length / 20))
        d = np.linspace(current_distance, current_distance + length, n_points)

        distance.extend(d)
        speed.extend([effective_speed * 3.6] * n_points)
        hybrid_power.extend([power_kw] * n_points)
        soc.extend([battery_mj] * n_points)

        current_distance += length

    return np.array(distance), np.array(speed), np.array(hybrid_power), np.array(soc), lap_time

d0, v0, p0, s0, t0 = simulate("none")
d1, v1, p1, s1, t1 = simulate("simple")
d2, v2, p2, s2, t2 = simulate("smart")

fig = plt.figure(figsize=(12, 9))

plt.subplot(4, 1, 1)
plt.plot(d2, v2)
plt.ylabel("Speed [km/h]")
plt.title("Simplified Hybrid Energy Deployment Strategy")

plt.subplot(4, 1, 2)
plt.plot(d2, p2)
plt.axhline(0, linewidth=0.8)
plt.ylabel("Hybrid Power [kW]")

plt.subplot(4, 1, 3)
plt.plot(d2, s2)
plt.ylabel("Battery Energy [MJ]")

plt.subplot(4, 1, 4)
strategies = ["No Hybrid", "Simple Deploy", "Smart Deploy"]
times = [t0, t1, t2]
plt.bar(strategies, times)
plt.ylabel("Lap Time [s]")

plt.tight_layout()
plt.savefig("results/hybrid_strategy_dashboard.png", dpi=200)
plt.show()

print(f"No Hybrid: {t0:.2f} s")
print(f"Simple Deploy: {t1:.2f} s")
print(f"Smart Deploy: {t2:.2f} s")