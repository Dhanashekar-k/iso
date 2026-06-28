import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from goal3.planner import Goal3Planner


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Goal 3 Step 1: Generate ISO 15118-20 attack planner JSON from user query."
    )

    parser.add_argument(
        "--query",
        required=True,
        help="User security query.",
    )

    parser.add_argument(
        "--output-dir",
        default="outputs",
        help="Directory where planner JSON will be saved.",
    )

    args = parser.parse_args()

    planner = Goal3Planner(output_dir=args.output_dir)
    plan = planner.create_plan(
        user_query=args.query,
        save=True,
    )

    print(json.dumps(plan, indent=2, ensure_ascii=False))
    print(f"\nSaved planner JSON to: {plan['_saved_path']}")


if __name__ == "__main__":
    main()
