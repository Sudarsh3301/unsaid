"""python test_unsaid.py"""
import json
from unsaid import check, lessons
R = "nda_agent/runs/"; undo = [("search tool", R + "undo_search.jsonl"), ("instructions", R + "undo_instructions.jsonl")]; key = json.load(open("nda_agent/key.json", encoding="utf-8"))
got = [check(R + "before.jsonl", R + f"after_{i}.jsonl", undo, key) for i in (1, 2, 3, 4)]
assert [r["changed"] for r in got] == [11, 15, 11, 16] and [r["wrong"] for r in got] == [[14, 22], [14, 24], [14, 17], [14, 25]]
assert [r["guilty"] for r in got] == ["instructions", "instructions", None, None]   # two clear passes, two "do not guess"
assert sorted(map(len, got[1]["groups"].values())) == [2, 13] and "J003" in got[1]["groups"]["silent"] and [u["wrong"] for u in got[1]["undo"]] == [23, 16]
kept = json.dumps(lessons(got[1])); assert "J003" not in kept and "clause" not in kept.lower()                # no job and no text stays
same = check(R + "before.jsonl", R + "before.jsonl", undo); assert same["changed"] == 0 and same["guilty"] is None
import os, tempfile
def log(*rows):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f: f.writelines(json.dumps(x) + "\n" for x in rows)
    return f.name
say = lambda job, args: dict(job=job, tool="answer", args=args)
def stops(old, new, text):
    try: check(old, new, []); raise AssertionError(text)
    except SystemExit as e: assert text in str(e)
stops(log({"id": 1}), log({"id": 1}), "not in the log format"); stops(log(say("1", "hold")), log(say("1", "high")), "not in the log format"); stops(log(say("1", ["a"])), log(say("2", ["a"])), "no job in common")
a, b = log(say("1", ["Acme Corp must pay Jane Doe 40000"])), log(say("1", ["no"])); one = check(a, b, [("x", a)])
assert "Acme" not in json.dumps(lessons(one)) and one["guilty"] is None                                       # client text never stays, 1 job is no proof
assert check(R + "before.jsonl", R + "after_2.jsonl", [("x", a)])["undo"][0]["missing"] == 60
# zero data retention: the log is gone, the verdict is the same
from unsaid import fingerprint
S = b"x" * 32; f = log(); fingerprint(R + "before.jsonl", f, S); raw = open(f).read(); assert len(raw.splitlines()) == 60 and "J003" not in raw and "silent" not in raw and "lause" not in raw
for i in (1, 2, 3, 4):
    a, b = check(R + "before.jsonl", R + f"after_{i}.jsonl", undo), check(f, R + f"after_{i}.jsonl", undo, salt=S)
    assert (a["changed"], a["guilty"], a["calls"], a["undo"], dict(a["groups"]), a["risk"]) == (b["changed"], b["guilty"], b["calls"], b["undo"], dict(b["groups"]), b["risk"])
# the engine: the day 1 risk is signals 1 and 2, and runs of other agents have 1 vote
from engine.engine import risk, signals
x, y, z = (frozenset("ab"), "", 3, 0), (frozenset("a"), "", 3, 0), (None, "", 0, 0)
for r in (x, y): s = signals(r, [x, y, z, y]); assert abs(risk(r, [x, y, z, y]) - (1 - (s[0] + s[1]) / 2)) < 1e-9
assert risk(z, [x, y, z]) == 1 and risk(x, [x]) == 0 and risk(x, [x], [z]) == .5
assert check(R + "before.jsonl", R + "after_2.jsonl", undo, also=[R + "after_1.jsonl"])["changed"] == 15
# continuous review: the same changes as the check after the update, and a broken line does not stop it
from unsaid import watch
seen, groups = watch(R + "before.jsonl", R + "after_2.jsonl", wait=0); assert seen == 60 and sorted(map(len, groups.values())) == [2, 13]
assert watch(R + "before.jsonl", log("not a run", say("J000", ["yes"]), say("new", ["x"])), wait=0)[0] == 2
# finds the suspects itself, tests each one, and never blames the wrong one
from unsaid import experiments
import shlex, sys
box = lambda: tempfile.mkdtemp(); me = shlex.quote(sys.executable.replace("\\", "/")); play = me + " nda_agent/replay.py {setup} {out}"
again, found = experiments("nda_agent/old.json", "nda_agent/new.json", play, box()); assert [n for n, _ in found] == ["search", "instructions"]
r = check(R + "before.jsonl", R + "after_2.jsonl", found, again=again); assert (r["luck"], [u["came_back"] for u in r["undo"]], r["guilty"]) == (5, [6, 11], "instructions")
all_ = [check(R + "before.jsonl", R + f"after_{i}.jsonl", found, again=R + f"after_{k}.jsonl") for i in (1, 2, 3, 4) for k in (1, 2, 3, 4) if i != k]
assert [r["guilty"] for r in all_].count("instructions") == 6 and [r["guilty"] for r in all_].count(None) == 6 and all(r["hint"] == "instructions" for r in all_)
assert check(R + "before.jsonl", R + "after_2.jsonl", found, again=found[1][1])["guilty"] is None                  # luck brings back as much: no verdict
def fails(text, *args):
    try: experiments(*args, box()); raise AssertionError(text)
    except SystemExit as e: assert text in str(e)
fails("Nothing in the setup changed", "nda_agent/new.json", "nda_agent/new.json", play); fails("your command stopped", "nda_agent/old.json", "nda_agent/new.json", me + " -c 'raise SystemExit(1)'"); fails("Cannot start", "nda_agent/old.json", "nda_agent/new.json", "no-such-program")
# a small agent that really runs: 3 changes, and only the model breaks it
d = box(); w = lambda n, x: (open(os.path.join(d, n), "w").write(x), os.path.join(d, n).replace("\\", "/"))[1]
agent = w("agent.py", '''import json, sys
s = json.load(open(sys.argv[1]))
with open(sys.argv[2], "w") as f:
    for i in range(20): print(json.dumps(dict(job=f"J{i}", tool="answer", args=["no" if s["model"] == "small" and i % 2 else "yes"])), file=f)
''')
old, new = w("old.json", '{"model": "big", "prompt": "v1"}'), w("new.json", '{"model": "small", "prompt": "v2", "tone": "warm"}'); live = [os.path.join(d, x) for x in ("old.jsonl", "new.jsonl")]
import subprocess
for s_, o in zip((old, new), live): subprocess.run([sys.executable, agent, s_, o], check=True)
again, found = experiments(old, new, f"{me} {shlex.quote(agent)} {{setup}} {{out}}", box()); r = check(*live, found, again=again)
assert [n for n, _ in found] == ["model", "prompt", "tone"] and (r["changed"], r["luck"], r["guilty"]) == (10, 0, "model")
# 2 changes that only fail together: name both. If each one repairs other jobs, do not
def two(blocked):
    d = box(); f = os.path.join(d, "a.py").replace("\\", "/"); p = lambda n: os.path.join(d, n).replace("\\", "/")
    open(f, "w").write("import json, sys\ns = json.load(open(sys.argv[1])); a, b = s['a'], s['b']\nwith open(sys.argv[2], 'w') as o:\n    for i in range(12): print(json.dumps(dict(job=f'T{i}', tool='answer', args=['blocked' if " + blocked + " else 'done'])), file=o)\n")
    for n, s in ("old", {"a": 0, "b": 0}), ("new", {"a": 1, "b": 1}): json.dump(s, open(p(n + ".json"), "w")); subprocess.run([sys.executable, f, p(n + ".json"), p(n + ".jsonl")], check=True)
    again, found = experiments(p("old.json"), p("new.json"), f"{me} {shlex.quote(f)} {{setup}} {{out}}", box()); return check(p("old.jsonl"), p("new.jsonl"), found, again=again)
r = two("a and b and i < 6"); assert (r["guilty"], r["together"]) == (None, ["a", "b"])
r = two("(a and i < 3) or (b and 3 <= i < 6)"); assert (r["guilty"], r["together"]) == (None, None)
assert all(r["together"] is None for r in all_)                                                                    # the 12 recorded tries: no false pair
# after an alarm, watch mode starts the tests by itself, 1 time, with every job in the log
calls = []; watch(R + "before.jsonl", R + "after_2.jsonl", wait=0, find=calls.append); assert len(calls) == 1 and len({json.loads(x)["job"] for x in calls[0]}) == 60
calls = []; watch(R + "before.jsonl", R + "before.jsonl", wait=0, find=calls.append); assert not calls
# actions: the same answer with a wrong refund is a change, the same refund 2 times is not 1 refund, and a refund that failed is no refund
import unsaid
def did(*refunds, **more): return log(*[x for j, v in enumerate(refunds) for x in [*(dict(job=f"T{j}", tool="refund", args=a, **more) for a in v), say(f"T{j}", ["done"])]])
ten, big = [{"amount": 10}], [{"amount": 999999}]; o, n = did(*[ten] * 4), did(*[big] * 3, ten * 2); assert check(o, n, [])["changed"] == 0
unsaid.ACTIONS.add("refund"); r = check(o, n, [("x", o)], again=n); assert (r["changed"], r["guilty"], sorted(r["groups"])) == (4, "x", ["the same answer, but an extra refund", "the same answer, but refund with other values"])
assert check(did(ten), did(ten, error=True), [])["changed"] == 1 and "999999" not in json.dumps(lessons(r))
f = log(); fingerprint(o, f, S); assert "10" not in [x["did"] for x in map(json.loads, open(f))][0][0].split() and {k: len(v) for k, v in check(f, n, [], salt=S)["groups"].items()} == {k: len(v) for k, v in r["groups"].items()}
assert sorted(map(len, watch(o, n, wait=0)[1].values())) == [1, 3]; unsaid.ACTIONS.clear()
# learning: 14 numbers for each confirmed run, no text. The ranking uses them from 200 on
home = os.getcwd(); old, new = (os.path.abspath(R + x) for x in ("before.jsonl", "after_2.jsonl")); os.chdir(box())
assert check(log(say(1, ["a"])), log(say("1", ["b"])), [])["changed"] == 1                                        # a job can have a number as its name
r = check(old, new, []); unsaid.confirm(r, ["J003"], ["J005"]); raw = open(unsaid.LEARNED).read(); assert "J003" not in raw and len(json.loads(raw.split("\n")[0])["signals"]) == 14 and unsaid.ranker() is risk
try: import sklearn
except ImportError: print("scikit-learn is missing: the learned ranking is not tested")
else: open(unsaid.LEARNED, "w").writelines(json.dumps(dict(signals=r["signals"](j), wrong=int(r["risk"][j] == 0))) + "\n" for _ in range(4) for j in r["risk"]); q = check(old, new, [])["risk"]; assert q["J003"] < .5 < q["J000"]   # taught the opposite: it follows the team
os.chdir(home)
# noise: with nothing to find, 3 suspects and 20 jobs, it names one in less than 5 of 100 tries (3 repeats: never)
import random
def noise(repeats):
    g = random.Random(1); one = lambda: log(*(say(str(j), ["no" if g.random() < .2 else "yes"]) for j in range(20))); many = lambda: [one() for _ in range(repeats)]
    return sum(check(one(), one(), [(n, many()) for n in "abc"], again=many())["guilty"] is not None for _ in range(100))
assert noise(1) < 5 and noise(3) == 0
# the page: view() has the changed jobs only, and --html is 1 file that no log text can break
import re
from unsaid import html, view
page = lambda path: json.loads(re.search(r'(?s)<script id="data" type="application/json">(.*?)</script>', open(path, encoding="utf-8").read())[1])
E2 = "docs/example/"; example = view(check(E2 + "old.jsonl", E2 + "new.jsonl", [(n, E2 + f"undo_{n}.jsonl") for n in ("search", "instructions")], key, again=E2 + "again.jsonl"))
assert page("docs/try.html") == json.loads(json.dumps(example)), "docs/try.html holds an old example result"
assert (example["changed"], example["guilty"], len(example["answers"]), len(example["risk"])) == (15, "instructions", 15, 15)
def money(amount): return log(dict(job="T0", tool="refund", args=[amount]), say("T0", ["done"]), say("T1", ["SAME-CLIENT-TEXT"]))
evil = "</script><script>alert(1)</script><!--"; unsaid.ACTIONS.add("refund"); r = check(money("10"), money(evil), []); unsaid.ACTIONS.clear()
f = log(); html(r, f); raw = open(f, encoding="utf-8").read()
assert evil not in raw and raw.count("</script>") == 2 and page(f)["answers"]["T0"]["new"]["actions"] == [f'refund ["{evil}"]'] and page(f)["report"]
assert "SAME-CLIENT-TEXT" not in raw and not any(x in raw for x in ('<link', 'googleapis', 'type="file"', '<form', 'connect-src'))
# 3 traps that looked like an all-clear: a typo in --actions, a verdict with no luck check, and free text as the answer
import subprocess, sys
def cli(*args): return subprocess.run([sys.executable, "unsaid.py", *args], capture_output=True, text=True, encoding="utf-8").stdout
assert "no log line has the tool refnd" in cli("--old", money("10"), "--new", money("999"), "--actions", "refnd")
undone = ("--old", E2 + "old.jsonl", "--new", E2 + "new.jsonl", "--undo", f"instructions={E2}undo_instructions.jsonl")
assert "Not tested against luck" in cli(*undone) and "Not tested against luck" not in cli(*undone, "--again", E2 + "again.jsonl")
prose = lambda v: log(*(say(f"T{n}", [f"Version {v} explains job {n} in its own words"]) for n in range(12)))
assert "End each job with a short label" in cli("--old", prose(1), "--new", prose(2))
print("ok")
