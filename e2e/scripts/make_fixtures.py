"""Create the synthetic resumes the end-to-end tests upload. Run from backend/:

    cd backend && uv run python ../e2e/scripts/make_fixtures.py

Only invented people and example.com addresses; no real personal data.
"""

import sys
from pathlib import Path

sys.path.insert(0, ".")
from tests.files import make_blank_pdf, make_pdf  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "fixtures"

RESUME = """Alex Rivera - Backend developer
Skills: Python3, SQL, Postgres, Git, REST API design, Docker, pytest
Built REST endpoints in Python and tested them with pytest.
Wrote SQL migrations for a PostgreSQL database and reviewed queries.
Packaged the service with Docker for deployment.
Have no experience with Kubernetes yet.
Hobbies: chess, cycling and bird watching.
"""


def main() -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / "synthetic-resume.pdf").write_bytes(make_pdf([RESUME]))
    (OUT / "scanned.pdf").write_bytes(make_blank_pdf(1))
    print("fixtures written")


if __name__ == "__main__":
    main()
