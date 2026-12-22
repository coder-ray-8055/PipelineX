"""Deterministic, private Phase 15D performance measurements (development only)."""
import argparse
import cProfile
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import platform
import pstats
from statistics import median
from threading import Event, Thread
from time import perf_counter

import psutil


def synthetic(rows, task="regression"):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["x", "z", "region", "segment", "missing", "amount", "flag", "code", "day", "answer"])
    for i in range(1, rows + 1):
        z = (i * 7) % 19
        writer.writerow([i, z, ("north", "south", "east")[i % 3], (" retail ", "online", "partner")[i % 3],
                         None if i % 13 == 0 else i % 31, (i % 71) * 1.25, i % 2 == 0,
                         f"{i:06}", f"2024-01-{i % 28 + 1:02}",
                         3*i + 2*z + 5 if task == "regression" else ("high" if i % 5 > 1 else "low")])
    return output.getvalue().encode()


class Meter:
    """Sample parent and observed children, without tracing allocations."""
    def __init__(self):
        self.process = psutil.Process()
        self.cpus = {}
        self.peak = 0
        self.stop = Event()

    def sample(self):
        total = 0
        for process in [self.process, *self.process.children(recursive=True)]:
            try:
                total += process.memory_info().rss
                times = process.cpu_times()
                cpu = times.user + times.system
                first, _ = self.cpus.get(process.pid, (cpu if process.pid == self.process.pid else 0, cpu))
                self.cpus[process.pid] = (first, cpu)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        self.peak = max(total, self.peak)

    def loop(self):
        while not self.stop.wait(.05):
            self.sample()

    def __enter__(self):
        self.sample()
        self.start = perf_counter()
        self.thread = Thread(target=self.loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.seconds = perf_counter() - self.start
        self.stop.set()
        self.thread.join()
        self.sample()

    def result(self):
        cpu = sum(max(0, end - start) for start, end in self.cpus.values())
        return {"seconds": self.seconds, "cpu_seconds_observed": cpu, "peak_rss_bytes": self.peak,
                "normalized_cpu_percent": 100 * cpu / self.seconds / (os.cpu_count() or 1)}


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def profile_series(sizes, repeats, output):
    from backend.engines.data_intelligence import loader, profiler

    rows = []
    for count in sizes:
        payload = synthetic(count)
        for iteration in range(repeats):
            with Meter() as meter:
                frame, _, _ = loader.load(payload, ".csv", None)
            rows.append({"operation": "parse", "rows": count, "iteration": iteration, **meter.result(),
                         "bytes": len(payload), "checksum": sha256(payload).hexdigest()})
            with Meter() as meter:
                result = profiler.analyze(frame, "number")
            rows.append({"operation": "profile", "rows": count, "iteration": iteration, **meter.result(),
                         "checksum": fingerprint(result), "output_bytes": len(json.dumps(result).encode())})
        print(f"{count} rows: {median(r['seconds'] for r in rows if r['rows']==count and r['operation']=='profile'):.3f}s profile median", flush=True)
        output.write_text(json.dumps({"environment": environment(), "measurements": rows}, indent=2), encoding="utf-8")
    if 100000 in sizes:
        frame, _, _ = loader.load(synthetic(100000), ".csv", None)
        profile = cProfile.Profile()
        profile.runcall(profiler.analyze, frame, "number")
        with output.with_suffix(".prof.txt").open("w", encoding="utf-8") as stream:
            pstats.Stats(profile, stream=stream).strip_dirs().sort_stats("cumulative").print_stats(35)


def environment():
    import pandas, numpy, sklearn, pymongo
    return {"platform": platform.platform(), "python": platform.python_version(), "logical_cpus": os.cpu_count(),
            "ram_bytes": psutil.virtual_memory().total, "pandas": pandas.__version__, "numpy": numpy.__version__,
            "sklearn": sklearn.__version__, "pymongo": pymongo.__version__, "psutil": psutil.__version__,
            "sample_interval_seconds": .05}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000, 50000, 100000])
    parser.add_argument("--repeats", type=int, default=3)
    options = parser.parse_args()
    root = (Path(__file__).resolve().parents[1] / "storage" / "datasets" / "phase15d").resolve()
    output = options.output.resolve()
    if not output.is_relative_to(root):
        raise ValueError("Choose a benchmark output under storage/datasets/phase15d.")
    output.parent.mkdir(parents=True, exist_ok=True)
    profile_series(options.sizes, options.repeats, output)


if __name__ == "__main__":
    main()
