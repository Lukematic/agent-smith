import re, sys
from pathlib import Path
from awino.cli import registered_command_names
doc = Path("docs/mission-audit.md").read_text(encoding="utf-8")
TAGS = {"understand", "plan", "explain", "notice", "critique", "prove", "infra", "none"}
rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([^`]+)` \| (\w+) \|", doc, re.M)}
cmds = set(registered_command_names())
skills = {p.name for p in Path("skills").iterdir() if (p / "SKILL.md").is_file()}
missing = sorted((cmds | skills) - rows.keys())
badtag = sorted(k for k, t in rows.items() if t not in TAGS)
print(f"commands {len(cmds)}, skills {len(skills)}, tagged rows {len(rows)}")
print("missing:", missing, "bad tags:", badtag)
sys.exit(1 if missing or badtag else 0)
