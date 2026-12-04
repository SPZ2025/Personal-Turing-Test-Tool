"""Render a standalone source / task / blind draft comparison for a completed run."""
import argparse
from difflib import SequenceMatcher
from html import escape
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from task_stage import digest, load

LABELS = [('scene_premise', '开场处境'), ('dramatic_pressure', '场景张力'),
          ('narrative_progression', '叙事推进'), ('perspective', '信息视角'),
          ('writing_constraints', '成文约束')]
FIELD_EN = {'scene_premise': 'Opening situation', 'dramatic_pressure': 'Dramatic pressure',
            'narrative_progression': 'Narrative progression', 'perspective': 'Perspective',
            'writing_constraints': 'Writing constraints'}


def language_span(zh, en):
    return f'<span data-lang="zh">{zh}</span><span data-lang="en">{en}</span>'


def language_script():
    script = Path(__file__).resolve().parents[1] / 'ui_language.js'
    return '<script>' + script.read_text(encoding='utf-8') + '</script>'


def paragraphs(value):
    return ''.join('<p>'+escape(line.strip())+'</p>' for line in value.splitlines() if line.strip())


def render(run, out, annotations, evidence=None):
    manifest=load(run/'manifest.json')
    sources={r['id']:r for r in manifest['records']}
    with (run/'tasks.jsonl').open(encoding='utf-8') as stream:
        tasks=[json.loads(line) for line in stream if line.strip()]
    drafts={r['id']:r['text'] for r in load(run/'drafts.json')}
    index=load(run/'task_index.json')
    if len(index)!=len(tasks) or set(drafts)!={r['id'] for r in index}:
        raise ValueError('Task index or drafts incomplete')
    sample_note=escape(annotations.get('sample_note',''))
    history = {}
    for path in sorted((run/'responses').glob('03-audit-*.json')):
        round_no = path.stem.split('-')[-1]
        for row in load(path)['results']:
            verdict = ('通过','Accepted') if row['accept'] else ('修订','Revise')
            scores = ' / '.join(str(v) for v in row['scores'])
            label = language_span(f'第 {round_no} 次　{verdict[0]}', f'Round {round_no} · {verdict[1]}')
            history.setdefault(row['id'], []).append(
                f'<p><b>{label}　{scores}</b><br>{escape(row["reason"])}</p>')
    nav=[]
    articles=[]
    reader_records = []
    for link in index:
        i=link['id']
        source=sources[i]['source']
        task=tasks[link['row']-1]
        if digest(task)!=link['task_sha256'] or digest(source)!=link['source_sha256']:
            raise ValueError('Source/task binding mismatch')
        draft=drafts[i]
        meta=annotations.get(i,{})
        if evidence is not None:
            pairs = evidence[i]
            if not pairs:
                raise ValueError(f'Missing comparisons for {i}')
            for side, body in [('source', source), ('draft', draft)]:
                spans = []
                for pair in pairs:
                    quote = pair[side]
                    if not quote or body.count(quote) != 1:
                        raise ValueError(f'Ambiguous or missing {side} quotation in {i}')
                    start = body.index(quote)
                    spans.append((start, start + len(quote)))
                spans.sort()
                if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
                    raise ValueError(f'Overlapping {side} quotations in {i}')
            reader_records.append(dict(id=i, title=meta.get('title', i),
                                       origin=meta.get('origin', ''), note=meta.get('note',''),
                                       source=source, draft=draft, pairs=pairs,
                                       task={key: task[key] for key, _ in LABELS}))
            continue
        title=escape(meta.get('title',i))
        origin=escape(meta.get('origin',' / '.join(str(k) for k in link['source_key'] if k)))
        details=[]
        for field,label in LABELS:
            val=task[field]
            value=('<ol>'+''.join('<li>'+escape(v)+'</li>' for v in val)+'</ol>') if isinstance(val,list) else escape(val)
            details.append(f'<dt>{language_span(label, FIELD_EN[field])}</dt><dd>{value}</dd>')
        # Retain punctuation and remove whitespace before comparing exact strings.
        a=''.join(source.split()); b=''.join(draft.split())
        overlap=SequenceMatcher(None,a,b,autojunk=False).find_longest_match().size
        escaped_id=escape(i)
        nav.append(f'<a href="#{escaped_id}">{escaped_id}　{title}</a>')
        note=paragraphs(meta.get('note',''))
        lengths=language_span(f'去空白字符数　原文 {len(a)} / 生成 {len(b)}　·　最长连续相同字串 {overlap} 字符',
                              f'Non-whitespace characters · Original {len(a)} / Draft {len(b)} · Longest exact match {overlap} characters')
        dimensions=language_span('依次为可执行性、叙事关系、开放性与泄漏、视角依据，每项满分 5。',
                                 'Scores out of 5, in order: executability, narrative relations, creative freedom and leakage, and perspective grounding.')
        articles.append(f"""<article id="{escaped_id}"><h2>{escaped_id}　{title}</h2><small>{origin}　{escape(str(link['source_key'][-1]))}</small>
        <details open><summary>{language_span('写作者收到的任务','Task given to the writer')}</summary><dl>{''.join(details)}</dl></details>
        <div class="spread"><section><h3>{language_span('原篇幅','Original passage')}</h3>{paragraphs(source)}</section>
        <section><h3>{language_span('仅凭任务生成的篇幅','Blind draft')}</h3>{paragraphs(draft)}</section></div>
        <aside><strong>{language_span('对照观察','Comparison notes')}</strong>{note}<small>{lengths}</small></aside>
        <details><summary>{language_span('查看任务审核记录','Task audit history')}</summary><small>{dimensions}</small>{''.join(history.get(i, []))}</details>
        <a href="#top">{language_span('返回目录 ↑','Back to contents ↑')}</a></article>""")
    if evidence is not None:
        template = Path(__file__).with_name('fiction_reader.html').read_text(encoding='utf-8')
        data = json.dumps(reader_records, ensure_ascii=False).replace('<', '\\u003c')
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(template.replace('<!--LANGUAGE_CONTROL-->', language_script()).replace('<!--RECORDS-->', data), encoding='utf-8')
        return
    methodology_zh="""<p>输入为已选出的小说篇幅。原文分析、匿名构题、对照审核和盲写分别交给新会话。审核者按可执行性、场景关系、创作空间与泄漏、视角依据逐项给分。每项至少 4/5 才可通过，最多修订两轮。审核分数评价任务，文后对读记录描述成文差异。</p>
    <p>从成稿反推题面借鉴 <a href="https://aclanthology.org/2024.findings-emnlp.414/">LongForm</a>；人物压力的设计借鉴 <a href="https://aclanthology.org/2020.emnlp-main.525/">STORIUM</a>；场景推进借鉴 <a href="https://aclanthology.org/2022.emnlp-main.296/">Re³</a>；可见信息依据 <a href="https://www-archiv.fdm.uni-hamburg.de/lhn/node/18/revisions/18/view.html">Niederhoff 的聚焦理论</a>。每题只盲写一次，无法据此估计多次生成的一致性。</p>"""
    construction='constructs an anonymized task'
    if manifest.get('method') == 'source_cast_v1':
        methodology_zh = methodology_zh.replace('匿名构题', '依据原作人物与场景构题')
        construction="constructs a task using the original cast and scene"
    methodology_en=f"""<p>Each example starts with a selected fiction passage. A fresh session analyzes the source, another {construction}, a third audits the task against the passage, and a fourth writes from the approved task alone. The auditor scores executability, scene relationships, creative freedom and leakage, and perspective grounding. All scores must reach 4/5, with at most two revisions. Audit scores evaluate the task. The comparison notes describe differences between the resulting texts.</p>
    <p>Task construction draws on <a href="https://aclanthology.org/2024.findings-emnlp.414/">LongForm</a>, character pressures on <a href="https://aclanthology.org/2020.emnlp-main.525/">STORIUM</a>, scene progression on <a href="https://aclanthology.org/2022.emnlp-main.296/">Re³</a>, and viewpoint on <a href="https://www-archiv.fdm.uni-hamburg.de/lhn/node/18/revisions/18/view.html">Niederhoff’s account of focalization</a>. Each task produced one blind draft, so consistency across repeated generations was unmeasured.</p>"""
    methodology=f"""<details><summary>{language_span('实验方法与研究依据','Method and references')}</summary>
    <div data-lang="zh">{methodology_zh}</div><div data-lang="en">{methodology_en}</div></details>"""
    style="""*{box-sizing:border-box}body{margin:0;color:#242d29;background:#f6f4ed;font:16px/1.75 system-ui,sans-serif}
    main{max-width:1420px;margin:auto;padding:32px clamp(16px,4vw,60px)}h1{font-size:clamp(28px,4vw,44px);margin:.2em 0}
    h2{margin:0;font:600 27px/1.5 Georgia,serif}h3{font-size:17px;color:#27604f}small{color:#5f6962;overflow-wrap:anywhere}
    nav{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}nav a{background:white;padding:6px 12px;border:1px solid #c5cfc3;border-radius:4px}
    a{color:#29594b}article{background:#fff;padding:clamp(16px,3vw,35px);margin:22px 0;border-top:3px solid #8e7754;scroll-margin:16px}
    .spread{display:grid;grid-template-columns:1fr 1fr;gap:32px}.spread section p{font:18px/1.9 Georgia,"Songti SC",SimSun,serif;margin:0 0 .75em}
    dl{display:grid;grid-template-columns:6em 1fr;gap:8px 16px}dt{font-weight:650}dd{margin:0}ol{padding-left:1.4em;margin:0}
    details{padding:12px 16px;background:#edf2ec;margin:16px 0}summary{cursor:pointer;font-weight:650}aside{border-top:1px solid #d5d8d1;padding:12px 0}
    aside p{margin:6px 0}@media(max-width:800px){.spread{grid-template-columns:1fr}dl{grid-template-columns:1fr}dd{padding-bottom:6px}}"""
    style+="""
    html[lang="zh-CN"] [data-lang="en"],html[lang="en"] [data-lang="zh"]{display:none}
    select{font:inherit;padding:5px 10px;color:inherit;background:white;border:1px solid #84968b;border-radius:4px}
    :focus-visible{outline:3px solid #176e9a;outline-offset:3px}"""
    title = language_span('小说写作任务：原文与盲写对照','Fiction writing tasks · Originals and blind drafts')
    subtitle = language_span('逐例查看原作怎样组织场景，以及另一位写作者拿到同一类叙事任务后保留、改变了什么。',
                             'Compare how each original builds its scene with the choices another writer made from the task alone.')
    empty = '' if articles else language_span('暂无可对读的篇目','No works to compare')
    html=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>小说写作任务 · 原文与盲写对照</title><style>{style}</style><main id="top">
    <select id="language" aria-label="界面语言 / Interface language"><option lang="zh-CN" value="zh">中文</option><option lang="en" value="en">English</option></select>
    <h1>{title}</h1><p>{subtitle}</p><p>{sample_note}</p><nav>{''.join(nav)}</nav>{empty}{methodology}{''.join(articles)}</main>
    {language_script()}<script>
    function updateTitle(){{document.title=document.querySelector('h1 [data-lang="'+lang.code+'"]').textContent;}}
    const lang=makeLanguageControl(updateTitle);updateTitle();
    </script></html>"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html,encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--annotations',type=Path)
    parser.add_argument('--evidence', type=Path, help='Paired exact quotations for the interactive reader')
    args=parser.parse_args()
    render(args.run,args.out,load(args.annotations) if args.annotations else {},
           load(args.evidence) if args.evidence else None)
