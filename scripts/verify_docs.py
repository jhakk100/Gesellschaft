"""Verify documentation links, extracted evidence, schema, and fixture references."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    schema = read_json(DOCS / "schemas" / "domain.schema.json")
    jsonschema.Draft202012Validator.check_schema(schema)
    validator = jsonschema.Draft202012Validator(schema)
    result = read_json(DOCS / "examples" / "replanning-result.json")
    bundle = result["bundle"]
    validator.validate(bundle)
    probability = jsonschema.Draft202012Validator({"$ref": "#/$defs/Probability", "$defs": schema["$defs"]})
    probability.validate(result["unknown_probability"])
    require(not probability.is_valid({"status": "unknown", "value": 0}), "Unknown probability treated as zero")
    require(not probability.is_valid({"status": "known", "value": 1.1, "provenance": []}), "Invalid known probability accepted")
    states = {s["state_id"]: s for s in bundle["states"]}
    actions = {a["action_id"]: a for a in bundle["actions"]}
    require(len(states) == len(bundle["states"]), "Duplicate state IDs")
    require(len(actions) == len(bundle["actions"]), "Duplicate action IDs")
    for state in states.values():
        require(state["data_version"] == bundle["dataset"]["data_version"], "Mixed data versions")
        require(state["ruleset_version"] == bundle["dataset"]["ruleset_version"], "Mixed rule versions")
        require(state["deck_revision_id"] == bundle["deck"]["deck_revision_id"], "Missing deck revision")
    for transition in bundle["transitions"]:
        before, after = states[transition["before_state_id"]], states[transition["after_state_id"]]
        action = actions[transition["action_id"]]
        require(action["before_state_id"] == before["state_id"], "Action state mismatch")
        require(action["expected_revision"] == before["revision"], "Action revision mismatch")
        require(action["ruleset_version"] == before["ruleset_version"], "Action rules mismatch")
        require(after["revision"] == before["revision"] + 1, "Transition revision mismatch")
        require(after["resources"]["coins"] - before["resources"]["coins"] == transition["deltas"]["coins"], "Resource delta mismatch")
    for plan in bundle["plans"]:
        cursor = plan["start_state_id"]
        for aid in plan["recommended_action_ids"]:
            action = actions[aid]
            require(action["before_state_id"] == cursor, "Plan chain discontinuity")
            matches = [t for t in bundle["transitions"] if t["action_id"] == aid]
            require(len(matches) == 1, "Nonunique plan transition")
            cursor = matches[0]["after_state_id"]

    manifest = read_json(DOCS / "evidence" / "xlsm" / "manifest.json")
    require(digest(ROOT / manifest["source"]) == manifest["expected_sha256"] == manifest["source_sha256_before"] == manifest["source_sha256_after"], "Workbook hash mismatch")
    for part in manifest["extracted_parts"]:
        require(digest(ROOT / part["path"]) == part["sha256"], "Raw evidence hash mismatch: " + part["path"])
    for table in manifest["tables"]:
        require(digest(ROOT / table["csv"]) == table["csv_sha256"], "Table evidence hash mismatch")
    # Only local Markdown destinations; no network requests or remote link claims.
    links = 0
    for path in DOCS.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                continue
            local = target.split("#", 1)[0]
            require((path.parent / local).exists(), f"Broken link in {path.name}: {target}")
            links += 1
    report = {"verified_at": datetime.now(timezone.utc).isoformat(), "status": "passed",
              "checks": {"json_schema_draft_2020_12": True, "fixture_schema_valid": True,
                         "reference_chains_and_resource_deltas": True, "unknown_probability_preserved": True,
                         "original_workbook_hash_unchanged": True, "extracted_part_hashes": len(manifest["extracted_parts"]),
                         "table_csv_hashes": len(manifest["tables"]), "local_markdown_links": links},
              "scope": "Documentation, local evidence and synthetic example only; no live game/model validation."}
    (DOCS / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
