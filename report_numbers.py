"""Generate the LaTeX tables and numeric macros from the experiment CSVs."""
import csv
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
PAPER = ROOT / "paper"


def read(name):
    with (OUT / name).open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def row(*pieces):
    return " & ".join(map(str, pieces)) + r" \\"


def code(word):
    return r"\texttt{" + "-".join(f"{ord(c):04X}" for c in word) + "}"


def main():
    summary = {(int(r["size"]), int(r["radius"]), r["algorithm"]): r for r in read("summary.csv")}
    quality = {(int(r["size"]), int(r["radius"])): r for r in read("quality.csv")}
    ablation = {(int(r["size"]), int(r["radius"])): float(r["unpruned_over_pruned"])
                for r in read("ablation.csv")}
    tests = read("paired-tests.csv")
    methods = ("DP", "RapidFuzz", "BK-tree", "SymSpell", "Trie")
    lines = []

    def macro(key, value):
        lines.append(r"\newcommand{" + chr(92) + key + "}{" + str(value) + "}")

    def table(key, rows):
        macro(key, "\n".join(["", *rows, ""]))

    def time(n, k, method):
        return float(summary[n, k, method]["median_us"])

    def spread(n, k, method):
        record = summary[n, k, method]
        value = f"{time(n,k,method):.2f}"
        if time(n,k,method) == min(time(n,k,m) for m in methods):
            value = r"\textbf{" + value + "}"
        return value + f" [{float(record['q1_us']):.2f}, {float(record['q3_us']):.2f}]"

    macro("TrieOne", f"{time(16000,1,'Trie'):.2f}")
    macro("FastOne", f"{time(16000,1,'SymSpell'):.2f}")
    macro("FastTwo", f"{time(16000,2,'SymSpell'):.2f}")
    macro("RatioOne", f"{time(16000,1,'Trie')/time(16000,1,'SymSpell'):.1f}")
    macro("RatioTwo", f"{time(16000,2,'Trie')/time(16000,2,'SymSpell'):.1f}")
    macro("PruneOne", f"{ablation[16000,1]:.1f}")
    macro("PruneTwo", f"{ablation[16000,2]:.1f}")
    macro("TopOne", quality[16000,1]["top1"])
    macro("TopFive", quality[16000,1]["top5"])
    macro("Adjusted", f"{max(float(r['holm_p']) for r in tests):.5f}")
    macro("CostOne", f"{float(summary[16000,1,'SymSpell']['build_ms_diagnostic']):.1f}")
    macro("CostTwo", f"{float(summary[16000,2,'SymSpell']['build_ms_diagnostic']):.1f}")

    table("LatencyRows", (row(m, spread(16000,1,m), spread(16000,2,m),
                              f"{float(summary[16000,1,m]['build_ms_diagnostic']):.2f}",
                              f"{float(summary[16000,2,m]['build_ms_diagnostic']):.2f}") for m in methods))
    table("QualityRows", (row(n, k, q["top1"], q["top5"], q["recall"])
                          for (n,k), q in sorted(quality.items())))
    table("TestRows", (row(r["radius"], r["a"], r["b"], f"{float(r['median_ratio_a_over_b']):.2f}",
                           f"{float(r['p']):.5f}", f"{float(r['holm_p']):.5f}") for r in tests))
    table("SlopeRows", (row(m, *(f"{math.log(time(16000,k,m)/time(1000,k,m),16):.2f}" for k in (1,2)))
                        for m in methods))
    table("AblationRows", (row(n, *(f"{ablation[n,k]:.2f}" for k in (1,2))) for n in (1000,4000,16000)))

    ranks = [r for r in read("ranks.csv") if r["size"] == "16000" and r["radius"] == "1"]
    groups = defaultdict(list)
    for r in ranks:
        groups[(r["family"], "Dictionary collision" if r["query"] == r["best"] else "No exact hit")].append(int(r["rank"]))
    table("GroupRows", (row(family.capitalize(), collision, len(values),
                            values.count(1), sum(0 < x <= 5 for x in values), sum(x > 0 for x in values))
                        for (family, collision), values in sorted(groups.items())))
    exact = next(r for r in ranks if r["query"] == r["best"] and r["rank"] != "1")
    successful = next(r for r in ranks if r["rank"] == "1")
    tied = next(r for r in ranks if r["query"] != r["best"] and int(r["rank"]) > 1)
    table("CaseRows", (row(label, code(r["query"]), code(r["target"]), code(r["best"]),
                          r["rank"], r["candidates"]) for label, r in
                       [("Exact hit", exact), ("Recovered", successful), ("Frequency tie", tied)]))
    macro("CaseExact", f"rank {exact['rank']} among {exact['candidates']} candidates")
    macro("CaseWin", f"first among {successful['candidates']} candidates")
    macro("CaseTie", f"rank {tied['rank']} among {tied['candidates']} candidates")
    (PAPER / "numbers.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

