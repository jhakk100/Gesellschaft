"""Build and validate a new versioned SQLite release; atomically switch active.json."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULESET = "md8-sisyphe-2026-11-30-research-1"


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(body):
    return hashlib.sha256(body).hexdigest()


def static_kind(path):
    path = path.replace("data_override/", "data/", 1)
    if re.match(r"data/egogift/ego-gift-.*\.json$", path):
        return "gift"
    if path.startswith("data/personality/info/personality-"):
        return "identity"
    if path.startswith("data/personality/skill/personality-skill-") or re.match(r"data/egoskill/ego-skill-", path):
        return "skill"
    if re.match(r"data/egoskill/ego-(?!skill)[0-9a-z].*\.json$", path):
        return "ego"
    if path.startswith("data/personality/passive/personality-passive-"):
        return "identity_passive"
    if path.startswith("data/personality/passive/passive"):
        return "passive"
    if path.startswith("data/floor_data/"):
        return "theme_pack"
    return None


def text_kind(path):
    name = path.rsplit("/", 1)[-1]
    if name.startswith(("KR_", "EN_")):
        name = name[3:]
    for prefix, kind in [("EGOgift", "gift"), ("Personalities", "identity"), ("Egos", "ego"),
                         ("Skills", "skill"), ("Passives", "passive"), ("Passive_Ego", "passive"),
                         ("BattleKeywords", "keyword"), ("UnitKeyword", "unit_keyword"),
                         ("Characters", "sinner"), ("MirrorDungeonTheme", "theme_pack")]:
        if name.startswith(prefix):
            return kind
    return None


def records(data):
    if isinstance(data, list):
        return data, "$"
    if isinstance(data, dict):
        for key in ("list", "dataList"):
            if isinstance(data.get(key), list):
                return data[key], "$." + key
    return [], "$"


def build(manifest_path, *, output_dir=None):
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest["required_failures"]:
        raise ValueError("Required source fetches failed; previous active release retained")
    successful = [s for s in manifest["snapshots"] if s["status"] == "ok"]
    # Validate every body BEFORE opening a candidate DB. No missing files or tampered cache.
    for s in successful:
        body = (ROOT / s["raw_path"]).read_bytes()
        if sha(body) != s["content_sha256"]:
            raise ValueError("Snapshot hash mismatch: " + s["path"])
    rulefile = ROOT / "data" / "rules" / "md8-rules.json"
    ruledata = json.loads(rulefile.read_text(encoding="utf-8"))
    policy_file = ROOT / "config" / "update-policy.json"
    policy = json.loads(policy_file.read_text(encoding="utf-8"))
    release_hash = sha(manifest_bytes + rulefile.read_bytes() + policy_file.read_bytes() + (ROOT / "db" / "schema.sql").read_bytes() + Path(__file__).read_bytes())[:16]
    release_id = "catalog-" + release_hash
    out = output_dir or ROOT / "data" / "db"
    out.mkdir(parents=True, exist_ok=True)
    target = out / (release_id + ".sqlite3")
    candidate = out / (release_id + ".building.sqlite3")
    if candidate.exists():
        raise ValueError("Existing unfinished candidate; inspect before retry: " + str(candidate))
    conn = sqlite3.connect(candidate)
    conn.row_factory = sqlite3.Row
    conn.executescript((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
    stamp = datetime.now(timezone.utc).isoformat()
    base, editorial = {}, []
    counts = Counter()

    def issue(code, eid, detail, severity="warning"):
        conn.execute("INSERT INTO data_issues(release_id,severity,code,entity_id,detail_json) VALUES(?,?,?,?,?)", (release_id, severity, code, eid, encode(detail)))

    def entity(kind, key):
        eid = kind + ":" + str(key)
        conn.execute("INSERT OR IGNORE INTO entities VALUES(?,?,?)", (eid, kind, str(key)))
        return eid

    with conn:
        conn.execute("INSERT INTO schema_migrations VALUES(1,?)", (stamp,))
        conn.execute("INSERT INTO releases VALUES(?,?,?,?,?,?)", (release_id, 1, RULESET, stamp, "catalog_ready_rules_partial", sha(manifest_bytes)))
        for source in manifest["sources"]:
            source_policy = policy["sources"][source["source_id"]]
            metadata = {**source, "update_policy": source_policy}
            conn.execute("INSERT INTO sources VALUES(?,?,?,?,?)", (source["source_id"], source["url"], source["source_type"], source.get("revision"), encode(metadata)))
        for snap in manifest["snapshots"]:
            conn.execute("INSERT INTO source_checks(source_id,checked_at,url,status,detail_json) VALUES(?,?,?,?,?)", (snap["source_id"], snap["fetched_at"], snap["url"], snap["status"], encode(snap)))
            if snap["status"] != "ok":
                continue
            sid = snap["snapshot_id"]
            conn.execute("INSERT OR IGNORE INTO source_snapshots VALUES(?,?,?,?,?,?,?,?,?)", (sid, snap["source_id"], snap["path"], snap["url"], snap.get("revision"), snap["fetched_at"], snap["content_sha256"], snap["raw_path"], snap["bytes"]))
            conn.execute("INSERT OR IGNORE INTO release_snapshots VALUES(?,?)", (release_id, sid))
            if not snap["path"].endswith(".json") or not policy["sources"][snap["source_id"]]["normalize_catalog"]:
                continue
            data = json.loads((ROOT / snap["raw_path"]).read_text(encoding="utf-8-sig"))
            path = snap["path"]
            skind = static_kind(path) if snap["source_id"] == "yeonsim" else None
            lang = "kr" if snap["source_id"] == "localization-kr" or "/kr/" in path else "en" if "/en/" in path else None
            tkind = text_kind(path) if lang else None
            rows, pointer = records(data)
            if skind and not rows:
                raise ValueError("Required static record list is empty or changed shape: " + path)
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                key = row.get("id", row.get("personalityID"))
                kind = skind or (tkind + "_text" if tkind else "unclassified")
                rid = conn.execute("INSERT INTO raw_records(snapshot_id,locator,record_kind,upstream_id,body_json) VALUES(?,?,?,?,?)", (sid, f"{pointer}[{index}]", kind, str(key) if key is not None else None, encode(row))).lastrowid
                counts["raw_records"] += 1
                if key is None:
                    if skind:
                        raise ValueError("Required static ID missing: " + path)
                    continue
                eid = entity(skind, key) if skind else None
                if skind:
                    (editorial if path.startswith("data_override/") else base.setdefault(eid, [])).append((rid, row))
                if tkind:
                    row_tkind = "character" if tkind == "sinner" and str(key) not in {str(i) for i in range(1, 13)} else tkind
                    display_name = row.get("name") or row.get("title")
                    if tkind == "identity" and row.get("title") and row.get("name"):
                        display_name = row["title"].replace("\n", " ") + " " + row["name"]
                    conn.execute("INSERT INTO localized_texts VALUES(?,?,?,?,?,?,?,?,?)", (release_id, row_tkind, str(key), lang, snap["source_id"], rid, display_name, row.get("desc") or row.get("description"), encode(row)))
                    if row_tkind in ("keyword", "unit_keyword", "sinner", "character", "passive"):
                        entity(row_tkind, key)

        for eid, observations in base.items():
            variants = {encode(row) for _, row in observations}
            conflict = len(variants) > 1
            rid, row = observations[0]
            conn.execute("INSERT INTO entity_versions VALUES(?,?,?,?,?)", (release_id, eid, None if conflict else rid, None if conflict else encode(row), "conflict" if conflict else "extracted"))
            conn.executemany("INSERT INTO entity_observations VALUES(?,?,?,'base')", [(release_id, eid, record_id) for record_id, _ in observations])
            if conflict:
                issue("CONFLICTING_BASE_RECORDS", eid, {"record_ids": [r for r, _ in observations]})
        # Editorial rows remain separate observations, with no automatic patching of game data.
        for rid, row in editorial:
            raw = conn.execute("SELECT record_kind FROM raw_records WHERE record_id=?", (rid,)).fetchone()
            eid = entity(raw[0], row["id"])
            conn.execute("INSERT OR IGNORE INTO entity_versions VALUES(?,?,NULL,NULL,'text_only')", (release_id, eid))
            conn.execute("INSERT INTO entity_observations VALUES(?,?,?,'editorial')", (release_id, eid, rid))
            issue("EDITORIAL_OVERRIDE_AVAILABLE", eid, {"record_id": rid}, "info")
        # Text-only keywords/sinners are searchable, while unavailable static details stay absent.
        conn.execute("INSERT OR IGNORE INTO entity_versions SELECT ?,entity_id,NULL,NULL,'text_only' FROM entities WHERE kind IN ('keyword','unit_keyword','sinner','character','passive')", (release_id,))

        def link(eid, kind, key, relation_kind, detail, rid):
            target_id = entity(kind, key)
            conn.execute("INSERT OR IGNORE INTO relations VALUES(?,?,?,?,?,?)", (release_id, eid, relation_kind, target_id, encode(detail), rid))
            target_version = conn.execute("SELECT verification_status FROM entity_versions WHERE release_id=? AND entity_id=?", (release_id, target_id)).fetchone()
            if not target_version:
                issue("UNRESOLVED_REFERENCE", eid, {"relation": relation_kind, "target": target_id})
            elif target_version[0] == "text_only" and kind in ("passive", "skill"):
                issue("MISSING_STATIC_DEFINITION", eid, {"relation": relation_kind, "target": target_id})

        for version in conn.execute("SELECT v.*,e.kind FROM entity_versions v JOIN entities e USING(entity_id) WHERE v.body_json IS NOT NULL").fetchall():
            eid, rid, kind = version["entity_id"], version["record_id"], version["kind"]
            row = json.loads(version["body_json"])
            tags = [("keyword", row["keyword"])] if row.get("keyword") else []
            tags += [("keyword", value) for value in row.get("skillKeywordList", [])]
            tags += [("faction", value) for value in row.get("associationList", [])]
            tags += [("tag", str(value)) for value in row.get("tag", [])]
            if kind == "gift":
                contexts = conn.execute("SELECT DISTINCT s.path FROM entity_observations o JOIN raw_records r USING(record_id) JOIN source_snapshots s USING(snapshot_id) WHERE o.entity_id=? AND o.layer='base'", (eid,)).fetchall()
                tags += [("source_file_context", p[0].rsplit("/", 1)[-1]) for p in contexts]
                for upgrade in row.get("upgradeDataList", []):
                    conn.execute("INSERT INTO gift_upgrades VALUES(?,?,?,?,?,?)", (release_id, eid, upgrade["upgradeLevel"], str(upgrade["localizeID"]), encode(upgrade.get("abilityIDList", [])), rid))
            if kind == "identity":
                link(eid, "sinner", row["characterId"], "belongs_to_sinner", {}, rid)
                for skill in row.get("attributeList", []):
                    link(eid, "skill", skill["skillId"], "attack_skill", {"count": skill["number"]}, rid)
                for skill in row.get("defenseSkillIDList", []):
                    link(eid, "skill", skill, "defense_skill", {}, rid)
            if kind == "ego":
                link(eid, "sinner", row["characterId"], "belongs_to_sinner", {}, rid)
                for field in ("awakeningSkillId", "corrosionSkillId"):
                    if field in row:
                        link(eid, "skill", row[field], field, {}, rid)
                for field in ("passiveList", "awakeningPassiveList", "synergyPassiveList"):
                    for value in row.get(field, []):
                        link(eid, "passive", value, field, {}, rid)
            if kind == "identity_passive":
                identity_id = entity("identity", row["personalityID"])
                for field in ("battlePassiveList", "supporterPassiveList"):
                    for tier in row.get(field, []):
                        for passive_id in tier.get("passiveIDList", []):
                            link(identity_id, "passive", passive_id, field, {"unlock_level": tier["level"]}, rid)
            if kind == "theme_pack":
                for field in ("egoGiftPool", "specificEgoGiftPool"):
                    for gid in row.get(field, []):
                        link(eid, "gift", gid, field, {"probability_status": "unknown", "probability": None}, rid)
            for tag_kind, value in tags:
                conn.execute("INSERT OR IGNORE INTO entity_tags VALUES(?,?,?,?,?)", (release_id, eid, tag_kind, str(value), rid))

        for raw in conn.execute("SELECT r.* FROM raw_records r JOIN source_snapshots s USING(snapshot_id) WHERE s.path='data/egogift/fusion.json'").fetchall():
            row = json.loads(raw["body_json"])
            if "result" not in row or "materials" not in row:
                raise ValueError("Fusion schema changed")
            output = entity("gift", row["result"])
            materials = [entity("gift", value) for value in row["materials"]]
            recipe_id = sha((release_id + encode(row)).encode())
            conn.execute("INSERT OR IGNORE INTO recipes VALUES(?,?,?,?,?,?,?,?)", (recipe_id, release_id, output, encode(materials), "unknown", None, "source_recipe_conditions_unverified", raw["record_id"]))

        for entry in ruledata["rules"]:
            rule = {**ruledata["defaults"], **entry}
            matches = [s for s in successful if s["source_id"] == rule["source_id"] and s["path"] == rule["source_path"]]
            if len(matches) != 1:
                raise ValueError("Missing/nonunique rule source: " + rule["source_path"])
            conn.execute("INSERT INTO rule_facts VALUES(?,?,?,?,?,?,?,?,?,?,?)", (release_id, rule["rule_id"], RULESET, rule["topic"], rule["statement_ko"], encode(rule["value"]), rule["verification_status"], rule.get("effective_from"), rule["scope"], matches[0]["snapshot_id"], rule["locator"]))
        issue("RULE_COVERAGE_PARTIAL", None, ruledata["limitations"])

    foreign_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if foreign_errors or integrity != "ok":
        conn.close()
        raise ValueError("SQLite integrity/reference checks failed")
    entity_counts = dict(conn.execute("SELECT kind,count(*) FROM catalog GROUP BY kind").fetchall())
    if any(entity_counts.get(kind, 0) < minimum for kind, minimum in {"identity": 12, "ego": 12, "gift": 100, "skill": 100, "theme_pack": 10}.items()):
        raise ValueError("Coverage unexpectedly small; previous active release retained")
    missing_names = conn.execute("SELECT count(*) FROM catalog WHERE kind IN ('identity','ego','gift') AND name_ko IS NULL").fetchone()[0]
    issues = dict(conn.execute("SELECT code,count(*) FROM data_issues GROUP BY code").fetchall())
    changes = {"previous_release_id": None, "added": [], "changed": [], "missing_from_candidate": []}
    active_path = out / "active.json"
    if active_path.exists():
        previous = json.loads(active_path.read_text(encoding="utf-8"))
        previous_database = Path(previous.get("database", ""))
        if not previous_database.is_absolute():
            previous_database = ROOT / previous_database
        if previous_database.is_file():
            with sqlite3.connect(previous_database.resolve().as_uri() + "?mode=ro", uri=True) as old:
                def signatures(db):
                    entities = {r[0]: [r[1], r[2], r[3]] for r in db.execute("SELECT entity_id,verification_status,body_json,name_ko FROM catalog")}
                    text_index = {}
                    for kind, key, lang, body in db.execute("SELECT kind,localize_id,language,body_json FROM localized_texts ORDER BY language,body_json"):
                        text_index.setdefault(kind + ":" + key, []).append((lang, key, body))
                    for eid in entities:
                        entities[eid].append(text_index.get(eid, []))
                    return {eid: sha(encode(value).encode()) for eid, value in entities.items()}
                before, after = signatures(old), signatures(conn)
                changes = {"previous_release_id": previous["release_id"], "added": sorted(after.keys() - before.keys()),
                           "changed": sorted(e for e in after.keys() & before.keys() if after[e] != before[e]),
                           "missing_from_candidate": sorted(before.keys() - after.keys())}
                core_missing = [e for e in changes["missing_from_candidate"] if e.split(":", 1)[0] in ("identity", "ego", "gift", "skill", "theme_pack")]
                if core_missing:
                    conn.close()
                    raise ValueError("Catalog entities disappeared; retain previous active release and review missing IDs: " + str(core_missing[:10]))
    summary = {"release_id": release_id, "ruleset_id": RULESET, "status": "catalog_ready_rules_partial", "created_at": stamp,
               "database": target.relative_to(ROOT).as_posix() if target.is_relative_to(ROOT) else str(target),
               "counts": entity_counts, "recipes": conn.execute("SELECT count(*) FROM recipes").fetchone()[0],
               "rule_facts": conn.execute("SELECT count(*) FROM rule_facts").fetchone()[0], "raw_records": counts["raw_records"],
               "missing_names_ko": missing_names, "issues": issues, "integrity_check": integrity,
               "foreign_key_errors": len(foreign_errors), "changes": changes, "limitations": ruledata["limitations"]}
    conn.close()
    # The prior release file is never overwritten; duplicate same-content builds use existing release.
    if target.exists():
        candidate.unlink()
    else:
        candidate.replace(target)
    summary["database_sha256"] = sha(target.read_bytes())
    (out / (release_id + ".json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pointer_tmp = out / "active.tmp.json"
    pointer_tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pointer_tmp.replace(out / "active.json")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=ROOT / "data" / "source-manifest.json")
    args = parser.parse_args()
    print(json.dumps(build(args.manifest), ensure_ascii=False, indent=2))
