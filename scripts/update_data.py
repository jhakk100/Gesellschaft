"""One update command. Scheduling/UI and rule interpretation are separate work."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Rebuild from already collected, hash-checked snapshots")
    args = parser.parse_args()
    steps = []
    commands = ([] if args.offline else ["collect_sources.py"]) + ["build_db.py"]
    try:
        for script in commands:
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT,
                                    encoding="utf-8", errors="replace", capture_output=True)
            steps.append({"script": script, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
            if result.returncode:
                raise RuntimeError(script + " failed; previous active release retained")
        active = json.loads((ROOT / "data/db/active.json").read_text(encoding="utf-8"))
        status = {"status": "success", "release_id": active["release_id"], "counts": active["counts"],
                  "rule_update_status": "manual_review_required", "rag_update_status": "not_implemented"}
    except Exception as error:
        status = {"status": "failed", "error": str(error)}
    status.update(checked_at=datetime.now(timezone.utc).isoformat(), offline=args.offline, steps=steps)
    target = ROOT / "data" / "last-update.json"
    target.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in status.items() if k != "steps"}, ensure_ascii=False, indent=2))
    return 0 if status["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
