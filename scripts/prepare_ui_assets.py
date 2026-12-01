"""Cache selected public game reference thumbnails for the local UI; retain attribution."""
import hashlib
import json
import re
import sqlite3
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest = json.loads((ROOT / 'data/source-manifest.json').read_text(encoding='utf-8'))
    source = next(s for s in manifest['sources'] if s['source_id'] == 'yeonsim')
    tree_entry = next(s for s in manifest['snapshots'] if s['source_id'] == 'yeonsim' and s['path'] == 'tree.json')
    paths = {x['path'] for x in json.loads((ROOT / tree_entry['raw_path']).read_text(encoding='utf-8'))['tree']}
    active = json.loads((ROOT / 'data/db/active.json').read_text(encoding='utf-8'))
    with sqlite3.connect(ROOT / active['database']) as db:
        entities = db.execute("SELECT entity_id,kind,upstream_id FROM catalog WHERE kind IN ('identity','ego','gift')").fetchall()
    out = ROOT / 'web/assets/catalog'
    out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for eid, kind, key in entities:
        sinner = str(int(key) // 100 % 100).zfill(2) if kind in ('identity','ego') else ''
        candidates = [f'static/images/personality/{sinner}/{key}_gacksung_profile.webp', f'static/images/personality/{sinner}/{key}_normal_info.webp'] if kind == 'identity' else [f'static/images/egoskill/{sinner}/{key}_awaken_profile.webp'] if kind == 'ego' else [f'static/images/egogift/{key}.png']
        path = next((p for p in candidates if p in paths), None)
        if path:
            jobs.append((eid, path))
    def fetch(job):
        eid, path = job
        target = out / (eid.replace(':','-') + Path(path).suffix)
        url = f"https://raw.githubusercontent.com/yeon-sim/yeon-sim.github.io/{source['revision']}/{path}"
        try:
            if not target.exists():
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'Gesellschaft-local-reference/0.1'}), timeout=20) as r:
                    body = r.read(2_000_001)
                if len(body) > 2_000_000:
                    raise ValueError('asset too large')
                target.write_bytes(body)
            return eid, {'url':'/assets/catalog/' + target.name,'source_url':url,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
        except Exception as exc:
            return eid, {'error':str(exc),'source_url':url}
    with ThreadPoolExecutor(max_workers=6) as pool:
        result = dict(pool.map(fetch, jobs))
    (ROOT/'web/assets/catalog-manifest.json').write_text(json.dumps({'copyright':'Game assets © Project Moon. Public reference mirror: yeon-sim. Local development use; no redistribution license inferred.','revision':source['revision'],'assets':result},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'assets':len(result),'failed':sum('error' in r for r in result.values())}))


if __name__ == '__main__':
    main()
