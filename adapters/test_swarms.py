"""python adapters/test_swarms.py"""
import json, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; D = Path(tempfile.mkdtemp())
def run(name, fails, judge="j", tasks=6, checks=10, extra=()):  # fails: {(task, check)}. A results folder as `src.cli score` writes it
    for t in range(tasks):
        f = D / name / "tax" / f"t{t}"; f.mkdir(parents=True)
        (f / "scores.json").write_text(json.dumps(dict(task=f"tax/t{t}", judge_model=judge, criteria_results=[dict(id=f"C-{c:03}", title=f"check {c}", verdict="fail" if (t, c) in fails else "pass", reasoning="why") for c in range(checks)] + list(extra))), encoding="utf-8-sig")
    return str(D / name)
def cli(*a): r = subprocess.run([sys.executable, str(HERE / "swarms.py"), *a], capture_output=True, text=True, encoding="utf-8"); return r.stdout + r.stderr
wide, one = {(t, 0) for t in range(6)}, {(0, c) for c in range(10)}
base, new, again, fixed = run("base", {(5, 9)}), run("new", wide), run("again", wide), run("fixed", set())
out = cli(base, new, "--again", again, "--undo", f"X={fixed}", "--undo", f"Y={again}"); assert "60 checks. 6 broke, in 6 tasks. 1 got better. Failing: 1 -> 6." in out and "Undo X: 6 of 6 come back, 0 failing" in out and "take back X." in out, out
assert "not clear yet" in cli(base, new, "--again", fixed, "--undo", f"X={fixed}")                              # luck repairs as much
cut = run("cut", one); assert "It depends on 1 task: tax/t0" in cli(base, cut, "--again", cut, "--undo", f"X={fixed}")   # 1 cut-off document is 1 witness
swap = {(t, c) for t in range(6) for c in (1, 2)}; b2 = run("b2", swap); assert "Your call" in cli(b2, new, "--again", new, "--undo", f"X={b2}")   # X also repaired 12 others
assert "different judges" in cli(base, run("other", set(), judge="k")) and "--undo needs --again" in cli(base, new, "--undo", f"X={fixed}")
short = run("short", set(), tasks=5); assert "Not scored in" in cli(base, short) and "10 checks are missing" in cli(base, new, "--again", again, "--undo", f"X={short}")
assert "Cannot find" in cli(base, "no\\such\\folder")
(D / "bad.jsonl").write_text("{"); assert "not correct JSON" in cli(base, str(D / "bad.jsonl"))
assert "Not scored in" in cli(base, short) and "no scored checks" in cli(base, tempfile.mkdtemp()) and "2 times" in cli(base, str(D))
odd = run("odd", set(), extra=[dict(title="no id", verdict="fail", reasoning="Judge error: 429"), dict(title="same", verdict="pass"), dict(title="same", verdict="fail")]); assert "6 checks left out" in cli(odd, odd) and "72 checks" in cli(odd, odd)
delta = lambda n, v: (f := D / n).write_text(json.dumps(dict(task_id="a/b", judge_model="j", criteria_results=[dict(criterion_id="C-001", type="citation", verdict=v, reasoning="é → ë")])) + "\n", encoding="utf-8") and str(f)
assert "C-001 citation" in cli(delta("a.jsonl", "PASS"), delta("b.jsonl", "FAIL")) and "no scored checks" in cli(delta("a.jsonl", "PASS"), delta("c.jsonl", "ERROR"))
print("ok")
