# Topic 17 · Approximate matching for Arabic spelling

This directory is a standalone project. Run it on its own. The selected team, seed, and error families are in [team.json](team.json). The exact roster and proposed ownership are in [TEAM.md](TEAM.md).

## Reproduce the experiment

Tested with Python 3.11.0 and GCC/MinGW-w64 14.2.0 on 64-bit Windows. You need Python, a C++17 compiler (default command `g++`, configurable with `CXX`), and internet access on the first run. RapidFuzz C++ v3.3.3 and the FrequencyWords Arabic subtitle list are pinned to revisions in `run.py`.

```powershell
python -m pip install -r requirements.txt
python run.py
```

The runner builds C++ with optimization, checks every candidate list against DP, then writes experiment data, summaries, the scaling plot, and tables used by the LaTeX source. Each run replaces the CSVs and generated tables. Existing PDFs report the included reference run.

- [Raw timings](results/raw.csv), [test instances](results/instances.csv), [rank and failure cases](results/ranks.csv), and [runtime environment](results/environment.json)
- [Latency and build summaries](results/summary.csv), [quality](results/quality.csv), [paired significance tests](results/paired-tests.csv), and [trie pruning ablation](results/ablation.csv)
- [Scaling plot](results/scaling.pdf)

## Deliverables

- [Proposal](paper/proposal.pdf) and [progress report](paper/progress.pdf)
- [LIPIcs paper](paper/paper.pdf) and [LaTeX source](paper/paper.tex)
- [Eight-slide presentation](paper/slides.pdf) and [speaker assignments](TEAM.md)

Rebuild all four documents from the `paper` directory by running `tectonic proposal.tex`, `tectonic progress.tex`, `tectonic paper.tex`, and `tectonic slides.tex` individually. Preserve the `paper` and `results` directories when moving the sources. The official LIPIcs template files retain their included license.

The course expects a public GitHub repository. This project directory can be uploaded as its own repository. The results shipped here are from a Codex-assisted local run. Before submission, the team should reproduce the results, verify each reference, and update the paper with actual author contributions and approved author details.
