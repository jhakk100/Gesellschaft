"""Fetch immutable, auditable game-data snapshots. Does not publish a DB release."""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "source-manifest.json"
UA = "Gesellschaft/0.1 (local reference database research)"


def now():
    return datetime.now(timezone.utc).isoformat()


def fetch(source_id, path, url, revision=None, *, cache=False):
    """A hash-addressed body and metadata; failures remain explicit, never empty success."""
    if cache and MANIFEST.exists():
        previous = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for entry in previous["snapshots"]:
            if entry["url"] == url and entry["status"] == "ok":
                body = (ROOT / entry["raw_path"]).read_bytes()
                if hashlib.sha256(body).hexdigest() == entry["content_sha256"]:
                    return entry
    result = {"source_id": source_id, "path": path, "url": url, "revision": revision, "fetched_at": now()}
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as response:
                body = response.read(20_000_001)
                if len(body) > 20_000_000:
                    raise ValueError("Response exceeds 20 MB limit")
                result.update(http_status=response.status, final_url=response.url,
                              content_type=response.headers.get("Content-Type"), etag=response.headers.get("ETag"),
                              last_modified=response.headers.get("Last-Modified"))
            digest = hashlib.sha256(body).hexdigest()
            dest = RAW / digest[:2] / digest
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                dest.write_bytes(body)
            result.update(status="ok", content_sha256=digest, bytes=len(body), raw_path=dest.relative_to(ROOT).as_posix())
            result["snapshot_id"] = hashlib.sha256((source_id + "\n" + url + "\n" + digest).encode()).hexdigest()
            return result
        except (urllib.error.URLError, ValueError, TimeoutError) as error:
            result.update(status="error", error=str(error), http_status=getattr(error, "code", None))
            if attempt == 0 and not (isinstance(error, urllib.error.HTTPError) and error.code in (403, 404)):
                time.sleep(0.3)
            else:
                break
    return result


def payload(entry):
    if entry["status"] != "ok":
        raise RuntimeError(f"Failed source: {entry['url']}: {entry.get('error')}")
    return json.loads((ROOT / entry["raw_path"]).read_text(encoding="utf-8-sig"))


def collect():
    entries, sources, jobs = [], [], []
    repos = [("yeonsim", "yeon-sim/yeon-sim.github.io", "master"),
             ("localization-kr", "x1bViolet/Limbus-Localization-Files", "Korean"),
             ("monthofjune", "monthofjune/limbus_data", "main"),
             ("pggb", "PGGB/limbus-company-data", "main")]
    for sid, repo, branch in repos:
        meta = fetch(sid, "repository.json", f"https://api.github.com/repos/{repo}")
        commit = fetch(sid, "commit.json", f"https://api.github.com/repos/{repo}/commits/{branch}")
        entries.extend([meta, commit])
        info, commit_info = payload(meta), payload(commit)
        revision = commit_info["sha"]
        sources.append({"source_id": sid, "url": f"https://github.com/{repo}", "source_type": "community_repository",
                        "revision": revision, "pushed_at": info["pushed_at"], "license": info.get("license"),
                        "redistribution_status": "unresolved_game_rights", "branch": branch})
        if sid in ("yeonsim", "localization-kr"):
            tree = fetch(sid, "tree.json", f"https://api.github.com/repos/{repo}/git/trees/{revision}?recursive=1", revision)
            entries.append(tree)
            tree_data = payload(tree)
            if tree_data.get("truncated"):
                raise ValueError("Truncated upstream tree")
            for item in tree_data["tree"]:
                p = item["path"]
                if sid == "yeonsim":
                    selected = (p.startswith("data/") and "/jp/" not in p and p.endswith(".json") and not p.startswith("data/preview/"))
                    selected |= p.startswith("data_override/") and p.endswith(".json") and "/jp/" not in p
                    selected |= p in ("LICENSE", "NOTICE.md")
                else:
                    selected = p.endswith(".json") and p.startswith(("EGOgift_", "Personalities", "Egos", "Characters", "MirrorDungeonUI", "MirrorDungeonTheme"))
                if selected:
                    jobs.append((sid, p, f"https://raw.githubusercontent.com/{repo}/{revision}/{p}", revision))
        else:
            paths = ["meta.json", "gifts.json", "identities.json", "egos.json", "packs.json"] if sid == "monthofjune" else ["Assets/Resources_moved/Localize/kr/KR_EGOgift_MirrorDungeon.json"]
            jobs.extend((sid, p, f"https://raw.githubusercontent.com/{repo}/{revision}/{p}", revision) for p in paths)

    probes = [
        ("steam", "news-en.json", "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=1973530&count=100&maxlength=0&format=json"),
        ("wiki", "Mirror_of_Sisyphe.html", "https://limbuscompany.wiki.gg/wiki/Mirror_of_Sisyphe"),
        ("wiki", "Mirror_Dungeon.html", "https://limbuscompany.wiki.gg/wiki/Mirror_Dungeon"),
        ("wiki", "Gifts.html", "https://limbuscompany.wiki.gg/wiki/Gifts"),
        ("wiki", "robots.txt", "https://limbuscompany.wiki.gg/robots.txt"),
        ("limbusdeck", "identities.html", "https://limbusdeck.com/ko/database/identities"),
        ("limbusdeck", "factions.html", "https://limbusdeck.com/ko/database/factions"),
        ("limbusdeck", "robots.txt", "https://limbusdeck.com/robots.txt"),
        ("yeonsim-web", "gifts.html", "https://yeon-sim.github.io/gift/"),
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda j: fetch(*j, cache=True), jobs))
    entries.extend(results)
    with ThreadPoolExecutor(max_workers=4) as pool:
        entries.extend(pool.map(lambda j: fetch(*j), probes))
    for sid, url, kind in [("steam", "https://store.steampowered.com/news/app/1973530", "official_notice"),
                           ("wiki", "https://limbuscompany.wiki.gg/", "community_wiki"),
                           ("limbusdeck", "https://limbusdeck.com/", "community_website"),
                           ("yeonsim-web", "https://yeon-sim.github.io/", "community_website")]:
        sources.append({"source_id": sid, "url": url, "source_type": kind, "redistribution_status": "unresolved_game_rights"})
    news = payload(next(e for e in entries if e["source_id"] == "steam" and e["path"] == "news-en.json"))
    image_jobs = []
    for item in news["appnews"]["newsitems"]:
        if item["title"] in ("New Content - Mirror of Sisyphe", "2026, Nov. 19th Scheduled Update Notice", "2026, Nov. 26th Scheduled Update Notice", "New Event - The 10th Walpurgis Night", "2026, Nov. 5th Scheduled Update Notice", "2026, Oct. 29th Scheduled Update Notice"):
            for index, img in enumerate(re.findall(r"\[img\](.*?)\[/img\]", item["contents"])):
                url = img.replace("{STEAM_CLAN_IMAGE}", "https://clan.fastly.steamstatic.com/images")
                image_jobs.append(("steam", f"{item['gid']}/page-{index + 1:02}.png", url))
    with ThreadPoolExecutor(max_workers=4) as pool:
        entries.extend(pool.map(lambda j: fetch(*j, cache=True), image_jobs))
    report = {"schema_version": 1, "collected_at": now(), "sources": sources, "snapshots": entries,
              "required_failures": [e for e in results if e["status"] != "ok"]}
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"sources": len(sources), "snapshots": len(entries), "required_failures": len(report["required_failures"]),
                      "bytes": sum(e.get("bytes", 0) for e in entries), "probe_status": [(e["source_id"], e["path"], e["status"]) for e in entries if e["path"] in [j[1] for j in probes]]}, ensure_ascii=False))
    if report["required_failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    collect()
