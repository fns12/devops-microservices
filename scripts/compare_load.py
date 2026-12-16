"""Compare two Locust runs: before horizontal scaling and with the HPA enabled.

Usage: python3 compare_load.py <before_stats.csv> <after_stats.csv> [output.txt]
"""

import csv
import sys

COLUMNS = [
    ("Requests", "Request Count", "{:.0f}"),
    ("Failures", "Failure Count", "{:.0f}"),
    ("Throughput (req/s)", "Requests/s", "{:.2f}"),
    ("Average response (ms)", "Average Response Time", "{:.0f}"),
    ("Median response (ms)", "Median Response Time", "{:.0f}"),
    ("95th percentile (ms)", "95%", "{:.0f}"),
    ("Max response (ms)", "Max Response Time", "{:.0f}"),
]


def read_rows(path):
    with open(path, newline="") as handle:
        return {row["Name"]: row for row in csv.DictReader(handle)}


def main():
    before, after = read_rows(sys.argv[1]), read_rows(sys.argv[2])
    lines = ["Performance comparison: 1 Stats Service pod (no HPA) vs HPA enabled (1-5 pods)", ""]
    for name in ["Aggregated", "GET /stats (statistics page)", "GET / (notes page)", "POST /add (add note)"]:
        if name not in before or name not in after:
            continue
        lines.append(f"== {name}")
        lines.append(f"{'Metric':26s}{'Before scaling':>18s}{'With HPA':>14s}{'Change':>10s}")
        for label, column, fmt in COLUMNS:
            b, a = float(before[name][column] or 0), float(after[name][column] or 0)
            change = f"{(a - b) / b * 100:+.0f}%" if b else "n/a"
            lines.append(f"{label:26s}{fmt.format(b):>18s}{fmt.format(a):>14s}{change:>10s}")
        lines.append("")
    report = "\n".join(lines)
    print(report)
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w") as handle:
            handle.write(report + "\n")


if __name__ == "__main__":
    main()
