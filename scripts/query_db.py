"""Read-only catalog CLI, also a small reusable repository layer for a future UI."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def connect(database=None):
    if database is None:
        active = json.loads((ROOT / "data" / "db" / "active.json").read_text(encoding="utf-8"))
        database = ROOT / active["database"]
    conn = sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


def search(conn, query="", kind=None, keyword=None, limit=20, offset=0):
    if not 1 <= limit <= 200 or offset < 0:
        raise ValueError("limit must be 1..200; offset must be nonnegative")
    clauses, args = ["1=1"], []
    if query:
        clauses.append("(instr(coalesce(c.name_ko,''),?)>0 OR instr(c.entity_id,?)>0)")
        args.extend([query, query])
    if kind:
        clauses.append("c.kind=?")
        args.append(kind)
    if keyword:
        clauses.append("EXISTS(SELECT 1 FROM entity_tags t WHERE t.entity_id=c.entity_id AND t.release_id=c.release_id AND t.tag_kind='keyword' AND lower(t.tag_value)=lower(?))")
        args.append(keyword)
    where = " AND ".join(clauses)
    total = conn.execute("SELECT count(*) FROM catalog c WHERE " + where, args).fetchone()[0]
    rows = conn.execute("SELECT c.entity_id,c.kind,c.name_ko,c.verification_status FROM catalog c WHERE " + where + " ORDER BY c.entity_id LIMIT ? OFFSET ?", args + [limit, offset]).fetchall()
    return {"total": total, "offset": offset, "limit": limit, "returned": len(rows),
            "availability_status": "not_validated_by_catalog_existence", "items": [dict(row) for row in rows]}


def show(conn, entity_id):
    row = conn.execute("SELECT * FROM catalog WHERE entity_id=?", (entity_id,)).fetchone()
    if row is None:
        raise KeyError(entity_id)
    result = dict(row)
    result["body"] = json.loads(result.pop("body_json")) if row["body_json"] else None
    kind, key, release = row["kind"], row["upstream_id"], row["release_id"]
    result["texts"] = [dict(x) for x in conn.execute("SELECT t.language,t.source_id,t.name,t.description,r.locator,s.url,s.upstream_revision FROM localized_texts t JOIN raw_records r USING(record_id) JOIN source_snapshots s USING(snapshot_id) WHERE t.release_id=? AND t.kind=? AND (t.localize_id=? OR t.localize_id IN (SELECT localize_id FROM gift_upgrades WHERE release_id=? AND entity_id=?)) ORDER BY t.language,t.record_id", (release, kind, key, release, entity_id))]
    result["provenance"] = [dict(x) for x in conn.execute("SELECT o.layer,r.locator,s.source_id,s.path,s.url,s.sha256 FROM entity_observations o JOIN raw_records r USING(record_id) JOIN source_snapshots s USING(snapshot_id) WHERE o.entity_id=? AND o.release_id=?", (entity_id, release))]
    result["relations"] = [dict(x) for x in conn.execute("SELECT relation_kind,target_entity_id,details_json FROM relations WHERE source_entity_id=? AND release_id=?", (entity_id, release))]
    result["upgrades"] = [dict(x) for x in conn.execute("SELECT level,localize_id,ability_ids_json FROM gift_upgrades WHERE entity_id=? AND release_id=?", (entity_id, release))]
    result["issues"] = [dict(x) for x in conn.execute("SELECT code,severity,detail_json FROM data_issues WHERE entity_id=? AND release_id=?", (entity_id, release))]
    result["availability_status"] = "unverified; provenance and source context do not alone prove current obtainability"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("summary")
    search_cmd = sub.add_parser("search")
    search_cmd.add_argument("query", nargs="?", default="")
    search_cmd.add_argument("--kind")
    search_cmd.add_argument("--keyword")
    search_cmd.add_argument("--limit", type=int, default=20)
    search_cmd.add_argument("--offset", type=int, default=0)
    show_cmd = sub.add_parser("show")
    show_cmd.add_argument("entity_id")
    rule_cmd = sub.add_parser("rules")
    rule_cmd.add_argument("--topic")
    sub.add_parser("sources")
    args = parser.parse_args()
    with connect() as conn:
        if args.command == "summary":
            result = json.loads((ROOT / "data/db/active.json").read_text(encoding="utf-8"))
        elif args.command == "search":
            result = search(conn, args.query, args.kind, args.keyword, args.limit, args.offset)
        elif args.command == "show":
            result = show(conn, args.entity_id)
        elif args.command == "rules":
            sql = "SELECT rule_id,topic,statement_ko,value_json,verification_status,locator FROM rule_facts"
            result = [dict(x) for x in conn.execute(sql + (" WHERE topic=?" if args.topic else "") + " ORDER BY rule_id", (args.topic,) if args.topic else ())]
        else:
            result = [dict(x) for x in conn.execute("SELECT * FROM sources ORDER BY source_id")]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
