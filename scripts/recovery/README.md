# Recovery tools

One-off tools from the 0.8.1 recovery, kept out of the installed package. Nothing in `awino` imports them.

## Contents

- `cutover.py` - journaled, restartable `.smith` to `.awino` cutover.
- `baseline.py` - repo-resident baseline capture (commit identity, diff, per-file sha256).

## Usage

Run `python scripts/recovery/baseline.py [--out PATH]` from the repository root. `cutover.py` is exercised by `tests/test_recovery_cutover.py`, which imports it from this directory.

## Format

Plain Python 3.12 modules using the `awino` package as a library; output is JSON.

## Stability

Frozen. They are not part of the wheel and are not extended; delete them once the recovery is closed out.
