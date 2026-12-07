# Changes made to Popper for Bach4Popper

This folder contains a copy of **Popper 1.1.0** (Andrew Cropper and contributors,
https://github.com/logic-and-learning-lab/Popper, MIT licence, see `LICENSE`),
taken from upstream commit `fd11f77` (18 January 2022). It is bundled so that
Bach4Popper always runs against the same Popper version.

The following changes were made. Everything else is identical to upstream.

| File | Change | Why |
|---|---|---|
| `popper/federatedtester.py` | **New file.** A tester that loads only Popper's `test.pl` (no examples, no background knowledge). | The learning server needs Popper's structural checks (redundant literals and clauses) but must never see data. |
| `popper/loop.py` (`build_rules`) | The two sub-clause checks that need the examples (`is_inconsistent` on each clause, `is_totally_incomplete` on each clause) are commented out. | They require access to the examples, which the server does not have. Bach4Popper is therefore equivalent to Popper 1.1.0 **without** these two optional pruning steps, and the centralized reference in `run_experiment.py` uses the same `build_rules`. |
| `popper/tester.py` | `is_inconsistent` and `is_totally_incomplete` commented out (consequence of the change above). | Same reason. |
| `popper/core.py` | Added `Literal.from_string`, `Literal.to_hashable`, `Clause.from_string`, `Clause.to_hashable`. | Rebuild clauses from the text exchanged through the Bach store. |
| `popper/asp.py`, `popper/tester.py`, `popper/federatedtester.py` | `pkg_resources` replaced by a path relative to the module. | `pkg_resources` is deprecated and removed from recent `setuptools`, which broke installation. Behaviour is unchanged. |
