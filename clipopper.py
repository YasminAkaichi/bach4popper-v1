"""CliPopper: a Bach4Popper client (one per data holder).

A client owns a local dataset (bk.pl, exs.pl, bias.pl). At each round it
reads the hypothesis published on the Bach store, tests it on its local
examples with Popper's tester, and tells back only symbolic feedback:
    epair(round, client_id, PositiveOutcome, NegativeOutcome, Score)
with outcomes in {all, some, none} and Score = TP + TN.
No example, no background knowledge and no confusion matrix leaves the client.

Usage:
    python3 clipopper.py --id 1 --data datasets/zendo1_part1 [--host 127.0.0.1] [--port 8000]
                         [--eval-timeout 0.1] [--verbose]
"""

import argparse
import re
import socket
import sys
import time
import traceback
from contextlib import contextmanager

from popper.core import Clause, Literal
from popper.loop import decide_outcome, calc_score
from popper.tester import Tester
from popper.util import Settings, load_kbpath

BUFSIZE = 65536
VERBOSE = False

BANNER = r"""
 __ .   .__
/  `|*  [__) _ ._ ._  _ ._.
\__.||  |   (_)[_)[_)(/,[
               |  |
"""


def log(msg):
    if VERBOSE:
        print(msg, flush=True)


def request(sock, msg):
    sock.send(msg.encode("utf-8"))
    return sock.recv(BUFSIZE).decode("utf-8").strip()


def connect(host, port, retries=50):
    for _ in range(retries):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect((host, port))
            return s
        except ConnectionRefusedError:
            s.close()
            time.sleep(0.2)
    sys.exit(f"[client] cannot reach the store at {host}:{port}")


# ----------------------------------------------------------------------
#  Hypothesis reading
# ----------------------------------------------------------------------

CLAUSE_RE = re.compile(r"\{\s*(.*?)\s*\}", re.S)


def read_clause(sock, round_id, i):
    resp = request(sock, f"ask(prgm({round_id},{i}))")
    m = CLAUSE_RE.search(resp)
    if not m:
        raise ValueError(f"malformed clause from store: {resp!r}")
    rule = m.group(1).strip()
    return rule if rule.endswith(".") else rule + "."


def read_hypothesis(sock, round_id):
    """Return (clauses, is_final). Blocks until the server publishes round_id."""
    resp = request(sock, f"ask(prgmlen({round_id}))")
    m = re.search(r"prgmlen\(\s*\d+\s*,\s*(\w+)\s*\)", resp)
    if not m:
        raise ValueError(f"malformed prgmlen from store: {resp!r}")
    value = m.group(1)
    if value == "final":
        clauses, i = [], 0
        while request(sock, f"in(prgm({round_id},{i}))") == "true":
            clauses.append(read_clause(sock, round_id, i))
            i += 1
        return clauses, True
    return [read_clause(sock, round_id, i) for i in range(int(value))], False


# ----------------------------------------------------------------------
#  Local test
# ----------------------------------------------------------------------

LITERAL_RE = re.compile(r"\w+\(.*?\)")


class ReceivedOrderTester(Tester):
    """Popper tester that keeps the body literals in the order chosen by the server.

    Literals rebuilt from text carry no input/output directions, so Popper's
    Clause.to_ordered() could reorder them arbitrarily (e.g. enumerate long(C)
    before has_car(A,C)), which can exceed the per-example time limit and make
    the local outcome differ from the centralized one. The server already
    sends each clause in Popper's evaluation order, so we assert it as is.
    """

    @contextmanager
    def using(self, rules):
        heads = set()
        try:
            for head, body in rules:
                self.prolog.assertz(Clause.to_code((head, body)))
                heads.add((head.predicate, head.arity))
            yield
        finally:
            for predicate, arity in heads:
                self.prolog.retractall(f"{predicate}({','.join(['_'] * arity)})")


def to_popper_rule(rule_str):
    head_str, body_str = rule_str.rstrip(".").split(":-", 1)
    head = Literal.from_string(head_str.strip().replace(" ", ""))
    body = tuple(Literal.from_string(lit.replace(" ", "")) for lit in LITERAL_RE.findall(body_str))
    return (head, body)


def local_test(clauses, tester):
    rules = [to_popper_rule(c) for c in clauses]
    cm = tester.test(rules)
    pos, neg = decide_outcome(cm)
    return str(pos).lower(), str(neg).lower(), int(calc_score(cm)), cm


# ----------------------------------------------------------------------
#  Main loop
# ----------------------------------------------------------------------

def run(client_id, data_dir, host, port, eval_timeout):
    print(BANNER, flush=True)
    bk, ex, bias = load_kbpath(data_dir)
    settings = Settings(bias, ex, bk, eval_timeout=eval_timeout)
    tester = ReceivedOrderTester(settings)
    print(f"[client {client_id}] {data_dir}: {len(tester.pos)} positive, "
          f"{len(tester.neg)} negative examples", flush=True)

    sock = connect(host, port)
    round_id = 0
    try:
        while True:
            clauses, final = read_hypothesis(sock, round_id)
            if final:
                print(f"[client {client_id}] final hypothesis received:", flush=True)
                for c in clauses:
                    print(f"    {c}", flush=True)
                break
            pos, neg, score, cm = local_test(clauses, tester)
            log(f"[client {client_id}] round {round_id}: {' '.join(clauses)} -> "
                f"({pos},{neg}) score={score} cm={cm}")
            request(sock, f"tell(epair({round_id},{client_id},{pos},{neg},{score}))")
            round_id += 1
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            request(sock, "close")
        except OSError:
            pass
        sock.close()
    print(f"[client {client_id}] done after {round_id} rounds", flush=True)


def main():
    global VERBOSE
    ap = argparse.ArgumentParser(description="Bach4Popper client")
    ap.add_argument("--id", type=int, required=True, help="client identifier, from 1 to N")
    ap.add_argument("--data", required=True, help="local dataset directory (bk.pl, exs.pl, bias.pl)")
    ap.add_argument("--host", default="127.0.0.1", help="store host")
    ap.add_argument("--port", type=int, default=8000, help="store port")
    ap.add_argument("--eval-timeout", type=float, default=0.1,
                    help="Prolog time limit (s) for testing one example (Popper's default is 0.001; "
                         "a larger value avoids spurious timeouts when several processes share a machine)")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    VERBOSE = args.verbose
    run(args.id, args.data, args.host, args.port, args.eval_timeout)


if __name__ == "__main__":
    main()
