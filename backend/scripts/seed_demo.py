"""Idempotent CLI script to seed (or reset) GTMFlow's fictional public demo environment."""

from __future__ import annotations

import sys

from app.database.session import SessionLocal
from app.modules.demo.seed import seed_demo_environment


def main() -> None:
    reset = "--reset" in sys.argv
    with SessionLocal() as db:
        summary = seed_demo_environment(db, reset=reset)
        print(f"Demo seed complete (reset={reset}): {summary}")


if __name__ == "__main__":
    main()
