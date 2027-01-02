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

**Why aim for a paragraph window of about 800 tokens?** A reader needs to see what set up the missing passage and what changed afterward. In a window near 800 tokens, a 100–200 token gap leaves most of the text available for clues. The gap could still fall near an edge, so we require at least 100 tokens on each side. Allowing 600–1,000 tokens for the window gives us room to stop at a paragraph break. These are design choices. We haven’t established optimal lengths across genres or languages.

1. **Select whole stories or chapters as passages.** The passage keeps all the prose in the record, with no 800-token cutoff. [Boundary review](prompts/en/fiction_boundary.md) checks each edge for truncation, damaged formatting or stray editorial material. A chapter can continue a previous scene, and a story can have an open ending. For [fiction continuation](fiction_method.en.md#fiction-continuation), give the model the opening of the selected work and hold back the rest as the reference.
2. **Build the context before choosing a paragraph.** Set aside training chapters and every story or chapter selected as a passage. The sampler uses a fixed random seed and cycles through the remaining works and chapters. Within a section, it groups consecutive whole paragraphs into disjoint windows of 600–1,000 E5 tokens, aiming for 800 including the paragraph to hide. A scene break ends the window.
3. **Draw at most one paragraph per window automatically.** The sampler randomly selects one complete interior paragraph of 100–200 tokens with at least 100 tokens on each side. The same rules apply to Chinese and English, including dialogue and pronouns. Windows without a qualifying paragraph are skipped. There is no manual or model review of paragraphs. Sentences still require review and come from outside the entire context of each selected paragraph.

**Plan the windows before drawing paragraphs.** The [fiction sampler](fiction_sampling.py) plans windows using paragraph token counts. It first maximizes coverage, breaking ties in favor of lengths closer to 800. It checks the length of each joined window and uses seed `20261208` to shuffle the order of works, chapters and windows as it cycles among works and chapters. It skips windows containing `[MASK]` and excludes paragraphs repeated within the window or conflicting with prior selections. Before export, a reviewed run replays the draw with the saved settings and checks the result.

### Academic selection and sentence review in both genres

| Target | What the script selects | What a semantic reviewer checks |
|---|---|---|
| Academic passage | A whole chapter or section of 500–1,000 tokens can enter directly. For longer sections, the splitter tries paragraph boundaries and adds complete sentence boundaries when needed. E5 and dynamic programming choose cuts with a target of 800 tokens, a preferred range of 600–1,000 and limits of 500–1,200. | Can the reader enter here without a missing referent or continuation? Does the closing cut leave an unfinished sentence, list or condition? An uncertain boundary is rejected. The assessment covers the two edges. |
| Academic paragraph | A single-line target of 100–300 tokens with text on both sides in an unused passage or a section that produced no passage. Whole natural paragraphs have priority, followed by consecutive sentences from one paragraph. The preferred length is 100–200 tokens. Each parent supplies at most one target. | Does the paragraph express an intelligible point that fits between its neighbors? Review stops at the first accepted option or after 20 reviewed options from that parent. |
| Sentence | One interior sentence per natural paragraph with a preference for 30–50 tokens, then the closest length to 40 within the paragraph. The script filters formatting debris and empty list announcements and uses each normalized paragraph context at most once. | Does the sentence convey a specific fact, inference, example or action? An opening connective such as “however” stays with the original sentence. |

**What does the reviewer see?** A [passage boundary job](pipeline.py) includes up to the first 1,000 and last 900 characters of the candidate. Academic jobs also include up to 500 characters of the same section beyond each edge. Whole-story jobs omit adjacent chapters. These limits count characters, while selection lengths count E5 tokens. See the [academic](prompts/en/cascade_boundary.md) and [fiction](prompts/en/fiction_boundary.md) boundary instructions.

**Answer leakage.** In both genres, the script checks paragraph pairs in both directions before review or export. Neither paragraph’s full answer may occur in the other’s context. [Academic review guidance](prompts/en/academic.md) · [Fiction review guidance](prompts/en/fiction.md)

### Scoring academic passage boundaries

Suppose two cuts both have a smoothed similarity of 0.70. Peaks of 0.90 and 0.85 give the first cut a depth of 0.35. Peaks of 0.72 and 0.71 give the second a depth of just 0.03. These illustrative values show why two equally low scores can carry different evidence for a change of subject.

The [splitter](tools/segmentation_project/segmenter.py) processes one section at a time. Below 500 E5 tokens it produces no passage candidate. From 500 through 1,000 the whole section becomes a candidate. Above 1,000 the splitter compares possible partitions. A section of 1,001–1,200 tokens can still stay intact. If paragraph breaks cannot yield a valid partition, the splitter adds sentence breaks that pass checks for open quotes and brackets. If that fails too, it records `no_feasible_partition`. It counts each actual substring separately because token counts need not add up across a boundary.

1. **Compare adjacent windows.** [Local E5](tools/segmentation_split_toll/backend.py) encodes the text between consecutive candidate boundaries as a unit vector. We take two units on each side, average each pair of vectors and compute the cosine similarity of the averages. Units are usually paragraphs. They can be shorter after sentence boundaries are added.
2. **Measure the dip.** Apply a centered three-point mean to the similarity curve, using available values at the edges. Walk out to the nearest peak on each side and sum the two drops to the current point. Using the section’s median depth and median absolute deviation (MAD), compute `E = clip((depth − median) / (1.4826 × MAD + 0.000001), −3, 3) / 3`. A cut with fewer than two units on either side remains eligible with `E = 0`.
3. **Choose the cuts together.** [Dynamic programming](tools/segmentation_project/algorithm.py) restricts each passage length `L` to 500–1,200. The cost of a passage is the mean squared distance of its vectors from their centroid plus `2 × ((L − 800) / 800)² + (d / 200)²`. Here `d` is the distance from `L` to the interval [600, 1,000], zero inside it. Each internal cut adds `0.15 − 0.25 × E`. The lowest total cost wins, with fewer cuts preferred on a tie.

The depth measure draws on [Hearst’s TextTiling](https://aclanthology.org/J97-1003/). Work on [vector-based segmentation](https://arxiv.org/abs/1503.05543) and [offline change-point detection](https://arxiv.org/abs/1801.00718) discusses how to compare entire partitions. The window size, weights and length ranges here are project choices. Use `segmentation_project` to reproduce them. The bundled upstream splitter has different weights and limits.

In an early comparison, we hid the chapter headings in Bertrand Russell’s *The Problems of Philosophy*. Smoothed dip depth recovered more chapter boundaries than raw distances between windows on that book. The [historical account](https://github.com/SPZ2025/Personal-Turing-Test-Tool/blob/f361f846efa8cdde86a1383af71cdcdabf605d41/README.en.md#how-we-select-examples-from-a-book) lacks the full settings and per-chapter results. It provides no estimate of the current splitter’s accuracy.

### Join three chapters and check the cuts

A normal run handles chapters separately. For this demonstration, join the three chapter bodies in file order with a single newline between them, omit the titles and run only the academic splitter. After [installing the local model](WORKBENCH.en.md#first-time-setup), run this Python code from the project root. Adjust `model_path` if needed.

```python
import json
import sys
from pathlib import Path

sys.path.insert(0, "tools")
from segmentation_project import LargeTextSegmenter

splitter = LargeTextSegmenter(model_path="models/multilingual-e5-small", device="cpu", batch_size=16)
for lang in ("zh", "en"):
    path = Path(f"examples/studio_sample.{lang}.jsonl")
    chapters = [json.loads(line)["text"] for line in path.read_text(encoding="utf-8-sig").splitlines()]
    text = "\n".join(chapters)
    result = splitter.segment(text)
    assert "".join(f.text for f in result.fragments) == text
    print(lang, [len("\n".join(chapters[:i])) + 1 for i in (1, 2)])
    print([(f.start, f.end, f.token_count) for f in result.fragments])
```

We obtained the following results on CPU with `intfloat/multilingual-e5-small` revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`. Positions are zero-based character offsets in the joined text. A chapter boundary is the position of the first character of the next chapter.

| Input | Original boundaries (characters) | Selected cut (characters) | Passage lengths (E5 tokens) |
|---|---|---|---|
| [Chinese sample](examples/studio_sample.zh.jsonl) | 1,062 and 1,540 | 1,062 | 790 and 906 |
| [English sample](examples/studio_sample.en.jsonl) | 2,921 and 3,819 | 3,722 | 781 and 559 |

The Chinese cut coincides with the first chapter boundary. The English cut falls 97 characters before the second. The middle chapter in each sample is shorter than 500 tokens, so splitting at both original boundaries would violate the minimum. This exercise illustrates a trade-off between length and boundaries. It compares no alternative algorithms and provides no estimate of chapter recovery on other books.

## Quotas and training reserve

For every 500,000 E5 tokens belonging to an author, the targets are **40 passages, 60 paragraphs and 80 sentences**. They scale with input length and round independently, with a minimum target of one per type for nonempty input. Extraction favors consecutive whole chapters and budgets up to half the author's tokens when several chapters are available. A single chapter may be used in full. Reserved chapters stay out of extraction even when quotas go unfilled. The sampling report shows actual counts, shortfalls and the whole chapters still available for RAG or LoRA after within-author duplicate checks. [Reserve and sampling rules](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

**Why concentrate extraction in a few chapters?** Once every chapter has supplied prompts or review material, it becomes hard to hold out a whole chapter for a retrieval experiment. The [sampler](sampling.py) estimates capacity from chapter lengths, eligible paragraphs and paragraphs with interior sentences. It compares how well consecutive chapters within budget can meet demand, prioritizing the least covered type. These estimates guide the choice of chapters. Actual yields depend on splitting, duplicate checks and the applicable reviews.

[Reserve checks](sampling.py) operate within the author’s current collection. They apply Unicode NFKC normalization and case folding and remove whitespace. No reserved chapter may contain a full selected target or a full exported context, regardless of length. Other source paragraphs and additional review snippets enter this check when they contain at least 15 letters or digits, including Chinese characters. A chapter copied in full inside an extraction chapter is excluded. Identical reserve chapters are kept only once.

The checks cover source coordinates and matching text. Contexts across item types can still overlap. The answer to an academic sentence question, for example, might appear in a paragraph question’s background. The checks do not cover reuse across authors, paraphrases or model pretraining. For stricter separation, compare the complete inputs sent to the model or split by work.

## Output files and source coordinates

The project ZIP contains `passages.jsonl`, `paragraphs.jsonl` and `sentences.jsonl`. Each paragraph carries its parent in `context`, and each sentence carries its natural paragraph in `paragraph`. The ZIP also includes the source chapters, tasks and passage mappings. Its `remaining_text.jsonl` holds the stretches left after subtracting target spans. The stricter `training_reserve.jsonl` contains whole chapters held out of extraction and screened for duplicate exposure. For actual counts and the IDs of passages without an approved task, see `manifest.json`. [Project ZIP file guide](README.en.md#inside-the-project-zip)

New fiction projects export a separate `paragraph_questions.jsonl` file. Quick previews write it to `pools/paragraph_questions.jsonl`. Each record contains only `sample_id` and `masked_context`. For blind completion, send only `masked_context`, where `[MASK]` replaces the selected paragraph. After completion, match `sample_id` in `paragraphs.jsonl` to recover the answer in `text` and the full background in `context`.

To reconstruct a target, look up the chapter by `unit_id` in the input (or the reviewed archive’s `source_units.jsonl`) and concatenate its `source_spans` in order. Paragraphs store the parent’s coordinates in `context_source_spans`, and sentences store the natural paragraph’s coordinates in `paragraph_source_spans`. Offsets use Python character indices with an exclusive end. Multiple slices preserve the exact source correspondence when extra blank lines have been removed.

```python
target = "".join(chapter["text"][start:end] for start, end in item["source_spans"])
assert target == item["text"]
```

[Academic tasks](tools/argument_aware/README.en.md) and [earlier scene prompts](fiction_method.en.md#scene-writing) use `tasks.jsonl`. For [fiction continuation](fiction_method.en.md#fiction-continuation), take the full text from `passages.jsonl` and store the opening and reference separately.

### Trace a prompt back to its source

Run a fiction preview of the [three English chapters](examples/studio_sample.en.jsonl). On the command line, use the `prepare` example below with `--genre fiction` and point both `prepare` and `pools` at the same new directory. We wrote these notes to demonstrate the workflow. The three chapters total 1,340 E5 tokens. With a budget of 670, the sampler used *The Sunday register* (608 tokens) and reserved the other two chapters (732 tokens).

1. Find `CF000001` in `pools/paragraph_questions.jsonl`. Match its `sample_id` in `pools/paragraphs.jsonl`. The answer begins “The registers could answer” at character span `[468, 1125)` in `book_demo_unit_001`. Replacing `[MASK]` in `masked_context` with `text` should reproduce `context` exactly.
2. Find the sentence about the librarian’s adjustments in `pools/sentences.jsonl`. Its original span, `[1250, 1407)`, falls in the text **after** the gap. Previews allow this cross-pool reuse. If the reviewed project selects the whole chapter as a passage, neither later stage can use it again.

### Auditing and reporting a collection

Count **source units, candidates, selected targets and approved prompts** separately. Duplicate checks and quotas can remove a passage after it passes boundary review. A selected passage can also finish without an approved writing task.

| Question | What to record or inspect |
|---|---|
| Which text and software were used? | Record the work, edition, translator, cleaning and chapter conventions, input order and actual E5 weight revision. `protocol.json` includes hashes for the input, tokenizer and relevant code, along with genre and prompt settings. The fiction seed is in `fiction_sampling.seed`. |
| Which chapters supplied items? Were quotas met? | Check `extraction_unit_ids`, `targets`, `selected`, `shortfall` and `excluded_reasons` in `sampling_report.json`. Report yields by author and item type, with separate counts of reserved and duplicate-excluded chapters. |
| What was reviewed? | `split_status.jsonl` records splitting outcomes. In reviewed runs, `audit/` and `verification.json` record decisions and final checks. Automatic fiction paragraphs carry `semantic_review: unreviewed`. Record the reviewer or model version. Replaying saved decisions differs from asking a model to review the same text again. |
| What did the writer receive? | Check `manifest.json` in the project ZIP and match writing prompts through `task_index.jsonl`. Record the passage ID and cutoff for continuations. Retain the exact prompt sent, including any author name, examples, retrieval results or other context. |

**Where are the records?** The project ZIP pairs the prompts with source material. For the run records above, download the reviewed corpus’s [individual run archive](WORKBENCH.en.md#api) with `GET /api/v1/runs/{id}/download` or inspect `cascade_dataset.zip` from a reviewed CLI run. Check for source text, review excerpts and local paths before sharing a report.

**Coverage matters.** Contiguous chapters concentrate the sample in one part of a book. Length and context rules also affect eligibility. A scene full of short exchanges might contain no paragraph of 100 tokens. A fixed seed lets you replay a draw with the same inputs, settings, code and runtime. It does not make every paragraph equally likely to appear. When comparing authors or models, report the works represented, chapter coverage and length distributions by item type.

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
