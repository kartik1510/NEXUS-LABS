# ML evaluation

**Status: preliminary prototype evaluation.** There are 30 labelled cases, but they are synthetic
and labelled by one author, so no agreement between labellers (Cohen's kappa) could be measured.
Treat every number here as a regression baseline and as a comparison between two matchers on the
same data. Do not quote any of it as accuracy. The label file records this (`annotators: 1`,
`cohens_kappa: null`) and `make eval` prints the same warning.

## What was compared

* **Keyword tier (default).** A skill is `matched` when its name or an alias appears in the resume
  and is not negated. Fully explainable, runs offline.
* **Hybrid tier (`MATCHER_MODE=hybrid`).** The keyword tier plus an embedding search with
  `BAAI/bge-small-en-v1.5`. Every required skill the keyword tier did not find is compared with
  every resume sentence; the best sentence at or above a threshold makes the skill `uncertain`,
  with that sentence and its similarity as evidence. The headline coverage score never changes;
  the hybrid tier adds a separate, labelled "potential" score that counts uncertain skills at half
  weight.

For precision and recall, the keyword tier predicts "matched" and the hybrid tier predicts
"matched or uncertain", both against the labelled `true_skills`, micro-averaged over each role's
required skills.

## Data and procedure

* 30 synthetic resumes across six roles (`data/eval/fixtures`, labels in `labels.json`). The
  fixtures are plain text and go straight to the matcher: they bypass the PDF/DOCX parser, so
  this evaluation measures keyword matching and the semantic tier, not text extraction from real
  files (which has its own tests).
  About a third describe skills without using their keywords, or are known keyword failures.
* **Dev split (20 cases)** is used to choose the threshold. **Test split (10 cases)** was scored
  once, after the threshold was fixed. The test split is held out procedurally: it was never used
  to choose or tune anything. It is not independent in the strong sense, because the same person
  wrote and labelled every case.
* The threshold is swept from 0.60 to 0.90 in steps of 0.02. The chosen value is the one with the
  best dev F1, with ties going to the higher threshold. BGE similarity scores cluster high (most
  unrelated sentences already score 0.5 to 0.7), which is why the sweep starts at 0.60.
* Intervals are 95% percentile bootstrap intervals (2,000 resamples, seed 7) over resumes.
  The comparison uses a paired bootstrap, resampling the same resumes for both tiers.

### A design change made after looking at dev errors (disclosed)

The first dev sweep showed a systematic false positive: the sentence "Not familiar with
scikit-learn or deep learning yet." was returned as evidence *for* scikit-learn, because a negated
sentence is about as close to a skill as an affirmative one. The fix is a rule that sentences
containing one of the keyword tier's negation cues (`no`, `not`, `without`, `lack`, `never`) are
never used as semantic evidence. It was added and its effect measured on the dev split only; the
test split had not been scored. All numbers below include the rule.

## Results

### Keyword tier on all 30 cases (`make eval`)

Precision 0.977, recall 0.801, F1 0.880. Precision is high because the matcher rarely invents a
skill; recall is lower because paraphrased skills are invisible to it.

### Threshold sweep, dev split (n = 20; keyword-only dev F1 = 0.889)

| Threshold | Precision | Recall | F1 | Uncertain skills | Of which truly present |
| --- | --- | --- | --- | --- | --- |
| 0.60 | 0.607 | 0.991 | 0.753 | 88 | 19 |
| 0.64 | 0.692 | 0.982 | 0.812 | 64 | 18 |
| 0.68 | 0.812 | 0.929 | 0.867 | 33 | 12 |
| 0.70 | 0.871 | 0.902 | 0.886 | 21 | 9 |
| **0.72 (chosen)** | **0.926** | **0.893** | **0.909** | **13** | **8** |
| 0.74 | 0.933 | 0.875 | 0.903 | 10 | 6 |
| 0.76 | 0.950 | 0.857 | 0.901 | 6 | 4 |
| 0.80 | 0.969 | 0.839 | 0.900 | 2 | 2 |
| 0.84 and above | 0.968 | 0.821 | 0.889 | 0 | 0 |

Low thresholds recover almost every missed skill but flood the report with wrong ones; high
thresholds find nothing and fall back to the keyword result. The curve is flat between about 0.72
and 0.80, so the exact choice matters less than staying out of the low range.

### Held-out test split (n = 10, threshold 0.72)

| Tier | Precision | Recall | F1 | 95% CI for F1 |
| --- | --- | --- | --- | --- |
| Keyword | 1.000 | 0.750 | 0.857 | 0.609 to 1.000 |
| Hybrid | 0.950 | 0.864 | 0.905 | 0.767 to 0.980 |

Difference, hybrid minus keyword, with paired 95% intervals: precision -0.139 to 0.000, recall
0.000 to +0.286, F1 -0.034 to +0.199.

Of the 7 skills the hybrid tier marked `uncertain` on the test split, 5 were truly present.

### Plain reading

On this data the hybrid tier found more of the skills that were described without their keyword
(recall 0.75 to 0.86) at a small cost in precision (1.00 to 0.95), and its F1 point estimate is
higher (0.857 to 0.905). **But the interval for the F1 difference includes zero**, and there are
only 10 test resumes, so this does not show that hybrid is better. The dev split points the same
way by a smaller margin (0.889 to 0.909). A fair summary is: promising, small, and not yet
distinguishable from no effect. More independently labelled resumes are needed to say more.

### Latency (one full analysis: parse, match, store; 50 runs, model already loaded)

The input is one synthetic six-line, one-page PDF, so these numbers say nothing about a real
40-page resume: parsing time grows with the file. They were measured with the parser running in
the API process. Uploads are now parsed in a separate worker process (see the threat model); a
re-measurement of keyword mode through the worker gave a steady-state median of 7.3 ms against
7.4 ms in-process, so the worker costs nothing measurable per file, but the first upload after
startup waits about half a second for the worker to start.

Measured on an Intel Core i5-12500H (16 logical cores), Linux, Python 3.11.17, CPU-only PyTorch.

| Mode | Median | 95th percentile |
| --- | --- | --- |
| Keyword | 6.8 ms | 12.4 ms |
| Hybrid | 29.9 ms | 38.1 ms |

The first hybrid request after startup also pays a one-off model load (a few seconds); the API
loads it in the background at startup and reports `model` readiness on `/ready`. Skill vectors are
cached on disk under `data/cache/`.

## Known limitations

* **Keywords, not meaning.** Paraphrased skills are missed by the keyword tier; hobby lines
  ("reading about deep learning") are counted by both tiers.
* **Negation is blunt.** A cue within six tokens before a skill in the same sentence drops it
  ("Not only Python but Docker" drops Docker), and a cue placed after the skill ("Docker: none")
  is not seen. The semantic tier skips any sentence containing a cue, so it can also skip a
  sentence like "Built it without supervision".
* **Case-sensitive names** (`React`, `Express`, `Flask`, `Excel`, `pandas`) can match a
  sentence-initial English word ("React to feedback.").
* **Shadowing.** A longer multi-word skill name beats a shorter overlapping one (the longest-match
  rule): "API Design" would have hidden "REST API" inside "REST API design" until an alias was added.
* **Generic paraphrases fool the semantic tier.** "Built simple predictive models" scored close
  enough to scikit-learn to be suggested at low thresholds.
* **Label quality.** One author, synthetic text, and paraphrases written by the same person who
  designed the semantic search, so the comparison is easier than it would be on real resumes.

## Reproduce

```bash
cd backend
uv sync --extra semantic
uv run python -m scripts.download_model          # fetches BAAI/bge-small-en-v1.5 (about 130 MB)
uv run python -m scripts.compare_tiers --dev-only   # sweep only; never scores the test split
uv run python -m scripts.compare_tiers              # sweep, choose, score the test split, latency
make eval                                           # keyword regression over all 30 cases
```

Results are written to `data/eval/results/` (`sweep.json`, `comparison.json`). A test checks that
the default `SEMANTIC_THRESHOLD` equals the threshold recorded in `sweep.json`.
