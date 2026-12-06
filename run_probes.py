#!/usr/bin/env python3
"""Run the automatic probe on every blinded candidate in parallel.

Usage: run_probes.py BLIND_DIR [-j N] [--timeout SEC] -- CMD [ARG...]

Reads BLIND_DIR/.key.json (written by blind.py: cand -> worktree path), runs
CMD once per candidate with the worktree as the working directory, and writes
stdout+stderr to BLIND_DIR/<cand>.probe.txt with the worktree path redacted.
In CMD, {wt} is replaced by the worktree path and {cand} by the candidate id.
Prints one line per candidate (id, exit code, seconds) and the wall time, so
the next run can be estimated before it starts.
"""
import argparse, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

def main():
    argv = sys.argv[1:]
    if "--" not in argv:
        sys.exit("usage: run_probes.py BLIND_DIR [-j N] [--timeout SEC] -- CMD [ARG...]")
    cut = argv.index("--")
    ap = argparse.ArgumentParser()
    ap.add_argument("blind")
    ap.add_argument("-j", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args(argv[:cut])
    cmd = argv[cut + 1:]
    if not cmd:
        sys.exit("no probe command after --")
    key = json.load(open(os.path.join(a.blind, ".key.json"), encoding="utf-8"))

    def probe(item):
        cand, wt = item
        args = [c.replace("{wt}", wt).replace("{cand}", cand) for c in cmd]
        t0 = time.monotonic()
        try:
            r = subprocess.run(args, cwd=wt, capture_output=True, text=True, timeout=a.timeout)
            out, rc = r.stdout + r.stderr, r.returncode
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            out, rc = out + f"\n[probe timed out after {a.timeout}s]\n", "timeout"
        with open(os.path.join(a.blind, cand + ".probe.txt"), "w", encoding="utf-8") as fh:
            fh.write(out.replace(wt, "<worktree>"))
        return cand, rc, time.monotonic() - t0

    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, a.j)) as pool:
        for cand, rc, secs in pool.map(probe, sorted(key.items())):
            print(f"{cand}\texit={rc}\t{secs:.0f}s", flush=True)
    print(f"wall\t{time.monotonic() - t0:.0f}s for {len(key)} candidates at -j {a.j}")

if __name__ == "__main__":
    main()
