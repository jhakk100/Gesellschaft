"""Small exhaustive synthetic fixture; no real Limbus rules or model calls."""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "examples" / "replanning-result.json"
DATA_VERSION = "synthetic-data-1"
RULESET = "synthetic-rules-1"
PROVENANCE = [{"snapshot_id": "synthetic-fixture-1", "locator": "docs/examples/replanning.md", "verification_status": "synthetic"}]
MEMBERS = [
    {"id": "A", "role": "active", "inflicts": ["burn"], "tags": ["burn"], "skills": 2},
    {"id": "B", "role": "active", "inflicts": ["burn"], "tags": ["burn", "rupture"], "skills": 1},
    {"id": "D", "role": "active", "inflicts": ["rupture"], "tags": ["rupture"], "skills": 1},
    {"id": "C", "role": "reserve", "inflicts": ["rupture"], "tags": ["rupture"], "skills": 2},
]


def analysis():
    # This fixture counts active identities with inflicting effects, not tags/skill copies.
    return {key: sum(m["role"] == "active" and key in m["inflicts"] for m in MEMBERS)
            for key in ("burn", "rupture")}


def initial(name="initial"):
    return {"state_id": name, "run_id": "synthetic-run-1", "revision": 0,
            "data_version": DATA_VERSION, "ruleset_version": RULESET, "deck_revision_id": "synthetic-deck-1",
            "mode": "synthetic", "observation_status": "simulated", "location": {"node": "synthetic-shop"},
            "resources": {"coins": 4}, "gifts": [], "flags": {}}


def levels(state):
    return {g["gift_revision_id"]: g["upgrade"] for g in state["gifts"]}


def score(state):
    gifts, counts = levels(state), analysis()
    result = 0
    if "ember" in gifts and counts["burn"] >= 2:
        result += 3 if gifts["ember"] == 0 else 6
    if "seed" in gifts and counts["rupture"] >= 1:
        result += 2
    if "crown" in gifts and counts["rupture"] >= 1:
        result += 10
    if "inert" in gifts and counts["rupture"] >= 2:
        result += 8
    return result


def available(state):
    gifts, coins = levels(state), state["resources"]["coins"]
    actions = []
    for gift in ("ember", "seed"):
        if coins >= 2 and gift not in gifts:
            actions.append(("buy", gift))
    if gifts.get("ember") == 0 and coins >= 2:
        actions.append(("enhance", "ember"))
    if {"seed", "token"} <= gifts.keys() and "crown" not in gifts and coins >= 1:
        actions.append(("synthesize", "crown"))
    return actions


def apply(state, kind, gift, *, observed=False):
    if state["ruleset_version"] != RULESET or state["data_version"] != DATA_VERSION:
        raise ValueError("version_mismatch")
    if kind == "acquire":
        if not observed or gift not in ("token", "inert") or gift in levels(state):
            raise ValueError("invalid_observation")
    elif (kind, gift) not in available(state):
        raise ValueError("action_not_allowed")
    result = copy.deepcopy(state)
    if kind == "buy":
        result["resources"]["coins"] -= 2
    elif kind == "enhance":
        result["resources"]["coins"] -= 2
        next(g for g in result["gifts"] if g["gift_revision_id"] == gift)["upgrade"] = 1
    elif kind == "synthesize":
        result["resources"]["coins"] -= 1
        result["gifts"] = [g for g in result["gifts"] if g["gift_revision_id"] not in ("seed", "token")]
    if kind != "enhance":
        result["gifts"].append({"instance_id": "instance-" + gift, "gift_revision_id": gift, "upgrade": 0})
    result["revision"] += 1
    result["state_id"] = f"{state['state_id']}/{kind}-{gift}"
    result["observation_status"] = "observed" if observed else "simulated"
    if result["resources"]["coins"] < 0:
        raise ValueError("negative_resource")
    return result


def search(state, max_depth=2):
    rows = []

    def visit(current, path):
        # Include stopping at every depth; no probabilistic events or pruned candidates.
        rows.append({"actions": [list(a) for a in path], "score": score(current),
                     "coins": current["resources"]["coins"], "gifts": levels(current)})
        if len(path) < max_depth:
            for kind, gift in available(current):
                visit(apply(current, kind, gift), path + [(kind, gift)])

    visit(state, [])
    rows.sort(key=lambda r: (-r["score"], -r["coins"], len(r["actions"]), r["actions"]))
    return {"best": rows[0], "all_sequences": rows,
            "search": {"method": "exhaustive", "candidate_scope": "synthetic fixed shop: buy ember/seed, enhance ember, synthesize crown; stopping allowed",
                       "max_depth": max_depth, "evaluated_sequences": len(rows), "approximate": False}}


def main():
    start = initial()
    before = search(start)
    # Observation creates a fresh state from actual input, not the previous forecast.
    unexpected = apply(start, "acquire", "token", observed=True)
    after = search(unexpected)
    missed = apply(start, "acquire", "inert", observed=True)
    missed_plan = search(missed)
    assert analysis() == {"burn": 2, "rupture": 1}
    assert before["best"]["actions"] == [["buy", "ember"], ["enhance", "ember"]]
    assert before["best"]["score"] == 6 and before["best"]["coins"] == 0
    assert after["best"]["actions"] == [["buy", "seed"], ["synthesize", "crown"]]
    assert after["best"]["score"] == 10 and after["best"]["coins"] == 1
    assert after["best"]["gifts"] == {"crown": 0}
    assert score(missed) == 0  # Reserve C and B's tag do not satisfy the two-inflictor condition.
    assert missed_plan["best"]["actions"] == before["best"]["actions"]
    assert before["search"]["evaluated_sequences"] == 6
    assert after["search"]["evaluated_sequences"] == 7
    original_copy = copy.deepcopy(start)
    failures = []
    for kind, gift in (("enhance", "ember"), ("synthesize", "crown")):
        try:
            apply(start, kind, gift)
        except ValueError as error:
            failures.append(str(error))
        else:
            raise AssertionError("Impossible action accepted")
    assert start == original_copy
    wrong_version = copy.deepcopy(start)
    wrong_version["ruleset_version"] = "different-rules"
    try:
        apply(wrong_version, "buy", "ember")
    except ValueError as error:
        assert str(error) == "version_mismatch"
    else:
        raise AssertionError("Mixed rules accepted")

    # Build a concrete trace matching the documented core boundary schema.
    states, actions, transitions, plans = [start, unexpected, missed], [], [], []
    for name, origin, report in (("initial", start, before), ("unexpected", unexpected, after), ("missed", missed, missed_plan)):
        current, ids = origin, []
        for index, (kind, gift) in enumerate(report["best"]["actions"]):
            aid = f"{name}-action-{index}"
            following = apply(current, kind, gift)
            actions.append({"action_id": aid, "kind": kind, "before_state_id": current["state_id"],
                            "expected_revision": current["revision"], "ruleset_version": RULESET,
                            "parameters": {"gift_revision_id": gift}, "origin": "simulation"})
            transitions.append({"transition_id": f"{aid}-transition", "before_state_id": current["state_id"],
                                "action_id": aid, "after_state_id": following["state_id"], "legality": "allowed",
                                "rule_refs": PROVENANCE, "deltas": {"coins": following["resources"]["coins"] - current["resources"]["coins"],
                                "gifts_before": levels(current), "gifts_after": levels(following)}, "outcome": "applied", "errors": []})
            states.append(following)
            ids.append(aid)
            current = following
        plans.append({"plan_id": name + "-plan", "start_state_id": origin["state_id"], "goal": "maximize synthetic score within 2 actions",
                      "validation_level": "synthetic", "recommended_action_ids": ids, "search": report["search"],
                      "uncertainties": ["No real game rules. No probabilities or damage estimates."], "provenance": PROVENANCE})
    for name, gift, observed_state in (("unexpected", "token", unexpected), ("missed", "inert", missed)):
        aid = name + "-observation"
        actions.append({"action_id": aid, "kind": "acquire", "before_state_id": start["state_id"], "expected_revision": 0,
                        "ruleset_version": RULESET, "parameters": {"gift_revision_id": gift}, "origin": "user_observation"})
        transitions.append({"transition_id": aid + "-transition", "before_state_id": start["state_id"], "action_id": aid,
                            "after_state_id": observed_state["state_id"], "legality": "allowed", "rule_refs": PROVENANCE,
                            "deltas": {"coins": 0, "gifts_after": levels(observed_state)}, "outcome": "applied", "errors": []})
    bundle = {"schema_version": "0.1", "dataset": {"data_version": DATA_VERSION, "ruleset_version": RULESET,
              "source_snapshot_ids": ["synthetic-fixture-1"], "status": "synthetic"},
              "deck": {"deck_revision_id": "synthetic-deck-1", "mode": "synthetic", "data_version": DATA_VERSION,
                       "ruleset_version": RULESET, "validation_level": "synthetic", "members": [
                           {"sinner_id": m["id"], "identity_revision_id": "identity-" + m["id"], "order": i + 1,
                            "role": m["role"], "ego_revision_ids": [], "growth": {},
                            "skills": [{"skill_revision_id": "skill-" + m["id"], "count": m["skills"]}]} for i, m in enumerate(MEMBERS)]},
              "states": states, "actions": actions, "transitions": transitions, "plans": plans}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"synthetic_only": True, "analysis": analysis(), "initial": before,
                              "unexpected_acquisition": after, "missed_target": missed_plan,
                              "unknown_probability": {"status": "unknown", "value": None},
                              "checks": {"impossible_actions_rejected": len(failures), "source_state_preserved": True,
                                         "mixed_rules_rejected": True}, "bundle": bundle}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"initial_best": before["best"], "replanned_best": after["best"], "counts": [len(before["all_sequences"]), len(after["all_sequences"])]}))


if __name__ == "__main__":
    main()
