"""Generate summaries, paired tests and figures from the raw benchmark."""
import csv
import itertools
from collections import defaultdict
from pathlib import Path
from statistics import median, quantiles

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent / "results"


def write(name, header, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def permutation_p(left, right):
    differences = [a - b for a, b in zip(left, right)]
    observed = abs(sum(differences))
    permutations = list(itertools.product((-1, 1), repeat=len(differences)))
    extreme = sum(abs(sum(d*s for d, s in zip(differences, signs))) >= observed - 1e-10
                  for signs in permutations)
    return extreme / len(permutations)


def main():
    measurements = defaultdict(list)
    qualities = defaultdict(list)
    builds = defaultdict(list)
    with (OUT / "raw.csv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            n, k, b = (int(row[field]) for field in ("size", "radius", "block"))
            method = row["algorithm"]
            measurements[n, k, method, b].append(float(row["us"]))
            if row["run"] == "0":
                builds[n, k, method].append(float(row["build_ms"]))
                if method == "DP":
                    qualities[n, k].append([int(row[f]) for f in ("top1", "top5", "recall", "queries")])
    blocked = defaultdict(list)
    for (n, k, method, b), samples in sorted(measurements.items()):
        blocked[n, k, method].append(median(samples))
    summary = []
    for (n, k, method), values in blocked.items():
        q1, _, q3 = quantiles(values, n=4, method="inclusive")
        summary.append((n, k, method, median(values), q1, q3, median(builds[n, k, method])))
    write("summary.csv", ("size", "radius", "algorithm", "median_us", "q1_us", "q3_us", "build_ms_diagnostic"), summary)
    write("quality.csv", ("size", "radius", "top1", "top5", "recall", "queries"),
          ((n, k, *map(sum, zip(*values))) for (n, k), values in sorted(qualities.items())))
    methods = ("BK-tree", "SymSpell", "Trie")
    largest = max(n for n, _, _ in blocked)
    pairs = []
    for k in (1, 2):
        for a, b in itertools.combinations(methods, 2):
            left, right = blocked[largest, k, a], blocked[largest, k, b]
            pairs.append((largest, k, a, b, median(left)/median(right), permutation_p(left, right)))
    ordered = sorted(enumerate(pairs), key=lambda item: item[1][-1])
    adjusted = [0.0] * len(pairs)
    running = 0.0
    for rank, (index, row) in enumerate(ordered):
        running = max(running, min(1.0, row[-1] * (len(pairs) - rank)))
        adjusted[index] = running
    write("paired-tests.csv", ("size", "radius", "a", "b", "median_ratio_a_over_b", "p", "holm_p"),
          ((*row, adjusted[i]) for i, row in enumerate(pairs)))
    write("ablation.csv", ("size", "radius", "unpruned_over_pruned"),
          ((n, k, median(blocked[n, k, "Trie-no-prune"])/median(values))
           for (n, k, method), values in blocked.items() if method == "Trie"))
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), layout="constrained")
    for k, ax in enumerate(axes, 1):
        for method in ("DP", "RapidFuzz", *methods):
            points = [r for r in summary if r[1] == k and r[2] == method]
            ax.loglog([r[0] for r in points], [r[3] for r in points], marker="o", label=method)
        ax.set(title=f"Edit radius {k}", xlabel="Dictionary entries", ylabel="Median latency (µs/query)")
        ax.grid(alpha=.25, which="both")
    axes[1].legend(fontsize=8)
    fig.savefig(OUT / "scaling.pdf")
    fig.savefig(OUT / "scaling.png", dpi=160)


if __name__ == "__main__":
    main()
