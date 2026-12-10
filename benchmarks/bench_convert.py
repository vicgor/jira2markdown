"""Time convert() on synthetic Jira documents.

Run before a release or a performance change and put the numbers in the PR:

    uv run python benchmarks/bench_convert.py
    uv run python benchmarks/bench_convert.py --lines 200 --repeat 5

Each document is one line of markup repeated N times. The grammar cache is
warmed up first, so the numbers are parse time only. Not run in CI: timings
on shared runners are too noisy to compare.
"""

from __future__ import annotations

import argparse
import statistics
import time
from importlib.metadata import version

from jira2markdown import convert

DOCUMENTS = {
    "heading + list": "h2. Section\n* item *bold* -strike- [link|http://x]\n",
    "list": "* item *bold* -strike- [link|http://x]\n",
    "paragraph": "text *bold* -strike- [link|http://x]\n",
    "simple effects": "text *bold* here\n",
    "table": "|a *b*|[l|http://x]|\n",
    "mentions, images": "see [~ivan.petrov] and !image.png! then [^file.txt]\n",
    "plain text": "just some plain text without any markup at all\n",
}


def bench(text: str, repeat: int) -> float:
    """Median wall time of convert(text) in milliseconds."""
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        convert(text)
        times.append(time.perf_counter() - start)
    return statistics.median(times) * 1000


def main() -> None:
    # Not __doc__: it is None under "python -OO".
    parser = argparse.ArgumentParser(description="Time convert() on synthetic Jira documents.")
    parser.add_argument("--lines", type=int, default=100, help="lines per document (default: 100)")
    parser.add_argument("--repeat", type=int, default=3, help="runs per document, the median is shown (default: 3)")
    args = parser.parse_args()

    convert("warm *up* the [grammar|http://x] cache")
    print(f"jira2markdown {version('jira2markdown')}, {args.lines} lines, median of {args.repeat}\n")
    print(f"{'document':20} {'ms':>9}")
    total = 0.0
    for name, unit in DOCUMENTS.items():
        ms = bench(unit * args.lines, args.repeat)
        total += ms
        print(f"{name:20} {ms:9.0f}")
    print(f"{'total':20} {total:9.0f}")


if __name__ == "__main__":
    main()
