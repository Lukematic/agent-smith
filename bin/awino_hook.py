"""Run one hook from source: ``python awino_hook.py <event>``, payload on stdin.

No virtualenv or installed package needed. PyYAML is the one third-party
module hooks use, so a copy ships in ``src/awino/_vendor`` as the fallback.
"""

import importlib.util
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
if importlib.util.find_spec("yaml") is None:
    sys.path.append(str(SRC / "awino" / "_vendor"))

from awino.hookguard import fire  # noqa: E402

if __name__ == "__main__":
    sys.exit(fire(sys.argv[1] if len(sys.argv) > 1 else "session-start"))
