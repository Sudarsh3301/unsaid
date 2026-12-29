"""Does Unsaid blame the right change on public agent runs? SkillsBench (BenchFlow, Apache-2.0). Results: results/E24.md
  python phone/skillsbench.py       downloads 3 tables (7 MB) to a temporary folder, needs no API key. The answer of a job is the verifier: pass or fail.
First set: 22 agents of June 2026. Second set: other leaderboard entries, first opened after the design and the results of the first set were fixed.
  A  1 real change (the skill removed, or the model swapped) + 1 innocent change (a repeat of the new version). Wrong = the innocent one gets blame
  B  nothing changed and no repeat run. Wrong = any blame
  C  2 real changes, model and skill. Each method sees 1 trial. The judge is the other 2: which undo comes nearer to the old pass count
  D  the real cause is not a suspect: only the innocent change is tested. Wrong = any blame
Other methods: pass rates = the undo with the pass count nearest to the old one. McNemar = the undo that differs from the new version, p < 0.05, if exactly 1 does.
  No doubt = the undo that brings back most answers. This is Unsaid without its checks."""
import collections, csv, itertools, json, math, os, sys, tempfile, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from unsaid import check
BASE, tmp, MIN = "https://huggingface.co/datasets/benchflow/skillsbench-leaderboard/resolve/main/analysis/", tempfile.mkdtemp(), 30
def table(path):
    f = os.path.join(tempfile.gettempdir(), "skillsbench_" + path.replace("/", "_"))
    if not os.path.exists(f): urllib.request.urlretrieve(BASE + path, f)
    return open(f, encoding="utf-8")
runs = collections.defaultdict(lambda: collections.defaultdict(list))   # (set, harness, model, skill) -> task -> [pass or fail]
def add(group, harness, model, skill, task, reward): runs[group, harness, model, skill][task].append("pass" if float(reward) == 1 else "fail")
for r in sorted(csv.DictReader(table("pr8_pr2_pr3_selected/selected_trials.csv")), key=lambda r: int(r["trial_slot"])): r["reward"] and add("first", r["harness"], r["model"], r["mode"] == "with-skills", r["task"], r["reward"])
for r in sorted(json.load(table("paper_v1_xiangyi_completed_archive/manifest.json"))["trials"], key=lambda r: r["trial_index"]):
    if r["condition"] in ("with", "without"): add("second", r["submission"].split("-with-")[0].split("-no-")[0], r["model"], r["condition"] == "with", r["task"], r["reward"])
for r in map(json.loads, table("skillsbench/v1.1/official-selected/selected_runs.jsonl")): add("second", "openhands", r["model"], r["mode"] == "with", r["task"], r["reward"])
runs = {c: [{t: v[i] for t, v in tasks.items() if len(v) >= 3} for i in range(3)] for c, tasks in runs.items()}
def jobs(*cs): return sorted(set.intersection(*(set(runs[c][0]) if c in runs else set() for c in cs)))
def log(c, i, t):
    p = os.path.join(tmp, f"{abs(hash((c, i, *t)))}.jsonl")
    if not os.path.exists(p):
        with open(p, "w") as f: f.writelines(json.dumps(dict(job=j, tool="answer", args=[runs[c][i][j]])) + "\n" for j in t)
    return p
def mcnemar(a, b, t):
    x, y = sum(a[j] == "pass" != b[j] for j in t), sum(b[j] == "pass" != a[j] for j in t); n = x + y
    return min(1, 2 * sum(math.comb(n, k) for k in range(min(x, y) + 1)) / 2 ** n)
ORDER = list(itertools.permutations(range(3))); count = lambda v, t: sum(v[j] == "pass" for j in t)
back = lambda v, o, n, t: sum(v[j] == o[j] != n[j] for j in t); pick = lambda real, fake: "right" if real > fake else "wrong" if fake > real else "not clear"
def one_change(old, new, t, out):
    for a, b in itertools.product(ORDER, ORDER):
        (O, R), (N, F) = (runs[old][i] for i in a[:2]), (runs[new][i] for i in b[:2]); o, n, real, fake, again = log(old, a[0], t), log(new, b[0], t), log(old, a[1], t), log(new, b[1], t), log(new, b[2], t)
        out["pass rates"][pick(-abs(count(R, t) - count(O, t)), -abs(count(F, t) - count(O, t)))] += 1
        r, f = mcnemar(N, R, t) < .05, mcnemar(N, F, t) < .05; out["McNemar"][pick(r, f)] += 1
        out["no doubt"][pick(back(R, O, N, t), back(F, O, N, t))] += 1
        u = check(o, n, [("real", real), ("fake", fake)], again=again); out["Unsaid"]["right" if u["guilty"] == "real" else "wrong" if u["guilty"] or u["together"] else "not clear"] += 1
        out["D, no doubt"]["wrong" if back(F, O, N, t) else "not clear"] += 1
        out["D, Unsaid"]["wrong" if check(o, n, [("fake", fake)], again=again)["guilty"] else "not clear"] += 1
def two_changes(old, new, skill, model, t, out):   # skill, model: the version with that part put back
    for i in range(3):
        rest = [k for k in range(3) if k != i]; far = lambda c: abs(sum(count(runs[c][k], t) - count(runs[old][k], t) for k in rest)); truth = "skill" if far(skill) < far(model) else "model"
        if far(skill) == far(model): continue
        r = check(log(old, i, t), log(new, i, t), [("skill", log(skill, i, t)), ("model", log(model, i, t))], again=log(new, rest[0], t))
        out["C, Unsaid"]["not clear" if not r["guilty"] else "right" if r["guilty"] == truth else "wrong"] += 1
def show(title, out, groups):
    print(f"\n{title}: {groups} groups")
    for name, c in out.items(): n = sum(c.values()); print(f"  {name:<12} right {c['right']:>5} ({100 * c['right'] / n:.0f}%)   not clear {c['not clear']:>5}   wrong {c['wrong']:>5} ({100 * c['wrong'] / n:.1f}%)   of {n}")
new_ = lambda: collections.defaultdict(collections.Counter)
if __name__ == "__main__":
    for part in ("first", "second"):
        agents = sorted({c[1:3] for c in runs if c[0] == part}); C = lambda g, skill: (part, *g, skill); print(f"\n===== {part.upper()} SET")
        out, used = new_(), 0
        for g in agents:
            t = jobs(C(g, True), C(g, False))
            if len(t) < MIN: continue
            one = new_(); one_change(C(g, True), C(g, False), t, one); used += 1; print("  ", *g, f"| {len(t)} tasks |", dict(one["Unsaid"]))
            for k, v in one.items(): out[k] += v
        show("A, skill removed", out, used)
        out, used = new_(), 0; both, pairs = new_(), 0
        for g, h in itertools.permutations(agents, 2):
            if g[0] != h[0]: continue
            t = jobs(C(g, True), C(h, True))
            if len(t) >= MIN: one_change(C(g, True), C(h, True), t, out); used += 1
            t = jobs(C(g, True), C(h, False), C(h, True), C(g, False))
            if len(t) >= MIN: two_changes(C(g, True), C(h, False), C(h, True), C(g, False), t, both); pairs += 1
        if used: show("A, model swapped", out, used)
        if pairs: show("C, both changed", both, pairs)
        out, used = new_(), 0
        for c in runs:
            if c[0] == part and len(t := jobs(c)) >= MIN:
                used += 1
                for a in ORDER: out["B, Unsaid"]["wrong" if check(log(c, a[0], t), log(c, a[1], t), [("fake", log(c, a[2], t))])["guilty"] else "not clear"] += 1
        show("B, nothing changed, no repeat run", out, used)
