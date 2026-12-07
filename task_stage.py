"""Optional passage-to-task stage. Model calls are issued as isolated JSON jobs."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from functools import partial
from pathlib import Path
from prompt_templates import LANGUAGES, template

ROOT = Path(__file__).resolve().parent
FIELDS = {'scene_premise', 'dramatic_pressure', 'narrative_progression', 'perspective', 'writing_constraints'}
# Catch explicit directions that an auditor may overlook. The auditor handles
# implicit style cues and distinguishes a character's actions from instructions.
STYLE_DIRECTION = re.compile(
    r'文风|语言风格|行文风格|叙述风格|写作风格|笔调|叙述语气|行文节奏|仿写|模仿.{0,14}(?:作者|风格|笔法|口吻)'
    r'|(?:语言|文字|文笔|行文|措辞|用词|写出)(?:要|应|须|保持|力求|宜|尽量|要求|为|偏|[：: ])*'
    r'(?:古雅|典雅|凝练|诙谐|幽默|俏皮|简练|含蓄|质朴|细腻|克制|华丽|冷峻|简洁|朴素|平实|生动)'
    r'|(?:多用|少用|采用|避免|使用)(?:长句|短句|排比|比喻|拟人|倒装句)'
    r'|(?:行文|文字|语言|表述|叙述|文笔|写作|整体|全文|全篇|叙事)(?:的)?(?:风格|腔调|句式|用词|修辞|措辞|笔法)'
    r'|(?:风格|笔法|用词|句式|文体|语调)(?:不作要求|任意|不限|自由|自选|不拘)'
    r'|(?:用|采用|保持|要求|以)(?:一种|较为|较)?(?:古雅|典雅|凝练|诙谐|幽默|口语化|含蓄|质朴|细腻|克制|华丽|冷峻|简洁|朴素|平实|生动)'
    r'(?:、\w{2,4})?的?(?:语言|文字|文笔|笔法|措辞|语调|文体|表达方式|叙述方式)'
    r'|(?:全篇|全文|通篇|行文|写作时|叙述时)(?:采用|要|须|应|以|用|尽量|保持|避免|多|少)*(?:长句|短句|排比|比喻|拟人|倒装|反讽|讽刺|夸张|幽默|诙谐)'
    r'|(?:用|以|采用)[^，。；\n]{1,14}的(?:口吻|语气)(?:写|叙|描)'
    r'|\b(?:writing style|prose style|narrative style|stylistic|in the style of|any style|narrative tone)\b'
    r'|\b(?:write|compose|narrate|use|adopt)\s+(?:in\s+)?(?:a\s+)?(?:\w+\s+){0,3}(?:prose|wording|literary voice|sentence structure)\b'
    r'|\b(?:use|adopt|maintain|favor|write in|narrate in|narrate with)\s+(?:\w+\s+){0,4}'
    r'(?:tone|style|diction|short sentences|long sentences|humou?r)\b',
    re.IGNORECASE)
OUTPUT_FORMAT = {
    'en': 'JSON object with input_hash copied from this job and results array, one entry per id.',
    'zh': '返回 JSON 对象，input_hash 照抄本任务的值，results 数组中每个 id 恰有一项。'
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(encode(value), encoding='utf-8')
    tmp.replace(path)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def init(source, run, limit, writing, prompt_language='zh'):
    if limit < 1:
        raise ValueError('limit must be positive')
    records = []
    seen = set()
    for line in source.read_text(encoding='utf-8-sig').split('\n'):
        if not line.strip():
            continue
        row = json.loads(line)
        ref = [row.get('scholar_id'), row.get('document_id'), row.get('unit_id'), row['sample_id']]
        if tuple(ref) in seen or not row['text'].strip():
            raise ValueError('Duplicate source key or empty passage')
        seen.add(tuple(ref))
        records.append({'id': f'F{len(records)+1:03d}', 'source_key': ref,
                        'source': row['text'], 'source_sha256': digest(row['text'])})
        if len(records) == limit:
            break
    if not records:
        raise ValueError('Empty selection')
    prompts = {k: template(f'fiction_{k}', prompt_language)
               for k in ('map','task','audit','write')}
    run.mkdir(parents=True, exist_ok=False)
    save(run/'manifest.json', {'schema':'apt_fiction_task_v1','method':'source_cast_v1','records':records,
                               'write':writing,'prompt_language':prompt_language,'prompts':prompts,
                               'language_policy':'language_only_v1',
                               'output_format':OUTPUT_FORMAT[prompt_language]})
    return advance(run)


def check_row(stage, row):
    def string(x):
        return isinstance(x, str) and bool(x.strip())
    if stage == 'map':
        return type(row.get('eligible')) is bool and string(row.get('map'))
    if stage == 'task':
        t = row.get('task')
        if not isinstance(t, dict) or set(t) != FIELDS:
            return False
        steps = t['narrative_progression']
        return (all(string(t[k]) for k in FIELDS-{'narrative_progression'}) and
                isinstance(steps,list) and 2 <= len(steps) <= 3 and all(map(string, steps)))
    if stage == 'audit':
        scores = row.get('scores')
        return (isinstance(scores,list) and len(scores)==4 and
                all(type(v) is int and 1<=v<=5 for v in scores) and type(row.get('accept')) is bool and
                (not row['accept'] or min(scores)>=4) and string(row.get('reason')))
    return string(row.get('text'))


def issue(run, label, stage, prompt, items, output_format=OUTPUT_FORMAT['en']):
    response = run/'responses'/f'{label}.json'
    job = {'stage':stage,'prompt':prompt,'items':items,'output_path':str(response.resolve()),
           'output_format':output_format}
    job['input_hash'] = digest(job)
    path = run/'jobs'/f'{label}.json'
    if path.exists() and load(path)!=job:
        raise ValueError('Job inputs changed: '+label)
    if not path.exists():
        save(path,job)
    response.parent.mkdir(exist_ok=True)
    if not response.exists():
        print(path.resolve())
        return None
    answer=load(response)
    rows=answer['results']
    ids=[i['id'] for i in items]
    if (answer.get('input_hash')!=job['input_hash'] or not isinstance(rows,list) or
            len(rows)!=len(ids) or {r['id'] for r in rows}!=set(ids) or not all(check_row(stage,r) for r in rows)):
        raise ValueError('Invalid response: '+label)
    return {r['id']:r for r in rows}


def style_feedback(task, language):
    for field, value in task.items():
        parts = value if isinstance(value, list) else [value]
        if any(STYLE_DIRECTION.search(part) for part in parts):
            if language == 'zh':
                return f'请删除 {field} 中对语言风格的提示。可以保留成文语言、篇幅和场景事实。'
            return f'Remove prose style guidance from {field}. The language, length and scene facts may stay.'
    return ''


def advance(run):
    config=load(run/'manifest.json')
    records=config['records']
    sources={r['id']:r['source'] for r in records}
    prompts=config['prompts']
    # Earlier runs used the same English output-format sentence for all jobs.
    issue_job = partial(issue, run, output_format=config.get('output_format', OUTPUT_FORMAT['en']))
    maps=issue_job('01-map','map',prompts['map'],[{'id':i,'source':s} for i,s in sources.items()])
    if maps is None: return
    pending=[i for i in sources if maps[i]['eligible']]
    accepted, failures, notes = {}, {i:'ineligible' for i in sources if i not in pending}, {}
    drafts = {}
    for n in range(1,4):
        if not pending: break
        inputs=[]
        for i in pending:
            has_cjk = any('\u3400' <= ch <= '\u9fff' for ch in sources[i])
            length = len(sources[i].strip()) if has_cjk else len(sources[i].split())
            unit = 'characters' if has_cjk else 'words'
            item={'id':i,'map':maps[i]['map'],'approx_length':f'{length} {unit}'}
            if i in notes: item.update(previous_task=notes[i]['task'],revision_request=notes[i]['reason'])
            inputs.append(item)
        tasks=issue_job(f'02-task-{n}','task',prompts['task'],inputs)
        if tasks is None: return
        audits=issue_job(f'03-audit-{n}','audit',prompts['audit'],
                     [{'id':i,'task':tasks[i]['task'],'source':sources[i]} for i in pending])
        if audits is None: return
        for i in pending:
            feedback = ''
            if config.get('language_policy') == 'language_only_v1':
                feedback = style_feedback(tasks[i]['task'], config['prompt_language'])
            if audits[i]['accept'] and not feedback:
                accepted[i]=tasks[i]['task']
                if config['write']:
                    reply = issue_job('04-write-' + i, 'write', prompts['write'],
                                  [{'id': i, 'task': accepted[i]}])
                    if reply is not None:
                        drafts[i] = reply[i]
            else:
                reason = '' if audits[i]['accept'] else audits[i]['reason']
                notes[i]={'task':tasks[i]['task'],'reason':' '.join(filter(None,(reason, feedback)))}
        pending=[i for i in pending if i not in accepted]
    failures.update({i:'review_required' for i in pending})
    ordered=[r for r in records if r['id'] in accepted]
    tasks=[{'schema_version':config['schema'],**accepted[r['id']]} for r in ordered]
    tmp=run/'tasks.jsonl.tmp'
    tmp.write_text(''.join(encode(t)+'\n' for t in tasks), encoding='utf-8')
    tmp.replace(run/'tasks.jsonl')
    save(run/'task_index.json',[{'row':n,'id':r['id'],'source_key':r['source_key'],
                                'source_sha256':r['source_sha256'],'task_sha256':digest(t)}
                                for n,(r,t) in enumerate(zip(ordered,tasks),1)])
    save(run/'failures.json',failures)
    if config['write'] and ordered:
        if len(drafts) != len(ordered):
            return
        save(run/'drafts.json',[drafts[r['id']] for r in ordered])
    print(f"Complete: {len(ordered)} accepted, {len(failures)} excluded")


def main(argv):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('init','next','submit','export'))
    parser.add_argument('--run',type=Path,required=True,help='Task work directory')
    parser.add_argument('--corpus-run',type=Path,help='Cascade run with passages.jsonl and protocol.json')
    parser.add_argument('--source',type=Path,help='Alternative reviewed passages.jsonl')
    parser.add_argument('--genre',choices=('academic','fiction'))
    parser.add_argument('--prompt-language', choices=LANGUAGES,
                        help='Instruction language for new jobs (fixed at init)')
    parser.add_argument('--limit',type=int,default=5)
    parser.add_argument('--write',action='store_true',help='Issue optional blind fiction execution jobs')
    parser.add_argument('--academic-engine',type=Path,default=ROOT/'tools'/'argument_aware'/'pipeline.py')
    args,extra=parser.parse_known_args(argv)
    genre=args.genre
    protocol = load(args.corpus_run/'protocol.json') if args.corpus_run else {}
    if not genre:
        genre = protocol.get('genre')
    if not genre and args.action!='init':
        meta=load(args.run/'manifest.json')
        genre='fiction' if meta.get('schema')=='apt_fiction_task_v1' else 'academic'
    if not genre: parser.error('Select --genre or --corpus-run')
    language = args.prompt_language
    if args.action == 'init':
        language = language or protocol.get('prompt_language')
    elif language:
        saved = load(args.run/'manifest.json')
        if language != saved.get('prompt_language', 'zh' if genre == 'fiction' else 'en'):
            parser.error('Prompt language differs from the existing task run')
    source=args.source or (args.corpus_run/'passages.jsonl' if args.corpus_run else None)
    if args.action=='init' and source is None: parser.error('Specify --corpus-run or --source')
    if genre=='academic':
        if args.write: parser.error('--write is available for fiction')
        cmd=[sys.executable,'-B',str(args.academic_engine),args.action,'--run',str(args.run),*extra]
        if args.action=='init':
            cmd+=['--source',str(source),'--limit',str(args.limit)]
            if language:
                cmd+=['--prompt-language',language]
            if args.corpus_run and '--tokenizer' not in extra:
                model_path=protocol['model_path']
                cmd+=['--tokenizer',str(Path(model_path)/'tokenizer.json')]
        subprocess.run(cmd,check=True)
    elif extra: parser.error('Unrecognized arguments: '+' '.join(extra))
    elif args.action=='init': init(source,args.run,args.limit,args.write,language or 'zh')
    elif args.action=='next': advance(args.run)
    else: parser.error('Fiction uses init and next. Save returned job responses at output_path.')
