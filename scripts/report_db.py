"""Write a compact, source-linked status report from the actual active DB."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    active = json.loads((ROOT / "data/db/active.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "data/source-manifest.json").read_text(encoding="utf-8"))
    with sqlite3.connect((ROOT / active["database"]).resolve().as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        report = {"reported_at": datetime.now(timezone.utc).isoformat(), **active,
                  "source_snapshots": len(manifest["snapshots"]), "source_bytes": sum(s.get("bytes", 0) for s in manifest["snapshots"]),
                  "normalized_sources": [r[0] for r in conn.execute("SELECT DISTINCT s.source_id FROM raw_records r JOIN source_snapshots s USING(snapshot_id) ORDER BY s.source_id")],
                  "source_commits": {s["source_id"]: s["revision"] for s in manifest["sources"] if s.get("revision")},
                  "missing_names": [dict(r) for r in conn.execute("SELECT entity_id,kind FROM catalog WHERE kind IN ('gift','identity','ego') AND name_ko IS NULL")],
                  "conflicts": [dict(r) for r in conn.execute("SELECT entity_id,detail_json FROM data_issues WHERE code='CONFLICTING_BASE_RECORDS'")],
                  "scope_note": "Counts are source definitions, not confirmed current playable/equippable/obtainable totals. Story, special and inherited gifts may coexist.",
                  "automatic_update_policy": "../config/update-policy.json"}
    path = ROOT / "docs/db-status.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(path), "release_id": active["release_id"], "counts": active["counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
