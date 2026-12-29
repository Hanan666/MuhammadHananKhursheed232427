"""Analyze PerfBench output and create fixed and scaled performance charts."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt


def read_results(path: Path) -> dict[int, dict[str, float]]:
    rows: dict[int, dict[str, float]] = {}
    current: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("p,"):
            continue
        if line.startswith("workers,"):
            continue
        if "=" in line:
            current.update(dict(item.split("=", 1) for item in line.split() if "=" in item))
            if "correct" in current:
                p = int(current["workers"])
                if current["correct"] != "YES":
                    raise ValueError(f"Incorrect result reported in {path} for p={p}")
                rows[p] = {k: float(current[k]) for k in ("total_ms", "serial_ms", "parallel_ms")}
                current = {}
        else:
            parsed = next(csv.reader([line]))
            if len(parsed) >= 4 and parsed[0].isdigit():
                p = int(parsed[0])
                rows[p] = {"total_ms": float(parsed[1]), "serial_ms": float(parsed[2]), "parallel_ms": float(parsed[3])}
    if not rows:
        raise ValueError(f"No benchmark rows found in {path}")
    return dict(sorted(rows.items()))


def calc_fixed(rows: dict[int, dict[str, float]]) -> list[dict[str, float]]:
    base = rows[min(rows)]["total_ms"]
    result = []
    for p, values in rows.items():
        speedup = base / values["total_ms"]
        efficiency = speedup / p
        karp_flatt = (1 / speedup - 1 / p) / (1 - 1 / p) if p > 1 else 0.0
        result.append({"p": p, "time": values["total_ms"], "speedup": speedup,
                       "efficiency": efficiency, "karp_flatt": karp_flatt})
    return result


def phase_serial_fraction(row: dict[str, float]) -> float:
    return row["serial_ms"] / (row["serial_ms"] + row["parallel_ms"])


def fit_serial_fraction(points: list[dict[str, float]]) -> float:
    # Least-squares fit to 1/S = f + (1-f)/p.
    xs = [1 / pt["p"] for pt in points]
    ys = [1 / pt["speedup"] for pt in points]
    xbar, ybar = sum(xs) / len(xs), sum(ys) / len(ys)
    denom = sum((x - xbar) ** 2 for x in xs)
    slope = sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys)) / denom if denom else 0
    return max(0.0, min(1.0, ybar - slope * xbar))


def amdahl(p: int, f: float) -> float:
    return 1 / (f + (1 - f) / p)


def write_csv(path: Path, points: list[dict[str, float]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(points[0]))
        writer.writeheader()
        writer.writerows(points)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixed", type=Path, help="fixed-size benchmark output")
    parser.add_argument("scaled", nargs="?", type=Path, help="optional scaled benchmark output")
    parser.add_argument("-o", "--output", type=Path, default=Path("analysis"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    fixed_rows = read_results(args.fixed)
    fixed = calc_fixed(fixed_rows)
    f_phase = phase_serial_fraction(fixed_rows[min(fixed_rows)])
    f_fit = fit_serial_fraction(fixed)
    print("p,total_ms,speedup,efficiency,karp_flatt")
    for pt in fixed:
        print(f"{int(pt['p'])},{pt['time']:.3f},{pt['speedup']:.4f},{pt['efficiency']:.4f},{pt['karp_flatt']:.5f}")
    print(f"serial_fraction_phases={f_phase:.5f} limit={1/f_phase:.3f}")
    print(f"serial_fraction_fitted={f_fit:.5f} limit={1/f_fit if f_fit else float('inf'):.3f}")
    write_csv(args.output / "fixed_metrics.csv", fixed)

    ps = [int(pt["p"]) for pt in fixed]
    plt.figure(figsize=(9, 5))
    plt.plot(ps, [pt["speedup"] for pt in fixed], "o-", label="Measured")
    dense = list(range(1, max(ps) + 1))
    plt.plot(dense, [amdahl(p, f_phase) for p in dense], "--", label=f"Amdahl, phase f={f_phase:.3f}")
    plt.plot(dense, [amdahl(p, f_fit) for p in dense], ":", label=f"Amdahl, fitted f={f_fit:.3f}")
    plt.xlabel("Workers p")
    plt.ylabel("Speedup")
    plt.title("Fixed-size speedup and Amdahl predictions")
    plt.grid(True, alpha=.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(args.output / "analysis_strong.png", dpi=180)
    plt.close()

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    axes[0].plot(ps, [pt["speedup"] for pt in fixed], "o-")
    axes[0].set(title="Fixed-size speedup", xlabel="Workers p", ylabel="Speedup")
    axes[1].plot(ps, [pt["efficiency"] for pt in fixed], "o-", color="darkorange")
    axes[1].axhline(.7, color="gray", linestyle="--", linewidth=1)
    axes[1].set(title="Fixed-size efficiency", xlabel="Workers p", ylabel="Efficiency")
    for ax in axes:
        ax.grid(True, alpha=.3)
    fig.tight_layout()
    fig.savefig(args.output / "analysis_efficiency.png", dpi=180)
    plt.close(fig)

    if args.scaled:
        scaled_rows = read_results(args.scaled)
        scaled = []
        base = scaled_rows[min(scaled_rows)]["total_ms"]
        base_parallel = scaled_rows[min(scaled_rows)]["parallel_ms"]
        for p, values in scaled_rows.items():
            scaled.append({"p": p, "rows": 400 * p, "time": values["total_ms"],
                           "speedup": base / values["total_ms"],
                           "gustafson": p - (p - 1) * f_phase,
                           "weak_efficiency": base_parallel / values["parallel_ms"]})
        print("\nScaled results: p,rows,total_ms,scaled_speedup,gustafson,weak_efficiency")
        for pt in scaled:
            print(f"{int(pt['p'])},{int(pt['rows'])},{pt['time']:.3f},{pt['speedup']:.4f},{pt['gustafson']:.4f},{pt['weak_efficiency']:.4f}")
        write_csv(args.output / "scaled_metrics.csv", scaled)
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
        axes[0].plot([p["p"] for p in scaled], [p["speedup"] for p in scaled], "o-", label="Measured")
        axes[0].plot([p["p"] for p in scaled], [p["gustafson"] for p in scaled], "--", label="Gustafson")
        axes[0].set(title="Scaled speedup", xlabel="Workers p", ylabel="Speedup")
        axes[0].legend()
        axes[1].plot([p["p"] for p in scaled], [p["weak_efficiency"] for p in scaled], "o-", color="seagreen")
        axes[1].set(title="Weak-scaling efficiency", xlabel="Workers p", ylabel="Efficiency")
        for ax in axes:
            ax.grid(True, alpha=.3)
        fig.tight_layout()
        fig.savefig(args.output / "analysis_scaled.png", dpi=180)
        plt.close(fig)


if __name__ == "__main__":
    main()
