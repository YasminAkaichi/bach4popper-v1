"""Reproduce the experiments of the Bach4Popper paper with one command.

For a dataset NAME, the script expects:
    datasets/NAME/            full dataset   (used by centralized Popper and for checking)
    datasets/NAME_part1 .. NAME_partN        one local dataset per client

For each run it:
  1. runs centralized Popper on datasets/NAME (reference);
  2. starts the Bach store, the learning server and N clients as separate processes;
  3. tests the federated hypothesis on the full dataset (accuracy, recall);
  4. checks that federated and centralized Popper tested the same number of
     hypotheses and returned the same hypothesis (both runs use the same
     PYTHONHASHSEED, on which Popper's search order depends).

Results (one JSON per run, plus a CSV and a Markdown summary) go to --out.

Examples:
    python3 run_experiment.py --dataset zendo1
    python3 run_experiment.py --dataset trains --clients 3 --runs 5
    python3 run_experiment.py --all --runs 3
"""

import argparse
import csv
import json
import os
import socket
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATASETS = ["trains", "zendo1"]


# ----------------------------------------------------------------------
#  Centralized Popper (reference) and evaluation on the full dataset
# ----------------------------------------------------------------------

CENTRAL_SCRIPT = r'''
import json, sys, time
from popper.asp import ClingoSolver, ClingoGrounder
from popper.constrain import Constrain
from popper.generate import generate_program
from popper.loop import build_rules, ground_rules, decide_outcome, calc_score
from popper.tester import Tester
from popper.util import Settings, Stats, load_kbpath
from popper.core import Clause

data, timeout, eval_timeout = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
bk, ex, bias = load_kbpath(data)
settings = Settings(bias, ex, bk, eval_timeout=eval_timeout)
stats = Stats(log_best_programs=False)
tester = Tester(settings)
settings.num_pos, settings.num_neg = len(tester.pos), len(tester.neg)
solver, grounder, constrainer = ClingoSolver(settings), ClingoGrounder(), Constrain()
best, n, status = None, 0, "exhausted"
t0, c0 = time.perf_counter(), time.process_time()
for size in range(1, settings.max_literals + 1):
    if status != "exhausted":
        break
    stats.update_num_literals(size)
    solver.update_number_of_literals(size)
    while True:
        if time.perf_counter() - t0 > timeout:
            status = "timeout"; break
        model = solver.get_model()
        if not model:
            break
        program, before, min_clause = generate_program(model)
        cm = tester.test(program)
        outcome, score = decide_outcome(cm), calc_score(cm)
        n += 1
        if best is None or score > best[0]:
            best = (score, program)
        if outcome == ("all", "none"):
            best, status = (score, program), "solution"; break
        rules = build_rules(settings, stats, constrainer, tester, program, before, min_clause, outcome)
        rules = ground_rules(stats, grounder, solver.max_clauses, solver.max_vars, rules)
        solver.add_ground_clauses(rules)
hyp = [Clause.to_code(Clause.to_ordered(c)).replace(":-", " :- ") + "." for c in best[1]] if best else []
print(json.dumps({"status": status, "hypotheses_tested": n, "hypothesis": hyp,
                  "wall": time.perf_counter() - t0, "cpu": time.process_time() - c0}))
'''

EVAL_SCRIPT = r'''
import json, re, sys
from popper.util import Settings, load_kbpath
from clipopper import ReceivedOrderTester, to_popper_rule
data, clauses = sys.argv[1], json.loads(sys.argv[2])
bk, ex, bias = load_kbpath(data)
tester = ReceivedOrderTester(Settings(bias, ex, bk, eval_timeout=float(sys.argv[3])))
rules = [to_popper_rule(c) for c in clauses]
tp, fn, tn, fp = tester.test(rules) if rules else (0, len(tester.pos), len(tester.neg), 0)
tot = tp + fn + tn + fp
print(json.dumps({"tp": tp, "fn": fn, "tn": tn, "fp": fp,
                  "accuracy": (tp + tn) / tot if tot else 0.0,
                  "recall": tp / (tp + fn) if tp + fn else 0.0}))
'''


SEED_ENV = {}


def run_python(code, *args, timeout=None):
    out = subprocess.run([sys.executable, "-c", code, *map(str, args)], cwd=HERE,
                         capture_output=True, text=True, timeout=timeout,
                         env={**os.environ, **SEED_ENV})
    if out.returncode != 0:
        raise RuntimeError(out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def canonical(clauses):
    """Order-insensitive normal form of a hypothesis, for comparison."""
    return sorted(c.replace(" ", "") for c in clauses)


# ----------------------------------------------------------------------
#  Federated run
# ----------------------------------------------------------------------

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def federated_run(name, nb_clients, timeout, eval_timeout, run_dir):
    os.makedirs(run_dir, exist_ok=True)
    port = free_port()
    procs, logs = [], []

    def start(cmd, log_name):
        f = open(os.path.join(run_dir, log_name), "w")
        logs.append(f)
        p = subprocess.Popen([sys.executable, *cmd], cwd=HERE, stdout=f, stderr=subprocess.STDOUT,
                             env={**os.environ, **SEED_ENV})
        procs.append(p)
        return p

    metrics_file = os.path.join(run_dir, "server_metrics.json")
    store = start(["bbpopper.py", "--port", str(port)], "store.log")
    time.sleep(0.5)
    try:
        server = start(["srvpopper.py", "--data", f"datasets/{name}", "--clients", str(nb_clients),
                        "--port", str(port), "--timeout", str(timeout),
                        "--metrics-out", metrics_file], "server.log")
        clients = [start(["clipopper.py", "--id", str(k), "--data", f"datasets/{name}_part{k}",
                          "--port", str(port), "--eval-timeout", str(eval_timeout)],
                         f"client_{k}.log")
                   for k in range(1, nb_clients + 1)]
        server.wait(timeout=timeout + 120)
        for c in clients:
            c.wait(timeout=60)
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        store.wait()
        for f in logs:
            f.close()
    with open(metrics_file) as f:
        return json.load(f)


# ----------------------------------------------------------------------
#  Main
# ----------------------------------------------------------------------

def print_run(row, fed, central):
    print(f"  Bach4Popper ({row['clients']} clients): {row['fed_status']}, "
          f"{row['fed_hypotheses']} hypotheses tested, "
          f"accuracy {row['accuracy_full']:.2f}, recall {row['recall_full']:.2f} on the full dataset")
    print("  learned rule(s):")
    for c in fed["hypothesis"] or ["(none)"]:
        print(f"      {c}")
    if central:
        print(f"  Centralized Popper: {central['status']}, {central['hypotheses_tested']} hypotheses tested")
        print("  learned rule(s):")
        for c in central["hypothesis"] or ["(none)"]:
            print(f"      {c}")
        print(f"  same hypothesis: {'yes' if row['same_hypothesis'] else 'NO'}, "
              f"same search: {'yes' if row['same_search'] else 'NO'}")
    print(flush=True)


def check_dataset(name, nb_clients):
    missing = [d for d in [name] + [f"{name}_part{k}" for k in range(1, nb_clients + 1)]
               if not os.path.isdir(os.path.join(HERE, "datasets", d))]
    if missing:
        sys.exit(f"missing dataset directories: {', '.join('datasets/' + m for m in missing)}\n"
                 f"(create partitions with: python3 partition.py datasets/{name} --parts {nb_clients})")


def main():
    ap = argparse.ArgumentParser(description="Reproduce the Bach4Popper experiments")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dataset", help="dataset name under datasets/")
    g.add_argument("--all", action="store_true", help=f"run {', '.join(DATASETS)}")
    ap.add_argument("--clients", type=int, default=3)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--eval-timeout", type=float, default=0.1,
                    help="per-example Prolog time limit, same for clients and centralized Popper")
    ap.add_argument("--seed", type=int, default=0,
                    help="PYTHONHASHSEED given to every process. Popper's search order depends on "
                         "Python's hash seed; with the same seed, federated and centralized Popper "
                         "explore exactly the same sequence of hypotheses. Use -1 for a random seed.")
    ap.add_argument("--no-central", action="store_true", help="skip the centralized reference run")
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    if args.seed >= 0:
        SEED_ENV["PYTHONHASHSEED"] = str(args.seed)
    names = DATASETS if args.all else [args.dataset]
    for n in names:
        check_dataset(n, args.clients)
    out_dir = os.path.join(HERE, args.out)
    os.makedirs(out_dir, exist_ok=True)

    rows = []
    for name in names:
        for r in range(1, args.runs + 1):
            print(f"=== {name}, run {r}/{args.runs}, {args.clients} clients", flush=True)
            run_dir = os.path.join(out_dir, name, f"run_{r:02d}")
            central = None if args.no_central else run_python(
                CENTRAL_SCRIPT, f"datasets/{name}", args.timeout, args.eval_timeout, timeout=args.timeout + 120)
            fed = federated_run(name, args.clients, args.timeout, args.eval_timeout, run_dir)
            ev = run_python(EVAL_SCRIPT, f"datasets/{name}", json.dumps(fed["hypothesis"]), args.eval_timeout)
            row = {
                "dataset": name, "run": r, "clients": args.clients,
                "fed_status": fed["status"], "fed_hypotheses": fed["hypotheses_tested"],
                "accuracy_full": round(ev["accuracy"], 4), "recall_full": round(ev["recall"], 4),
                "fed_wall_central": round(fed["wall"]["central"], 4),
                "fed_wall_federated": round(fed["wall"]["federated"], 4),
                "fed_wall_total": round(fed["wall"]["total"], 4),
                "fed_cpu_central": round(fed["cpu"]["central"], 4),
                "fed_cpu_federated": round(fed["cpu"]["federated"], 4),
                "fed_cpu_total": round(fed["cpu"]["total"], 4),
                "fed_hypothesis": " ".join(fed["hypothesis"]),
            }
            if central:
                row.update({
                    "central_status": central["status"],
                    "central_hypotheses": central["hypotheses_tested"],
                    "central_wall_total": round(central["wall"], 4),
                    "central_hypothesis": " ".join(central["hypothesis"]),
                    "same_hypothesis": canonical(central["hypothesis"]) == canonical(fed["hypothesis"]),
                    "same_search": central["hypotheses_tested"] == fed["hypotheses_tested"],
                })
            with open(os.path.join(run_dir, "result.json"), "w") as f:
                json.dump({"row": row, "federated": fed, "central": central, "evaluation": ev}, f, indent=2)
            rows.append(row)
            print_run(row, fed, central)

    keys = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
    with open(os.path.join(out_dir, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    md = ["| Dataset | Runs | Status | Acc. (full) | Recall (full) | Same hyp. as Popper | Same search | "
          "Core wall (s) | Fed. wall (s) | Total wall (s) | Core CPU (s) | Fed. CPU (s) | Total CPU (s) |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name in names:
        rs = [r for r in rows if r["dataset"] == name]
        m = lambda k: f"{statistics.mean(r[k] for r in rs):.4f}"
        same = lambda k: f"{sum(bool(r.get(k)) for r in rs)}/{len(rs)}" if k in rs[0] else "n/a"
        md.append(f"| {name} | {len(rs)} | {', '.join(sorted({r['fed_status'] for r in rs}))} | "
                  f"{m('accuracy_full')} | {m('recall_full')} | {same('same_hypothesis')} | "
                  f"{same('same_search')} | {m('fed_wall_central')} | {m('fed_wall_federated')} | "
                  f"{m('fed_wall_total')} | {m('fed_cpu_central')} | {m('fed_cpu_federated')} | "
                  f"{m('fed_cpu_total')} |")
    md += ["", "Learned rules (Bach4Popper, last run of each dataset):", ""]
    for name in names:
        last = [r for r in rows if r["dataset"] == name][-1]
        md.append(f"- **{name}**: `{last['fed_hypothesis'] or '(none)'}`")
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print("\n" + "\n".join(md))
    print(f"\nDetailed results in {out_dir}/")


if __name__ == "__main__":
    main()
