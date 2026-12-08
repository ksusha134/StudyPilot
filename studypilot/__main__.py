"""Run the planner with a JSON input file and print a JSON result."""

import argparse
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from studypilot.planner import Task, create_plan


def main() -> None:
    parser = argparse.ArgumentParser(description="StudyPilot study planner")
    parser.add_argument("input", type=Path, help="JSON with tasks and availability")
    args = parser.parse_args()
    try:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        start = date.fromisoformat(raw["start"])
        availability = {
            date.fromisoformat(day): minutes
            for day, minutes in raw["availability"].items()
        }
        tasks = [
            Task(**{**item, "deadline": date.fromisoformat(item["deadline"])})
            for item in raw["tasks"]
        ]
        result = create_plan(tasks, availability, start)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(2, f"Invalid input: {exc}\n")
    print(json.dumps(asdict(result), ensure_ascii=True, indent=2, default=str))


if __name__ == "__main__":
    main()
