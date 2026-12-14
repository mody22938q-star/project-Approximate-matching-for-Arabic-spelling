"""Prepare Arabic instances and run the optimized C++ experiment."""
import csv
import json
import os
import platform
import random
import subprocess
import sys
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "work"
OUT = ROOT / "results"
PROFILE = json.loads((ROOT / "team.json").read_text(encoding="utf-8-sig"))
FREQUENCY_REV = "525f9b560de45753a5ea01069454e72e9aa541c6"
RAPIDFUZZ_REV = "6c10b68930df73bfe5679720e4008518ba4265b1"
ALPHABET = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"
FAMILIES = ("أإاآ", "يى", "ةه", "ؤو", "ئء")
FIELDS = ("algorithm", "run", "us", "build_ms", "top1", "top5", "recall", "queries")


def fetch(url, destination):
    if not destination.exists():
        with urllib.request.urlopen(url, timeout=90) as response:
            destination.write_bytes(response.read())


def dictionary():
    source = WORK / "ar_50k.txt"
    fetch(f"https://raw.githubusercontent.com/hermitdave/FrequencyWords/{FREQUENCY_REV}/content/2018/ar/ar_50k.txt", source)
    counts = {}
    for line in source.read_text(encoding="utf-8-sig").splitlines():
        parts = line.split()
        if len(parts) != 2 or not parts[1].isdigit():
            continue
        token = unicodedata.normalize("NFC", parts[0])
        token = "".join(c for c in token if unicodedata.category(c) != "Mn" and c != "ـ")
        if 2 <= len(token) <= 24 and all("\u0621" <= c <= "\u063a" or "\u0641" <= c <= "\u064a" for c in token):
            counts[token] = counts.get(token, 0) + int(parts[1])
    return sorted(counts, key=lambda word: (-counts[word], word))


def mutate(word, family, rng):
    if family == "orthographic":
        choices = [(i, other) for i, c in enumerate(word)
                   for group in FAMILIES if c in group for other in group if other != c]
        if not choices:
            return None
        i, letter = rng.choice(choices)
        return word[:i] + letter + word[i + 1:]
    i = rng.randrange(len(word))
    letter = rng.choice(ALPHABET)
    if family == "insertion":
        i = rng.randrange(len(word) + 1)
        return word[:i] + letter + word[i:]
    if family == "deletion":
        return word[:i] + word[i + 1:]
    return word[:i] + word[i:i + 1] + word[i:]


def encode(word):
    return " ".join(format(ord(c), "x") for c in word)


def main():
    WORK.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    archive = WORK / "rapidfuzz.zip"
    compiler = os.environ.get("CXX", "g++")
    fetch(f"https://codeload.github.com/rapidfuzz/rapidfuzz-cpp/zip/{RAPIDFUZZ_REV}", archive)
    include = WORK / f"rapidfuzz-cpp-{RAPIDFUZZ_REV}"
    if not (include / "rapidfuzz").is_dir():
        with zipfile.ZipFile(archive) as package:
            package.extractall(WORK)
    exe = WORK / ("bench.exe" if os.name == "nt" else "bench")
    flags = ["-std=c++17", "-O3", "-DNDEBUG"]
    subprocess.run([compiler, *flags, "-I", str(include), str(ROOT / "bench.cpp"), "-o", str(exe)], check=True)
    words = dictionary()
    families = PROFILE["families"]
    sizes = (1000, 4000, 16000)
    all_rows = []
    instances = []
    ranks = []
    for size in sizes:
        if len(words) < size:
            raise ValueError("Dictionary is smaller than the requested benchmark tier")
        lexicon = WORK / "dictionary.txt"
        lexicon.write_text("\n".join(map(encode, words[:size])), encoding="ascii")
        rng = random.Random(PROFILE["seed"])
        used = set()
        assignments = []
        for block in range(8):
            batch = []
            while len(batch) < 12:
                target = rng.randrange(size)
                if target in used or len(words[target]) < 4:
                    continue
                family = families[(block + len(batch)) % len(families)]
                query = mutate(words[target], family, rng)
                if query is None or query == words[target]:
                    continue
                used.add(target)
                batch.append((target, query, family))
                instances.append((size, block, family, query, words[target], query in words[:size]))
            assignments.append(batch)

        for block, batch in enumerate(assignments):
            inputs = WORK / "queries.txt"
            inputs.write_text("\n".join(f"{target} {encode(query)}" for target, query, _ in batch), encoding="ascii")
            for radius in (1, 2):
                print(f"{PROFILE['team']} | N={size} block={block+1}/8 radius={radius}", flush=True)
                result = subprocess.run([str(exe), str(lexicon), str(inputs), str(radius), "7"],
                                        text=True, capture_output=True, check=False)
                if result.returncode:
                    raise RuntimeError(result.stderr)
                details = (WORK / "queries.txt.ranks").read_text(encoding="ascii").splitlines()
                for (target, query, family), detail in zip(batch, details, strict=True):
                    rank, best, candidates = map(int, detail.split(","))
                    ranks.append((size, block, radius, family, query, words[target],
                                  rank, words[best] if best >= 0 else "", candidates))
                all_rows.extend((size, block, radius, *row) for row in csv.reader(result.stdout.splitlines()))
    with (OUT / "raw.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("size", "block", "radius", *FIELDS))
        writer.writerows(all_rows)
    with (OUT / "instances.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("size", "block", "family", "query", "target", "query_in_dictionary"))
        writer.writerows(instances)
    with (OUT / "ranks.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("size", "block", "radius", "family", "query", "target", "rank", "best", "candidates"))
        writer.writerows(ranks)
    metadata = dict(platform=platform.platform(), architecture=platform.machine(),
                    processor=platform.processor(), flags=flags, python=sys.version,
                    compiler=subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
                    profile=PROFILE, frequency_revision=FREQUENCY_REV, rapidfuzz_revision=RAPIDFUZZ_REV)
    (OUT / "environment.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "analyze.py")], check=True)
    subprocess.run([sys.executable, str(ROOT / "report_numbers.py")], check=True)


if __name__ == "__main__":
    main()

