PRAGMA foreign_keys = ON;
CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE sources(
 source_id TEXT PRIMARY KEY, url TEXT NOT NULL, source_type TEXT NOT NULL,
 upstream_revision TEXT, metadata_json TEXT NOT NULL CHECK(json_valid(metadata_json))
);
CREATE TABLE source_snapshots(
 snapshot_id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources,
 path TEXT NOT NULL, url TEXT NOT NULL, upstream_revision TEXT, fetched_at TEXT NOT NULL,
 sha256 TEXT NOT NULL, raw_path TEXT NOT NULL, byte_count INTEGER NOT NULL CHECK(byte_count>=0)
);
CREATE TABLE releases(
 release_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, ruleset_id TEXT NOT NULL,
 created_at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('catalog_ready_rules_partial','superseded')),
 manifest_sha256 TEXT NOT NULL
);
CREATE TABLE release_snapshots(
 release_id TEXT NOT NULL REFERENCES releases, snapshot_id TEXT NOT NULL REFERENCES source_snapshots,
 PRIMARY KEY(release_id,snapshot_id)
);
CREATE TABLE raw_records(
 record_id INTEGER PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES source_snapshots,
 locator TEXT NOT NULL, record_kind TEXT NOT NULL, upstream_id TEXT,
 body_json TEXT NOT NULL CHECK(json_valid(body_json)), UNIQUE(snapshot_id,locator)
);
CREATE INDEX raw_record_kind ON raw_records(record_kind,upstream_id);
CREATE TABLE entities(
 entity_id TEXT PRIMARY KEY, kind TEXT NOT NULL, upstream_id TEXT NOT NULL,
 UNIQUE(kind,upstream_id)
);
CREATE TABLE entity_versions(
 release_id TEXT NOT NULL REFERENCES releases, entity_id TEXT NOT NULL REFERENCES entities,
 record_id INTEGER REFERENCES raw_records, body_json TEXT CHECK(body_json IS NULL OR json_valid(body_json)),
 verification_status TEXT NOT NULL CHECK(verification_status IN ('extracted','conflict','text_only')),
 PRIMARY KEY(release_id,entity_id)
);
CREATE TABLE entity_observations(
 release_id TEXT NOT NULL, entity_id TEXT NOT NULL, record_id INTEGER NOT NULL REFERENCES raw_records,
 layer TEXT NOT NULL CHECK(layer IN ('base','editorial')),
 PRIMARY KEY(release_id,entity_id,record_id),
 FOREIGN KEY(release_id,entity_id) REFERENCES entity_versions
);
CREATE TABLE localized_texts(
 release_id TEXT NOT NULL REFERENCES releases, kind TEXT NOT NULL, localize_id TEXT NOT NULL,
 language TEXT NOT NULL, source_id TEXT NOT NULL REFERENCES sources, record_id INTEGER NOT NULL REFERENCES raw_records,
 name TEXT, description TEXT, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
 PRIMARY KEY(release_id,kind,localize_id,language,record_id)
);
CREATE INDEX texts_lookup ON localized_texts(release_id,kind,localize_id,language);
CREATE TABLE gift_upgrades(
 release_id TEXT NOT NULL, entity_id TEXT NOT NULL, level INTEGER NOT NULL CHECK(level>=0),
 localize_id TEXT NOT NULL, ability_ids_json TEXT NOT NULL CHECK(json_valid(ability_ids_json)),
 record_id INTEGER NOT NULL REFERENCES raw_records,
 PRIMARY KEY(release_id,entity_id,level), FOREIGN KEY(release_id,entity_id) REFERENCES entity_versions
);
CREATE TABLE entity_tags(
 release_id TEXT NOT NULL, entity_id TEXT NOT NULL, tag_kind TEXT NOT NULL, tag_value TEXT NOT NULL,
 record_id INTEGER NOT NULL REFERENCES raw_records,
 PRIMARY KEY(release_id,entity_id,tag_kind,tag_value), FOREIGN KEY(release_id,entity_id) REFERENCES entity_versions
);
CREATE INDEX tags_filter ON entity_tags(release_id,tag_kind,tag_value,entity_id);
CREATE TABLE relations(
 release_id TEXT NOT NULL REFERENCES releases, source_entity_id TEXT NOT NULL REFERENCES entities,
 relation_kind TEXT NOT NULL, target_entity_id TEXT NOT NULL REFERENCES entities,
 details_json TEXT NOT NULL CHECK(json_valid(details_json)), record_id INTEGER NOT NULL REFERENCES raw_records,
 PRIMARY KEY(release_id,source_entity_id,relation_kind,target_entity_id)
);
CREATE TABLE recipes(
 recipe_id TEXT PRIMARY KEY, release_id TEXT NOT NULL REFERENCES releases,
 output_entity_id TEXT NOT NULL REFERENCES entities, materials_json TEXT NOT NULL CHECK(json_valid(materials_json)),
 probability_status TEXT NOT NULL CHECK(probability_status IN ('known','unknown')),
 probability REAL CHECK(probability IS NULL OR probability BETWEEN 0 AND 1),
 eligibility_status TEXT NOT NULL, record_id INTEGER NOT NULL REFERENCES raw_records,
 CHECK((probability_status='unknown' AND probability IS NULL) OR (probability_status='known' AND probability IS NOT NULL))
);
CREATE TABLE rule_facts(
 release_id TEXT NOT NULL REFERENCES releases, rule_id TEXT NOT NULL, ruleset_id TEXT NOT NULL,
 topic TEXT NOT NULL, statement_ko TEXT NOT NULL, value_json TEXT NOT NULL CHECK(json_valid(value_json)),
 verification_status TEXT NOT NULL, effective_from TEXT, scope TEXT NOT NULL,
 snapshot_id TEXT NOT NULL REFERENCES source_snapshots, locator TEXT NOT NULL,
 PRIMARY KEY(release_id,rule_id)
);
CREATE TABLE data_issues(
 issue_id INTEGER PRIMARY KEY, release_id TEXT NOT NULL REFERENCES releases,
 severity TEXT NOT NULL, code TEXT NOT NULL, entity_id TEXT, detail_json TEXT NOT NULL CHECK(json_valid(detail_json))
);
CREATE TABLE source_checks(
 check_id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources, checked_at TEXT NOT NULL,
 url TEXT NOT NULL, status TEXT NOT NULL, detail_json TEXT NOT NULL CHECK(json_valid(detail_json))
);
CREATE VIEW catalog AS
SELECT v.release_id,e.entity_id,e.kind,e.upstream_id,v.verification_status,v.body_json,
 (SELECT t.name FROM localized_texts t WHERE t.release_id=v.release_id AND t.kind=e.kind
   AND t.localize_id=e.upstream_id AND t.language='kr' AND t.name IS NOT NULL
   ORDER BY CASE t.source_id WHEN 'localization-kr' THEN 0 ELSE 1 END,t.record_id LIMIT 1) AS name_ko
FROM entity_versions v JOIN entities e ON e.entity_id=v.entity_id;
