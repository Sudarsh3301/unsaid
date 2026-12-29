"""One engine for every product. It scores a run by 14 signals: how it differs from other runs of the same job (old versions or repeats).
It never sees a word, a tool name or the product.

A run = (changes, answer, steps, errors). changes = a set of what it changed, as any labels or hashes. Use None as changes if the run is empty or gave up.
  risk(run, others)            day 1, no labels: 0 = safe, 1 = nobody else ended like this
  risk(run, others, elsewhere) the same, and elsewhere = runs of the same job by other agents. Both groups have 1 vote
  learn(signals, wrong)        after your team confirmed about 200 runs: a small model (needs scikit-learn)

python engine.py               demo: the legal AI after its update"""

import collections, glob, json, math, os
from statistics import mean, median


def similar(a, b):
    if a[0] is None or b[0] is None:
        return 0.0
    u = len(a[0] | b[0])
    return (len(a[0] & b[0]) / u if u else 1.0) * (a[1] == b[1])


def signals(run, others):
    k = len(others)
    same = collections.Counter((o[0], o[1]) for o in others if o[0] is not None)
    top = max(same.values(), default=0)
    n = same[run[0], run[1]]
    s = [similar(run, o) for o in others]
    items = collections.Counter(i for o in others if o[0] for i in o[0])
    most = {i for i, c in items.items() if c * 2 > k}
    mine = run[0]
    log = math.log1p
    return [
        n / k,  # same result
        mean(s),
        max(s),  # similar result
        top / k,
        float(n == top and top > 0),
        len(same) / k,  # how much the others agree with each other
        mean([similar(a, b) for i, a in enumerate(others) for b in others[:i]] or [0]),
        sum(o[0] is None for o in others) / k,  # others that gave up
        len(most - mine) / max(1, len(most)),  # changes that most others made and this run did not
        sum(i not in items for i in mine) / max(1, len(mine)),  # changes that only this run made
        log(len(mine)) - median([log(len(o[0])) for o in others if o[0] is not None] or [0]),
        log(run[2]) - median(log(o[2]) for o in others),
        log(run[3]) - median(log(o[3]) for o in others),  # steps and errors
        min((items[i] / k for i in mine), default=n / k),
    ]  # its rarest change


def risk(run, others, elsewhere=()):
    r = 1 - mean((o[0] is not None and o[:2] == run[:2]) + similar(run, o) for o in others) / 2
    return (r + risk(run, elsewhere)) / 2 if elsewhere else r


def learn(X, wrong):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    a = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=500)).fit(X, wrong)
    b = HistGradientBoostingClassifier(
        max_depth=3, max_iter=150, learning_rate=0.05, l2_regularization=1.0, random_state=0
    ).fit(X, wrong)
    return lambda Z: (a.predict_proba(Z)[:, 1] + b.predict_proba(Z)[:, 1]) / 2


def legal(folder):  # -> {version: {job: run}} from the logs of the NDA agent
    out = {}
    for f in sorted(glob.glob(folder + "/runs/*.jsonl")):
        steps = collections.Counter()
        answer = {}
        for l in open(f, encoding="utf-8"):
            x = json.loads(l)
            steps[x["job"]] += 1
            if x["tool"] == "answer":
                answer[x["job"]] = x["args"][0]
        out[os.path.basename(f)[:-6]] = {j: (frozenset(), a, steps[j], 0) for j, a in answer.items()}
    return out


if __name__ == "__main__":
    N = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nda_agent")
    R = legal(N)
    key = json.load(open(N + "/key.json", encoding="utf-8"))
    new = R.pop("after_2")
    score = {j: risk(r, [v[j] for v in R.values()]) for j, r in new.items()}
    wrong = {j: r[1] != key[j]["answer"] for j, r in new.items()}
    top = sorted((j for j in score if score[j] > 0.499), key=lambda j: (-score[j], j))
    print(
        f"{len(new)} answers after the update. {sum(wrong.values())} are wrong, and no run gave an error.\nThe engine flags {len(top)}, without an answer key:"
    )
    for j in top:
        print(f"  {j}  risk {score[j]:.2f}  says {new[j][1]:7s} {'WRONG' if wrong[j] else 'right'}")
    print(
        f"{sum(wrong[j] for j in top)} of {len(top)} are wrong. By chance it would be {len(top) * sum(wrong.values()) / len(new):.0f}."
    )
