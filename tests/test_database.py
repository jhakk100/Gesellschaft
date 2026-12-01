"""Integration checks against the collected real catalog, without network calls."""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_db import build
from query_db import connect, search, show


class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.active = json.loads((ROOT / "data/db/active.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.conn = connect()

    def tearDown(self):
        self.conn.close()

    def test_integrity_and_foreign_keys(self):
        self.assertEqual(self.conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        db_path = ROOT / self.active["database"]
        self.assertEqual(hashlib.sha256(db_path.read_bytes()).hexdigest(), self.active["database_sha256"])

    def test_recent_identity_and_search_pagination(self):
        row = show(self.conn, "identity:10117")
        self.assertIn("건조장", row["name_ko"])
        result = search(self.conn, "르누아르", "identity", limit=1)
        self.assertGreater(result["total"], 1)
        self.assertEqual(result["returned"], 1)
        second = search(self.conn, "르누아르", "identity", limit=1, offset=1)
        self.assertNotEqual(result["items"][0]["entity_id"], second["items"][0]["entity_id"])
        self.assertEqual(search(self.conn, "' OR 1=1 --")["total"], 0)

    def test_real_gift_upgrade_text_and_provenance(self):
        row = show(self.conn, "gift:9001")
        self.assertEqual(row["name_ko"], "지옥나비의 꿈")
        self.assertEqual([g["level"] for g in row["upgrades"]], [0, 1, 2])
        self.assertTrue(any(t["language"] == "kr" and "[Combustion]" in (t["description"] or "") for t in row["texts"]))
        self.assertTrue(row["provenance"])
        self.assertGreater(search(self.conn, kind="gift", keyword="Combustion")["total"], 0)

    def test_identity_attack_skill_counts_and_distinct_reserve_passive(self):
        row = show(self.conn, "identity:10101")
        attacks = [json.loads(r["details_json"])["count"] for r in row["relations"] if r["relation_kind"] == "attack_skill"]
        self.assertEqual(sorted(attacks), [1, 2, 3])
        kinds = {r["relation_kind"] for r in row["relations"]}
        self.assertIn("battlePassiveList", kinds)
        self.assertIn("supporterPassiveList", kinds)

    def test_conflict_is_not_arbitrarily_merged(self):
        row = show(self.conn, "gift:9754")
        self.assertEqual(row["verification_status"], "conflict")
        self.assertIsNone(row["body"])
        self.assertTrue(any(i["code"] == "CONFLICTING_BASE_RECORDS" for i in row["issues"]))

    def test_unknown_probabilities_and_current_rule_exceptions(self):
        self.assertEqual(self.conn.execute("SELECT count(*) FROM recipes WHERE probability_status='unknown' AND probability IS NOT NULL").fetchone()[0], 0)
        count = self.conn.execute("SELECT count(*) FROM recipes WHERE probability_status='unknown'").fetchone()[0]
        self.assertGreater(count, 0)
        rule = self.conn.execute("SELECT value_json,effective_from FROM rule_facts WHERE rule_id='MD8-029'").fetchone()
        self.assertEqual(json.loads(rule[0])["count_scope"], "active_and_backup")
        self.assertEqual(rule[1], "2026-11-19")
        skill = self.conn.execute("SELECT value_json FROM rule_facts WHERE rule_id='MD8-018'").fetchone()
        self.assertTrue(json.loads(skill[0])["within_same_identity_only"])

    def test_text_only_character_is_not_a_thirteenth_sinner(self):
        self.assertEqual(search(self.conn, kind="sinner")["total"], 12)
        self.assertEqual(show(self.conn, "character:400005")["kind"], "character")

    def test_read_only_connection_rejects_mutation(self):
        with self.assertRaises(sqlite3.OperationalError):
            self.conn.execute("DELETE FROM sources")

    def test_update_policy_excludes_historical_and_html_sources(self):
        sources = {row[0] for row in self.conn.execute("SELECT DISTINCT s.source_id FROM raw_records r JOIN source_snapshots s USING(snapshot_id)")}
        self.assertEqual(sources, {"yeonsim", "localization-kr"})
        metadata = json.loads(self.conn.execute("SELECT metadata_json FROM sources WHERE source_id='wiki'").fetchone()[0])
        self.assertFalse(metadata["update_policy"]["ai_training"])
        self.assertFalse(metadata["update_policy"]["normalize_catalog"])

    def test_failed_update_keeps_last_active_pointer(self):
        source_manifest = json.loads((ROOT / "data/source-manifest.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="gesellschaft-db-check-") as temp:
            folder = Path(temp)
            out = folder / "db"
            out.mkdir()
            pointer = out / "active.json"
            prior = b'{"release_id":"last-good-release"}\n'
            pointer.write_bytes(prior)
            for failure in ("network", "tampered_snapshot"):
                manifest = copy.deepcopy(source_manifest)
                if failure == "network":
                    manifest["required_failures"] = [{"error": "offline"}]
                else:
                    next(s for s in manifest["snapshots"] if s["status"] == "ok")["content_sha256"] = "0" * 64
                path = folder / "manifest.json"
                path.write_text(json.dumps(manifest), encoding="utf-8")
                with self.assertRaises(ValueError):
                    build(path, output_dir=out)
                self.assertEqual(pointer.read_bytes(), prior)
                self.assertEqual(list(out.glob("*.sqlite3")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
