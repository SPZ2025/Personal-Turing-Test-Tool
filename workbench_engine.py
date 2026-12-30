"""Local workbench adapter to the three native pipeline protocols.

The service supplies immutable configuration, a private engine directory and a
per-run lock. drive() advances deterministic stages until completion or a real
review. jobs() is read-only. Each packet exposes the native prompt, semantic
inputs and opaque response bindings, without a filesystem destination. submit()
accepts a native response, or {response, actor, model}. The latter is mandatory
for academic tasks, whose engine records the actual reviewer and model.

All native operations run in a fresh offline child of the service interpreter.
Bad reviewer input raises ValueError without installing an answer or advancing
the run. Local engine, integrity and dependency failures raise RuntimeError.
"""
from contextlib import contextmanager, redirect_stdout
import errno
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import uuid
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parent


def _call(operation, config, engine_dir, **args):
    request = dict(operation=operation, config=config, run=str(engine_dir.resolve()), **args)
    env = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
               HF_HUB_DISABLE_TELEMETRY='1', PYTHONUTF8='1')
    env.pop('PYTHONOPTIMIZE', None)  # Native corpus validation uses assertions.
    process = subprocess.run(
        [sys.executable, '-B', '-X', 'utf8', str(Path(__file__).resolve())],
        input=json.dumps(request, allow_nan=False), encoding='utf-8',
        capture_output=True, cwd=ROOT, env=env,
    )
    if process.returncode:
        raise RuntimeError(f'Offline pipeline worker exited with code {process.returncode}.')
    try:
        reply = json.loads(process.stdout)
    except ValueError as error:
        raise RuntimeError('Invalid reply from the offline pipeline worker.') from error
    if 'error' in reply:
        exception = ValueError if reply.get('invalid_response') else RuntimeError
        raise exception(reply['error'])
    return reply['value']


def drive(config, engine_dir: Path, source: Path, model_path: Path | None):
    return _call('drive', config, engine_dir, source=str(source.resolve()),
                 model=str(model_path.resolve()) if model_path else None)


def jobs(config, engine_dir: Path):
    return _call('jobs', config, engine_dir)


def submit(config, engine_dir: Path, job_id, payload):
    _call('submit', config, engine_dir, job_id=job_id, payload=payload)


class InvalidResponse(ValueError):
    pass


def _public(job_id, packet):
    exposed = {key: value for key, value in packet.items() if key not in ('output_path', 'execution_rules')}
    # The final CLI transport rule refers to a private output_path. Preserve
    # the native reviewer's data-handling and response-format instructions.
    if 'execution_rules' in packet:
        exposed['execution_rules'] = packet['execution_rules'][:-1]
    return {'id': job_id, 'stage': packet['stage'], 'packet': exposed}


def _response(req):
    payload = req['payload']
    if not isinstance(payload, dict):
        raise InvalidResponse('Expected a JSON object.')
    try:
        json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, UnicodeError) as error:
        raise InvalidResponse('Response must be UTF-8 JSON.') from error
    if 'response' not in payload:
        return payload, None, None
    if set(payload) - {'response', 'actor', 'model'} or not isinstance(payload['response'], dict):
        raise InvalidResponse('Expected a response object with optional actor and model.')
    return payload['response'], payload.get('actor'), payload.get('model')


def _selected(packets, req):
    job = next((p for p in packets if p['id'] == req['job_id']), None)
    if job is None:
        raise InvalidResponse('Unknown or already answered job.')
    return job['packet']


def _corpus_jobs(e, run):
    protocol = e.verify_protocol(run)
    pending = []
    for stage in e.PROMPTS:
        prompt = e.review_prompt(protocol, stage)
        for path in sorted((run/'jobs'/stage).glob('*.json')):
            destination = run/'results'/stage/path.name
            if destination.exists():
                continue
            packet = e.read(path)
            assert (packet['job_id'] == path.stem and packet['stage'] == stage
                    and Path(packet['output_path']) == destination
                    and packet['prompt'] == prompt and packet['prompt_sha256'] == e.sha(prompt)), 'Issued corpus job changed.'
            for group in packet['groups']:
                original = {k: v for k, v in group.items() if k != 'input_hash'}
                assert group['input_hash'] == e.digest({
                    'stage': stage, 'prompt': packet['prompt_sha256'], 'input': original,
                }), 'Issued corpus input changed.'
            pending.append(_public(path.stem, packet))
    return pending


def _submit_corpus(e, run, req):
    packet = _selected(_corpus_jobs(e, run), req)
    stage, job_id = packet['stage'], packet['job_id']
    answer, _, _ = _response(req)
    if not isinstance(answer.get('results'), list):
        raise InvalidResponse('Expected a results array.')
    # stage_results reads its response from the job's output_path. Point a
    # scratch copy of just this job at the proposed answer. The authoritative
    # protocol and candidate tables are read-only throughout validation.
    with TemporaryDirectory(dir=run.parent) as temporary:
        scratch = Path(temporary)
        for name in ('protocol.json', 'paragraph_options.jsonl', 'remaining_passages.jsonl', 'sentence_candidates.jsonl'):
            if (run/name).is_file():
                try:
                    os.link(run/name, scratch/name)
                except OSError:
                    shutil.copyfile(run/name, scratch/name)
        candidate = scratch/'answer.json'
        e.write(candidate, answer)
        e.write(scratch/'jobs'/stage/(job_id + '.json'), dict(packet, output_path=str(candidate)))
        try:
            e.stage_results(scratch, stage)
        except (AssertionError, ValueError, KeyError, TypeError, IndexError) as error:
            raise InvalidResponse('Response does not match the issued candidate IDs, hashes or stage schema.') from error
        candidate.replace(run/'results'/stage/(job_id + '.json'))


def _preserve_partial(path):
    path.rename(path.with_name(f'{path.name}.interrupted-{uuid.uuid4().hex}'))


def _recover_initial_directory(run, manifest, temporary_name):
    if not run.is_dir() or (run/manifest).is_file():
        return
    contents = {p.name for p in run.iterdir()}
    if not contents:
        run.rmdir()
    elif contents == {temporary_name}:
        _preserve_partial(run)
    else:
        raise RuntimeError('Existing engine directory has data but no valid manifest.')


def _archive_complete(run):
    expected = {
        'passages.jsonl', 'paragraphs.jsonl', 'sentences.jsonl', 'source_units.jsonl',
        'remaining_passages.jsonl', 'README.md', 'protocol.json', 'verification.json',
        'split_status.jsonl', 'passage_selection.json', 'paragraph_selection.json',
        'sentence_selection.json', 'audit/boundary.jsonl', 'audit/paragraph.jsonl', 'audit/sentence.jsonl',
    }
    if (run/'protocol.json').is_file() and 'fiction_sampling' in json.loads((run/'protocol.json').read_text(encoding='utf-8-sig')):
        expected.update(['paragraph_contexts.jsonl', 'paragraph_questions.jsonl'])
    try:
        with ZipFile(run/'cascade_dataset.zip') as archive:
            return expected <= set(archive.namelist()) and archive.testzip() is None
    except (BadZipFile, FileNotFoundError, EOFError):
        return False


def _drive_corpus(e, run, config):
    _recover_initial_directory(run, 'protocol.json', 'protocol.json.tmp')
    prepared = ('chapters.jsonl', 'passage_partition.jsonl', 'split_status.jsonl')
    if not all((run/name).is_file() for name in prepared):
        e.prepare(run, config['author'], config['genre'], config['prompt_language'],
                  density=bool(config.get('sampling_policy')), mode=config['mode'], sentence_cap=config.get('sentence_target'))
    if config['mode'] == 'pools':
        e.export_pools(run)
        return 'completed'
    commands = {'boundary-jobs': e.boundary_jobs, 'select-passages': e.select_passages,
                'paragraph-jobs': e.paragraph_jobs, 'select-paragraphs': e.select_paragraphs,
                'sentence-jobs': e.sentence_jobs, 'finalize': e.finalize}
    journal = run/'workbench_phase.json'
    while True:
        if journal.exists():
            phase = e.read(journal)
            command = phase['command']
            # A crash while issuing a batch can leave only a prefix of jobs.
            # No reviewer has access to a batch until drive returns.
            if command.endswith('-jobs'):
                stage = command.split('-')[0]
                partial = [p for p in (run/'jobs'/stage).glob('*.json') if p.name not in phase['prior_jobs']]
                if any((run/'results'/stage/p.name).exists() for p in partial):
                    raise RuntimeError('An interrupted job batch already has a response.')
                for path in partial:
                    path.unlink()
        else:
            step = e.incremental.next_step(e, run)
            if step['action'] == 'agent_review':
                return 'waiting_review'
            if step['action'] == 'complete':
                if _archive_complete(run):
                    return 'completed'
                command = 'finalize'
            else:
                command = step['stage']
            phase = {'command': command}
            if command.endswith('-jobs'):
                phase['prior_jobs'] = [p.name for p in (run/'jobs'/command.split('-')[0]).glob('*.json')]
            e.write(journal, phase)
        if command == 'finalize' and (run/'cascade_dataset.zip').exists():
            if _archive_complete(run):
                journal.unlink()
                return 'completed'
            _preserve_partial(run/'cascade_dataset.zip')
        commands[command](run)
        journal.unlink()
        if command == 'finalize':
            return 'completed'


def _corpus(req, run, config):
    import pipeline as e
    protocol = e.read(run/'protocol.json') if (run/'protocol.json').is_file() else {}
    if req['operation'] == 'jobs' and not protocol:
        return []
    model = protocol.get('model_path') or req.get('model') or os.environ.get('APT_E5_MODEL_PATH')
    if not model or not (Path(model)/'tokenizer.json').is_file():
        raise RuntimeError('An existing local E5 model and tokenizer are required.')
    e.input_data.SOURCE_FILE = Path(protocol.get('source_path') or req['source'])
    e.TOKENIZER = Path(model)/'tokenizer.json'
    e.SENTENCE_TARGET = protocol.get('sentence_target',config.get('sentence_target') or 200)
    if protocol:
        for field in ('genre', 'prompt_language', 'author'):
            if protocol[field] != config[field]:
                raise RuntimeError('Run configuration differs from its protocol.')
        scheme = protocol.get('sampling',{})
        if (scheme.get('policy') != config.get('sampling_policy') or
                (scheme and (scheme['mode'] != config['mode'] or scheme['sentence_cap'] != config.get('sentence_target'))) or
                (not scheme and protocol['sentence_target'] != config.get('sentence_target'))):
            raise RuntimeError('Sampling configuration differs from the frozen protocol.')
    if req['operation'] == 'jobs':
        return _corpus_jobs(e, run)
    if req['operation'] == 'submit':
        return _submit_corpus(e, run, req)
    if protocol:
        e.verify_protocol(run)
    return _drive_corpus(e, run, config)


def _fiction_jobs(f, run):
    pending = []
    for path in sorted((run/'jobs').glob('*.json')):
        destination = run/'responses'/path.name
        if destination.exists():
            continue
        packet = f.load(path)
        binding = f.digest({k: v for k, v in packet.items() if k != 'input_hash'})
        if packet['input_hash'] != binding or Path(packet['output_path']) != destination:
            raise RuntimeError('Issued fiction job changed.')
        pending.append(_public(path.stem, packet))
    return pending


def _fiction(req, run, config):
    import task_stage as f
    if req['operation'] == 'drive':
        _recover_initial_directory(run, 'manifest.json', 'manifest.tmp')
        if (run/'manifest.json').exists():
            f.advance(run)
        else:
            f.init(Path(req['source']), run, config['limit'], config['write'], config['prompt_language'])
        return 'waiting_review' if _fiction_jobs(f, run) else 'completed'
    pending = _fiction_jobs(f, run)
    if req['operation'] == 'jobs':
        return pending
    packet = _selected(pending, req)
    answer, _, _ = _response(req)
    results = answer.get('results')
    ids = {item['id'] for item in packet['items']}
    try:
        valid = (answer.get('input_hash') == packet['input_hash'] and isinstance(results, list)
                 and len(results) == len(ids) and {r['id'] for r in results} == ids
                 and all(f.check_row(packet['stage'], r) for r in results))
    except (TypeError, ValueError, KeyError, AttributeError):
        valid = False
    if not valid:
        raise InvalidResponse('Response does not match the issued fiction job hash, IDs or stage schema.')
    f.save(run/'responses'/(req['job_id'] + '.json'), answer)


def _academic(req, run, config):
    spec = importlib.util.spec_from_file_location('argument_aware', ROOT/'tools/argument_aware/pipeline.py')
    a = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(a)
    if req['operation'] == 'drive':
        if not (run/'manifest.json').is_file():
            source = Path(req['source'])
            protocol = source.parent/'protocol.json'
            model = a.read(protocol)['model_path'] if protocol.is_file() else req['model']
            tokenizer = Path(model)/'tokenizer.json' if model else a.default_tokenizer()
            # Initialization exports the state before the first path-bound job.
            # Publish that state together, even if the process stops during init.
            run.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=run.parent) as temporary:
                prepared = Path(temporary)/'prepared'
                a.init_run(source, prepared, config['limit'], tokenizer, config['prompt_language'])
                prepared.rename(run)
        # Repairs derived exports after a crash between submit's state commit
        # and its export, and verifies receipts against the saved hashes.
        a.export(run)
        return 'completed' if a.next_job(run)['action'] == 'complete' else 'waiting_review'
    if not (run/'manifest.json').exists() and req['operation'] == 'jobs':
        return []
    _, manifest, state, _sources = a.load_run(run)
    pending = []
    for job in state['jobs']:
        if job['status'] == 'pending':
            packet = a.read(a.checked_packet(run, manifest, job))
            pending.append(_public(job['job_id'], packet))
    if req['operation'] == 'jobs':
        return pending
    packet = _selected(pending, req)
    answer, actor, model = _response(req)
    # The command-line submit records invalid attempts as audit events. Call
    # its validators before submit so an HTTP rejection has no side effects.
    try:
        a.string(actor)
        a.string(model)
        a.require(all(j.get('actor') != actor for j in state['jobs']), 'Use a fresh actor for each academic job.')
        a.exact(answer, ('job_id', 'input_hash', 'result'))
        a.require(answer['job_id'] == packet['job_id'] and answer['input_hash'] == packet['input_hash'],
                  'Response does not match the issued job ID and hash.')
        stage, result = packet['stage'], answer['result']
        if stage == 'analyze':
            a.validate_analysis(result, packet['payload']['source_text'])
        elif stage in ('construct', 'revise'):
            a.validate_task(result)
        else:
            a.validate_audit(result)
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise InvalidResponse(str(error)) from error
    with TemporaryDirectory(dir=run.parent) as temporary:
        candidate = Path(temporary)/'response.json'
        a.write(candidate, answer)
        a.submit(run, packet['job_id'], candidate, actor, model)


@contextmanager
def _worker_lock(run):
    """Surviving children retain this lock if the service is forcibly stopped."""
    run.parent.mkdir(parents=True, exist_ok=True)
    with (run.parent/f'.{run.name}.worker.lock').open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            while True:
                try:
                    # Windows permits locking a region beyond end-of-file.
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as error:
                    if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    time.sleep(0.1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield  # Closing the descriptor releases the OS lock on either platform.


def _worker():
    req = json.load(sys.stdin)
    config, run = req['config'], Path(req['run'])
    branch = _corpus if config['kind'] == 'corpus' else {'academic': _academic, 'fiction': _fiction}[config['genre']]
    try:
        with _worker_lock(run), open(os.devnull, 'w', encoding='utf-8') as sink, redirect_stdout(sink):
            value = branch(req, run, config)
        reply = {'value': value}
    except Exception as error:
        reply = {'error': str(error) or type(error).__name__, 'invalid_response': isinstance(error, InvalidResponse)}
    print(json.dumps(reply, ensure_ascii=True, allow_nan=False))


if __name__ == '__main__':
    _worker()
