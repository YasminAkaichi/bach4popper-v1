"""SrvPopper: the Bach4Popper learning server.

It runs the generate and constrain phases of Popper's generate-test-constrain
loop. The test phase is delegated to the clients (clipopper.py) through the
Bach store (bbpopper.py). The server only reads the language bias (bias.pl);
it never sees examples or background knowledge.

Coordination protocol for round r (all si-terms live on the store):
    server : reset ; tell(round(r)) ; tell(prgmlen(r,n)) ; tell(prgm(r,i,{clause_i}))  i = 0..n-1
    client k: ask(prgmlen(r)) ; ask(prgm(r,i)) ; tell(epair(r,k,PosOutcome,NegOutcome,Score))
    server : ask(epair(r,k))  for k = 1..N, then aggregation with the oplus operator
At the end, the server tells the final hypothesis as prgm(r,i,{...}) followed
by prgmlen(r,final), which makes every client stop.

Usage:
    python3 srvpopper.py --data datasets/zendo1 --clients 3 [--host 127.0.0.1] [--port 8000]
                         [--timeout 600] [--metrics-out results/run.json] [--verbose]
"""

import argparse
import json
import os
import socket
import sys
import time

from popper.asp import ClingoSolver, ClingoGrounder
from popper.constrain import Constrain
from popper.core import Clause
from popper.federatedtester import FederatedTester
from popper.generate import generate_program
from popper.loop import build_rules, ground_rules
from popper.util import load_kbpath, Settings, Stats

from aggstrategy import aggregate_outcomes, aggregate_scores

BUFSIZE = 65536
POLL_DELAY = 0.05
VERBOSE = False

BANNER = r"""
   _____               ____
  / ___/______   __   / __ \____  ____  ____  ___  _____
  \__ \/ ___/ | / /  / /_/ / __ \/ __ \/ __ \/ _ \/ ___/
 ___/ / /   | |/ /  / ____/ /_/ / /_/ / /_/ /  __/ /
/____/_/    |___/  /_/    \____/ .___/ .___/\___/_/
                              /_/   /_/
"""


def log(msg):
    if VERBOSE:
        print(msg, flush=True)


# ----------------------------------------------------------------------
#  Store communication
# ----------------------------------------------------------------------

def request(store, msg):
    store.send(msg.encode("utf-8"))
    return store.recv(BUFSIZE).decode("utf-8").strip()


def connect(host, port, retries=50):
    for _ in range(retries):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((host, port))
            return s
        except ConnectionRefusedError:
            s.close()
            time.sleep(0.2)
    sys.exit(f"[server] cannot reach the store at {host}:{port}")


def to_store_clause(clause):
    """Popper clause -> 'head :- body.' string used inside prgm(r,i,{...}).

    Body literals are put in Popper's evaluation order (inputs bound first),
    exactly as centralized Popper asserts them before testing.
    """
    code = Clause.to_code(Clause.to_ordered(clause)).strip()
    if code.endswith("."):
        code = code[:-1]
    if ":-" in code:
        head, body = code.split(":-", 1)
        code = f"{head.strip()} :- {body.strip()}"
    return code + "."


def publish_hypothesis(store, round_id, clauses, final=False):
    request(store, "reset")
    request(store, f"tell(round({round_id}))")
    if final:
        for i, c in enumerate(clauses):
            request(store, f"tell(prgm({round_id},{i},{{{c}}}))")
        request(store, f"tell(prgmlen({round_id},final))")
    else:
        request(store, f"tell(prgmlen({round_id},{len(clauses)}))")
        for i, c in enumerate(clauses):
            request(store, f"tell(prgm({round_id},{i},{{{c}}}))")


def parse_epair(resp):
    # expected: "epair(r, k, Pos, Neg, Score) present"
    inner = resp[resp.find("(") + 1: resp.rfind(")")]
    parts = [p.strip().lower() for p in inner.split(",")]
    if len(parts) < 5:
        raise ValueError(f"malformed client answer: {resp!r}")
    return parts[2], parts[3], float(parts[4])


def collect_evaluations(store, nb_clients, round_id):
    answers = []
    for k in range(1, nb_clients + 1):
        while True:
            resp = request(store, f"ask(epair({round_id},{k}))")
            if "present" in resp:
                answers.append(parse_epair(resp))
                log(f"[server] round {round_id} client {k}: {answers[-1]}")
                break
            time.sleep(POLL_DELAY)
    return answers


def federated_test(store, program, nb_clients, round_id):
    """Distributed counterpart of Popper's tester.test(program)."""
    clauses = [to_store_clause(c) for c in program]
    publish_hypothesis(store, round_id, clauses)
    answers = collect_evaluations(store, nb_clients, round_id)
    outcome = aggregate_outcomes([(p, n) for p, n, _ in answers])
    score = aggregate_scores([s for _, _, s in answers])
    return outcome, score, clauses


# ----------------------------------------------------------------------
#  Main loop
# ----------------------------------------------------------------------

def run(data_dir, nb_clients, host, port, timeout, metrics_out):
    print(BANNER, flush=True)
    _, _, bias_file = load_kbpath(data_dir)
    settings = Settings(bias_file, None, None)
    stats = Stats(log_best_programs=settings.info)
    solver = ClingoSolver(settings)
    grounder = ClingoGrounder()
    constrainer = Constrain()
    tester = FederatedTester(settings)  # used only for structural checks, never sees examples

    store = connect(host, port)
    print(f"[server] connected to store {host}:{port}, waiting for {nb_clients} clients", flush=True)

    t_central = t_fed = 0.0            # wall-clock time
    c_central = c_fed = 0.0            # CPU time of this process
    best_score, best_clauses, best_round = None, None, None
    status = "exhausted"
    round_id = 0
    t0, c0 = time.perf_counter(), time.process_time()

    try:
        for size in range(1, settings.max_literals + 1):
            if status != "exhausted":
                break
            stats.update_num_literals(size)
            solver.update_number_of_literals(size)

            while True:
                if time.perf_counter() - t0 > timeout:
                    status = "timeout"
                    print(f"[server] timeout reached ({timeout}s)", flush=True)
                    break

                # GENERATE (symbolic core)
                ts, cs = time.perf_counter(), time.process_time()
                model = solver.get_model()
                if not model:
                    t_central += time.perf_counter() - ts
                    c_central += time.process_time() - cs
                    break
                program, before, min_clause = generate_program(model)
                t_central += time.perf_counter() - ts
                c_central += time.process_time() - cs

                # TEST (federated)
                ts, cs = time.perf_counter(), time.process_time()
                outcome, score, clauses = federated_test(store, program, nb_clients, round_id)
                t_fed += time.perf_counter() - ts
                c_fed += time.process_time() - cs

                print(f"[server] round {round_id}: outcome={outcome} score={score:g}  "
                      f"{' '.join(clauses)}", flush=True)

                if best_score is None or score > best_score:
                    best_score, best_clauses, best_round = score, clauses, round_id

                if outcome == ("all", "none"):
                    best_score, best_clauses, best_round = score, clauses, round_id
                    status = "solution"
                    round_id += 1
                    break

                # CONSTRAIN (symbolic core)
                ts, cs = time.perf_counter(), time.process_time()
                rules = build_rules(settings, stats, constrainer, tester,
                                    program, before, min_clause, outcome)
                rules = ground_rules(stats, grounder, solver.max_clauses, solver.max_vars, rules)
                solver.add_ground_clauses(rules)
                t_central += time.perf_counter() - ts
                c_central += time.process_time() - cs

                round_id += 1
    finally:
        # tell the clients to stop, with the final hypothesis
        try:
            publish_hypothesis(store, round_id, best_clauses or [], final=True)
            request(store, "close")
        except OSError:
            pass
        store.close()

    t_total = time.perf_counter() - t0
    c_total = time.process_time() - c0

    print("\n========== RESULT ==========", flush=True)
    print(f"status            : {status}")
    print(f"hypotheses tested : {round_id}")
    if best_clauses:
        print(f"best hypothesis (round {best_round}, score {best_score:g}):")
        for c in best_clauses:
            print(f"    {c}")
    else:
        print("no hypothesis found")
    print("\n========== TIMES ==========")
    print(f"                    wall-clock (s)   CPU (s)")
    print(f"symbolic core       {t_central:14.4f} {c_central:9.4f}")
    print(f"federated testing   {t_fed:14.4f} {c_fed:9.4f}")
    print(f"total               {t_total:14.4f} {c_total:9.4f}", flush=True)

    metrics = {
        "dataset": os.path.abspath(data_dir),
        "nb_clients": nb_clients,
        "status": status,
        "converged": status == "solution",
        "hypotheses_tested": round_id,
        "best_round": best_round,
        "best_score": best_score,
        "hypothesis": best_clauses or [],
        "wall": {"central": t_central, "federated": t_fed, "total": t_total},
        "cpu": {"central": c_central, "federated": c_fed, "total": c_total},
        "timeout": timeout,
    }
    if metrics_out:
        os.makedirs(os.path.dirname(os.path.abspath(metrics_out)), exist_ok=True)
        with open(metrics_out, "w") as f:
            json.dump(metrics, f, indent=2)
    return metrics


def main():
    global VERBOSE
    ap = argparse.ArgumentParser(description="Bach4Popper learning server")
    ap.add_argument("--data", required=True,
                    help="directory containing bias.pl (only the bias is read)")
    ap.add_argument("--clients", type=int, required=True, help="number of clients")
    ap.add_argument("--host", default="127.0.0.1", help="store host")
    ap.add_argument("--port", type=int, default=8000, help="store port")
    ap.add_argument("--timeout", type=float, default=600, help="global timeout in seconds")
    ap.add_argument("--metrics-out", default=None, help="write a JSON summary to this file")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    VERBOSE = args.verbose
    run(args.data, args.clients, args.host, args.port, args.timeout, args.metrics_out)


if __name__ == "__main__":
    main()
