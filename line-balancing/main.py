
import os
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as patches

from tasks import tasks, num_stations, current_line, station_time, check_order
from balance import balance_line, largest_candidate_rule
from simulate import simulate_line, oee

shift = 8 * 3600     # one 8-hour shift, in seconds
runs = 10            # repeat each shift with different random seeds
os.makedirs("results", exist_ok=True)


# ---------- 0. check the solver against published answers ----------

# best cycle times for buxey, from scholl (1993), table 5
published = {7: 47, 8: 41, 9: 37, 10: 34, 11: 32, 12: 28, 13: 27, 14: 25}

print("=== 0. solver check vs published optimal cycle times (buxey) ===")
matches = 0
for m, best in published.items():
    _, found = balance_line(tasks, m)
    ok = found == best
    matches += ok
    print(f"  {m:>2} stations: published {best}, ours {found}  {'match' if ok else 'DIFFERENT'}")
print(f"  matched {matches} of {len(published)}")


# ---------- 1. balance the line ----------

balanced_line, best_cycle = balance_line(tasks, num_stations)
heuristic_line, heuristic_cycle = largest_candidate_rule(tasks, num_stations)
assert check_order(current_line), "current line breaks the task order"
assert check_order(balanced_line), "balanced line breaks the task order"
assert check_order(heuristic_line), "heuristic line breaks the task order"

total_work = sum(t["time"] for t in tasks.values())


def summarize_balance(name, line):
    loads = [station_time(s) for s in line]
    cycle = max(loads)
    idle = num_stations * cycle - total_work
    efficiency = total_work / (num_stations * cycle)
    print(f"\n{name}")
    for s, station_tasks in enumerate(line):
        print(f"  station {s + 1}: tasks {station_tasks}, {loads[s]} s")
    print(f"  cycle time: {cycle} s  |  idle time per unit: {idle} s  |  balance efficiency: {efficiency:.1%}")
    return loads, cycle, idle, efficiency


print("\n=== 1. line balancing ===")
print(f"total work content: {total_work} s per unit, {num_stations} stations")
print(f"best possible cycle time (if perfectly even): {total_work / num_stations:.1f} s")
before_loads, before_cycle, before_idle, before_eff = summarize_balance("current line (first draft: same number of tasks per station)", current_line)
summarize_balance("largest candidate rule (by-hand heuristic)", heuristic_line)
after_loads, after_cycle, after_idle, after_eff = summarize_balance("balanced line (integer program)", balanced_line)


# ---------- 2. simulate a shift, before and after ----------

def run_many(line):
    totals = None
    good = []
    for seed in range(runs):
        stats, good_parts, base_time = simulate_line(line, tasks, shift_seconds=shift, seed=seed)
        good.append(good_parts)
        if totals is None:
            totals = [{k: 0 for k in st} for st in stats]
        for s, st in enumerate(stats):
            for k in st:
                totals[s][k] += st[k] / runs

    rows = []
    for s, st in enumerate(totals):
        a, p, q, o = oee(st, base_time[s], shift)
        rows.append({
            "station": s + 1,
            "load_s": base_time[s],
            "working_%": 100 * st["working"] / shift,
            "starved_%": 100 * st["starved"] / shift,
            "blocked_%": 100 * st["blocked"] / shift,
            "down_%": 100 * st["down"] / shift,
            "availability": a,
            "performance": p,
            "quality": q,
            "oee": o,
        })
    return pd.DataFrame(rows), sum(good) / runs


print("\n=== 2. simulation: one 8-hour shift, average of", runs, "runs ===")
before_df, before_good = run_many(current_line)
after_df, after_good = run_many(balanced_line)

before_rate = before_good / 8
after_rate = after_good / 8
throughput_gain = (after_good - before_good) / before_good

before_idle_pct = (before_df["starved_%"] + before_df["blocked_%"]).mean()
after_idle_pct = (after_df["starved_%"] + after_df["blocked_%"]).mean()
idle_cut = (before_idle_pct - after_idle_pct) / before_idle_pct

bottleneck = int(before_df.loc[before_df["load_s"].idxmax(), "station"])

pd.set_option("display.float_format", lambda v: f"{v:.2f}")
print("\ncurrent line, per station:")
print(before_df.to_string(index=False))
print("\nbalanced line, per station:")
print(after_df.to_string(index=False))

print("\n=== 3. results ===")
print(f"bottleneck in current line: station {bottleneck} ({before_cycle} s)")
print(f"cycle time: {before_cycle} s -> {after_cycle} s")
print(f"balance efficiency: {before_eff:.1%} -> {after_eff:.1%}")
print(f"good units per shift: {before_good:.0f} -> {after_good:.0f} ({throughput_gain:+.1%})")
print(f"good units per hour: {before_rate:.1f} -> {after_rate:.1f}")
print(f"average station idle time (starved + blocked): {before_idle_pct:.1f}% -> {after_idle_pct:.1f}% ({-idle_cut:+.1%})")
print(f"average station oee: {before_df['oee'].mean():.1%} -> {after_df['oee'].mean():.1%}")

before_df.to_csv("results/current_line_stations.csv", index=False)
after_df.to_csv("results/balanced_line_stations.csv", index=False)
pd.DataFrame([{
    "metric": "cycle time (s)", "current": before_cycle, "balanced": after_cycle}, {
    "metric": "balance efficiency", "current": before_eff, "balanced": after_eff}, {
    "metric": "good units per shift", "current": before_good, "balanced": after_good}, {
    "metric": "good units per hour", "current": before_rate, "balanced": after_rate}, {
    "metric": "avg station idle %", "current": before_idle_pct, "balanced": after_idle_pct}, {
    "metric": "avg station oee", "current": before_df["oee"].mean(), "balanced": after_df["oee"].mean()},
]).to_csv("results/summary.csv", index=False)


# ---------- 3. charts ----------

blue = "#2f5d7c"
orange = "#c8642a"
grey = "#b9b4ad"
dark = "#2a1f1a"

# chart 1: yamazumi (stacked task times per station) before vs after
fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
for ax, line, cycle, title in [(axes[0], current_line, before_cycle, "current line"),
                               (axes[1], balanced_line, after_cycle, "balanced line")]:
    for s, station_tasks in enumerate(line):
        bottom = 0
        for t in station_tasks:
            h = tasks[t]["time"]
            color = orange if station_time(station_tasks) == cycle else blue
            ax.bar(s + 1, h, bottom=bottom, color=color, edgecolor="white", width=0.7)
            ax.text(s + 1, bottom + h / 2, str(t), ha="center", va="center", color="white", fontsize=9)
            bottom += h
    ax.axhline(cycle, color=dark, linestyle="--", linewidth=1)
    ax.text(num_stations + 0.45, cycle + 1, f"cycle time {cycle:.0f} s", ha="right", fontsize=9)
    ax.axhline(total_work / num_stations, color=grey, linestyle=":", linewidth=1)
    ax.set_title(title)
    ax.set_xlabel("station")
    ax.set_xticks(range(1, num_stations + 1))
axes[0].set_ylabel("seconds per unit (numbers = task ids)")
fig.suptitle("station loads (yamazumi chart): orange = at the cycle time (bottleneck), dotted = perfect balance")
fig.tight_layout()
fig.savefig("results/yamazumi.png", dpi=150)
plt.close(fig)

# chart 2: how each station spends the shift
fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
for ax, df, title in [(axes[0], before_df, "current line"), (axes[1], after_df, "balanced line")]:
    bottom = [0] * len(df)
    for col, color, label in [("working_%", blue, "working"), ("starved_%", grey, "starved"),
                              ("blocked_%", orange, "blocked"), ("down_%", dark, "down")]:
        ax.bar(df["station"], df[col], bottom=bottom, color=color, label=label, width=0.7)
        bottom = [b + v for b, v in zip(bottom, df[col])]
    ax.set_title(title)
    ax.set_xlabel("station")
    ax.set_xticks(df["station"])
axes[0].set_ylabel("% of shift")
axes[1].legend(loc="upper left", bbox_to_anchor=(1.01, 1))
fig.suptitle("how each station spends an 8-hour shift")
fig.tight_layout()
fig.savefig("results/station_time.png", dpi=150)
plt.close(fig)

# chart 3: simple top-down layout, a reference to redraw in autocad
fig, axes = plt.subplots(2, 1, figsize=(13, 5))
for ax, line, cycle, title in [(axes[0], current_line, before_cycle, "current layout"),
                               (axes[1], balanced_line, after_cycle, "balanced layout")]:
    for s, station_tasks in enumerate(line):
        x = s * 1.5
        load = station_time(station_tasks)
        color = orange if load == cycle else blue
        ax.add_patch(patches.Rectangle((x, 0), 1.1, 1, facecolor=color, edgecolor=dark))
        ax.text(x + 0.55, 0.68, f"S{s + 1}", ha="center", color="white", fontsize=11, weight="bold")
        ax.text(x + 0.55, 0.42, ",".join(str(t) for t in station_tasks), ha="center", color="white", fontsize=8)
        ax.text(x + 0.55, 0.15, f"{load} s", ha="center", color="white", fontsize=9)
        if s < len(line) - 1:
            ax.annotate("", xy=(x + 1.45, 0.5), xytext=(x + 1.15, 0.5),
                        arrowprops=dict(arrowstyle="->", color=dark))
    ax.set_xlim(-0.2, len(line) * 1.5)
    ax.set_ylim(-0.1, 1.1)
    ax.axis("off")
    ax.set_title(f"{title} (cycle time {cycle:.0f} s)")
fig.tight_layout()
fig.savefig("results/layout_reference.png", dpi=150)
plt.close(fig)

print("\nsaved results/ (3 charts + 3 csv files)")
