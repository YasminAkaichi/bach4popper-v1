# Changelog

## 1.1.0 (software paper version)

Same algorithm and protocol as 1.0 (COORDINATION artefact, Zenodo
10.5281/zenodo.18981901). Changes:

### Fixed
- Aggregation of client outcomes (`aggstrategy.py`) now implements the ⊕
  operator of the paper. Version 1.0 returned `none` instead of `some` when the
  first client answered `none` and another one `all` or `some`, so the result
  depended on the order of the clients and could add the wrong constraints.
- The server now publishes a final hypothesis (`prgmlen(r,final)`) when it
  stops; in 1.0 the clients never terminated.
- Clients keep the literal order chosen by the server when testing a
  hypothesis. In 1.0, clauses rebuilt from text had no mode directions and
  Popper could evaluate them in an inefficient order, hit the per-example time
  limit and report a wrong outcome.
- The time spent generating hypotheses is now counted in the symbolic-core time
  (1.0 only counted constraint building).
- `reset` on the store is now thread-safe.
- Messages are no longer truncated at 1024 bytes.
- `pkg_resources` (removed from recent setuptools) is no longer used.

### Added
- Command-line options for every process (`--data`, `--clients`, `--id`,
  `--host`, `--port`, `--timeout`, `--eval-timeout`, `--metrics-out`, `--verbose`),
  replacing values hard-coded in the scripts and the three copies
  `clipopper1/2/3.py`.
- `run_experiment.py`: runs centralized and federated Popper, evaluates on the
  full dataset and checks that both explore the same hypotheses.
- `partition.py` (replaces the notebook), `docker-compose.yml`, pinned
  dependencies, `LICENSE`, `CITATION.cff`, `external/popper/MODIFICATIONS.md`.
- `datasets/trains` (full dataset, was missing).

### Removed
- Unused code and files (old clients, test scripts, backups, duplicated data).
