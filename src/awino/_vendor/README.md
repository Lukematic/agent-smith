# `_vendor`

## Contents

`yaml/`: PyYAML 6.0.1, pure Python, unmodified, MIT (see `yaml/LICENSE`).

## Usage

Only `bin/awino_hook.py` uses it, and only when the running Python has no PyYAML.
Hooks must fire on a machine where no package was ever installed; the CLI uses the
PyYAML pinned in `uv.lock`.

## Format

Third-party source, copied as published.

## Stability

Replace the whole folder to upgrade. Never edit it.
