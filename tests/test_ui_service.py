import copy
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path
from datetime import datetime

from app.service import Service, InputError, ConflictError, DEFAULT_IDENTITIES
from app.server import AppServer


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='gesellschaft-ui-test-')
        self.service=Service(Path(self.temp.name)/'workspace.sqlite3')
        release=self.service.active()['release_id']
        self.deck={'id':'test-deck','name':'테스트 편성','mode':'game','release_id':release,'notes':'검증용',
                   'members':[{'sinner':1,'identity':'identity:10101','role':'active','egos':['ego:20101'],
                               'skills':[{'id':'skill:1010101','count':3},{'id':'skill:1010102','count':2},{'id':'skill:1010103','count':1}]}]}
        self.data={'owned':['identity:10101','ego:20101'],'decks':[self.deck],'runs':[]}

    def tearDown(self):
        self.temp.cleanup()

    def test_save_survives_service_restart_and_keeps_history(self):
        saved=self.service.save_workspace(0,self.data)
        self.assertEqual(saved['revision'],1)
        restarted=Service(self.service.user_path)
        self.assertEqual(restarted.workspace()['decks'][0]['name'],'테스트 편성')
        with closing(sqlite3.connect(self.service.user_path)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM workspace_history').fetchone()[0],1)

    def test_base_lcb_identities_are_always_owned_without_default_egos(self):
        self.assertEqual(set(self.service.workspace()['owned']),set(DEFAULT_IDENTITIES))
        saved=self.service.save_workspace(0,{'owned':[],'decks':[],'runs':[]})
        self.assertEqual(set(saved['owned']),set(DEFAULT_IDENTITIES))
        self.assertFalse(any(e.startswith('ego:') for e in saved['owned']))

    def test_existing_collection_migration_preserves_records_and_is_idempotent(self):
        legacy={'owned':['identity:10117','ego:20101'],'decks':[self.deck],'runs':[]}
        with closing(sqlite3.connect(self.service.user_path)) as conn,conn:
            conn.execute('UPDATE workspace SET revision=5,body=? WHERE id=1',(json.dumps(legacy),))
        migrated=Service(self.service.user_path).workspace()
        self.assertEqual(migrated['revision'],6)
        self.assertEqual(set(migrated['owned']),set(DEFAULT_IDENTITIES)|set(legacy['owned']))
        self.assertEqual(migrated['decks'],legacy['decks'])
        self.assertEqual(Service(self.service.user_path).workspace()['revision'],6)

    def test_ownership_groups_are_disjoint_sorted_and_move_on_registration(self):
        self.service.save_workspace(0,self.data)
        params={'kind':'identity','order':'formation','limit':'200'}
        owned=self.service.list_catalog({**params,'owned':'1'})
        missing=self.service.list_catalog({**params,'owned':'missing'})
        owned_ids={r['id'] for r in owned['items']};missing_ids={r['id'] for r in missing['items']}
        self.assertFalse(owned_ids & missing_ids)
        self.assertEqual(owned['total']+missing['total'],self.service.list_catalog(params)['total'])
        for group in (owned,missing):
            keys=[(r['sinner'],int(r['id'].split(':')[1])) for r in group['items']]
            self.assertEqual(keys,sorted(keys))
        self.assertIn('identity:10115',missing_ids)
        self.data['owned'].append('identity:10115')
        self.service.save_workspace(1,self.data)
        self.assertIn('identity:10115',{r['id'] for r in self.service.list_catalog({**params,'owned':'1'})['items']})
        self.assertNotIn('identity:10115',{r['id'] for r in self.service.list_catalog({**params,'owned':'missing'})['items']})

    def test_stale_save_cannot_overwrite_changes(self):
        self.service.save_workspace(0,self.data)
        with self.assertRaises(ConflictError):
            self.service.save_workspace(0,{'owned':[],'decks':[],'runs':[]})
        self.assertEqual(len(self.service.workspace()['decks']),1)

    def test_duplicate_sinner_and_wrong_ego_rejected(self):
        data=copy.deepcopy(self.data)
        data['decks'][0]['members']*=2
        with self.assertRaises(InputError):
            self.service.save_workspace(0,data)
        data=copy.deepcopy(self.data)
        data['decks'][0]['members'][0]['egos']=['ego:20201']
        with self.assertRaises(InputError):
            self.service.save_workspace(0,data)

    def test_modified_skill_counts_require_sandbox(self):
        data=copy.deepcopy(self.data)
        data['decks'][0]['members'][0]['skills'][0]['count']=1
        with self.assertRaises(InputError):
            self.service.save_workspace(0,data)
        data['decks'][0]['mode']='sandbox'
        self.service.save_workspace(0,data)

    def test_run_snapshot_stays_when_original_deck_changes(self):
        self.data['runs']=[{'id':'test-run','name':'테스트 진행','release_id':self.deck['release_id'],
                           'deck_id':self.deck['id'],'deck_snapshot':copy.deepcopy(self.deck),'floor':1,
                           'difficulty':'normal','cost':100,'gifts':[{'id':'gift:9001','level':2}],
                           'targets':['gift:9001'],'notes':'','status':'ongoing'}]
        self.service.save_workspace(0,self.data)
        self.data['decks'][0]['name']='바뀐 원래 편성'
        saved=self.service.save_workspace(1,self.data)
        self.assertEqual(saved['runs'][0]['deck_snapshot']['name'],'테스트 편성')
        self.assertEqual(saved['runs'][0]['gifts'][0]['level'],2)

    def test_unknown_gift_upgrade_and_invalid_floor_rejected(self):
        run={'id':'test-run','name':'진행','release_id':self.deck['release_id'],'deck_id':None,'deck_snapshot':None,
             'floor':1,'difficulty':'normal','cost':0,'gifts':[{'id':'gift:9002','level':2}], 'targets':[],'notes':'','status':'ongoing'}
        self.data['runs']=[run]
        with self.assertRaises(InputError):
            self.service.save_workspace(0,self.data)
        run['gifts']=[];run['floor']=12
        with self.assertRaises(InputError):
            self.service.save_workspace(0,self.data)
        self.assertEqual(self.service.workspace()['revision'],0)

    def test_catalog_filters_and_upgrade_text_ids(self):
        result=self.service.list_catalog({'kind':'identity','sinner':'1','limit':'200'})
        self.assertTrue(all(r['sinner']==1 for r in result['items']))
        gift=self.service.detail('gift:9001')
        self.assertTrue(any(t['localize_id']=='19001' and t['language']=='kr' for t in gift['texts']))
        skill=self.service.detail('skill:1010101')
        self.assertEqual(skill['name_ko'],'쳐내기')
        self.assertEqual(self.service.keyword_names().get('Combustion'),'화상')

    def test_hidden_ego_definition_is_not_directly_equippable(self):
        result=self.service.list_catalog({'kind':'ego','sinner':'1','limit':'200'})
        self.assertNotIn('ego:201011',[r['id'] for r in result['items']])
        self.assertTrue(self.service.detail('ego:201011')['body']['hidden'])
        self.data['decks'][0]['members'][0]['egos']=['ego:201011']
        with self.assertRaises(InputError):
            self.service.save_workspace(0,self.data)

    def test_new_identity_extraction_is_time_bounded(self):
        result=self.service.active_extractions(datetime.fromisoformat('2026-11-30T16:00:00+09:00'))
        ids=[item['id'] for banner in result['banners'] for item in banner['items']]
        self.assertEqual(ids,['identity:10117','identity:11217'])
        self.assertEqual(self.service.active_extractions(datetime.fromisoformat('2026-11-26T11:59:59+09:00'))['banners'],[])
        self.assertEqual(self.service.active_extractions(datetime.fromisoformat('2026-12-10T10:00:00+09:00'))['banners'],[])

    def test_theory_collection_and_hypothesis_are_persisted(self):
        theory=copy.deepcopy(self.deck)
        theory.update(id='theory-deck',category='theory',hypothesis='보조 키워드와 기프트의 복합 조합',conditions='특정 기프트 필요',test_results='아직 사용 전',experiment_status='untested')
        self.data['decks'].append(theory)
        saved=self.service.save_workspace(0,self.data)
        self.assertEqual(len([d for d in saved['decks'] if d.get('category','user')=='user']),1)
        self.assertEqual(len([d for d in saved['decks'] if d.get('category')=='theory']),1)
        self.assertEqual(saved['decks'][1]['experiment_status'],'untested')
        self.assertEqual(saved['decks'][1]['hypothesis'],theory['hypothesis'])

    def test_api_token_host_and_persistence(self):
        server=AppServer(('127.0.0.1',0),self.service)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(url+'/') as response:
                self.assertEqual(response.status,200)
                self.assertIn('frame-ancestors',response.headers['Content-Security-Policy'])
            with urllib.request.urlopen(url+'/api/bootstrap') as response:
                token=json.load(response)['token']
            body=json.dumps({'revision':0,'data':self.data}).encode()
            request=urllib.request.Request(url+'/api/workspace',data=body,headers={'Content-Type':'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urllib.request.urlopen(request)
            self.assertEqual(denied.exception.code,403)
            request=urllib.request.Request(url+'/api/workspace',data=body,headers={'Content-Type':'application/json','Origin':url,'X-Gesellschaft-Token':token})
            with urllib.request.urlopen(request) as response:
                self.assertEqual(json.load(response)['revision'],1)
            hostile=urllib.request.Request(url+'/api/bootstrap',headers={'Host':'untrusted.invalid'})
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urllib.request.urlopen(hostile)
            self.assertEqual(denied.exception.code,403)
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':
    unittest.main(verbosity=2)
