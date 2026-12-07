"""Split a Popper dataset into N client datasets for Bach4Popper.

Given datasets/NAME (bk.pl, exs.pl, bias.pl), creates datasets/NAME_part1 ..
datasets/NAME_partN. Positive and negative examples are shuffled (with a fixed
seed, for reproducibility) and dealt round-robin, so each part receives a
balanced share. bias.pl and bk.pl are copied unchanged to every part.

Note: copying the whole bk.pl to every client is the simplest setting. It is
compatible with the correctness result of the paper as long as an example's
coverage only depends on background facts about that example; splitting the
background facts per client is left to the user.

Usage:
    python3 partition.py datasets/trains --parts 3 [--seed 42] [--no-shuffle]
"""

import argparse
import os
import random
import shutil


def partition(kbpath, parts, seed=42, shuffle=True):
    kbpath = kbpath.rstrip("/")
    with open(os.path.join(kbpath, "exs.pl")) as f:
        lines = [l for l in f if l.strip()]
    pos = [l for l in lines if l.strip().startswith("pos(")]
    neg = [l for l in lines if l.strip().startswith("neg(")]
    if shuffle:
        rng = random.Random(seed)
        rng.shuffle(pos)
        rng.shuffle(neg)

    created = []
    for i in range(parts):
        part_dir = f"{kbpath}_part{i + 1}"
        os.makedirs(part_dir, exist_ok=True)
        shutil.copy(os.path.join(kbpath, "bk.pl"), os.path.join(part_dir, "bk.pl"))
        shutil.copy(os.path.join(kbpath, "bias.pl"), os.path.join(part_dir, "bias.pl"))
        p, n = pos[i::parts], neg[i::parts]
        with open(os.path.join(part_dir, "exs.pl"), "w") as f:
            f.writelines(p + n)
        print(f"{part_dir}: {len(p)} positive, {len(n)} negative examples")
        created.append(part_dir)
    return created


def main():
    ap = argparse.ArgumentParser(description="Partition a Popper dataset for Bach4Popper clients")
    ap.add_argument("dataset", help="dataset directory, e.g. datasets/trains")
    ap.add_argument("--parts", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-shuffle", action="store_true")
    args = ap.parse_args()
    partition(args.dataset, args.parts, args.seed, not args.no_shuffle)


if __name__ == "__main__":
    main()
