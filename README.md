![Unsaid: 15 answers changed, and the obvious suspect was innocent. 60 jobs, not 60 answers: the 24/7 QA department for companies that ship AI products.](docs/cover.png)

# Unsaid

**Your AI workflow got an update last night. Something broke? Why wait for frustrated users and angry complaints?**

Unsaid is the 24/7 QA department for companies that ship AI products. After every update, it shows what broke and which change did it. It is for the engineer who must explain why an answer changed. Legal AI is first, then support, shopping and coding agents.

**[Try it in your browser](https://sudarsh3301.github.io/unsaid/try.html)**: paste 2 lists of answers, from before and after an update. No install, and your data stays on your device.

```bash
git clone https://github.com/Sudarsh3301/unsaid
cd unsaid
python unsaid.py --demo
```

Python 3.9 or newer, nothing to install, no API key. If `python` is not found, use `python3`.

**It comes with a Claude Code skill.** Run `/plugin marketplace add Sudarsh3301/unsaid`, then `/plugin install unsaid@unsaid`. In your own project, type "test my last update with Unsaid", and Claude does the whole check for you. [How it works](#try-it).

**[Watch the film](https://youtu.be/ypNN5XkfUvg)**: 2 minutes. **[Watch a night with Unsaid](https://sudarsh3301.github.io/unsaid/night.html)**: a live control room. **[Read the story](https://sudarsh3301.github.io/unsaid/)**: 1 broken update, from alarm to cause.

`RUN → COMPARE → GROUP → UNDO → LEARN`

## The update that nobody complained about

In our demo, a legal AI got an update: a cheaper search tool, and the instruction "be quick". No errors. No complaints. The next morning, a lawyer asks: "The law forces us to disclose their information. Must we tell the other side?"

The old version says yes, clause 36. The new version says that the NDA does not say. The new version is wrong.

![One of 15 changed answers. The old version found the duty to give notice in clause 36. The new version says that the NDA does not say.](docs/changed-answers.png)

Unsaid compared 60 jobs and found 15 changed answers: 12 real breaks, 2 fixes, and 1 that was wrong both times. 13 of them are 1 problem: the AI stopped its search too early.

The cheap tool was the obvious suspect. We took it back: still 23 wrong answers, and the AI still made only 4.3 tool calls per job. The tool was innocent. Then we took back "be quick": 16 wrong answers, and 9.4 tool calls per job, almost the 9.7 from before the update. **That was the cause.**

Is it luck? Unsaid also runs the new version again and changes nothing. A change must beat that run too. If it does not, Unsaid says "not clear yet" and does not guess.

| Of the 15 changed answers | Come back |
|---|---|
| Change nothing, run again | 5 |
| Undo the search tool | 6 |
| Undo the instructions | **11** |

We tried every pair of our 4 recorded passes: 12 of 12 point to the instructions, 6 with a clear verdict and 6 with "not clear yet, look here first". It blamed the wrong change 0 times. [Test](phone/results/E22.md).

**Also on agents that we did not build.** The public SkillsBench leaderboard has runs of 15 agents with and without a skill, such as Claude Code, Codex and Gemini CLI. We gave each method the real change and an innocent one:

| Method | Skill removed: right / wrong | Model swapped: right / wrong |
|---|---|---|
| Compare pass rates | 96% / 3.3% | 74% / 17.9% |
| Statistical test (McNemar) | 78% / 0% | 24% / 3.0% |
| **Unsaid** | **91% / 0%** | **74% / 0.7%** |

The rest is "not clear yet". [Every number, and the limits](phone/results/E24.md).

![Wrong answers out of 60: before 14, after 24, undo the search tool 23, undo the instructions 16.](docs/cause.png)

## 92 of 100 alarms are real failures

![Of 100 alarms, how many are real failures? Picked at random 33, heuristics 40, ModernBERT 62, Unsaid 92.](docs/benchmark.png)

The engine compares each run with 15 others of the same job, 3 by the same model and 12 by 3 other models. It scores 50,000 runs in 5 seconds on 1 CPU core. The command itself gives the same 92 on these runs: [test](phone/results/E23.md).

| 2,196 public runs of retail and airline agents | Real, of 100 alarms | Time for 50,000 runs | API cost | Needs |
|---|---|---|---|---|
| Heuristics: errors, length, latency | 40 | not timed | $0 | labels |
| TF-IDF + logistic regression | 57 | not timed | $0 | labels |
| ModernBERT, 149M | 62 | 4.5 hours | $0 | labels, GPU |
| [Jev](https://typesafe.ai) | 83 | 2.7 hours | $13 | labels, API |
| Unsaid, repeats of 1 model | 85 | 5 seconds | $0 | 4 runs per job |
| **Unsaid, 4 models** | **92** | **5 seconds** | **$0** | 16 runs per job |
| **Unsaid + Jev** | **95** | 2.7 hours | $13 | labels, API |

On the legal agent, 24 answers were wrong. An LLM judge (Claude Sonnet) found 8, and Unsaid with Jev found 16. [Method](phone/results/E18.md), [the test with 4 models](phone/results/E21.md), [cost and speed](phone/results/E20.md).

## Zero data retention

The engine only asks if 2 runs ended the same way. A salted hash can answer that, so the logs can go.

```bash
python unsaid.py --old old.jsonl --fingerprint old.prints   # then delete old.jsonl
python unsaid.py --old old.prints --new new.jsonl --again new2.jsonl --undo "prompt=undo_prompt.jsonl"
```

222 KB of logs become 7 KB of salted hashes and step counts. The verdict is the same with and without the logs, and [the test](test_unsaid.py) checks this. Jev is optional: it sends text to an API, so leave it off for client data.

## 60 jobs, not 60 answers

A normal test set needs an expert to write every right answer. This one needs only the jobs, because your old version is the reference.

1. **Run.** After each update, you run the same jobs on the old and the new version.
2. **Compare.** Unsaid reads the logs and compares what each version said and did. A refund of 999,999 in place of 10 is a change, also when the answer is still "done".
3. **Group.** 13 changed answers become 1 problem, not 13 tickets.
4. **Undo.** Unsaid compares the old and the new setup. Each difference is a suspect: the prompt, a tool, the model. It takes back 1 at a time, runs your command, and names the change that did it. You approve the fix.
5. **Learn.** Your team confirms or rejects a flag with `--wrong J003 --right J005`. Unsaid saves 14 numbers for each run, and no text. From 200 confirmed runs on, it ranks with what your team taught it (this step needs `pip install scikit-learn`).

**Then it stays on, 24/7.** Watch mode reviews each run in the moment that it finishes, and raises an alarm when 3 jobs break in the same way:

```bash
python unsaid.py --old old.jsonl --watch live.jsonl --setup old.json new.json --run "python agent.py {setup} {out}"
```

When each job has finished once, it looks for the cause by itself.

[![A night with Unsaid: 3 AI products on a time line, an inbox, and the cause of the alarm](docs/night.png)](https://sudarsh3301.github.io/unsaid/night.html)

A customer complains? Add 1 job of that type. The set grows with your product.

| Today | With Unsaid |
|---|---|
| A customer finds the failure | Your team finds it on the day of the update |
| An engineer reads runs, one by one | The failures come in groups |
| The team blames the obvious suspect | One change is taken back, and you see the result |

**Why not an AI judge?** It gives an opinion on what your AI said, and a wrong answer can sound right. Unsaid compares what your AI did, takes back 1 change, and checks if the old answers return.

## Where is the AI?

Claude Code finds your last change, builds the test and runs it. The verdict uses no AI, on purpose: it is the same each time, it costs $0, and no model grades another model.

## The engine: 14 signals, no words

A strong model reads what your AI *said*. Unsaid looks at what it *did*. It compares each run with other runs of the same job, from your old versions or from repeats, and measures 14 differences. Did the others end the same way? What did most of them change that this one did not?

![X-ray of one phone support run. The agent fixed 3 of 4 things. The 6 other runs also turned off the VPN, so this run shows a hole. The 14 signals raise the risk from 11% to 86%. The run really failed.](docs/xray.png)

A real run. The agent fixed 3 things and stopped, with no error. All 6 other runs also turned off the VPN. The hole raises the risk from 11% to 86%, and the run really failed. [See it for legal AI and a coding agent](https://sudarsh3301.github.io/unsaid/#engine).

![The engine: logs, fingerprints, compare with 6 other runs, 14 signals, risk, your team. The answers of the team teach the 14 signals.](docs/engine.png)

**It never sees a word, a tool name or your product.** On day 1 it needs no labels: it ranks each run by how differently it ended from the others. After 200 confirmed runs, a small model on the 14 signals takes over.

| Precision on the top 10%, in % | Base rate | **Day 1, no labels** | **After 200 confirmed runs** | All runs confirmed |
|---|---|---|---|---|
| Phone support | 11 | **55** | **70** | 79 |
| Coding agents | 40 | **84** | **95** | 97 |
| Web shop | 26 | **91** | **92** | 92 |

## Who needs this

Any team that ships an AI product and changes a prompt, a tool or a model.

- **The gap:** 87% of AI teams run evals. Only 12% are very confident that they can catch a quality drop in production ([LangChain](https://langchain.com/state-of-agent-engineering), 1,106 people, 2026).
- **The size, our estimate: $54M a year.** 50,000 companies use 1 LLM monitoring tool, by its own count ([Langfuse](https://langfuse.com/handbook/chapters/customers.md)). If 36% of them are not confident either, as in the LangChain survey, that is 18,000 companies. At a [list price of $249 a month](https://www.braintrust.dev/pricing) for a tool of this kind, it is $54M.
- **The money:** Gartner expects half of all GenAI deployments to invest in LLM observability by 2028, up from 15% in 2026 ([release](https://prwire.com.au/pr/127706/gartner-predicts-explainable-ai-will-drive-llm-observability-investments-to-50-for-secure-genai-deployment-by-2028)). Braintrust raised [$80M](https://www.braintrust.dev/blog/announcing-series-b) in February 2026.
- **The start:** legal AI, where a wrong answer costs most and logs often cannot stay. 1 tracker lists [197 startups, past and present](https://newmarketpitch.com/blogs/news/legal-ai-top-startups-fundraising).

The engineer who must explain the change uses it. The head of engineering buys it.

**Do you use LangSmith or Promptfoo?** Keep them: they score free text with the judges and rules that you write. Unsaid answers the next question: which change broke it? [Shadow](https://github.com/manav8498/Shadow) traces a regression to a change in a pull request. Unsaid stays on after the release, checks each verdict against luck, and works when the logs are deleted.

## More results

**5 products, 27,000 runs, about 50 agent versions.** Legal AI, phone support, web shop, airline and coding agents.

| | Simple signals | **Unsaid** |
|---|---|---|
| Names the better of 2 versions, coding agents ([AppWorld](https://appworld.dev)) | 55% to 91% | **97%** |
| Names the better of 2 versions, phone support ([tau2-bench](https://github.com/sierra-research/tau2-bench)) | 56% to 92% | **94%** |

- **No answer key and no AI judge.** Right results repeat across versions more often than wrong ones, and 3 versions are enough to start.
- **Less to read.** On phone support, QA can skip 85% of the finished runs, and 99% of those are right.
- **A failure that was on no list.** After an update, a phone support agent asked customers to pay a bill that they never asked about: 0 of 456 runs before, 175 after. 55 of those runs passed the official test. We found it when we read the runs with AI, and then counted it with one simple rule.

## Try it

From the `unsaid` folder, with Python 3.9 or newer:

```bash
python unsaid.py --demo
```

```text
Replay: recorded runs stand in for the agent.
2 suspects: search, instructions
...
60 jobs. 15 answers changed. Tool calls for each job: 9.7 -> 5.5.
Wrong answers: 14 -> 24.
...
Change nothing, run again: 5 of 15 answers come back by luck
Undo search: 6 of 15 answers come back, 23 wrong, 4.3 tool calls for each job
Undo instructions: 11 of 15 answers come back, 16 wrong, 9.4 tool calls for each job

Verdict: take back the instructions.
```

Add `--html report.html` to get the result as 1 file for your team. It opens without a network and contains answers from your logs.

**In Claude Code.** Install the skill, open the project of your agent, and type "test my last update with Unsaid":

```text
/plugin marketplace add Sudarsh3301/unsaid
/plugin install unsaid@unsaid
```

Claude finds your last change, runs the old and the new version in a sandbox, asks before a run that costs money, and tells you what broke and which change did it. In our test on a small support agent with 3 changes at once, it found the 1 bad change and all 6 wrong refunds.

**From [Harbor](https://github.com/harbor-framework/harbor).** Unsaid reads Harbor job folders: the verifier reward is the answer, and the ATIF 1.x tool calls are the behaviour. Tested on public Terminal-Bench 2.0 runs. Agents change between identical runs, so use more than 1 attempt (`-k 5`):

```bash
python adapters/harbor.py jobs/old old        # writes old.1.jsonl, old.2.jsonl ... 1 log for each attempt
python adapters/harbor.py jobs/new new
python unsaid.py --old old.1.jsonl --new new.1.jsonl --again new.2.jsonl --undo "prompt=undo.1.jsonl"
```

**From [irys-stateful-swarms](https://github.com/dl1683/irys-stateful-swarms).** See which legal checks broke between 2 scored runs, and which setting did it. Use a new results folder for each setting, and the same judge. We tested it on the public scores of that repo, and opened [a pull request](https://github.com/dl1683/irys-stateful-swarms/pull/65) that adds this check to it:

```bash
python adapters/swarms.py results/base results/new --again results/new2 --undo "web search=results/no_search"
```

**With your own agent.** It must end each job with a short answer: yes or no, a category, or "done". Name the tools that change something with `--actions refund,send_email`, and Unsaid compares those actions too. Free text is next. You write the 2 setup files and the command that runs your agent:

```bash
python unsaid.py --old old.jsonl --new new.jsonl --setup old.json new.json --run "python agent.py {setup} {out}"
```

A setup is a short list of what your product runs with: `{"model": "...", "prompt": "v2.md"}` ([example](nda_agent/new.json)). Your command reads it, does every job, and writes the log to `{out}`. Run it in a sandbox, where your tools cannot reach real customers, and keep keys out of the setup. Add `--repeats 3` to run each test 3 times: luck then has almost no chance to blame the wrong change. Do you have the undo logs already? Use `--undo "prompt=undo_prompt.jsonl"`, and `--again new2.jsonl` for the luck check.

The tool ranks the changed answers with the engine, highest risk first. Did another model do the same jobs? Add its log with `--also other.jsonl`, and the ranking gets better. One line for each tool call: `{"job": "J001", "tool": "find", "args": ["notice"], "out": "..."}`. A tool call that failed has `"error": true`. The line with the tool `answer` holds the final answer as a short label, such as yes, no or a category.

**Did you run it on your own logs?** [Tell me what broke, or where you got stuck](https://github.com/Sudarsh3301/unsaid/issues/new?title=I+ran+it+on+my+logs). Do not paste client data.

## Data and next steps

The demo uses recorded runs: our own small legal agent on 60 public NDAs (we ran the new version 4 times: 22, 24, 17 and 25 wrong, and the story uses the second pass), and public runs of phone support and coding agents. Next: free-text answers.

Every test: [Jev and Unsaid](phone/results/E18.md), [the engine](phone/results/E17.md), [versions](phone/results/E16.md), [single runs](phone/results/E15.md), [all results](phone/results). Run them yourself (first download the data, see [phone](phone/README.md)): [engine](engine/bench.py), [versions](versions/README.md).

## Licence

Code: MIT. Data credits: [THIRD_PARTY.md](THIRD_PARTY.md).
