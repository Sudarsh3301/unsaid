"""Unsaid: which answers did your last update break, and which change did it?

  python unsaid.py --demo
  python unsaid.py --old old.jsonl --new new.jsonl --setup old.json new.json --run "python agent.py {setup} {out}"
                                                                finds the suspects and tests each one. With --watch in place of --new: by itself, after an alarm
  python unsaid.py --old old.jsonl --new new.jsonl --undo "search tool=undo1.jsonl" --undo "instructions=undo2.jsonl" [--key key.json] [--save lessons.json] [--html report.html]
  python unsaid.py --old old.jsonl --watch live.jsonl           24/7: reviews each run in the moment that it finishes
  python unsaid.py --old old.jsonl --new new.jsonl --wrong J003,J004 --right J005    your team confirms: after 200 confirmed runs it ranks with what it learned
  python unsaid.py --old old.jsonl --fingerprint old.prints     then delete old.jsonl, and use --old old.prints at the next update

A log has one line for each tool call: {"job": "J001", "tool": "find", "args": [...], "out": "..."}. The line with tool "answer" holds the answer in args[0].
--actions refund,send_email names the tools that change something. Then a wrong refund counts as a change, also if the answer is still "done".
--again new2.jsonl is the new version, run again with nothing changed: what comes back by luck?
Add --also other.jsonl for the same jobs done by another agent or model: the ranking gets better.
A setup is a JSON list of what your product runs with: {"prompt": "v2.md", "model": "..."}. No keys or passwords in it. Run the command where your tools cannot reach real customers.
An undo log is the new version with one change taken back. No answer key is needed. With a key, wrong answers are counted too."""

import argparse, atexit, collections, hashlib, json, os, re, secrets, shlex, shutil, subprocess, sys, tempfile, time
from engine.engine import learn, risk, signals

HERE = os.path.dirname(os.path.abspath(__file__))

ACTIONS = set()  # the tools that change something, from --actions
LEARNED = "unsaid.learned"
ENOUGH = 200  # confirmed runs: 14 numbers each, no text. From 200 on, learning beats day 1 (phone/results/E17.md)
text = lambda v: v if isinstance(v, str) else json.dumps(v, sort_keys=True, ensure_ascii=False)
load = lambda path: json.load(open(path, encoding="utf-8-sig"))


class Runs:
    """Takes log lines. A finished job = [answer, clause, note, what it did, errors]"""

    def __init__(self):
        self.did, self.errors, self.calls, self.tools = (
            collections.defaultdict(list),
            collections.Counter(),
            collections.Counter(),
            set(),
        )

    def add(self, line):  # -> job, answer or None
        x = json.loads(line)
        j, tool, args = str(x["job"]), x["tool"], x.get("args", [])
        if tool == "answer" and not isinstance(args, list):
            raise TypeError
        self.calls[j] += 1
        self.errors[j] += bool(x.get("error"))
        if tool == "answer":
            return j, [text(v) for v in [*args, "", "", ""][:3]]
        self.tools.add(tool)
        if tool in ACTIONS and not x.get("error"):
            a = f"{tool} {text(args)}"
            n = self.did[j].count(a)
            self.did[j].append(a)
            self.did[j][-1] += f" #{n + 1}" * bool(n)  # the same refund 2 times is not 1 refund
        return j, None

    def done(self, j, answer):
        return [*answer, frozenset(self.did.pop(j, ())), self.errors.pop(j, 0)]


def read(path):
    """-> {job: [answer, clause, note, what it did, errors]} and the number of tool calls for each job"""
    answers, R = {}, Runs()
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                j, a = R.add(line)
            except (ValueError, KeyError, TypeError):
                sys.exit(
                    f'{path}: this line is not in the log format. Expected {{"job": "J001", "tool": "find", "args": ["notice"], "out": "..."}}, got: {line.strip()[:120]}'
                )
            if a:
                answers[j] = a
    if not answers:
        sys.exit(f'{path}: no line with tool "answer"')
    return {j: R.done(j, a) for j, a in answers.items()}, R.calls


def tools(paths):
    """The tool names in these logs"""
    return {json.loads(line)["tool"] for path in paths for line in open(path, encoding="utf-8-sig") if line.strip()}


end = lambda a: (a[0], a[3])  # how a run ended: the answer and the actions


def kind(o, w):  # one problem = the same new answer, or the same difference in the actions
    if o[0] != w[0]:
        return w[0]
    new, old = ({x.split(" ", 1)[0] for x in d} for d in (w[3] - o[3], o[3] - w[3]))
    return ACT + ", ".join(
        [f"{t} with other values" for t in sorted(new & old)]
        + [f"an extra {t}" for t in sorted(new - old)]
        + [f"no {t}" for t in sorted(old - new)]
    )


ACT = "the same answer, but "


def mark(text, salt):
    return hashlib.blake2b(text.encode(), key=salt, digest_size=12).hexdigest()


def salt(new=False):  # stays on your machine. Without it, nobody can test a guess against a fingerprint
    if not new and not os.path.exists("unsaid.salt"):
        sys.exit("unsaid.salt is not in this folder. Run the command in the folder where you made the fingerprints")
    if not os.path.exists("unsaid.salt"):
        open("unsaid.salt", "w").write(secrets.token_hex(32))
    return bytes.fromhex(open("unsaid.salt").read())


def fingerprint(path, out, salt):
    """Zero data retention: 1 line for each job with salted hashes, tool names and the number of steps. No text. The log can go."""
    A, c = read(path)
    with open(out, "w") as f:
        f.writelines(
            json.dumps(
                dict(
                    job=mark(j, salt),
                    result=mark(j + "|" + str(A[j][0]), salt),
                    steps=c[j],
                    did=[f"{t} {mark(j + v, salt)}" for t, v in sorted(x.split(" ", 1) for x in A[j][3])],
                    errors=A[j][4],
                )
            )
            + "\n"
            for j in A
        )


def recall(
    path, logs, salt
):  # old results from fingerprints: a result is known again only if a new run ends in the same way
    P = {x["job"]: x for x in map(json.loads, open(path))}
    O, c = {}, collections.Counter()
    for j in {j for A in logs for j in A}:
        if mark(j, salt) in P:
            x = P[mark(j, salt)]
            known = {
                f"{t} {mark(j + v, salt)}": f"{t} {v}"
                for A in logs
                if j in A
                for t, v in (y.split(" ", 1) for y in A[j][3])
            }
            O[j] = (
                next(
                    (A[j][0] for A in logs if j in A and mark(j + "|" + str(A[j][0]), salt) == x["result"]),
                    "(another answer)",
                ),
                "",
                "(the log is deleted)",
                frozenset(known.get(d, d) for d in x.get("did", ())),
                x.get("errors", 0),
            )
            c[j] = x["steps"]
    return O, c


def experiments(old, new, command, folder, repeats=1):
    """Each entry that differs between the 2 setups is 1 suspect. Runs the new setup again as it is (what comes back by luck?), and with each suspect taken back"""
    A, B = load(old), load(new)
    if not isinstance(A, dict) or not isinstance(B, dict):
        sys.exit('A setup is a list of names and values: {"prompt": "v2.md", "model": "..."}')
    names = [k for k in {**B, **A} if A.get(k) != B.get(k)]
    logs = []
    if not names:
        sys.exit("Nothing in the setup changed. Look outside it: the model of your provider, the data, or the jobs")
    print(f"{len(names)} suspect{'s' * (len(names) > 1)}: {', '.join(names)}", flush=True)
    for i, name in enumerate([None, *names]):
        s = dict(B)
        if name:
            s.pop(name, None)
            s.update({name: A[name]} if name in A else {})
        setup, out = (os.path.join(folder, f"{i}.{x}") for x in ("json", "jsonl"))
        json.dump(s, open(setup, "w", encoding="utf-8"))
        print(
            f"Test {i + 1} of {len(names) + 1}: {'take back the ' + name if name else 'change nothing, run again'}{f', {repeats} times' * (repeats > 1)}",
            flush=True,
        )
        outs = [out.replace(".jsonl", f".{n}.jsonl") for n in range(repeats)]
        for out in outs:
            try:
                ok = (
                    subprocess.run(
                        [
                            x.replace("{setup}", setup).replace("{out}", out)
                            for x in shlex.split(command.replace("\\", "/") if os.name == "nt" else command)
                        ]
                    ).returncode
                    == 0
                )
            except OSError as err:
                sys.exit(f"Cannot start your command: {err}")
            if not ok or not os.path.exists(out):
                sys.exit(f"Cannot test this setup, your command stopped: {s}")
        logs.append((name, outs))
    return logs[0][1], logs[1:]


def check(old, new, undo, key=None, salt=None, also=(), again=None):
    W, nc = read(new)
    O, oc = (
        recall(old, [W] + [read(p)[0] for p in [*[q for _, p in undo for q in many(p)], *many(again)]], salt)
        if salt
        else read(old)
    )
    jobs = sorted(set(O) & set(W))
    lost = sorted(set(O) - set(W))
    if not jobs:
        sys.exit("The old and the new log have no job in common")
    groups = collections.defaultdict(list)
    for j in jobs:
        if end(O[j]) != end(W[j]):
            groups[kind(O[j], W[j])].append(j)
    changed = [j for v in groups.values() for j in v]
    wrong = lambda A: sum(A[j][0] != key[j]["answer"] for j in jobs if j in A) if key else None
    rows, logs, same = [], [(O, oc)], {}
    fixed = lambda A: {j for j in changed if j in A and end(A[j]) == end(O[j])}
    N = [read(p) for p in many(again)]
    luck = avg([len(fixed(A)) for A, _ in N])
    for name, path in undo:
        U = [read(p) for p in many(path)]
        logs += U
        same[name] = set.intersection(*(fixed(A) for A, _ in U))
        rows.append(
            dict(
                change=name,
                came_back=avg([len(fixed(A)) for A, _ in U]),
                wrong=avg([wrong(A) for A, _ in U]) if key else None,
                calls=avg([mean(c, jobs) for _, c in U]),
                missing=max(sum(j not in A for j in jobs) for A, _ in U),
            )
        )
    # guilty = taking it back restores half of the changed answers, and 1.5 times as many as the next change and as luck, and 3 jobs more. If not: do not guess
    top = sorted(rows, key=lambda r: -r["came_back"])
    best = top[0] if top else None
    beats = lambda n, m: n * 2 >= len(changed) and n >= 1.5 * m and n >= m + 3
    clear = best and beats(best["came_back"], max(luck, *[r["came_back"] for r in top[1:]], 0))
    # together = each undo alone repairs the same jobs, at least half of the changed ones and 1.5 times luck: these changes only fail in company
    enough = lambda n: beats(n, luck)
    pair = [n for n in same if enough(len(same[n]))]
    together = (
        pair
        if again and not clear and len(pair) > 1 and enough(len(set.intersection(*(same[n] for n in pair))))
        else None
    )
    # a hint, not a verdict: only 1 undo brings the number of tool calls at least half of the way back, and luck does not
    a, b = mean(oc, jobs), mean(nc, jobs)
    way = lambda calls: (calls - b) / (a - b) if abs(a - b) > 0.2 * a else 0
    near = [r["change"] for r in rows if way(r["calls"]) >= 0.5]
    more = [read(p) for p in also]
    score, about = (
        ranker(),
        lambda j: (run(W, nc, j), [run(A, c, j) for A, c in logs if j in A], [run(A, c, j) for A, c in more if j in A]),
    )
    return dict(
        jobs=len(jobs),
        no_answer=lost,
        calls=[mean(oc, jobs), mean(nc, jobs)],
        groups=groups,
        changed=len(changed),
        wrong=[wrong(O), wrong(W)],
        undo=rows,
        luck=luck if again else None,
        hint=near[0] if len(near) == 1 and way(avg([mean(c, jobs) for _, c in N] or [b])) < 0.5 else None,
        guilty=best["change"] if clear else None,
        together=together,
        answers=(O, W),
        risk={j: score(*about(j)) for j in jobs},
        signals=lambda j: signals(about(j)[0], about(j)[1] + about(j)[2]),
    )


def ranker():
    """Day 1: how many others ended in another way. After 200 confirmed runs: the model that learned from your team"""
    L = [json.loads(l) for l in open(LEARNED)] if os.path.exists(LEARNED) else []
    y = [x["wrong"] for x in L]
    if len(L) < ENOUGH or min(sum(y), len(y) - sum(y)) < 10:
        return risk
    try:
        model = learn([x["signals"] for x in L], y)
    except ImportError:
        print("To use what your team confirmed, run: pip install scikit-learn")
        return risk
    return lambda one, others, more=(): float(model([signals(one, [*others, *more])])[0])


def confirm(r, wrong, right):
    """Your team looked at these jobs. Saves 14 numbers for each one: no job name, no text"""
    bad = [j for j in wrong + right if j not in r["risk"]]
    if bad or set(wrong) & set(right):
        sys.exit(
            f"Cannot save: {', '.join(bad) + ' not in both logs' if bad else 'a job is in --wrong and in --right'}"
        )
    with open(LEARNED, "a") as f:
        f.writelines(json.dumps(dict(signals=r["signals"](j), wrong=int(j in wrong))) + "\n" for j in wrong + right)
    n = sum(1 for _ in open(LEARNED))
    print(
        f"\nSaved {len(wrong + right)} confirmed runs, {n} in total. "
        + ("The ranking uses them." if n >= ENOUGH else f"The ranking uses them from {ENOUGH} on.")
    )


def follow(path, wait=1):  # like tail -f: every line, then wait for new ones. wait=0: stop at the end
    with open(path, encoding="utf-8") as f:
        part = ""
        while True:
            line = f.readline()
            if line:
                part += line
            elif not wait:
                return
            else:
                time.sleep(wait)
            if part.endswith("\n"):
                yield part
                part = ""


def watch(old, live, also=(), wait=1, alarm=3, find=None):
    """Continuous review. The old version and the other models are the reference, so a repeated failure never becomes normal.
    find(log) starts after an alarm, when each job has finished once"""
    O, oc = read(old)
    more = [read(p) for p in also]
    R, score, seen, open_ = Runs(), ranker(), 0, collections.defaultdict(set)
    lines = collections.defaultdict(list)
    last = {}
    for line in follow(live, wait):
        if not line.strip():
            continue
        try:
            j, done = R.add(line)
            lines[j].append(line)
        except (ValueError, KeyError, TypeError):
            print(f"skipped, not in the log format: {line.strip()[:80]}", flush=True)
            continue
        if not done:
            continue
        A, c = {j: R.done(j, done)}, {j: R.calls.pop(j)}
        seen += 1
        last[j] = lines.pop(j)
        if j not in O:
            print(f"{seen}  {j}  new job, no reference yet", flush=True)
            continue
        r = score(run(A, c, j), [run(O, oc, j)], [run(B, d, j) for B, d in more if j in B])
        new = end(A[j]) != end(O[j]) and kind(O[j], A[j])
        print(
            f"{seen}  {j}  risk {r:.2f}  {'ok' if new is False else 'CHANGED ' + (new if new.startswith(ACT) else O[j][0] + ' -> ' + new)}",
            flush=True,
        )
        if new is not False:
            g = open_[new]
            g.add(j)
            if len(g) == alarm:
                print(
                    f"ALARM  {alarm} jobs now {say(new)}: {', '.join(sorted(g))}. {'The undo tests start when each job has finished once' if find else 'Run the undo tests to find the cause'}.",
                    flush=True,
                )
        if find and set(O) <= set(last) and any(len(g) >= alarm for g in open_.values()):
            find([x for v in last.values() for x in v])
            find = None
    return seen, open_


run = lambda A, c, j: (
    A[j][3],
    A[j][0],
    c[j],
    A[j][4],
)  # what the engine compares: the actions, the result, the steps and the errors
say = lambda b: "give " + b if b.startswith(ACT) else f"say '{b}'"
many = lambda p: [] if not p else [p] if isinstance(p, str) else list(p)  # 1 log, or 1 for each repeat
avg = lambda v: (lambda m: int(m) if m == int(m) else round(m, 1))(sum(v) / max(1, len(v)))
mean = lambda c, jobs: round(sum(c[j] for j in jobs) / max(1, len(jobs)), 1)


def report(r):
    O, W = r["answers"]
    acts = sum(len(v) for b, v in r["groups"].items() if b.startswith(ACT))
    what = "results" if acts else "answers"
    note = lambda a, b: (", ".join(sorted(a[3] - b[3])) or "none of these actions") if a[0] == b[0] else a[2] or a[0]
    print(
        f"{r['jobs']} jobs. {r['changed']} {what} changed{f', {acts} of them only in what the agent did' * bool(acts)}. Tool calls for each job: {r['calls'][0]} -> {r['calls'][1]}."
    )
    if r["no_answer"]:
        print(f"The new version gave no answer for: {', '.join(r['no_answer'])}")
    if r["wrong"][0] is not None:
        print(f"Wrong answers: {r['wrong'][0]} -> {r['wrong'][1]}.")
    for b, js in sorted(r["groups"].items(), key=lambda x: -len(x[1])):
        js = sorted(js, key=lambda j: (-r["risk"][j], j))
        j = js[0]
        print(
            f"\n{len(js)} x  now {say(b)}   (highest risk first: {', '.join(js)})\n     {j} old: {note(O[j], W[j])}\n     {j} new: {note(W[j], O[j])}"
        )
    if r["undo"]:
        print()
    if r["luck"] is not None:
        print(f"Change nothing, run again: {r['luck']} of {r['changed']} {what} come back by luck")
    for u in r["undo"]:
        print(
            f"Undo {u['change']}: {u['came_back']} of {r['changed']} {what} come back"
            + (f", {u['wrong']} wrong" if u["wrong"] is not None else "")
            + f", {u['calls']} tool calls for each job"
            + (f". Warning: {u['missing']} jobs are missing in this log" if u["missing"] else "")
        )
    if r["changed"] >= 10 and len(r["groups"]) * 2 > r["changed"]:
        print(
            "\nMost changed jobs now end with different words. That is often free text, not a problem. End each job with a short label, such as yes or no."
        )
    if r["undo"] and r["luck"] is None:
        print("Not tested against luck. Run the new version again with nothing changed, and add that log with --again.")
    if r["undo"]:
        print(
            f"\nVerdict: {'take back the ' + r['guilty'] if r['guilty'] else ' and '.join(r['together']) + ' only fail together. Take back 1 of them, any one is enough' if r['together'] else 'not clear yet. Do not guess, run more test jobs or passes' + ('. Look first at the ' + r['hint'] + ': only this undo brings the tool calls back' if r['hint'] else '')}."
        )


def lessons(r):
    """What stays when the logs are deleted: counts only. No job, no question, no answer text. A label that fewer than 3 jobs share becomes "other"."""
    O, W = r["answers"]
    seen = collections.Counter(v for j in W if j in O for v in {O[j][0], W[j][0]})
    seen.update({b: len(v) for b, v in r["groups"].items() if b.startswith(ACT)})
    label = lambda v: v if seen[v] >= 3 else "other"
    return dict(
        jobs=r["jobs"],
        calls=r["calls"],
        changed=dict(collections.Counter(f"{label(O[j][0])} -> {label(b)}" for b, v in r["groups"].items() for j in v)),
        guilty=r["guilty"],
        undo=[{k: u[k] for k in ("change", "came_back")} for u in r["undo"]],
    )


def view(r):
    """The result as plain JSON, for the page. Of the logs it has the changed jobs only"""
    O, W = r["answers"]
    side = lambda a: dict(answer=a[0], clause=a[1], note=a[2], actions=sorted(a[3]))
    groups = [
        dict(now=say(b), jobs=sorted(js, key=lambda j: (-r["risk"][j], j)))
        for b, js in sorted(r["groups"].items(), key=lambda x: -len(x[1]))
    ]
    changed = [j for g in groups for j in g["jobs"]]
    return dict(
        {
            k: r[k]
            for k in ("jobs", "no_answer", "changed", "wrong", "calls", "undo", "luck", "guilty", "together", "hint")
        },
        groups=groups,
        risk={j: r["risk"][j] for j in changed},
        answers={j: dict(old=side(O[j]), new=side(W[j])) for j in changed},
    )


def html(r, out):
    """docs/try.html with this result in it: 1 file that opens without a network"""
    page = open(os.path.join(HERE, "docs", "try.html"), encoding="utf-8").read()
    page = re.sub(r"(?s)<!--live-->.*?<!--/live-->\n?", "", page)
    data = json.dumps(dict(view(r), report=time.strftime("%Y-%m-%d"))).replace(
        "<", "\\u003c"
    )  # no log text can close the script tag
    with open(out, "w", encoding="utf-8") as f:
        f.write(
            re.sub(
                r'(?s)(<script id="data" type="application/json">).*?(</script>)', lambda m: m[1] + data + m[2], page
            )
        )


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--old")
    p.add_argument("--new")
    p.add_argument("--undo", action="append", default=[], metavar="NAME=LOG")
    p.add_argument("--also", action="append", default=[], metavar="LOG")
    p.add_argument("--again", action="append", default=[], metavar="LOG")
    p.add_argument("--key")
    p.add_argument("--save")
    p.add_argument("--html", metavar="REPORT")
    p.add_argument("--actions", default="", metavar="TOOLS")
    p.add_argument("--wrong", default="", metavar="JOBS")
    p.add_argument("--right", default="", metavar="JOBS")
    p.add_argument("--repeats", type=int, default=1, metavar="N")
    p.add_argument("--setup", nargs=2, metavar=("OLD", "NEW"))
    p.add_argument("--run", metavar="COMMAND")
    p.add_argument("--watch", metavar="LIVE_LOG")
    p.add_argument("--fingerprint", metavar="OUT")
    p.add_argument("--demo", action="store_true")
    a = p.parse_args()
    jobs = lambda v: [x.strip() for x in v.split(",") if x.strip()]
    ACTIONS.update(jobs(a.actions))
    if a.demo:
        d = os.path.join(HERE, "nda_agent", "runs", "").replace("\\", "/")
        a.old, a.new, a.key = d + "before.jsonl", d + "after_2.jsonl", HERE + "/nda_agent/key.json"
        w = HERE.replace("\\", "/") + "/nda_agent/"
        a.setup = [w + "old.json", w + "new.json"]
        a.run = shlex.join([sys.executable.replace("\\", "/"), w + "replay.py", "{setup}", "{out}"])
        print("Replay: recorded runs stand in for the agent.")
    if a.fingerprint and a.old:
        fingerprint(a.old, a.fingerprint, salt(new=True))
        print(
            f"Saved {a.fingerprint}: salted hashes, tool names and step counts, no text. You can delete {a.old}. Keep unsaid.salt private."
        )
        sys.exit()
    if bool(a.setup) != bool(a.run):
        p.error("--setup needs --run, and --run needs --setup")
    tmp = tempfile.mkdtemp(prefix="unsaid")
    atexit.register(shutil.rmtree, tmp, True)
    if a.watch and a.old:

        def find(log):
            new = os.path.join(tmp, "new.jsonl")
            open(new, "w", encoding="utf-8").writelines(log)
            again, undo = experiments(*a.setup, a.run, tmp, max(1, a.repeats))
            report(check(a.old, new, undo, again=again, also=a.also))
            [os.remove(os.path.join(tmp, x)) for x in os.listdir(tmp)]

        try:
            watch(a.old, a.watch, a.also, find=find if a.setup else None)
        except KeyboardInterrupt:
            sys.exit()
    if not (a.old and a.new):
        p.error("give --old and --new, or --demo")
    if any("=" not in u for u in a.undo):
        p.error("--undo needs NAME=LOG")
    again, undo = (
        experiments(*a.setup, a.run, tmp, max(1, a.repeats))
        if a.setup
        else (a.again, [u.split("=", 1) for u in a.undo])
    )
    r = check(
        a.old, a.new, undo, load(a.key) if a.key else None, salt() if a.old.endswith(".prints") else None, a.also, again
    )
    print()
    report(r)
    unknown = sorted(
        ACTIONS - tools(p for p in (a.old, a.new) if not p.endswith(".prints"))
    )  # a typo here would hide every wrong action
    if unknown:
        print(
            f"\nWarning: no log line has the tool {' or '.join(unknown)}. Check the spelling in --actions, or wrong actions stay hidden."
        )
    if not (ACTIONS or a.demo):
        print(
            "\nDoes one of your tools change something, such as a refund or an email? Add --actions NAME. Then a wrong action counts too."
        )
    if a.wrong or a.right:
        confirm(r, jobs(a.wrong), jobs(a.right))
    if a.html:
        html(r, a.html)
        print(
            f"\nSaved the report: {a.html}\nThis file contains answers from your logs. Share it only with people who may read them."
        )
    if a.save:
        json.dump(lessons(r), open(a.save, "w", encoding="utf-8"), indent=1)
        print(f"\nSaved counts only: {a.save}")


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as e:
        sys.exit(f"Cannot find the file {e.filename}")
    except json.JSONDecodeError as e:
        sys.exit(f"A setup, key or fingerprint file is not correct JSON: {e}")
