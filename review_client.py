"""Send a pipeline job to a user-configured chat completions endpoint."""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from pipeline import read


def chat_endpoint(value, *, allow_remote_http=False):
    """Accept a deployment's /v1 base or its complete Chat Completions URL."""
    if not isinstance(value, str):
        raise ValueError('Enter a model endpoint URL.')
    value = value.strip()
    if not value or '\\' in value or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError('Enter a valid HTTP or HTTPS model URL.')
    parts = urlsplit(value)
    if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or parts.port == 0):
        raise ValueError('Use an HTTP or HTTPS model URL without embedded credentials, query or fragment.')
    if (parts.scheme == 'http' and parts.hostname not in ('localhost', '127.0.0.1', '::1')
            and not allow_remote_http):
        raise ValueError('Remote HTTP is unencrypted. Confirm its use for this model address.')
    path = parts.path.rstrip('/')
    if path.endswith('/v1'):
        return parts._replace(path=path + '/chat/completions').geturl()
    return value


def complete(job, endpoint, model, key, timeout):
    academic = 'response_contract' in job and 'payload' in job
    if academic:
        payload = {k: job[k] for k in ('job_id', 'input_hash', 'payload')}
        prompt = job['prompt'] + '\n' + job['response_contract']
    elif 'items' in job and 'input_hash' in job:
        payload = {'input_hash': job['input_hash'], 'items': job['items']}
        prompt = job['prompt'] + '\n' + job['output_format']
    else:
        payload = job['groups']
        prompt = job['prompt']
    body = {'model': model, 'messages': [
        {'role': 'system', 'content': prompt},
        {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]}
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    req = Request(chat_endpoint(endpoint, allow_remote_http=True),
                  data=json.dumps(body).encode(), headers=headers, method='POST')
    with urlopen(req, timeout=timeout) as response:
        msg = json.load(response)['choices'][0]['message']['content']
    result = json.loads(msg)
    if academic:
        if (not isinstance(result, dict) or result.get('job_id') != job['job_id']
                or result.get('input_hash') != job['input_hash'] or 'result' not in result):
            raise ValueError('Academic response does not match this job')
        return result
    if not isinstance(result, dict) or not isinstance(result.get('results'), list):
        raise ValueError('Reviewer must return the results JSON object')
    if 'items' in job and result.get('input_hash') != job['input_hash']:
        raise ValueError('Task response does not match this job')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True, type=Path)
    parser.add_argument('--endpoint', required=True, help='Chat Completions endpoint or /v1 base URL')
    parser.add_argument('--model', required=True)
    parser.add_argument('--key-env', help='Environment variable holding the optional API credential')
    parser.add_argument('--timeout', default=120, type=float)
    args = parser.parse_args()
    key = os.environ[args.key_env] if args.key_env else None
    job = read(args.job)
    destination = Path(job['output_path'])
    if destination.exists():
        parser.error('A response already exists for this job')
    result = complete(job, args.endpoint, args.model, key, args.timeout)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False)
    print(destination)
