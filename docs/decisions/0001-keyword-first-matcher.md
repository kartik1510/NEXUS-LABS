# 0001: Keyword matcher first, semantic tier as an add-on

**Status:** accepted (from the implementation plan)

**Context.** The project needs an explainable matcher that runs on a CPU and gives an AI/ML story.

**Decision.** The default matcher is keyword-based and fully offline. An embedding model
(`BAAI/bge-small-en-v1.5`) is added in Phase C behind `MATCHER_MODE=hybrid`; it only contributes
`uncertain` skills and a separate "potential" score, never the headline coverage.

**Consequences.** Every headline number can be traced to a taxonomy alias and a resume sentence.
The semantic tier can be evaluated against the baseline on the same fixtures, and if it does not
help, the report says so. If the model cannot load, the API returns `503 model_unavailable`
instead of silently returning keyword-only results.

**Update (2026-12-10).** The semantic tier is no longer behind `MATCHER_MODE`: every analysis runs
it, and its packages are ordinary dependencies. The headline coverage is still keyword-only.
