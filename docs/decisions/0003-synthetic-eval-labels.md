# 0003: Synthetic fixtures with single-author labels, reported as preliminary

**Status:** accepted

**Context.** The plan asks for 30 or more hand-labelled resumes labelled independently by two team
members, with Cohen's kappa. Real resumes cannot be used without consent, and the second labeller
is not available during this build.

**Decision.** Evaluation fixtures are synthetic. Labels are written by one author, recorded in
`labels.json` with notes, and every report that quotes them says "preliminary prototype
evaluation" and states that agreement was not measured. About a third of the cases are
paraphrased on purpose so the semantic tier has something to find.

**Consequences.** The numbers are useful as a regression baseline and for comparing the keyword
and hybrid tiers on the same data, but they must not be presented as accuracy. To remove the
caveat: add independently labelled cases from consenting students, have two people label them
without seeing each other's work, resolve disagreements, and report kappa.
