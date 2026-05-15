import argparse
import json
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from cogs.altimit_site import AltimitSiteCog


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import linked Altimit character sheets into the Altimit site profile store."
    )
    parser.add_argument(
        "names",
        nargs="*",
        help="Optional character names to import. Defaults to every linked character sheet.",
    )
    args = parser.parse_args()

    target_names = {str(value).strip() for value in list(args.names or []) if str(value).strip()}
    cog = AltimitSiteCog(bot=None)
    results = cog.refresh_all_directory_sheet_snapshots(
        target_names={value.casefold() for value in target_names} if target_names else None,
        seed_dossier_state=True,
    )
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if not any(str(row.get("status", "")).strip().lower() == "error" for row in results) else 1


if __name__ == "__main__":
    sys.exit(main())
