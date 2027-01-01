"""Local run lifecycle and review ownership for the /api/v1 workbench."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from threading import RLock
import time
import uuid

from sampling import DENSITY
from start_workbench import valid_model
import workbench_engine as engine
import workbench_delivery as delivery
from workbench_store import Store, boundary_counts, question_file


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('x', encoding='utf-8') as out:
            json.dump(obj, out, ensure_ascii=False, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def fingerprint(body):
    data = json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


@contextmanager
def workspace_lock(root):
    """Only one local server may own a storage directory; OS releases the lock on exit."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.workbench.lock').open('a+b') as stream:
        if stream.seek(0, 2) == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError('A workbench already owns this data directory.') from error
        yield


def text_field(value, name, limit=256):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{name} must be nonempty text of at most {limit} characters')
    return value


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer in [{low}, {high}]')
    return value


def allow_fields(body, names):
    if set(body) - set(names):
        raise ValueError('Unknown fields: ' + ', '.join(sorted(set(body) - set(names))))


def choice(value, options, name):
    if value not in options:
        raise ValueError(f'{name} must be one of {", ".join(options)}')
    return value


class Workbench:
    def __init__(self, root, model_path=None):
        self.root = Path(root).resolve()
        self.store = Store(self.root)
        self.model = Path(model_path).resolve() if model_path else None
        self.runs_dir = self.root / 'runs'
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.mutex = RLock()
        self.metadata_lock = RLock()
        self.run_locks = {}
        self.delivery_counts = {}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='pipeline')
        for p in self.runs_dir.glob('*/run.json'):
            m = read(p)
            if m['status'] in ('queued', 'running') or (
                    m['status']=='waiting_review' and any((p.parent/'intents').glob('*.json'))):
                self.change(m, 'interrupted', 'Service stopped before the operation completed. Resume this run.')

    def close(self):
        self.pool.shutdown(wait=True)

    def folder(self, rid):
        if not re.fullmatch(r'[0-9a-f]{32}', rid):
            raise KeyError('Unknown run')
        return self.runs_dir / rid

    def lock(self, rid):
        self.folder(rid)
        with self.mutex:
            return self.run_locks.setdefault(rid, RLock())

    def get(self, rid):
        path = self.folder(rid) / 'run.json'
        with self.metadata_lock:
            if not path.is_file():
                raise KeyError('Unknown run')
            return read(path)

    def all_runs(self):
        with self.metadata_lock:
            return sorted((read(p) for p in self.runs_dir.glob('*/run.json')),
                          key=lambda r: r['created_at'], reverse=True)

    def model_ready(self):
        return self.model is not None and valid_model(self.model)

    def change(self, run, status, error=None):
        run.update(status=status, error=error, updated_at=timestamp())
        with self.metadata_lock:
            save(self.folder(run['id'])/'run.json', run)
        return run

    def config(self, body):
        kind = choice(body.get('kind'), ('corpus', 'tasks'), 'kind')
        if kind == 'corpus':
            allow_fields(body, ('kind','dataset_id','author','genre','mode','prompt_language','sentence_target'))
            did = text_field(body.get('dataset_id'), 'dataset_id')
            ds = self.store.dataset(did)
            author = text_field(body.get('author'), 'author')
            if author not in ds['authors']:
                raise ValueError('Selected author is absent from the dataset')
            if not self.model_ready():
                raise ApiError(409, 'model_not_configured', 'Choose a local E5 folder containing tokenizer.json, config.json and the model weights.')
            return dict(kind=kind, dataset_id=did, author=author,
                        genre=choice(body.get('genre','academic'), ('academic','fiction'), 'genre'),
                        mode=choice(body.get('mode','pools'), ('pools','reviewed'), 'mode'),
                        prompt_language=choice(body.get('prompt_language','zh'), ('zh','en'), 'prompt_language'),
                        sampling_policy=DENSITY,
                        sentence_target=integer(body['sentence_target'],'sentence_target',1,1000000) if 'sentence_target' in body else None)
        allow_fields(body, ('kind','parent_run_id','prompt_language','limit','write'))
        pid = text_field(body.get('parent_run_id'), 'parent_run_id')
        parent = self.get(pid)
        pc = parent['config']
        if parent['status'] != 'completed' or pc.get('mode') != 'reviewed' or pc['kind'] != 'corpus':
            raise ApiError(409, 'parent_not_ready', 'A completed reviewed corpus run is required.')
        if not (self.folder(pid)/'engine'/'passages.jsonl').stat().st_size:
            raise ApiError(409, 'no_passages', 'The reviewed parent has no selected passages.')
        writing = body.get('write', False)
        if type(writing) is not bool or (writing and pc['genre'] != 'fiction'):
            raise ValueError('write must be boolean; blind writing is available for fiction')
        return dict(kind=kind, parent_run_id=pid, genre=pc['genre'], write=writing,
                    prompt_language=choice(body.get('prompt_language',pc['prompt_language']), ('zh','en'),'prompt_language'),
                    limit=integer(body.get('limit',5),'limit',1,1000000))

    def create(self, body, request_key=None):
        if request_key is not None:
            text_field(request_key, 'Idempotency-Key', 128)
        with self.mutex:
            if request_key:
                request_path = self.root/'requests'/fingerprint(request_key)
                if request_path.exists():
                    binding = read(request_path)
                    if binding['body'] != fingerprint(body):
                        raise ApiError(409, 'key_reused', 'This Idempotency-Key belongs to another request.')
                    if (self.folder(binding['id'])/'run.json').is_file():
                        return self.get(binding['id'])
            conf = self.config(body)
            rid = uuid.uuid4().hex
            if request_key:
                save(request_path, {'id':rid, 'body':fingerprint(body)})
            run = dict(id=rid, config=conf, created_at=timestamp())
            self.change(run, 'queued')
            self.pool.submit(self.drive, rid)
            return run

    def drive(self, rid):
        with self.lock(rid):
            run = self.change(self.get(rid), 'running')
        conf = run['config']
        folder = self.folder(rid)
        try:
            src = (self.store.source(conf['dataset_id']) if conf['kind']=='corpus'
                   else self.folder(conf['parent_run_id'])/'engine'/'passages.jsonl')
            status = engine.drive(conf, folder/'engine', src, self.model)
            if status not in ('completed','waiting_review'):
                raise RuntimeError('Unexpected engine state')
            with self.lock(rid):
                # A durable intent can survive a crash between engine acceptance and the receipt.
                pending = {p['id'] for p in engine.jobs(conf, folder/'engine')} if status=='waiting_review' else set()
                for path in (folder/'intents').glob('*.json'):
                    intent = read(path)
                    if intent['id'] not in pending:
                        save(folder/'receipts'/path.name, intent)
                    path.unlink()
                self.change(run, status)
        except Exception as error:
            with self.lock(rid):
                self.change(run, 'failed', str(error)[-5000:])

    def resume(self, rid):
        with self.lock(rid):
            run = self.get(rid)
            # A stop after the final receipt was committed can leave this state
            # with no outstanding jobs. Re-enter the native state machine.
            if run['status'] in ('interrupted','failed') or (run['status']=='waiting_review' and not self.pending(rid)):
                self.change(run,'queued')
                self.pool.submit(self.drive, rid)
            return run

    def pending(self, rid):
        with self.lock(rid):
            run = self.get(rid)
            if run['status'] != 'waiting_review':
                return []
            folder = self.folder(rid)
            jobs = engine.jobs(run['config'],folder/'engine')
            for job in jobs:
                path = folder/'leases'/fingerprint(job['id'])
                if path.exists():
                    lease = read(path)
                    if lease['expires_at'] > time.time():
                        job['claim'] = {k:lease[k] for k in ('owner','expires_at')}
            return jobs

    def claim(self, rid, jid, owner, ttl):
        text_field(owner, 'owner', 100)
        integer(ttl,'ttl_seconds',30,3600)
        with self.lock(rid):
            if not any(j['id']==jid for j in self.pending(rid)):
                raise ApiError(409,'not_pending','The job is not pending.')
            path = self.folder(rid)/'leases'/fingerprint(jid)
            if path.exists() and read(path)['expires_at'] > time.time():
                raise ApiError(409,'already_claimed','A reviewer holds an active lease.')
            claim = dict(owner=owner, token=secrets.token_urlsafe(32), expires_at=int(time.time())+ttl)
            save(path,claim)
            return claim

    def submit(self, rid, jid, payload, token):
        with self.lock(rid):
            run = self.get(rid)
            folder = self.folder(rid)
            name = fingerprint(jid)+'.json'
            receipt = folder/'receipts'/name
            binding = dict(id=jid, digest=fingerprint(payload))
            if receipt.exists():
                if read(receipt) != binding:
                    raise ApiError(409,'already_submitted','A different answer was already accepted for this job.')
                return run
            if not any(j['id']==jid for j in self.pending(rid)):
                raise ApiError(409,'not_pending','The job is not pending.')
            lease = folder/'leases'/fingerprint(jid)
            if lease.exists():
                current = read(lease)
                if current['expires_at']>time.time() and not secrets.compare_digest(current['token'],token or ''):
                    raise ApiError(409,'lease_required','Submit the lease token in X-Review-Token.')
            intent = folder/'intents'/name
            save(intent,binding)
            try:
                engine.submit(run['config'],folder/'engine',jid,payload)
            except ValueError:
                intent.unlink(missing_ok=True)
                raise
            except (OSError, RuntimeError) as error:
                self.change(run, 'interrupted', str(error)[-5000:])
                raise
            try:
                save(receipt,binding)
                if not self.pending(rid):
                    self.change(run,'queued')
                    self.pool.submit(self.drive,rid)
            except (OSError, RuntimeError) as error:
                self.change(run, 'interrupted', str(error)[-5000:])
                raise
            # Keep the intent until both the receipt and the next run state are
            # durable. A restart can then reconcile an accepted final answer.
            intent.unlink(missing_ok=True)
            return run

    def output(self, rid):
        run = self.get(rid)
        if run['status'] != 'completed':
            raise ApiError(409, 'outputs_not_ready', 'Outputs become available when this run completes.')
        folder = self.folder(rid)
        return run['config'], folder/'engine', folder

    def cached_delivery_stat(self, run, names, read_count):
        folder = self.folder(run['id'])
        key = run['id'], names
        stamp = delivery.stamps(delivery.engine_paths(folder, names))
        cached = self.delivery_counts.get(key)
        if cached is None or cached[0] != stamp:
            cached = stamp, read_count(folder/'engine')
            self.delivery_counts[key] = cached
        return cached[1]

    def delivery(self, rid):
        requested = self.get(rid)
        pid = requested['config'].get('parent_run_id', rid)
        parent = self.get(pid)
        cfg = parent['config']
        if cfg['kind'] != 'corpus':
            raise ApiError(409, 'invalid_project', 'A project must be rooted in a corpus extraction.')
        counts = dict.fromkeys(('passages','paragraphs','sentences','tasks','training_reserve'))
        state = dict(corpus_run_id=pid, corpus_status=parent['status'], task_run_id=None,
                     task_status=None, stage='corpus', counts=counts,
                     automatic_paragraphs=False, has_paragraph_questions=False)
        try:
            if parent['status'] == 'completed':
                questions = question_file(cfg, self.folder(pid)/'engine')
                state['automatic_paragraphs'] = questions is not None
                files, counter = ((delivery.POOL_FILES, delivery.preview_counts) if cfg['mode'] == 'pools'
                                  else (delivery.CORPUS_FILES, delivery.corpus_counts))
                counts.update(self.cached_delivery_stat(parent, files, counter))
                state['has_paragraph_questions'] = bool(counts['paragraphs'] and questions and questions.is_file())
            if cfg['mode'] == 'pools':
                state['stage'] = 'preview'
                return state
            if parent['status'] != 'completed':
                return state
            state.update(boundary_counts(self.folder(pid)/'engine'))
            if counts['passages'] == 0:
                state['stage'], counts['tasks'] = 'ready', 0
                return state
            full = [r for r in self.all_runs() if r['config'].get('parent_run_id') == pid
                    and r['config']['genre'] == cfg['genre'] and r['config']['limit'] >= counts['passages']]
            if not full:
                state['stage'] = 'tasks_needed'
                return state
            # Prefer a deliverable run, then one making progress, then a
            # resumable one. all_runs() orders alternatives newest first.
            child = min(full, key=lambda r: (r['status'] != 'completed',
                                             r['status'] in ('interrupted','failed')))
            state.update(task_run_id=child['id'], task_status=child['status'], stage='tasks')
            if child['status'] == 'completed':
                state['stage'] = 'ready'
                counts['tasks'] = self.cached_delivery_stat(child, delivery.TASK_FILES[cfg['genre']],
                                                             lambda folder: delivery.task_count(child, folder))
                if counts['tasks'] > counts['passages']:
                    raise ValueError('Approved task count exceeds parent passage count')
            return state
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise ApiError(409, 'delivery_artifacts_incomplete',
                           'The completed run lacks verified delivery metadata: '+str(error)) from error

    def start_delivery_tasks(self, rid):
        pid = self.get(rid)['config'].get('parent_run_id', rid)
        with self.lock(pid):
            state = self.delivery(pid)
            if state['task_run_id']:
                return self.get(state['task_run_id'])
            if state['stage'] != 'tasks_needed':
                raise ApiError(409, 'tasks_not_available', 'Complete a reviewed extraction with accepted passages first.')
            return self.create(dict(kind='tasks', parent_run_id=pid, limit=state['counts']['passages']),
                               'project-tasks-'+pid)

    def delivery_zip(self, rid):
        pid = self.get(rid)['config'].get('parent_run_id', rid)
        with self.lock(pid):
            state = self.delivery(pid)
            if state['stage'] != 'ready':
                raise ApiError(409, 'delivery_not_ready', 'Finish corpus review and writing tasks before downloading the project.')
            parent = self.get(pid)
            child = self.get(state['task_run_id']) if state['task_run_id'] else None
            try:
                source = self.store.source(parent['config']['dataset_id'])
                return delivery.write_archive(self.folder(pid), parent, child, source, state)
            except (OSError, ValueError, TypeError, KeyError) as error:
                raise ApiError(409, 'delivery_artifacts_incomplete',
                               'Could not verify the project files: '+str(error)) from error

