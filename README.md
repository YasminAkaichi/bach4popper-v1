# Bach4Popper

**Federated Inductive Logic Programming through coordination.**

Bach4Popper distributes the generate–test–constrain loop of the ILP system
[Popper](https://github.com/logic-and-learning-lab/Popper) over several data
holders. A learning server generates candidate hypotheses and learns
constraints; each client tests the hypotheses on its own private examples.
The two sides only communicate through a shared store, implemented with
**BLPy**, a Python implementation of the Linda-like coordination language
**Bach**. Clients send back symbolic outcomes only (`all`/`some`/`none` and a
score), never examples, background knowledge or confusion matrices.

Under the federated-partition assumption of the paper, Bach4Popper learns the
same hypothesis as centralized Popper. `run_experiment.py` checks this on every
run.

This repository is the version described in the Science of Computer
Programming software paper (v1.1). It is the artefact of the COORDINATION
paper "Bach4Popper: Towards Federated Inductive Logic Programming using
Coordination" (EAPLS badges *Available*, *Functional* and *Reusable*), with the
fixes and tooling listed in [CHANGELOG.md](CHANGELOG.md).

## Test it in 5 minutes (Docker)

You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
installed and running. No Python, Prolog or Popper installation is needed.

**Step 1. Get the code** and open a terminal in its folder:

```bash
git clone https://github.com/YasminAkaichi/bach4popper-v1.git
cd bach4popper-v1
```

**Step 2. Build the image** (a few minutes the first time):

```bash
docker build -t bach4popper .
```

The build ends with the line `Bach4Popper environment OK`.

**Step 3. Run the experiments** (about one minute):

```bash
docker run --rm bach4popper python3 run_experiment.py --all
```

For each dataset (Trains, Zendo), this runs centralized Popper, then
Bach4Popper with a store, a server and 3 clients, and compares them. For each
dataset you see the rule learned by both systems:

```
=== zendo1, run 1/1, 3 clients
  Bach4Popper (3 clients): solution, 194 hypotheses tested, accuracy 1.00, recall 1.00 on the full dataset
  learned rule(s):
      zendo(A) :- piece(A,D),size(D,B),small(B),contact(D,C),red(C).
  Centralized Popper: solution, 194 hypotheses tested
  learned rule(s):
      zendo(A) :- piece(A,D),size(D,B),small(B),contact(D,C),red(C).
  same hypothesis: yes, same search: yes
```

The output ends with a summary table (times vary from one machine to another):

```
| Dataset | Runs | Status   | Acc. (full) | Recall (full) | Same hyp. as Popper | Same search | ...
| trains  | 1    | solution | 1.0000      | 1.0000        | 1/1                 | 1/1         | ...
| zendo1  | 1    | solution | 1.0000      | 1.0000        | 1/1                 | 1/1         | ...

Learned rules (Bach4Popper, last run of each dataset):
- trains: f(A) :- has_car(A,B),three_wheels(B),has_car(A,C),roof_closed(C),long(C).
- zendo1: zendo(A) :- piece(A,D),size(D,B),small(B),contact(D,C),red(C).
```

**What to check:** `Status` is `solution`, accuracy and recall are `1.0000`,
both `Same hyp. as Popper` and `Same search` are `1/1`, and the two learned
rules are identical. This means that
Bach4Popper learned exactly the same hypothesis as centralized Popper, after
testing exactly the same sequence of hypotheses.

**Optional checks:**

```bash
# keep the logs of every process on your machine (in ./results)
docker run --rm -v "$PWD/results:/app/results" bach4popper python3 run_experiment.py --all

# run each role in its own container (store, server, 3 clients)
docker compose up --build --abort-on-container-exit --exit-code-from server

# unit tests of the aggregation operator
docker run --rm bach4popper python3 tests/test_aggstrategy.py
```

**If something goes wrong:** check that Docker Desktop is running, that you
are in the `bach4popper-v1` folder, and rebuild with
`docker build --no-cache -t bach4popper .`.

## Architecture

```
                 +-------------------------+
                 |  bbpopper.py            |   Bach store (BLPy server, TCP)
                 |  store / parser /       |   tell, ask, get, nask, in, reset
                 |  interpreter            |
                 +-----------+-------------+
          tell(prgm...)      |        tell(epair...)
     +-----------------------+-------------------------+
     |                       |                         |
+----+-------------+  +------+---------+       +-------+--------+
| srvpopper.py     |  | clipopper.py 1 |  ...  | clipopper.py N |
| generate (ASP)   |  | test on local  |       | test on local  |
| aggregate (+)    |  | E1+, E1-, B1   |       | EN+, EN-, BN   |
| constrain        |  +----------------+       +----------------+
| reads bias only  |
+------------------+
```

| File | Role |
|---|---|
| `bbpopper.py` | Bach coordination store (BLPy server). |
| `store.py`, `parser.py`, `grammar.py`, `grammar_tree_visitor.py`, `interpreter.py`, `data_structures.py` | BLPy: si-term store, request grammar and interpreter. |
| `srvpopper.py` | Learning server: Popper's generate and constrain phases, aggregation of client feedback. |
| `clipopper.py` | Client: tests each hypothesis on its local data. |
| `aggstrategy.py` | Aggregation operator ⊕ on outcomes and sum of scores. |
| `run_experiment.py` | Runs federated and centralized Popper and compares them (reproduces the paper's tables). |
| `partition.py` | Splits a Popper dataset into N client datasets. |
| `blcli.py` | Interactive BLPy client, to use the store on its own. |
| `external/popper/` | Popper 1.1.0 (MIT), with the changes listed in `external/popper/MODIFICATIONS.md`. |
| `datasets/` | Trains and Zendo (used in the paper) and IGGP-RPS, each with three client partitions. |

### Coordination protocol (round *r*)

| Who | Primitive | Meaning |
|---|---|---|
| server | `reset`, `tell(round(r))` | start a new round |
| server | `tell(prgmlen(r,n))`, `tell(prgm(r,i,{clause}))` | publish the hypothesis (n clauses) |
| client *k* | `ask(prgmlen(r))`, `ask(prgm(r,i))` | read the hypothesis (suspends until published) |
| client *k* | `tell(epair(r,k,Pos,Neg,Score))` | local outcome, `Pos`, `Neg` ∈ {all, some, none}, `Score` = TP+TN |
| server | `ask(epair(r,k))` for k = 1..N | collect, then aggregate with ⊕ |
| server | `tell(prgm(r,i,{…}))`, `tell(prgmlen(r,final))` | final hypothesis; clients stop |

## More Docker options

Run one dataset, or several runs per dataset:

```bash
docker run --rm -v "$PWD/results:/app/results" bach4popper \
    python3 run_experiment.py --dataset zendo1
docker run --rm -v "$PWD/results:/app/results" bach4popper \
    python3 run_experiment.py --all --runs 5
```

The summary is printed and written to `results/summary.md` and
`results/summary.csv`; logs of every process are in `results/<dataset>/run_XX/`.
IGGP-RPS is not part of the reported experiments: the bundled Popper 1.1.0 does
not find a complete and consistent hypothesis for it within a few minutes. It is
a good example of what happens when the time limit is reached (next section).

### When the time limit is reached: IGGP-RPS

When the search stops before finding a hypothesis that covers all positive and
no negative examples (here, after `--timeout` seconds), Bach4Popper returns, as
Popper does, the hypothesis with the best score (TP + TN) found so far. The
clients receive it as the final hypothesis and stop.

```bash
docker run --rm bach4popper python3 run_experiment.py --dataset iggp-rps --no-central --timeout 120
```

Output on a laptop (Docker Desktop on macOS):

```
=== iggp-rps, run 1/1, 3 clients
  Bach4Popper (3 clients): timeout, 4353 hypotheses tested, accuracy 0.92, recall 0.65 on the full dataset
  learned rule(s):
      next_score(A,B,C) :- my_true_score(A,B,D),my_succ(D,C),wins(A,B).
      next_score(A,B,C) :- wins(A,D),my_true_score(A,B,C),different(D,B).
```

`Status` is `timeout`: the returned rules cover no negative example
(accuracy 0.92) but only 65% of the positive ones. The number of hypotheses
tested within the time limit depends on the machine; `--no-central` skips the
centralized run, which would take as long again.

**One container per role** (store, server and three clients, each client
seeing only its own partition):

```bash
docker compose up --build --abort-on-container-exit --exit-code-from server
DATASET=trains docker compose up --build --abort-on-container-exit --exit-code-from server
```

## Running the processes by hand

Inside the container (`docker run --rm -it bach4popper`) or on a machine with
the dependencies below, open one terminal per process:

```bash
python3 bbpopper.py                                                 # store
python3 srvpopper.py --data datasets/zendo1 --clients 3             # server
python3 clipopper.py --id 1 --data datasets/zendo1_part1            # client 1
python3 clipopper.py --id 2 --data datasets/zendo1_part2            # client 2
python3 clipopper.py --id 3 --data datasets/zendo1_part3            # client 3
```

The processes can run on different machines: start the store with
`--host 0.0.0.0` and give the other processes `--host <store address>`.
Use `--verbose` to see every round, and `--help` for all options.

## Using your own data

1. Put a Popper dataset (`bk.pl`, `exs.pl`, `bias.pl`) in `datasets/NAME/`.
2. Split it: `python3 partition.py datasets/NAME --parts 4`.
3. Run: `python3 run_experiment.py --dataset NAME --clients 4`.

Each client directory can also be prepared by hand; the server only needs
`bias.pl`.

## Using the coordination layer alone

```bash
python3 bbpopper.py --port 8000 &
python3 blcli.py --port 8000
Bach:   tell(token(1))
Bach:   ask(token)
Bach:   in(token(2))
Bach:   get(token(1))
Bach:   close
```

## Installation without Docker

Python ≥ 3.10, SWI-Prolog 9 (`swipl` on the `PATH`), then:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install ./external/popper
python3 run_experiment.py --dataset trains
```

## Tests

```bash
python3 tests/test_aggstrategy.py      # aggregation operator: table, commutativity, associativity, order independence
python3 run_experiment.py --dataset trains   # end-to-end: federated vs centralized Popper
```

## Reproducibility notes

- Popper's search order depends on Python's hash seed. `run_experiment.py`
  gives the same `PYTHONHASHSEED` (option `--seed`, default 0) to every
  process, so federated and centralized Popper explore exactly the same
  sequence of hypotheses. With different seeds both still find a solution, but
  possibly a different one of the same size, after a different number of steps.
- Popper tests each example with a time limit (`--eval-timeout`, default
  0.1 s here, 0.001 s in Popper). With several processes on one machine, a
  1 ms limit causes spurious timeouts that change outcomes.
- Times depend on the machine; outcomes and hypotheses do not.

## Assumptions and limitations

- The number of clients is fixed at start; clients are numbered 1..N.
- The server waits for every client at each round (no fault tolerance).
- Messages travel in clear over TCP; the store trusts every connected process.
- Correctness requires the federated-partition assumption of the paper; the
  provided partitions copy the full background knowledge to every client.
- Popper's two optional per-clause pruning checks are disabled because they
  need the examples (see `external/popper/MODIFICATIONS.md`).

## Citation

If you use Bach4Popper, please cite the conference paper and, if relevant,
the exact software version:

```bibtex
@inproceedings{akaichi2026bach4popper,
  author    = {Akaichi, Yasmine and Barkallah, Manel and Jacquet, Jean-Marie
               and Linden, Isabelle and Vanhoof, Wim},
  title     = {Bach4Popper: Towards Federated Inductive Logic Programming
               using Coordination},
  booktitle = {Coordination Models and Languages (COORDINATION 2026)},
  series    = {Lecture Notes in Computer Science},
  publisher = {Springer},
  year      = {2026}
}

@software{bach4popper_v1_1_0,
  author    = {Akaichi, Yasmine and Barkallah, Manel and Jacquet, Jean-Marie
               and Linden, Isabelle and Vanhoof, Wim},
  title     = {Bach4Popper},
  version   = {1.1.0},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.24941983}
}
```

The same information is in [CITATION.cff](CITATION.cff), which GitHub uses for
its "Cite this repository" button.

## Licence

MIT (see [LICENSE](LICENSE)). Popper is © Logic and Learning lab, MIT.
