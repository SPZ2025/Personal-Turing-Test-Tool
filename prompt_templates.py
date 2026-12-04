"""Resolve a prompt template when initializing a run."""
from pathlib import Path


PROMPT_DIR = Path(__file__).resolve().parent / 'prompts'
LANGUAGES = ('zh', 'en')


def template(name, language):
    if language not in LANGUAGES:
        raise ValueError(f'Unknown prompt language: {language}')
    directory = PROMPT_DIR if language == 'zh' else PROMPT_DIR / language
    return (directory / f'{name}.md').read_text(encoding='utf-8')
