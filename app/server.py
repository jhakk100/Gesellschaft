"""Loopback-only local web application; catalog and user saves remain on disk."""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .service import ROOT, Service, InputError, ConflictError, DEFAULT_IDENTITIES

WEB = ROOT / 'web'


class AppServer(ThreadingHTTPServer):
    daemon_threads=True

    def __init__(self,address,service=None):
        self.service=service or Service()
        self.token=secrets.token_urlsafe(32)
        super().__init__(address,Handler)


class Handler(BaseHTTPRequestHandler):
    server_version='Gesellschaft/0.1'

    def respond(self,status,payload,content_type='application/json; charset=utf-8',extra=None):
        body=payload if isinstance(payload,bytes) else json.dumps(payload,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store' if content_type.startswith('application/json') else 'no-cache')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for key,value in (extra or {}).items():
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(body)

    def allowed_host(self):
        port=self.server.server_port
        return self.headers.get('Host') in (f'127.0.0.1:{port}',f'localhost:{port}')

    def do_GET(self):
        if not self.allowed_host():
            return self.respond(403,{'error':'로컬 앱 주소로 접속해 주세요.'})
        parsed=urlsplit(self.path)
        params={k:v[-1] for k,v in parse_qs(parsed.query).items()}
        try:
            service=self.server.service
            if parsed.path=='/api/health':
                return self.respond(200,{'app':'gesellschaft','status':'ready','pid':os.getpid()})
            if parsed.path=='/api/bootstrap':
                assets_path=WEB/'assets/catalog-manifest.json'
                assets=json.loads(assets_path.read_text(encoding='utf-8'))['assets'] if assets_path.exists() else {}
                return self.respond(200,{'active':service.active(),'workspace':service.workspace(),'token':self.server.token,
                                        'default_owned':list(DEFAULT_IDENTITIES),
                                        'keyword_names':service.keyword_names(),
                                        'assets':{eid:value['url'] for eid,value in assets.items() if 'url' in value}})
            if parsed.path=='/api/catalog':
                return self.respond(200,service.list_catalog(params))
            if parsed.path=='/api/entity':
                return self.respond(200,service.detail(params.get('id'),params.get('release')))
            if parsed.path=='/api/rules':
                return self.respond(200,service.rules())
            if parsed.path=='/api/extractions':
                return self.respond(200,service.active_extractions())
            if parsed.path=='/api/policy':
                return self.respond(200,json.loads((ROOT/'config/update-policy.json').read_text(encoding='utf-8')))
            if parsed.path=='/api/workspace':
                return self.respond(200,service.workspace())
            if parsed.path=='/api/export':
                return self.respond(200,{'format':'gesellschaft-workspace','schema_version':1,'workspace':service.workspace()},extra={'Content-Disposition':'attachment; filename="gesellschaft-backup.json"'})
            if parsed.path.startswith('/api/'):
                return self.respond(404,{'error':'해당 기능을 찾을 수 없습니다.'})
            relative='index.html' if parsed.path=='/' else parsed.path.lstrip('/')
            file=(WEB/relative).resolve()
            if not file.is_relative_to(WEB.resolve()) or not file.is_file():
                return self.respond(404,{'error':'파일을 찾을 수 없습니다.'})
            mime=mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
            if file.suffix=='.js':
                mime='text/javascript'
            return self.respond(200,file.read_bytes(),mime+('; charset=utf-8' if mime.startswith('text/') else ''))
        except KeyError:
            self.respond(404,{'error':'해당 항목을 찾을 수 없습니다.'})
        except (InputError,ValueError,TypeError) as error:
            self.respond(400,{'error':str(error)})
        except Exception as error:
            print('GET failed:',repr(error),file=sys.stderr,flush=True)
            self.respond(500,{'error':'데이터를 읽지 못했습니다. 서버 로그를 확인해 주세요.'})

    def do_POST(self):
        if not self.allowed_host():
            return self.respond(403,{'error':'허용되지 않은 요청입니다.'})
        origins={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
        if self.headers.get('Origin') not in origins or not secrets.compare_digest(self.headers.get('X-Gesellschaft-Token',''),self.server.token):
            return self.respond(403,{'error':'화면을 새로고침한 뒤 다시 시도해 주세요.'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=2_000_000:
                raise InputError('저장 데이터 크기가 잘못됐습니다.')
            if not self.headers.get('Content-Type','').startswith('application/json'):
                raise InputError('JSON 요청이 필요합니다.')
            payload=json.loads(self.rfile.read(length))
            if self.path=='/api/workspace':
                return self.respond(200,self.server.service.save_workspace(payload.get('revision'),payload.get('data')))
            if self.path=='/api/shutdown':
                self.respond(200,{'status':'stopping'})
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            self.respond(404,{'error':'해당 기능을 찾을 수 없습니다.'})
        except ConflictError as error:
            self.respond(409,{'error':str(error)})
        except (InputError,ValueError,TypeError,KeyError) as error:
            self.respond(400,{'error':str(error)})
        except Exception as error:
            print('POST failed:',repr(error),file=sys.stderr,flush=True)
            self.respond(500,{'error':'저장하지 못했습니다. 기존 저장 기록은 유지됩니다.'})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    args=parser.parse_args()
    server=AppServer(('127.0.0.1',args.port))
    runtime=ROOT/'data/user/runtime.json'
    runtime.write_text(json.dumps({'app':'gesellschaft','pid':os.getpid(),'url':f'http://127.0.0.1:{server.server_port}'}),encoding='utf-8')
    print(f'Gesellschaft ready: http://127.0.0.1:{server.server_port}',flush=True)
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__=='__main__':
    main()
