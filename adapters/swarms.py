"""Two scored runs of irys-stateful-swarms: which checks broke, in which task, and which setting did it?
  python adapters/swarms.py BASE NEW [--again RUN ...] [--undo NAME=RUN ...]
A RUN is a results folder with scores.json files, or a DELTA scores .jsonl file.
--again: NEW, run again with nothing changed. --undo: NEW with 1 setting taken back. Repeat both for more runs."""
import argparse, collections, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from unsaid import check

def load(path):  # -> {(task, check): (verdict, title, reason)}, judges
    p, C, judges, tasks, bad = Path(path), {}, set(), set(), 0
    if not p.exists(): sys.exit(f"Cannot find {path}")
    try: rows = [json.loads(s) for s in ([f.read_text(encoding="utf-8-sig") for f in sorted(p.rglob("scores.json"))] if p.is_dir() else p.read_text(encoding="utf-8-sig").split("\n")) if s.strip()]
    except ValueError as e: sys.exit(f"{path}: not correct JSON: {e}")
    for r in rows:
        task = isinstance(r, dict) and (r.get("task") or r.get("task_id"))
        if not task or not isinstance(r.get("criteria_results"), list): sys.exit(f"{path}: no task or no criteria_results. Give a results folder after `python -m src.cli score`, or a DELTA scores .jsonl")
        if task in tasks: sys.exit(f"{path} has {task} 2 times. Give 1 run at a time")
        tasks.add(task); judges.add(r.get("judge_model")); seen = collections.Counter()
        for i, c in enumerate(r["criteria_results"]):
            v, why, name = str(c.get("verdict")).lower(), str(c.get("reasoning") or ""), str(c.get("criterion_id") or c.get("id") or c.get("title") or f"check {i + 1}")
            seen[name] += 1   # counted before a check is left out, so a name means the same check in each run
            if v not in ("pass", "fail") or why.startswith("Judge error"): bad += 1; continue  # the judge failed, not the swarm
            C[task, name + f" #{seen[name]}" * (seen[name] > 1)] = v, str(c.get("title") or c.get("type") or ""), " ".join(why.split())
    if not C: sys.exit(f"{path}: no scored checks. Score this run first")
    if bad: print(f"{path}: {bad} checks left out, the judge gave no verdict")
    return C, judges - {None}

def decide(keys, base, new, again, undo):  # Unsaid's own rule, on the checks that BASE passed: a check that got better is no damage
    with tempfile.TemporaryDirectory() as d:
        def log(run):
            with tempfile.NamedTemporaryFile("w", dir=d, delete=False, encoding="utf-8") as f: f.writelines(json.dumps(dict(job="::".join(k), tool="answer", args=[run[k][0]])) + "\n" for k in keys if base[k][0] == "pass")
            return f.name
        return check(log(base), log(new), [(n, [log(u) for u in us]) for n, us in undo.items()], again=[log(a) for a in again])

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("base"); p.add_argument("new"); p.add_argument("--again", action="append", default=[]); p.add_argument("--undo", action="append", default=[], metavar="NAME=RUN"); a = p.parse_args()
    if any("=" not in u for u in a.undo): p.error("--undo needs NAME=RUN")
    if a.undo and not a.again: p.error("--undo needs --again: checks also come back by luck")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace"); judges, runs = set(), []
    def get(path): C, j = load(path); judges.update(j); runs.append((path, C)); return C
    base, new, again, undo = get(a.base), get(a.new), [get(x) for x in a.again], collections.defaultdict(list)
    for name, path in (u.split("=", 1) for u in a.undo): undo[name].append(get(path))
    if len(judges) > 1: sys.exit(f"These runs have different judges: {', '.join(sorted(judges))}. Score them with the same --judge-model")
    for path, R in runs[1:]:
        lost = sorted({t for t, _ in base} - {t for t, _ in R})
        if lost: print(f"Not scored in {path}: {', '.join(lost)}")
    both = [k for k in base if k in new]
    if not both: sys.exit("The 2 runs have no check in common")
    broke = [k for k in both if (base[k][0], new[k][0]) == ("pass", "fail")]; better = sum((base[k][0], new[k][0]) == ("fail", "pass") for k in both); fails = lambda R, keys: sum(R[k][0] == "fail" for k in keys)
    T = collections.Counter(t for t, _ in broke)
    print(f"{len({t for t, _ in both})} tasks, {len(both)} checks. {len(broke)} broke, in {len(T)} tasks. {better} got better. Failing: {fails(base, both)} -> {fails(new, both)}.")
    for t, n in sorted(T.items(), key=lambda x: (-x[1], x[0])):
        print(f"\n{t}: {n} broke")
        for c in [c for u, c in broke if u == t][:5]: title = new[t, c][1]; print(f"  {c}{(' ' + title) * (title not in ('', c))}: {new[t, c][2][:160]}")
        if n > 5: print(f"  and {n - 5} more")
    if not a.undo or not broke: return
    # the verdict compares the same checks in every run: a check that a run lacks would look like less luck, or less harm
    keys = [k for k in both if all(k in R for _, R in runs)]; broke = [k for k in broke if k in set(keys)]; print()
    if len(keys) < len(both): print(f"{len(both) - len(keys)} checks are missing in a repeat or undo run. The rest of this uses the other {len(keys)}.")
    if not broke: print("Verdict: not clear yet. No broken check is in every run."); return
    r = decide(keys, base, new, again, undo); guilty = r["guilty"]; left = {n: sum(fails(u, keys) for u in us) / len(us) for n, us in undo.items()}
    print(f"Change nothing, run again: {r['luck']} of {len(broke)} come back by luck")
    for u in r["undo"]: print(f"Undo {u['change']}: {u['came_back']} of {len(broke)} come back, {left[u['change']]:g} failing")
    why = "not clear yet. Do not guess, run more tasks or repeats"
    if guilty:  # 1 cut-off document can break 30 checks: the verdict must hold without the task that carries it most
        top = max(T, key=lambda t: sum(u[k][0] == "pass" for u in undo[guilty] for k in broke if k[0] == t)); rest = [k for k in keys if k[0] != top]
        if not any(k[0] != top for k in broke) or decide(rest, base, new, again, undo)["guilty"] != guilty: guilty, why = None, f"not clear yet. It depends on 1 task: {top}"
        elif left[guilty] >= fails(new, keys): guilty, why = None, f"{guilty} broke these checks, but it repairs as many others. Your call"
    print(f"\nVerdict: {'take back ' + guilty if guilty else why}.")

if __name__ == "__main__": main()
