"""Print one line per trial and fail unless every expected task has exactly one trial with reward 1."""
import json, sys
from pathlib import Path

expected = Path(sys.argv[2]).read_text().split()
seen, bad = [], 0
for f in sorted(Path(sys.argv[1]).glob("*/result.json")):
    r = json.loads(f.read_text())
    task = r["task_name"].split("__")[-1]
    reward = ((r.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    error = (r.get("exception_info") or {}).get("exception_type")
    ok = reward == 1.0 and error is None
    seen.append(task)
    bad += not ok
    print("TRIAL", task, "reward", reward, "error", error)
complete = sorted(seen) == sorted(expected)
print(f"SHARD expected {len(expected)} trials {len(seen)} not passed {bad} complete {complete}")
sys.exit(bool(bad) or not complete)
