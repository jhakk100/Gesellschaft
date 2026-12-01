"""Catalog reads and versioned local user records, independent of the UI."""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IDENTITIES = tuple(f'identity:{10101 + index * 100}' for index in range(12))
sys.path.insert(0, str(ROOT / 'scripts'))
import query_db


class InputError(ValueError):
    pass


class ConflictError(ValueError):
    pass


def integer(value, low, high, label):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise InputError(f'{label}: {low}~{high} 범위의 정수가 필요합니다.')
    return value


class Service:
    def __init__(self, user_path=None):
        self.user_path = Path(user_path or ROOT / 'data/user/workspace.sqlite3')
        self.user_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.user_connection()) as conn, conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS workspace(
                    id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
                    body TEXT NOT NULL CHECK(json_valid(body)), updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS workspace_history(
                    revision INTEGER PRIMARY KEY, body TEXT NOT NULL, saved_at TEXT NOT NULL);
            ''')
            conn.execute('INSERT OR IGNORE INTO workspace VALUES(1,0,?,?)', (json.dumps({'owned':list(DEFAULT_IDENTITIES), 'decks':[], 'runs':[]}), self.now()))
            current=conn.execute('SELECT revision,body FROM workspace WHERE id=1').fetchone()
            data=json.loads(current['body'])
            if not set(DEFAULT_IDENTITIES).issubset(data['owned']):
                stamp=self.now()
                data['owned']=sorted(set(data['owned']) | set(DEFAULT_IDENTITIES))
                conn.execute('INSERT OR IGNORE INTO workspace_history VALUES(?,?,?)',(current['revision'],current['body'],stamp))
                conn.execute('UPDATE workspace SET revision=?,body=?,updated_at=? WHERE id=1',(current['revision']+1,json.dumps(data,ensure_ascii=False),stamp))

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def user_connection(self):
        conn = sqlite3.connect(self.user_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def active(self):
        return json.loads((ROOT / 'data/db/active.json').read_text(encoding='utf-8'))

    def catalog_connection(self, release=None):
        if release is None:
            return query_db.connect()
        if not isinstance(release, str) or not re.fullmatch(r'catalog-[0-9a-f]{16}', release):
            raise InputError('잘못된 데이터 버전입니다.')
        path = ROOT / 'data/db' / (release + '.sqlite3')
        if not path.is_file():
            raise InputError('저장 기록에 연결된 데이터 버전을 찾을 수 없습니다.')
        return query_db.connect(path)

    def workspace(self):
        with closing(self.user_connection()) as conn:
            row = conn.execute('SELECT * FROM workspace WHERE id=1').fetchone()
            return {'revision':row['revision'],'updated_at':row['updated_at'], **json.loads(row['body'])}

    def list_catalog(self, params):
        kind = params.get('kind','identity')
        if kind not in ('identity','ego','gift','theme_pack','keyword','passive','skill'):
            raise InputError('지원하지 않는 도감 분류입니다.')
        try:
            limit, offset = int(params.get('limit',24)), int(params.get('offset',0))
        except (ValueError, TypeError):
            raise InputError('페이지 값이 잘못됐습니다.')
        if not 1 <= limit <= 200 or offset < 0:
            raise InputError('페이지 범위가 잘못됐습니다.')
        clauses, args = ['kind=?'], [kind]
        if kind in ('identity','ego'):
            clauses.append("coalesce(json_extract(body_json,'$.hidden'),0)=0")
        q = params.get('q','').strip()
        if q:
            clauses.append('(instr(coalesce(name_ko,\'\'),?)>0 OR instr(entity_id,?)>0)')
            args += [q,q]
        if params.get('sinner'):
            try:
                sinner = int(params['sinner'])
            except ValueError:
                raise InputError('수감자 값이 잘못됐습니다.')
            clauses.append("json_extract(body_json,'$.characterId')=?")
            args.append(sinner)
        if params.get('keyword'):
            clauses.append("EXISTS(SELECT 1 FROM entity_tags t WHERE t.entity_id=catalog.entity_id AND t.release_id=catalog.release_id AND t.tag_kind='keyword' AND t.tag_value=?)")
            args.append(params['keyword'])
        if params.get('owned') in ('1','missing'):
            owned = self.workspace()['owned']
            if not owned and params['owned']=='1':
                return {'total':0,'items':[],'offset':offset,'limit':limit}
            if owned:
                operator='IN' if params['owned']=='1' else 'NOT IN'
                clauses.append('entity_id '+operator+' ('+','.join('?' for _ in owned)+')')
                args.extend(owned)
        where = ' AND '.join(clauses)
        with closing(self.catalog_connection(params.get('release'))) as conn:
            total = conn.execute('SELECT count(*) FROM catalog WHERE '+where,args).fetchone()[0]
            order = "coalesce(json_extract(body_json,'$.updatedDate'),0) DESC,entity_id" if kind in ('identity','ego') else 'cast(upstream_id AS INTEGER)'
            if params.get('order')=='formation' and kind in ('identity','ego'):
                order="coalesce(cast(json_extract(body_json,'$.characterId') AS INTEGER),999),cast(upstream_id AS INTEGER)"
            rows = conn.execute('SELECT * FROM catalog WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            items=[]
            for r in rows:
                b=json.loads(r['body_json']) if r['body_json'] else {}
                items.append({'id':r['entity_id'],'kind':r['kind'],'name':r['name_ko'] or b.get('desc') or '명칭 미확인',
                              'status':r['verification_status'],'sinner':b.get('characterId'),'rank':b.get('rank'),
                              'keywords':b.get('skillKeywordList',[]) or ([b['keyword']] if b.get('keyword') not in (None,'None') else []),
                              'tags':b.get('tag',[]),'ego_type':b.get('egoType'),'price':b.get('price'),'updated':b.get('updatedDate')})
            return {'total':total,'items':items,'offset':offset,'limit':limit}

    def detail(self, eid, release=None):
        with closing(self.catalog_connection(release)) as conn:
            result = query_db.show(conn,eid)
            result['texts']=[dict(t) for t in conn.execute('''SELECT t.language,t.source_id,t.localize_id,t.name,t.description,t.body_json,
                r.locator,s.url,s.upstream_revision FROM localized_texts t JOIN raw_records r USING(record_id)
                JOIN source_snapshots s USING(snapshot_id) WHERE t.release_id=? AND t.kind=? AND
                (t.localize_id=? OR t.localize_id IN (SELECT localize_id FROM gift_upgrades WHERE release_id=? AND entity_id=?))
                ORDER BY t.language,t.record_id''',(result['release_id'],result['kind'],result['upstream_id'],result['release_id'],eid))]
            result['related_names']={}
            if not result.get('name_ko'):
                for text in result['texts']:
                    if text['language']=='kr':
                        levels=json.loads(text['body_json']).get('levelList',[])
                        if levels and levels[-1].get('name'):
                            result['name_ko']=levels[-1]['name']
                            break
            for rel in result['relations']:
                r=conn.execute('SELECT name_ko FROM catalog WHERE entity_id=?',(rel['target_entity_id'],)).fetchone()
                if r and r[0]:
                    result['related_names'][rel['target_entity_id']]=r[0]
                elif rel['target_entity_id'].startswith('skill:'):
                    t=conn.execute("SELECT body_json FROM localized_texts WHERE kind='skill' AND localize_id=? AND language='kr' LIMIT 1",(rel['target_entity_id'].split(':')[1],)).fetchone()
                    if t:
                        levels=json.loads(t[0]).get('levelList',[])
                        if levels:
                            result['related_names'][rel['target_entity_id']]=levels[-1].get('name')
            return result

    def rules(self):
        with closing(self.catalog_connection()) as conn:
            return [dict(r) for r in conn.execute('SELECT r.rule_id,r.topic,r.statement_ko,r.value_json,r.effective_from,r.locator,s.url FROM rule_facts r JOIN source_snapshots s USING(snapshot_id) ORDER BY r.rule_id')]

    def keyword_names(self):
        with closing(self.catalog_connection()) as conn:
            return {r[0]:r[1] for r in conn.execute("SELECT upstream_id,name_ko FROM catalog WHERE kind='keyword' AND name_ko IS NOT NULL")}

    def active_extractions(self,at=None):
        instant=at or datetime.now(timezone.utc)
        config=json.loads((ROOT/'config/new-identity-extractions.json').read_text(encoding='utf-8'))
        active=[]
        with closing(self.catalog_connection()) as conn:
            for banner in config['banners']:
                if not datetime.fromisoformat(banner['starts_at'])<=instant<datetime.fromisoformat(banner['ends_at']):
                    continue
                items=[]
                for eid in banner['identity_ids']:
                    row=conn.execute("SELECT * FROM catalog WHERE kind='identity' AND entity_id=?",(eid,)).fetchone()
                    if row is None:
                        continue
                    body=json.loads(row['body_json'] or '{}')
                    items.append({'id':eid,'kind':'identity','name':row['name_ko'],'status':row['verification_status'],
                                  'rank':body.get('rank'),'keywords':body.get('skillKeywordList',[]),'sinner':body.get('characterId')})
                active.append({**banner,'items':items})
        return {'banners':active,'reviewed_at':config['reviewed_at'],'scope':config['scope']}

    def validate_workspace(self, data):
        if not isinstance(data,dict) or set(data) != {'owned','decks','runs'}:
            raise InputError('저장 데이터 형식이 잘못됐습니다.')
        if not isinstance(data['owned'],list) or len(data['owned']) > 1000 or len(set(data['owned'])) != len(data['owned']):
            raise InputError('보유 목록이 잘못됐습니다.')
        if not isinstance(data['decks'],list) or len(data['decks']) > 100 or not isinstance(data['runs'],list) or len(data['runs']) > 100:
            raise InputError('편성/진행 기록은 각각 최대 100개입니다.')
        with closing(self.catalog_connection()) as conn:
            for eid in data['owned']:
                row=conn.execute('SELECT kind,body_json FROM catalog WHERE entity_id=?',(eid,)).fetchone()
                if row is None or row[0] not in ('identity','ego'):
                    raise InputError('보유 목록에는 인격·E.G.O만 등록할 수 있습니다.')
                if row[1] and json.loads(row[1]).get('hidden'):
                    raise InputError('게임의 숨김 정의는 보유 항목으로 등록할 수 없습니다.')
        all_ids=set()
        for deck in data['decks']:
            self.valid_record(deck, all_ids)
            if deck.get('category','user') not in ('user','theory'):
                raise InputError('편성 보관함 분류가 잘못됐습니다.')
            if deck.get('experiment_status','untested') not in ('untested','testing','tried'):
                raise InputError('실험 상태가 잘못됐습니다.')
            for field in ('hypothesis','conditions','test_results'):
                if not isinstance(deck.get(field,''),str) or len(deck.get(field,''))>10000:
                    raise InputError('실험 기록은 항목당 10,000자 이내로 입력해 주세요.')
            if deck.get('mode') not in ('game','sandbox'):
                raise InputError('편성 모드가 잘못됐습니다.')
            members=deck.get('members')
            if not isinstance(members,list) or len(members)>12:
                raise InputError('편성은 최대 12명입니다.')
            with closing(self.catalog_connection(deck.get('release_id'))) as conn:
                seen=set()
                for member in members:
                    integer(member.get('sinner'),1,12,'수감자')
                    if member['sinner'] in seen:
                        raise InputError('같은 수감자를 두 번 편성할 수 없습니다.')
                    seen.add(member['sinner'])
                    body=self.body(conn,member.get('identity'),'identity')
                    if body.get('characterId')!=member['sinner']:
                        raise InputError('수감자와 인격이 일치하지 않습니다.')
                    if member.get('role') not in ('active','reserve'):
                        raise InputError('출전/대기 설정이 잘못됐습니다.')
                    if not isinstance(member.get('egos',[]),list) or len(member.get('egos',[]))>5:
                        raise InputError('E.G.O 목록이 잘못됐습니다.')
                    tiers=set()
                    for eid in member.get('egos',[]):
                        ego=self.body(conn,eid,'ego')
                        if ego.get('characterId')!=member['sinner'] or ego.get('egoType') in tiers:
                            raise InputError('E.G.O는 같은 수감자의 서로 다른 등급으로 장착해야 합니다.')
                        tiers.add(ego.get('egoType'))
                    if len(member.get('skills',[]))>10:
                        raise InputError('스킬 구성이 잘못됐습니다.')
                    for skill in member.get('skills',[]):
                        integer(skill.get('count'),0,99,'스킬 장수')
                        if skill.get('id') not in ['skill:'+str(s['skillId']) for s in body.get('attributeList',[])]:
                            raise InputError('이 인격의 스킬이 아닙니다.')
                    if deck['mode']=='game' and member.get('skills'):
                        baseline={str(s['skillId']):s['number'] for s in body.get('attributeList',[])}
                        proposed={s['id'].split(':')[1]:s['count'] for s in member['skills']}
                        if baseline!=proposed:
                            raise InputError('변경한 스킬 구성은 자유 실험 모드에서 저장해 주세요. 실제 교체 가능성 검증은 준비 중입니다.')
        for run in data['runs']:
            self.valid_record(run,all_ids)
            integer(run.get('floor'),1,15,'층')
            if run.get('difficulty') not in ('normal','hard','superposition','extreme'):
                raise InputError('난이도가 잘못됐습니다.')
            if run['difficulty']=='superposition' and run['floor'] not in range(6,11) or run['difficulty']=='extreme' and run['floor'] not in range(11,16) or run['difficulty'] in ('normal','hard') and run['floor']>5:
                raise InputError('선택한 난이도와 층 구간이 맞지 않습니다.')
            integer(run.get('cost'),0,999999,'코스트')
            if run.get('status') not in ('ongoing','completed'):
                raise InputError('진행 상태가 잘못됐습니다.')
            if not isinstance(run.get('gifts'),list) or len(run['gifts'])>600:
                raise InputError('기프트 목록이 잘못됐습니다.')
            with closing(self.catalog_connection(run.get('release_id'))) as conn:
                seen=set()
                for gift in run['gifts']:
                    if gift['id'] in seen:
                        raise InputError('같은 기프트가 중복됐습니다.')
                    seen.add(gift['id'])
                    self.body(conn,gift['id'],'gift', allow_conflict=True)
                    level=integer(gift.get('level'),0,10,'강화 단계')
                    levels=[r[0] for r in conn.execute('SELECT level FROM gift_upgrades WHERE entity_id=?',(gift['id'],))] or [0]
                    if level not in levels:
                        raise InputError('데이터에서 확인되지 않은 강화 단계입니다.')
                for target in run.get('targets',[]):
                    self.body(conn,target,'gift',allow_conflict=True)
            if run.get('deck_id'):
                deck=next((d for d in data['decks'] if d['id']==run['deck_id']),None)
                if deck is None or run.get('deck_snapshot') is None:
                    raise InputError('진행에 연결할 편성과 편성 사본이 필요합니다.')
                if run['deck_snapshot'].get('release_id')!=run['release_id']:
                    raise InputError('진행과 편성 사본의 데이터 버전이 다릅니다.')
                if run['deck_snapshot'].get('id')!=run['deck_id']:
                    raise InputError('연결된 편성과 편성 사본 ID가 다릅니다.')
                self.validate_workspace({'owned':[],'decks':[run['deck_snapshot']],'runs':[]})

    @staticmethod
    def body(conn,eid,kind,allow_conflict=False):
        if not isinstance(eid,str):
            raise InputError('항목 ID가 필요합니다.')
        row=conn.execute('SELECT kind,body_json,verification_status FROM catalog WHERE entity_id=?',(eid,)).fetchone()
        if not row or row['kind']!=kind:
            raise InputError('항목을 데이터에서 찾을 수 없습니다: '+eid)
        if not row['body_json'] and not allow_conflict:
            raise InputError('이 항목은 구조 데이터가 부족하여 편성할 수 없습니다.')
        body=json.loads(row['body_json']) if row['body_json'] else {}
        if kind in ('identity','ego') and body.get('hidden'):
            raise InputError('게임의 숨김 정의는 직접 편성할 수 없습니다.')
        return body

    @staticmethod
    def valid_record(record,ids):
        if not isinstance(record,dict) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',record.get('id','')) or record['id'] in ids:
            raise InputError('기록 ID가 잘못됐거나 중복됐습니다.')
        ids.add(record['id'])
        if not isinstance(record.get('release_id'),str) or not re.fullmatch(r'catalog-[0-9a-f]{16}',record['release_id']):
            raise InputError('기록에 데이터 버전이 필요합니다.')
        if not isinstance(record.get('name'),str) or not record['name'].strip() or len(record['name'])>100:
            raise InputError('이름은 1~100자로 입력해 주세요.')
        if not isinstance(record.get('notes',''),str) or len(record.get('notes',''))>10000:
            raise InputError('메모는 10,000자 이내로 입력해 주세요.')

    def save_workspace(self, revision, data):
        integer(revision,0,1_000_000_000,'저장 버전')
        self.validate_workspace(data)
        data={**data,'owned':sorted(set(data['owned']) | set(DEFAULT_IDENTITIES))}
        stamp=self.now()
        with closing(self.user_connection()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            current=conn.execute('SELECT revision,body FROM workspace WHERE id=1').fetchone()
            if current['revision']!=revision:
                raise ConflictError('다른 창에서 저장된 변경이 있습니다. 새로고침한 뒤 다시 시도해 주세요.')
            conn.execute('INSERT OR IGNORE INTO workspace_history VALUES(?,?,?)',(revision,current['body'],stamp))
            conn.execute('UPDATE workspace SET revision=?,body=?,updated_at=? WHERE id=1',(revision+1,json.dumps(data,ensure_ascii=False),stamp))
        return self.workspace()
