"""Local-only REST workbench for corpus preparation, reviews, tasks and exports."""
import argparse
import errno
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import re
from secrets import token_hex
import shutil
from threading import Lock
from urllib.parse import parse_qs, unquote, urlsplit

import review_client
from start_workbench import configured_model
import workbench_store as artifacts
from workbench_service import ApiError, Workbench, allow_fields, choice, fingerprint, integer, read, workspace_lock
from workbench_spec import specification

ROOT = Path(__file__).resolve().parent
MAX_UPLOAD = 64 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024
ASSETS = {'/': ('workbench.html','text/html'), '/workbench_ui.js': ('workbench_ui.js','text/javascript'),
          '/workbench.css': ('workbench.css','text/css'),
          '/workbench_studio.css': ('workbench_studio.css','text/css'),
          '/workbench_projects.css': ('workbench_projects.css','text/css'),
          '/workbench_review.css': ('workbench_review.css','text/css'),
          '/workbench_pixels.svg': ('workbench_pixels.svg','image/svg+xml'),
          '/pixel-studio.png': ('docs/images/pixel-studio.png','image/png'),
          '/library-desk.webp': ('docs/images/library-desk.webp','image/webp'),
          '/examples/upload/chapter-01.zh.txt': ('examples/upload/chapter-01.zh.txt','text/plain'),
          '/examples/upload/chapter-01.en.txt': ('examples/upload/chapter-01.en.txt','text/plain'),
          '/ui_language.js': ('ui_language.js','text/javascript'), '/docs': ('workbench_docs.html','text/html'),
          '/examples/source_units.jsonl': ('examples/source_units.jsonl','application/x-ndjson'),
          '/examples/studio_sample.en.jsonl': ('examples/studio_sample.en.jsonl','application/x-ndjson'),
          '/examples/studio_sample.zh.jsonl': ('examples/studio_sample.zh.jsonl','application/x-ndjson'),
          '/examples/source_units.zh.jsonl': ('examples/source_units.zh.jsonl','application/x-ndjson')}
METHODS = [(re.compile(re.sub(r'\{\w+\}', '[^/]+', path)), set(v.upper() for v in ops))
           for path, ops in specification()['paths'].items()]


def json_object(raw):
    def unique(pairs):
        obj = {}
        for key, val in pairs:
            if key in obj:
                raise ValueError('Duplicate JSON key: ' + key)
            obj[key] = val
        return obj
    result = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique,
                        parse_constant=invalid_number)
    if not isinstance(result, dict):
        raise ValueError('Expected a JSON object')
    return result


def invalid_number(_):
    raise ValueError('Non-finite JSON number')


def make_handler(app, provider=None):
    # Rotate an opaque version even on a key-only edit or a server restart.
    # Replace the whole snapshot so in-flight requests keep their recipient.
    connection_lock = Lock()
    connection = (dict(provider) if provider else None, token_hex(16))
    class Handler(BaseHTTPRequestHandler):
        server_version = 'APT-Workbench/1'
        timeout = 45

        def send_data(self, data, code=200, mime='application/json; charset=utf-8', location=None):
            if not isinstance(data, bytes):
                data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            if location:
                self.send_header('Location', location)
            self.end_headers()
            self.wfile.write(data)

        def raw(self, media, limit, *, optional=False):
            if self.headers.get('Transfer-Encoding'):
                raise ApiError(400,'invalid_transfer','Use a body with Content-Length.')
            header = self.headers.get('Content-Length')
            if header is None:
                if optional:
                    return b''
                raise ApiError(411,'length_required','Content-Length is required.')
            if not header.isascii() or not header.isdecimal():
                raise ValueError('Invalid Content-Length')
            size = int(header)
            if size > limit:
                raise ApiError(413,'body_too_large',f'Maximum allowed bytes: {limit}')
            if not size and optional:
                return b''
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError('Incomplete request body')
            if self.headers.get_content_type() not in media:
                raise ApiError(415,'unsupported_media_type','Expected '+', '.join(sorted(media)))
            return body

        def body(self, *, optional=False):
            raw = self.raw({'application/json'}, MAX_JSON, optional=optional)
            return json_object(raw) if raw else {}

        def send_zip(self, path, filename):
            with path.open('rb') as stream:
                self.send_response(200)
                self.send_header('Content-Type','application/zip')
                self.send_header('Content-Length',str(os.fstat(stream.fileno()).st_size))
                self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                shutil.copyfileobj(stream,self.wfile)

        def guard(self):
            host = self.headers.get('Host','').lower()
            port = self.server.server_port
            allowed = {f'localhost:{port}', f'127.0.0.1:{port}'}
            if port==80:
                allowed.update(('localhost','127.0.0.1'))
            if host not in allowed or (self.command!='GET' and self.headers.get('Sec-Fetch-Site')=='cross-site'):
                raise ApiError(403,'local_only','Use the local workbench origin.')
            origin = self.headers.get('Origin')
            if origin and origin.lower() != 'http://' + host:
                raise ApiError(403,'wrong_origin','Cross-origin requests are disabled.')

        def handle_route(self):
            nonlocal connection
            self.guard()
            url = urlsplit(self.path)
            path = url.path
            method=self.command
            query=parse_qs(url.query,keep_blank_values=True)
            def param(name, default):
                values=query.get(name,[default])
                if len(values)!=1:
                    raise ValueError('Repeated query parameter: '+name)
                return values[0]
            if method=='GET' and path in ASSETS:
                name, mime=ASSETS[path]
                if mime.startswith('text/') or mime == 'application/x-ndjson':
                    mime += '; charset=utf-8'
                return self.send_data((ROOT/name).read_bytes(), mime=mime)
            if method=='GET' and path=='/openapi.json':
                return self.send_data(specification())
            prefix = '/api/v1/'
            if not path.startswith(prefix):
                raise ApiError(404,'not_found','Unknown route')
            methods = next((verbs for pattern, verbs in METHODS if pattern.fullmatch(path)), None)
            if methods is None:
                raise ApiError(404,'not_found','Unknown route')
            if method not in methods:
                permitted=', '.join(sorted(methods))
                self.send_response(405)
                self.send_header('Allow',permitted)
                data=json.dumps({'error':{'code':'method_not_allowed','message':'Use '+permitted}}).encode()
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            s=[unquote(piece) for piece in path[len(prefix):].split('/')]
            if s==['model-connection']:
                replacement=None
                if method=='PUT':
                    b=self.body()
                    allow_fields(b,('endpoint','model','key','allow_remote_http'))
                    endpoint,model,key=b.get('endpoint'),b.get('model'),b.get('key')
                    if not all(isinstance(x,str) and x.strip() and len(x)<2048 for x in (endpoint,model)):
                        raise ValueError('Enter the model URL and model name.')
                    consent=b.get('allow_remote_http',False)
                    if not isinstance(consent,bool):
                        raise ValueError('allow_remote_http must be a boolean.')
                    endpoint=review_client.chat_endpoint(endpoint,allow_remote_http=consent)
                    if key is not None and (not isinstance(key,str) or len(key)>8192 or any(ord(c)<32 for c in key)):
                        raise ValueError('Invalid credential.')
                    replacement=dict(endpoint=endpoint,model=model.strip(),key=key or None)
                with connection_lock:
                    if method in ('PUT','DELETE'):
                        connection=(replacement,token_hex(16))
                    cfg,version=connection
                # Provider paths may include private deployment identifiers.
                addr=urlsplit(cfg['endpoint']) if cfg else None
                return self.send_data(dict(configured=bool(cfg),version=version,service=addr.hostname if addr else None,
                                           destination=f'{addr.scheme}://{addr.netloc.rpartition("@")[2]}' if addr else None,
                                           model=cfg['model'] if cfg else None))
            if method=='GET' and s==['health']:
                with connection_lock:
                    configured=bool(connection[0])
                return self.send_data(dict(version='1',model_ready=app.model_ready(),model_service=configured,
                                           max_upload_bytes=MAX_UPLOAD))
            if s==['datasets']:
                if method=='GET':
                    return self.send_data({'items':app.store.datasets()})
                if method=='POST':
                    raw=self.raw({'application/x-ndjson','application/jsonl','application/octet-stream'},MAX_UPLOAD)
                    row=app.store.upload(raw, param('name','chapters.jsonl'))
                    return self.send_data(row,201,location=prefix+'datasets/'+row['id'])
            if method=='GET' and len(s)==2 and s[0]=='datasets':
                return self.send_data(app.store.dataset(s[1]))
            if method=='GET' and len(s)==3 and s[0]=='datasets' and s[2]=='excerpt':
                author=param('author', '')
                if not author.strip():
                    raise ValueError('An author is required for a project excerpt.')
                return self.send_data(app.store.excerpt(s[1],author))
            if method=='GET' and len(s) in (3,4) and s[0]=='datasets' and s[2]=='units':
                if len(s)==4:
                    return self.send_data(app.store.unit(s[1],s[3]))
                offset=integer(int(param('offset','0')),'offset',0,2**31-1)
                limit=integer(int(param('limit','20')),'limit',1,100)
                return self.send_data(app.store.units(s[1],param('q',''),offset,limit))
            if s==['runs']:
                if method=='GET':
                    return self.send_data({'items':app.all_runs()})
                if method=='POST':
                    row=app.create(self.body(),self.headers.get('Idempotency-Key'))
                    return self.send_data(row,202,location=prefix+'runs/'+row['id'])
            if len(s)<2 or s[0]!='runs':
                raise ApiError(404,'not_found','Unknown resource')
            rid=s[1]
            tail=s[2:]
            if tail==['delivery'] and method=='GET':
                return self.send_data(app.delivery(rid))
            if tail==['delivery','tasks'] and method=='POST':
                allow_fields(self.body(optional=True),())
                child=app.start_delivery_tasks(rid)
                return self.send_data(child,202,location=prefix+'runs/'+child['id'])
            if tail==['delivery','prepare'] and method=='POST':
                allow_fields(self.body(optional=True),())
                app.delivery_zip(rid)
                return self.send_data({'ready':True})
            if tail==['delivery','download'] and method=='GET':
                project=app.get(rid)
                parent=project['config'].get('parent_run_id',rid)
                with app.lock(parent):
                    return self.send_zip(app.delivery_zip(rid),f'project-{parent}.zip')
            if tail==['sampling'] and method=='GET':
                run=app.get(rid)
                if run['config']['kind']!='corpus':
                    raise ApiError(404,'not_found','Sampling applies to corpus extraction.')
                path=app.folder(rid)/'engine'/'sampling_report.json'
                return self.send_data({'report':read(path) if path.is_file() else None})
            if not tail and method=='GET':
                return self.send_data(app.get(rid))
            if tail==['resume'] and method=='POST':
                allow_fields(self.body(optional=True),())
                return self.send_data(app.resume(rid),202)
            if tail==['jobs'] and method=='GET':
                return self.send_data({'items':app.pending(rid)})
            if len(tail)>=2 and tail[0]=='jobs':
                jid=tail[1]
                if tail[2:] in (['source'],['passages']) and method=='GET':
                    cid=param('candidate_id','') if tail[2]=='source' else None
                    if cid=='':
                        raise ValueError('A candidate ID is required.')
                    with app.lock(rid):
                        cfg=app.get(rid)['config']
                        if cfg['kind']!='corpus':
                            raise KeyError('Source lookup is available for corpus reviews only')
                        job=next((j for j in app.pending(rid) if j['id']==jid),None)
                        if job is None:
                            raise KeyError('Unknown pending job')
                        engine=app.folder(rid)/'engine'
                        if tail[2]=='passages':
                            data=app.store.review_passages(cfg,engine,job)
                        else:
                            data=app.store.review_source(cfg,engine,job,cid)
                    return self.send_data(data)
                if len(tail)==2 and method=='GET':
                    job=next((j for j in app.pending(rid) if j['id']==jid),None)
                    if job is None:
                        raise KeyError('Unknown pending job')
                    return self.send_data(job)
                if len(tail)==2 and method=='PUT':
                    run=app.submit(rid,jid,self.body(),self.headers.get('X-Review-Token'))
                    return self.send_data(run)
                if tail[2:]==['claim'] and method=='POST':
                    b=self.body()
                    allow_fields(b,('owner','ttl_seconds'))
                    return self.send_data(app.claim(rid,jid,b.get('owner'),b.get('ttl_seconds',300)))
                if tail[2:]==['execute'] and method=='POST':
                    b=self.body(optional=True)
                    allow_fields(b,('connection_version',))
                    # Match and pin the displayed recipient before claiming a job.
                    # Older API clients may omit the version to use the current one.
                    with connection_lock:
                        provider,version=connection
                        if b.get('connection_version',version)!=version:
                            raise ApiError(409,'model_connection_changed','The model connection changed. Check the recipient and try again.')
                    if not provider:
                        raise ApiError(409,'model_service_unconfigured','Open the model settings on the review page to connect a model.')
                    job=next((j for j in app.pending(rid) if j['id']==jid),None)
                    if job is None:
                        raise ApiError(409,'not_pending','The job is not pending.')
                    lease=app.claim(rid,jid,'configured-model',300)
                    try:
                        answer=review_client.complete(job['packet'],provider['endpoint'],provider['model'],provider['key'],120)
                        payload={'actor':'workbench-'+jid,'model':provider['model'],'response':answer}
                        run=app.submit(rid,jid,payload,lease['token'])
                    except ApiError:
                        raise
                    except (ValueError, OSError, KeyError, IndexError, TypeError) as error:
                        raise ApiError(502,'model_job_failed','Model request failed or response did not match the job contract.') from error
                    finally:
                        with app.lock(rid):
                            file=app.folder(rid)/'leases'/fingerprint(jid)
                            if file.exists() and read(file)['token']==lease['token']:
                                file.unlink()
                    return self.send_data(run)
            if tail==['paragraph-questions'] and method=='GET':
                cfg, work, _ = app.output(rid)
                path = artifacts.question_file(cfg, work)
                if path is None or not path.is_file():
                    raise ApiError(404, 'questions_unavailable', 'This project has no separate question file.')
                allow_fields(query, ('offset', 'sample_id'))
                if 'offset' in query and 'sample_id' in query:
                    raise ValueError('Choose either offset or sample_id')
                offset = integer(int(param('offset','0')), 'offset', 0, 2**31-1)
                return self.send_data(artifacts.paragraph_question(path, offset, param('sample_id','')))
            if tail and tail[0] in ('results','annotations','download'):
                cfg, work, folder=app.output(rid)
                if len(tail) in (2,3) and tail[0]=='results' and method=='GET':
                    if len(tail)==3:
                        return self.send_data(artifacts.result(cfg,work,tail[1],tail[2]))
                    offset=integer(int(param('offset','0')),'offset',0,2**31-1)
                    limit=integer(int(param('limit','20')),'limit',1,100)
                    decision = param('decision','')
                    notes = ()
                    if decision:
                        choice(decision, ('unmarked', *artifacts.DECISIONS), 'decision')
                        with app.lock(rid):
                            notes = artifacts.list_annotations(folder)
                    return self.send_data(artifacts.results(cfg,work,tail[1],param('q',''),offset,limit,
                                                            decision=decision, notes=notes))
                if tail==['annotations'] and method=='GET':
                    with app.lock(rid):
                        notes=artifacts.list_annotations(folder)
                    return self.send_data({'items':notes})
                if len(tail)==3 and tail[0]=='annotations' and method=='PUT':
                    b=self.body()
                    allow_fields(b,('decision','note'))
                    decision=choice(b.get('decision'),('accept','reject','flag'),'decision')
                    note=b.get('note','')
                    if not isinstance(note,str) or len(note)>12000:
                        raise ValueError('note must be text up to 12000 characters')
                    with app.lock(rid):
                        artifacts.result(cfg,work,tail[1],tail[2])
                        item=artifacts.set_annotation(folder,tail[1],tail[2],decision,note)
                    return self.send_data(item)
                if tail==['download'] and method=='GET':
                    selection=choice(param('selection','all'),('all','accepted','training'),'selection')
                    suffix='-'+selection if selection!='all' else ''
                    with app.lock(rid):
                        try:
                            archive=artifacts.download(cfg,work,folder,selection)
                        except artifacts.EmptySelection as error:
                            raise ApiError(409,'empty_selection',str(error)) from error
                        self.send_zip(archive,f'apt-{rid}{suffix}.zip')
                    return
            raise ApiError(404,'not_found','Unknown route or method.')

        def dispatch(self):
            try:
                self.handle_route()
            except (ConnectionResetError,ConnectionAbortedError,BrokenPipeError,TimeoutError):
                self.close_connection=True
            except ApiError as error:
                self.send_data({'error':{'code':error.code,'message':str(error)}},error.status)
            except (KeyError,FileNotFoundError) as error:
                self.send_data({'error':{'code':'not_found','message':str(error)}},404)
            except (ValueError,UnicodeError) as error:
                self.send_data({'error':{'code':'invalid_input','message':str(error)}},422)
            except Exception:
                logging.exception('Workbench operation failed')
                self.send_data({'error':{'code':'internal_error','message':'Operation failed; see the local server log.'}},500)
        do_GET=do_POST=do_PUT=do_PATCH=do_DELETE=dispatch
    return Handler


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=Path.home()/'.apt-bench'/'workbench')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--model-path',type=Path,
                        help='Local E5 folder; defaults to APT_E5_MODEL_PATH or models/multilingual-e5-small')
    parser.add_argument('--endpoint',help='Optional Chat Completions endpoint or /v1 base URL')
    parser.add_argument('--model',help='Model served by the endpoint')
    parser.add_argument('--key-env',help='Name of environment variable for the optional service credential')
    a=parser.parse_args()
    if bool(a.endpoint)!=bool(a.model) or (a.key_env and (not a.endpoint or not os.environ.get(a.key_env))):
        parser.error('Supply --endpoint and --model together; --key-env must name an existing credential.')
    provider=None
    if a.endpoint:
        try:
            endpoint=review_client.chat_endpoint(a.endpoint,allow_remote_http=True)
        except ValueError as error:
            parser.error(str(error))
        provider=dict(endpoint=endpoint,model=a.model,key=os.environ.get(a.key_env) if a.key_env else None)
    with workspace_lock(a.data_dir):
        app=Workbench(a.data_dir,a.model_path or configured_model())
        try:
            try:
                server = ThreadingHTTPServer(('127.0.0.1',a.port),make_handler(app,provider))
            except OSError as error:
                if error.errno == errno.EADDRINUSE or getattr(error, 'winerror', None) == 10048:
                    parser.error(f'端口 {a.port} 已占用，添加 --port 0 自动选择空闲端口。'
                                 f' Port {a.port} is busy. Retry with --port 0 to choose a free port.')
                raise
            with server:
                print(f'http://127.0.0.1:{server.server_port}/',flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
        finally:
            app.close()


if __name__=='__main__':
    main()

