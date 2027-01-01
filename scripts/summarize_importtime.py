"""Top cumulative import costs from `python -X importtime` output."""
import re
import sys

rows = []
with open(sys.argv[1], encoding="utf-8", errors="replace") as fh:
    for line in fh:
        m = re.match(r"import time:\s+(\d+) \|\s+(\d+) \| (.+)", line)
        if m:
            rows.append((int(m.group(1)), int(m.group(2)), m.group(3).strip()))
rows.sort(key=lambda r: -r[1])
print(f"{'self us':>10s} {'cum us':>10s}  module")
for self_us, cum_us, mod in rows[:30]:
    print(f"{self_us:10d} {cum_us:10d}  {mod}")
