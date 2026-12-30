# Corpus selection methods

[Project home](README.en.md) · [Workbench and REST API](WORKBENCH.en.md) · [中文](METHODS.md)

## Selection and review

Each input record holds one chapter or standalone article, with each natural paragraph on a separate line. Academic projects keep targets and context in a single Markdown section. New fiction projects omit Markdown headings and join the body sections in source order for a single passage candidate per record. Unmarked headings such as “Chapter II” count as prose. Existing projects retain their original rules.

**Quick extraction** produces three independent pools. It checks for duplicates within each pool, so pools can cover the same source positions. Fiction previews use the same paragraph windows and whole-paragraph selection described below. **Reviewed extraction** selects one target type at a time and excludes overlapping source intervals and normalized targets that match or contain one another across all three types.

```mermaid
flowchart TD
    A["One author's source chapters"] --> B["Choose a compact window of whole chapters"]
    A --> R["Check chapters outside the window for duplicates and reserve them for training"]
    B --> D["Quick extraction"]
    D --> P["Three independent candidate pools for manual selection"]
    B --> E["Reviewed extraction"]
    E --> F["Review passage boundaries and select passages"]
    F --> G["Fiction: draw whole paragraphs from windows of about 800 tokens in unused chapters"]
    F --> I["Academic: nominate and review paragraphs from remaining text"]
    G --> H["Select and review sentences from remaining positions"]
    I --> H
```

### Fiction and narrative

1. **Use a whole story or chapter for each writing task.** The passage keeps all the prose in the record, with no 800-token cutoff. [Boundary review](prompts/en/fiction_boundary.md) checks each edge for truncation, damaged formatting or stray editorial material. A chapter can continue a previous scene, and a story can have an open ending. Selected passages still go through scene mapping, task construction and independent review.
2. **Build the context before choosing a paragraph.** Set aside training chapters and every story or chapter selected as a passage. The sampler uses a fixed random seed and cycles through the remaining works and chapters. Within a section, it groups consecutive whole paragraphs into disjoint windows of 600–1,000 E5 tokens, aiming for 800 including the paragraph to hide. A scene break ends the window.
3. **Draw at most one paragraph per window automatically.** The sampler randomly selects one complete interior paragraph of 100–200 tokens with at least 100 tokens on each side. The same rules apply to Chinese and English, including dialogue and pronouns. Windows without a qualifying paragraph are skipped. There is no manual or model review of paragraphs. Sentences still require review and come from outside the entire context of each selected paragraph.

### Academic selection and sentence review in both genres

| Target | What the script selects | What a semantic reviewer checks |
|---|---|---|
| Academic passage | A whole chapter or section of 500–1,000 tokens can enter directly. For longer sections, the splitter tries paragraph boundaries and adds complete sentence boundaries when needed. E5 and dynamic programming choose cuts with a target of 800 tokens, a preferred range of 600–1,000 and limits of 500–1,200. | Can the reader enter here without a missing referent or continuation? Does the closing cut leave an unfinished sentence, list or condition? An uncertain boundary is rejected. The assessment covers the two edges. |
| Academic paragraph | A single-line target of 100–300 tokens with text on both sides in an unused passage or a section that produced no passage. Whole natural paragraphs have priority, followed by consecutive sentences from one paragraph. The preferred length is 100–200 tokens. Each parent supplies at most one target. | Does the paragraph express an intelligible point that fits between its neighbors? Review stops at the first accepted option or after 20 reviewed options from that parent. |
| Sentence | One interior sentence per natural paragraph with a preference for 30–50 tokens, then the closest length to 40 within the paragraph. The script filters formatting debris and empty list announcements and uses each normalized paragraph context at most once. | Does the sentence convey a specific fact, inference, example or action? An opening connective such as “however” stays with the original sentence. |

**Answer leakage.** In both genres, the script checks paragraph pairs in both directions before review or export. Neither paragraph’s full answer may occur in the other’s context. [Academic review guidance](prompts/en/academic.md) · [Fiction review guidance](prompts/en/fiction.md)

## Quotas and training reserve

For every 500,000 E5 tokens belonging to an author, the targets are **40 passages, 60 paragraphs and 80 sentences**. They scale with input length and round independently, with a minimum target of one per type for nonempty input. Extraction favors consecutive whole chapters and budgets up to half the author's tokens when several chapters are available. A single chapter may be used in full. Reserved chapters stay out of extraction even when quotas go unfilled. The sampling report shows actual counts, shortfalls and the whole chapters still available for RAG or LoRA after within-author duplicate checks. [Reserve and sampling rules](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

## Output files and source coordinates

The project ZIP contains `passages.jsonl`, `paragraphs.jsonl` and `sentences.jsonl`. Each paragraph carries its parent in `context`, and each sentence carries its natural paragraph in `paragraph`. The ZIP also includes the source chapters, tasks and passage mappings. Its `remaining_text.jsonl` holds the stretches left after subtracting target spans. The stricter `training_reserve.jsonl` contains whole chapters held out of extraction and screened for duplicate exposure. For actual counts and the IDs of passages without an approved task, see `manifest.json`. [Project ZIP file guide](README.en.md#inside-the-project-zip)

New fiction projects export a separate `paragraph_questions.jsonl` file. Quick previews write it to `pools/paragraph_questions.jsonl`. Each record contains only `sample_id` and `masked_context`. For blind completion, send only `masked_context`, where `[MASK]` replaces the selected paragraph. After completion, match `sample_id` in `paragraphs.jsonl` to recover the answer in `text` and the full background in `context`.

To reconstruct a target, look up the chapter by `unit_id` in the input (or the reviewed archive’s `source_units.jsonl`) and concatenate its `source_spans` in order. Paragraphs store the parent’s coordinates in `context_source_spans`, and sentences store the natural paragraph’s coordinates in `paragraph_source_spans`. Offsets use Python character indices with an exclusive end. Multiple slices preserve the exact source correspondence when extra blank lines have been removed.

```python
target = "".join(chapter["text"][start:end] for start, end in item["source_spans"])
assert target == item["text"]
```

Accepted passages can supply writing tasks. Task export includes a separate index linking each task to its original passage. [Academic task protocol](tools/argument_aware/README.en.md) · [Fiction task protocol](fiction_method.en.md)

## Command-line reproduction

The CLI accepts UTF-8 JSONL with one chapter per line. The six nonempty string fields are `scholar_id`, `document_id`, `document_title`, `unit_id`, `unit_title` and `text`. Chapter IDs must be unique within the file. Chapters sharing a work ID must have the same author and work title. [Example input](examples/studio_sample.en.jsonl)

From the project directory, check the input and prepare a fresh run for one author. The input check lists chapters, sections and paragraphs and can run before you configure E5. For your own corpus, change the file and author ID together.

```sh
python -B pipeline.py validate-input --source examples/studio_sample.en.jsonl
python -B pipeline.py prepare --author author_demo --source examples/studio_sample.en.jsonl --run runs/demo --model-path "/path/to/multilingual-e5-small" --genre academic --prompt-language en
```

To **export quick candidates**, run the following and open the address printed by the read-only results browser. Use a free port if the workbench is already running.

```sh
python -B pipeline.py pools --run runs/demo
python -B browse.py --data runs/demo/pools --port 8001
```

With the bundled English example and default settings, expect one passage, one paragraph and one sentence in the three pools, plus two whole chapters in the training reserve.

For a **reviewed run**, use `python -B pipeline.py next --run runs/demo` after preparation. Follow each stage or job it prints. For a review job, submit the response required by its prompt to its `output_path`, then run `next` again. The completed run produces `cascade_dataset.zip`. To resume, use the same run directory with the original input, model, prompts and code. Use a new directory to change genre or prompt language. The workbench language switch changes the interface. The CLI flag `--prompt-language en` or `zh` controls reviewer instructions and defaults to Chinese for corpus preparation.

For new reviewed runs prepared with `--genre fiction`, after `select-passages` the `next` command skips `paragraph-jobs` and directs you to `select-paragraphs`, then `sentence-jobs`. In the run directory, `remaining_passages.jsonl` holds unused stories or chapters, `paragraph_contexts.jsonl` holds the selected paragraph windows and `audit/paragraph.jsonl` is empty.

For a model-backed review job, `python -B review_client.py --help` lists the endpoint, model and credential options. Sending a job to an external endpoint includes its excerpts. The workbench’s interactive API explorer is at `/docs` and its OpenAPI document is at `/openapi.json`. [REST API and review jobs](WORKBENCH.en.md#api)

## Project map

| To inspect or change | Start here |
|---|---|
| Chapter validation, Markdown sections and exact source coordinates | [input_data.py](input_data.py), [source_utils.py](source_utils.py) |
| Passage cuts, length limits and sentence boundaries | [Passage segmenter](tools/segmentation_project/segmenter.py), [segmentation algorithm](tools/segmentation_project/algorithm.py), [sentence_utils.py](sentence_utils.py) |
| Author quotas, extraction window and training reserve | [sampling.py](sampling.py) |
| Candidate selection, deduplication, review job validation and export | [pipeline.py](pipeline.py), [fiction_sampling.py](fiction_sampling.py), [incremental.py](incremental.py) |
| What reviewers are asked | [Chinese and genre-specific prompts](prompts/), [English prompts](prompts/en/), [prompt assembly](prompt_templates.py) |
| Writing-task stages and output schemas | [task_stage.py](task_stage.py), [fiction task schema](schemas/apt_fiction_task_v1.schema.json), [academic task schema](tools/argument_aware/schemas/apt_task_v1_1.schema.json) |
| Workbench user interface, HTTP routes and API contract | [workbench_ui.js](workbench_ui.js), [workbench.py](workbench.py), [workbench_spec.py](workbench_spec.py) |

To read the Chinese and English instructions assembled for each review stage, run `python -B tools/build_prompt_catalog.py --out runs/prompts.html` and open the resulting file in a browser. Run the regression suite with `python -B -m unittest discover -s tests -v`.
