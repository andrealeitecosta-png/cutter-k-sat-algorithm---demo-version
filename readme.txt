# Cutter Model

Reduced prototype of a sequential structural framework for k-SAT.

This repository contains Version 0 of the Cutter Model, an incomplete structural-ordering prototype for CNF formulas. The algorithm represents a CNF formula as a residual grid of literals and clauses, computes the S1/S2 decomposition of each variable column, and selects dominant poles according to residual column differential.

## Status

This is not a complete SAT solver.

The current version is a proof-of-concept implementation designed to construct SAT certificates by sequential contraction. It does not implement complete UNSAT certification, binary inextensibility detection, or trajectory blockage verification.

When the prototype encounters an obstruction, the result should be interpreted as a diagnostic outcome, such as `UNKNOWN_DIAGNOSTIC`, `CONFLICT_DIAGNOSTIC`, or `UNRESOLVED_DIAGNOSTIC`, rather than as a complete UNSAT proof.

## Method

For each variable `x`, the algorithm compares the residual incidence of `x` and `-x`.

* `S1(x)` is the more incident pole of the variable column.
* `S2(x)` is the less incident pole.
* `Delta(x) = deg(S1(x)) - deg(S2(x))`.

Equivalently:

```text
Delta(x) = |deg(x) - deg(-x)|
```

At each step, the algorithm selects `S1(x)` from the column with maximal `Delta(x)`, adds the selected literal to the Valid Set, removes satisfied clauses, cuts opposite literals from remaining clauses, and recomputes the residual grid.

## Outputs

The prototype may return:

* `SAT_DIAGNOSTIC`: all clauses were removed and a Valid Set was produced.
* `UNKNOWN_DIAGNOSTIC`: the reduced prototype encountered an obstruction.
* `CONFLICT_DIAGNOSTIC`: the reduced prototype detected a conflict during contraction.
* `UNRESOLVED_DIAGNOSTIC`: the prototype reached a fixed point without full contraction.

Only `SAT_DIAGNOSTIC` is treated as a positive SAT certificate in this reduced version.

## Installation

Install the required dependency:

```bash
pip install -r requirements.txt
```

## Usage

Place a DIMACS CNF file named `test.cnf` in the repository folder and run:

```bash
python cutter.py
```

The result will be printed in the terminal and saved as:

```text
result.json
```

## Example DIMACS Format

```text
p cnf 3 2
1 -2 3 0
-1 2 0
```

## Citation

Costa, Andréa Leite. *A Sequential Structural Framework for k-SAT: Practical Efficiency Without Backtracking*. Preprint, 2026.

## License

This code is released under the MIT License.