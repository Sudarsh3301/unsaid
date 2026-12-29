"""SkillsBench (benchflow, Apache-2.0): does Unsaid blame the right change on public agent runs?
  python phone/skillsbench.py          downloads 1 table (3 MB), needs no API key. The answer of a job is the verifier: pass or fail.
Design, fixed before the first run:
  A  1 real change (skill removed, or model swapped) + 1 fake change (a repeat of the new version). Wrong = the fake one gets the blame
  B  no change: old, new and both undos are repeats of the same version. Wrong = any blame
  C  2 real changes: model and skill. Unsaid sees 1 trial of each. Judge = the other 2 trials: which undo comes nearer to the old pass rate
"""
import collections, csv, io, itertools, json, os, sys, tempfile, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from unsaid import check
URL = "https://huggingface.co/datasets/benchflow/skillsbench-leaderboard/resolve/main/analysis/pr8_pr2_pr3_selected/selected_trials.csv"
F = "selected_trials.csv"
if not os.path.exists(F): urllib.request.urlretrieve(URL, F)
rows = list(csv.DictReader(open(F, encoding="utf-8")))
T = collections.defaultdict(dict)   # (harness, model, mode, slot) -> {task: pass/fail}
for r in rows:
    if r["reward"] not in ("", None): T[r["harness"], r["model"], r["mode"], int(r["trial_slot"])][r["task"]] = "pass" if float(r["reward"]) == 1 else "fail"
print("status:", collections.Counter(r["status_for_analysis"] for r in rows).most_common(8))
config = sorted({k[:3] for k in T}); full = collections.defaultdict(lambda: [{}, {}, {}])
for c in config:
    s = [T.get((*c, i), {}) for i in (1, 2, 3)]; both = set.intersection(*map(set, s)); full[c] = s
    print(*c, "| tasks with 3 trials:", len(both), "| pass:", [sum(v[t] == "pass" for t in both) for v in s])
d = tempfile.mkdtemp()
def log(c, i, tasks):
    p = os.path.join(d, "_".join(map(str, (*c, i))).replace("/", "-") + f"_{len(tasks)}.jsonl")
    if not os.path.exists(p):
        with open(p, "w") as f: f.writelines(json.dumps(dict(job=t, tool="answer", args=[full[c][i][t]])) + "\n" for t in sorted(tasks))
    return p
def jobs(*cs): return set.intersection(*(set(v) for c in cs for v in full[c]))   # a group without runs has no job
P = list(itertools.permutations(range(3)))
def tally(): return collections.Counter()
def show(name, c): n = sum(c.values()); print(f"{name}: {n} tests | " + ", ".join(f"{k} {v} ({100 * v / n:.0f}%)" for k, v in c.most_common()))
def one_change(old, new):
    out = tally(); t = jobs(old, new)
    if len(t) < 30: return out
    for a in P:
        for b in P:
            r = check(log(old, a[0], t), log(new, b[0], t), [("real", log(old, a[1], t)), ("fake", log(new, b[1], t))], again=log(new, b[2], t))
            out[r["guilty"] or ("pair" if r["together"] else "not clear")] += 1
    return out
A1, A2, B, C = tally(), tally(), tally(), tally()
off = lambda c: (c[0], c[1], next(m for m in {x[2] for x in config} if "without" in m or "no" in m)); on = lambda c: (c[0], c[1], next(m for m in {x[2] for x in config} if not ("without" in m or "no" in m)))
agents = sorted({c[:2] for c in config})
for g in agents:
    x = one_change(on(g + ("",)), off(g + ("",))); A1 += x
    print("  skill removed", g, dict(x), "tasks", len(jobs(on(g + ("",)), off(g + ("",)))))
for g, h in itertools.permutations(agents, 2):
    if g[0] == h[0]: A2 += one_change(on(g + ("",)), on(h + ("",)))
for c in config:
    t = jobs(c)
    if len(t) < 30: continue
    for a in P:   # 3 trials: old, new, and the last one as fake 1; luck and fake 2 would need 5. So: 1 fake change against no luck run, and with new again = the same trial left out
        r = check(log(c, a[0], t), log(c, a[1], t), [("fake", log(c, a[2], t))]); B[r["guilty"] and "blamed" or "not clear"] += 1
passes = lambda c, i, t: sum(full[c][i][x] == "pass" for x in t)
for g, h in itertools.permutations(agents, 2):
    if g[0] != h[0]: continue
    o, n, us, um = on(g + ("",)), off(h + ("",)), on(h + ("",)), off(g + ("",)); t = jobs(o, n, us, um)   # us: skill back. um: model back
    if len(t) < 30: continue
    for i in range(3):
        rest = [k for k in range(3) if k != i]; rate = lambda c: sum(passes(c, k, t) for k in rest)
        r = check(log(o, i, t), log(n, i, t), [("skill", log(us, i, t)), ("model", log(um, i, t))], again=log(n, rest[0], t))
        far = {"skill": abs(rate(us) - rate(o)), "model": abs(rate(um) - rate(o))}; best = min(far, key=far.get)
        C[("right" if r["guilty"] == best else "wrong") if r["guilty"] else "pair" if r["together"] else "not clear"] += 1
show("A skill removed", A1); show("A model swapped", A2); show("B nothing changed", B); show("C both changed", C)
