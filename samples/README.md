# Sample resumes

Six synthetic resumes for demonstrating SkillBridge AI without using a real one. Every person,
address and e-mail is invented. Upload one on the Analyze page and pick the role in the last column.

| File | What it shows | Best role | Coverage |
| --- | --- | --- | --- |
| `01-backend-strong.pdf` | A strong match: every skill is named, so every card has a highlighted sentence | Junior Backend Engineer | 100% |
| `02-backend-student-paraphrased.pdf` | Skills described in other words. In hybrid mode, Docker and CI/CD appear as **uncertain** with a similarity score; Testing, Agile and Linux are **potentially missing**, so you get resources, a roadmap and the what-if tool | Junior Backend Engineer | 70% (potential 77% in hybrid mode) |
| `03-data-analyst.pdf` | A different role, and a resume that fits several roles partly (compare with every role) | Data Analyst | 100% |
| `04-frontend-developer.docx` | A **Word** file (headings, bullets), not a PDF | Frontend Developer | 100% |
| `05-ml-engineer.pdf` | A near-complete match with one small gap (MLOps) | ML / AI Engineer | 97% |
| `06-needs-work.pdf` | A weak resume. Skills that are negated ("no experience with Docker") are not counted, but keywords in an interests line are: a known limit of keyword matching, shown on purpose. Also triggers a resume tip | Junior Backend Engineer | 40% |

Hybrid mode (the "uncertain" tier) needs the model: see the main README, "Hybrid mode".

## What does not work

A PDF that is only a **picture** of a resume (a screenshot, a photo, an image exported to PDF)
has no text to read, and the app says so: there is no OCR. If you cannot select a word in the PDF
with your mouse, it is a picture. Open it in Google Docs (which reads images) or export the
original document as a PDF with selectable text.

## Regenerating

```bash
cd backend && uv run python -m scripts.make_samples
```

`backend/tests/api/test_samples.py` checks the best role and coverage of each file, so the table
above stays true.
