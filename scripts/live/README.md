# Live bench

Unit tests show a hook works when called. This shows whether it changes what the agent
does. It runs real `claude -p` sessions on small throwaway projects, with and without the
plugin, and grades them with checks the agent never sees.

## Contents

- `bench.py` - the scenarios, their hidden checks and the runner.
- `features.py` - runs every command for real, in about 25 seconds, without an AI or your usage.
- `pileup.py` - five requests in a row on one file, old version against new. Run it before
  changing the coding rules in `agents/awino.md` or `src/awino/coding.py`, and
  drop the change if the code stops working or ends longer.
- `upgrade.py` - an update on a machine full of old files.

## Usage

```bash
uv sync --frozen --no-dev
uv run python scripts/live/features.py
python3 scripts/live/bench.py /tmp/bench --arms plain,awino=$PWD --reps 2 --model haiku
python3 scripts/live/bench.py /tmp/bench --arms plain,awino=$PWD --only tiny,whatnext
```

- Needs the `claude` CLI signed in, `python3` with pytest, and `git`. It uses your Claude usage.
- Write output outside the repository. Each run leaves its project, transcript and checks there.
- Compare versions by giving each its own checkout: `--arms old=/path/a,new=/path/b`.
- Run the smaller model too: the larger one passes most scenarios with or without a harness.
- One run proves little. Repeat with `--reps` before believing a difference.

## Format

Each run writes `<scenario>-<arm>-<rep>.json` (checks, commands, replies, hook output) and
the raw transcript beside it as `.jsonl`. The project it worked on is kept under `proj/`.

## Stability

Scenarios may be added. Change a check only when it is unfair, and regrade both arms.

## upgrade.py

Rehearses `awino update` on a machine with months of old files, then asks the real Kilo which
agents it sees and whether the hooks reach the model. CI runs it on Linux and Windows. It tests
committed code, so commit first.

    python scripts/live/upgrade.py --kilo path/to/kilo
