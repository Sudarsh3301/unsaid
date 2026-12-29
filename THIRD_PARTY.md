# Data that is not ours

**ContractNLI** (Yuta Koreeda and Christopher D. Manning, 2021; Hitachi America, Ltd. and Stanford). Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source: https://stanfordnlp.github.io/contract-nli/
We use 60 of its NDAs with 1 question each. `nda_agent/jobs.json` holds the contract text, cut into the clauses of the data set. `nda_agent/key.json` holds its answers. The logs in `nda_agent/runs` and the page data in `docs/legal.js` quote parts of the contracts.

**tau2-bench** (Sierra). Licence: MIT. Source: https://github.com/sierra-research/tau2-bench
We use its published runs. This repository holds numbers and notes made from them, not the runs.

**SkillsBench** (BenchFlow). Licence: Apache 2.0. Not copied here: `phone/skillsbench.py` downloads 3 results tables. Source: https://github.com/benchflow-ai/skillsbench

**AppWorld** (Stony Brook University NLP). Licence: Apache 2.0. The protected part (data and runs) may be shared in public only in encrypted form. Source: https://github.com/StonyBrookNLP/appworld
We use the public leaderboard runs. This repository holds only totals and code, no run, no job text.
