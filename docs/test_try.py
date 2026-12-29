"""python docs/test_try.py    Pages serves only docs/, so docs/ holds copies. This fails when a copy differs from its original."""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(here)
COPIES = {"py/unsaid.py": "unsaid.py", "py/engine/engine.py": "engine/engine.py",
          "example/old.jsonl": "nda_agent/runs/before.jsonl", "example/new.jsonl": "nda_agent/runs/after_2.jsonl",
          "example/again.jsonl": "nda_agent/runs/after_1.jsonl",   # the new version run again, as nda_agent/replay.py does
          "example/undo_search.jsonl": "nda_agent/runs/undo_search.jsonl", "example/undo_instructions.jsonl": "nda_agent/runs/undo_instructions.jsonl",
          "example/key.json": "nda_agent/key.json"}
bad = [(c, o) for c, o in COPIES.items() if open(os.path.join(here, c), "rb").read() != open(os.path.join(root, o), "rb").read()]
if bad: sys.exit("These copies differ. Refresh them from the unsaid folder:\n" + "\n".join(f"  cp {o} docs/{c}" for c, o in bad))
for n in ("old", "new", "undo_instructions", "again"):   # the lists that "Show me an example" puts in the boxes
    rows = map(json.loads, open(os.path.join(here, "example", n + ".jsonl"), encoding="utf-8"))
    want = "job,answer\n" + "".join(f"{j},{a}\n" for j, a in sorted((r["job"], r["args"][0]) for r in rows if r["tool"] == "answer"))
    if open(os.path.join(here, "example", n + ".csv"), encoding="utf-8").read() != want: sys.exit(f"example/{n}.csv does not agree with {n}.jsonl")
print("ok")
