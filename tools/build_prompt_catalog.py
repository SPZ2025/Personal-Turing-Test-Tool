"""Build a standalone, annotatable catalog from runtime prompts and archived jobs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def paired_entry(group, group_en, title, title_en, directory, stems, canonical):
    versions = {}
    for language in ('zh', 'en'):
        folder = directory if language == canonical else directory / language
        paths = [folder / (stem + '.md') for stem in stems]
        text = '\n\n'.join(path.read_text(encoding='utf-8') for path in paths)
        versions[language] = {'text': text, 'id': sha(text),
                              'source': ' + '.join(path.relative_to(ROOT).as_posix() for path in paths)}
    return {'group': group, 'group_en': group_en, 'title': title, 'title_en': title_en,
            'versions': versions, **versions[canonical]}


def inventory(archive=None):
    entries = []
    prompts = ROOT / 'prompts'
    stages = [('boundary', '篇幅边界', 'Passage boundaries'),
              ('paragraph', '段落选取', 'Paragraph selection'),
              ('sentence', '句子选取', 'Sentence selection')]
    for stage, title, title_en in stages:
        for genre, name in [('academic', '学术'), ('fiction', '小说')]:
            entries.append(paired_entry('当前通用流程', 'Corpus selection',
                                        f'{title} · {name}', f'{title_en} · {genre}',
                                        prompts, ['cascade_' + stage, genre], 'zh'))
    task_sources = [
        ('小说任务', 'Fiction tasks', prompts, 'zh',
         [('fiction_map', '叙事图', 'Scene map'), ('fiction_task', '独立构题', 'Task construction'),
          ('fiction_audit', '任务审核', 'Task audit'), ('fiction_write', '任务盲写', 'Blind writing')]),
        ('学术任务', 'Academic tasks', ROOT / 'tools/argument_aware/prompts', 'en',
         [('analyze', '论证图', 'Argument map'), ('construct', '独立构题', 'Task construction'),
          ('audit', '任务审核', 'Task audit'), ('revise', '任务修订', 'Task revision')])]
    for group, group_en, folder, canonical, names in task_sources:
        for stem, title, title_en in names:
            entries.append(paired_entry(group, group_en, title, title_en, folder, [stem], canonical))
    if archive is None:
        return entries
    saved = {}
    for path in sorted(archive.rglob('*.json')):
        rel = path.relative_to(archive)
        if not any('job' in part.lower() for part in rel.parts[:-1]):
            continue
        job = json.loads(path.read_text(encoding='utf-8-sig'))
        prompt = job.get('prompt') if isinstance(job, dict) else None
        if not isinstance(prompt, str) or not prompt.strip():
            continue
        digest = sha(prompt)
        if job.get('prompt_sha256') and job['prompt_sha256'] != digest:
            raise ValueError(f'Archived prompt hash mismatch in {rel}')
        if digest not in saved:
            title = prompt.strip().splitlines()[0].lstrip('# ').strip()
            if 'numbers_cases' in rel.parts:
                title = '序号与数字 · 三例专项补审'
            elif 'numbers' in rel.parts:
                title = '数字与序号通审'
            elif 'paragraph_context' in rel.parts:
                title = '段落前后文与指代复核'
            saved[digest] = {'group': '生产派单记录', 'group_en': 'Archived production jobs',
                             'id': digest, 'title': title, 'source': rel.as_posix(),
                             'text': prompt, 'uses': Counter()}
        saved[digest]['uses'][rel.parts[0]] += 1
    entries.extend(saved.values())
    return entries


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='Optionally include prompt text from archived job files')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.archive is not None and not args.archive.is_dir():
        parser.error('Missing archive directory')
    entries = inventory(args.archive)
    payload = json.dumps(entries, ensure_ascii=False).replace('<', '\\u003c')
    template = (ROOT / 'prompt_catalog.html').read_text(encoding='utf-8')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    template = template.replace('<!--LANGUAGE_CONTROL-->', '<script>' +
                                (ROOT / 'ui_language.js').read_text(encoding='utf-8') + '</script>')
    args.out.write_text(template.replace('CATALOG_PAYLOAD', payload), encoding='utf-8')
    print(dict(Counter(entry['group'] for entry in entries)))
