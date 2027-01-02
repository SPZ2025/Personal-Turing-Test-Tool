# Personal Turing Test (PTT)

This repository contains the **question generation code** for the PTT experiments in our paper. We derive passage, paragraph and sentence tasks from an author’s work and vary how much information each prompt supplies to study how closely a model can imitate the author’s writing style.

[中文](README.md) · [Selection methods and reproduction](METHODS.en.md) · [Quick start](#quick-start)

## Writing tasks

| Unit | What the model receives | Reference text |
|---|---|---|
| Academic passage | A question and the scope of the argument. The model chooses its evidence and draws its own conclusions. [Example](tools/argument_aware/README.en.md) | The author’s discussion of the same question |
| Fiction passage | An instruction to continue a story or chapter from the opening provided. The prompt gives no plot summary or hints about later events. [Choosing a cutoff](fiction_method.en.md#fiction-continuation) | The rest of the story or chapter |
| Paragraph | The text on both sides of a missing paragraph. | The omitted passage |
| Sentence | The rest of the paragraph with one interior sentence masked. | The omitted sentence |

## Example sentence task

This sentence task comes from the sample [*The Sunday register*](examples/upload/chapter-01.en.txt).

> The comparison had a limit. School holidays fell in the middle of the trial and altered the number of children in the room.
>
> **[Add one sentence here.]**
>
> Neither adjustment could establish what each reader would have done under another schedule. Together they explained why a single crowded afternoon offered weak evidence for a permanent change.

<details>
<summary>Show the original sentence</summary>

> The librarian therefore kept a separate series for adults and compared children of school age with their own visits over the same weeks of the previous year.

</details>

## Selection and overlap checks

We group texts by author. Each input record contains a standalone work or one chapter. In reviewed runs, we first choose the chapters available for extraction, then select passages, paragraphs and sentences in that order. When an author has multiple chapters, we allocate at most half the author’s prose tokens to extraction and favor consecutive chapters from one work. A single chapter may be used in full. Whole chapters outside the extraction range enter the training or retrieval reserve after duplicate screening. We report actual yields and shortfalls by task type.

We measure text length with the [Multilingual E5](https://arxiv.org/abs/2402.05672) `multilingual-e5-small` tokenizer, excluding special tokens. The length limits and weights below are experimental settings. Their optimality across languages and genres has not been established. [Quotas and reserve policy](METHODS.en.md#quotas-and-training-reserve)

### 1. Semantic segmentation of academic passages

An author may change vocabulary and subject matter when moving from a claim to an illustration, even when the illustration directly supports the claim. A decision based on the distance between two adjacent paragraphs could separate the claim from its evidence. We therefore consider both **topic shifts around each boundary** and **semantic cohesion within the resulting passages**.

**Candidate boundaries** — We process each section independently, using the whole chapter when there are no subsections. Sections below 500 tokens yield no passage candidate. A section of 500–1,000 tokens becomes a single candidate. For longer sections, we first try paragraph breaks and require 500–1,200 tokens per passage. A section of 1,001–1,200 tokens may therefore remain intact. If paragraph breaks cannot yield a valid partition of the entire section, we add sentence boundaries that pass checks for unclosed quotation marks and brackets. If no feasible partition exists, we record that outcome.

**Boundary scores** — We encode each unit of text between consecutive candidate boundaries as a unit vector with E5. At each candidate boundary, we average the two vectors on each side and compute the cosine similarity between the two means. Following [Hearst’s TextTiling](https://aclanthology.org/J97-1003/), we smooth the similarity curve with a centered three-point mean. The depth at a boundary is the sum of the drops from the nearest peak on either side to that point. We calibrate depth using the median and median absolute deviation (MAD) within the section, yielding a score *E*<sub>*b*</sub> in [−1, 1]. Boundaries with fewer than two units on either side remain eligible with a score of zero.

**Joint selection** — A locally strong boundary may leave too little text for the next passage. Drawing on [vector-based segmentation](https://arxiv.org/abs/1503.05543) and [offline change-point detection](https://arxiv.org/abs/1801.00718), we use dynamic programming to minimize the following objective over feasible partitions.

```math
\begin{aligned}
J(P) &= \sum_{S\in P}\bigl[V(S)+g(L_S)\bigr]
             + \sum_{b\in B(P)}(0.15-0.25E_b),\\
g(L) &= 2\left(\frac{L-800}{800}\right)^2
      + \left(\frac{d(L)}{200}\right)^2 .
\end{aligned}
```

Let *P* be a feasible partition of the section, *S* a passage in that partition, and *B*(*P*) the set of internal boundaries. The total cost *J*(*P*) has three components.

- **Within-passage cohesion** — *V*(*S*) is the mean squared distance of the unit vectors in *S* from their centroid. Smaller values indicate greater semantic similarity within the passage.
- **Length penalty** — *L*<sub>*S*</sub> is the actual token count of *S*. The penalty *g*(*L*) is lowest at 800 tokens. The distance *d*(*L*) from length *L* to the interval [600, 1,000] is zero inside that interval and adds a penalty outside it.
- **Boundary cost** — *E*<sub>*b*</sub> is the score at boundary *b*. A higher score lowers the cost of cutting there.

The partition with the lowest total cost determines the number of passages.

[Boundary review](prompts/en/cascade_boundary.md) then screens for unresolved opening references, truncated conditions and other defects at the two edges. This step does not assess the quality of the argument as a whole. [Parameters and reproduction example](METHODS.en.md#scoring-academic-passage-boundaries)

### 2. Context construction and paragraph sampling in fiction

For continuation, we select a complete story or chapter as the source. A paragraph completion task requires clues on both sides of the gap. The opening establishes the situation, and the subsequent text can reveal the consequences of the missing events. We control the amount of context by constructing a window before selecting a paragraph within it. **The target of 800 tokens includes the missing paragraph.** It does not constrain the length of the opening in continuation experiments.

After excluding entire stories and chapters selected as passages, we group consecutive whole paragraphs from the remaining extraction chapters into nonoverlapping windows. Windows stay within a section and do not cross detected scene breaks. Using individual paragraph lengths, we first maximize the number of tokens covered by windows of 600–1,000 tokens. For equal coverage, we minimize the sum of squared deviations from 800. We recount the tokens in the joined source text and discard windows outside the specified range.

An eligible paragraph must be a complete interior paragraph of 100–200 tokens, with at least 100 tokens on each side, and must occur only once in the window after the text normalization described below. Using seed `20261208`, the sampler cycles among works and chapters. For each window, it draws one paragraph uniformly from those passing the length and duplicate checks and replaces it with `[MASK]`. It skips windows with no eligible paragraph. Fiction paragraphs undergo no additional human or model review.

Uniform sampling applies only to eligible paragraphs within a given window. A chapter dominated by brief exchanges may contain few paragraphs reaching 100 tokens. Chapter representation therefore also depends on the distribution of paragraph lengths. [Implementation](fiction_sampling.py) · [Sampling rules](METHODS.en.md#fiction-and-narrative)

### 3. Duplicate and leakage checks across tasks

A **target** is the selected passage, paragraph or sentence. The **context** is the full unmasked source excerpt for a paragraph task and the containing paragraph for a sentence task. Two targets may occupy disjoint spans while the context of one question contains the full answer to the other. Reviewed selection applies three checks.

1. **Source overlap** — Each target carries a source unit ID and one or more zero-based, half-open character spans. Targets in the same unit conflict if any pair of spans intersects. Adjacent spans may share an endpoint.
2. **Text duplication** — We lowercase the target text, trim leading and trailing whitespace and collapse internal whitespace runs to single spaces. Punctuation is retained. Within the current author’s run, we exclude targets whose normalized text matches or wholly contains another target, even across chapters.
3. **Answer exposure** — For each pair of paragraph tasks, we apply the same normalization and test whether either complete answer appears in the other task’s context. A match in either direction excludes the pair. Fiction sentence selection also excludes the entire window of each selected paragraph, including the visible text on both sides.

In the [English fiction preview](METHODS.en.md#trace-a-prompt-back-to-its-source), the 608-token window has 101 tokens before the gap, 139 in the target paragraph and 368 after it. The sentence about the librarian’s adjustments occupies `[1250, 1407)` in the original chapter. The paragraph occupies `[468, 1125)`. These spans do not intersect, yet the visible text after the gap gives away the sentence. Previews allow cross-pool reuse and check duplicates within each pool. Reviewed fiction selection excludes this combination.

These checks address identifiable reuse of source text within a run. Contexts can still overlap across task types, and paraphrases may go undetected. A model could also recognize the work from character names or have encountered it during pretraining. [Audit records and reporting](METHODS.en.md#auditing-and-reporting-a-collection)

## Quick start

[Install Python and the local E5 model](WORKBENCH.en.md#first-time-setup). Supply one chapter or standalone work per record, with each paragraph on its own line. [Sample input](examples/studio_sample.en.jsonl) · [Command line](METHODS.en.md#command-line-reproduction) · [Workbench instructions](WORKBENCH.en.md#using-the-workspace)

## Inside the project ZIP

- **Academic passages** — Find the prompt in `tasks.jsonl` and match it to the source using `task_line` and `passage_id` in `task_index.jsonl`.
- **Fiction passages** — Choose a cutoff in the full text from `passages.jsonl`. Fiction prompts in `tasks.jsonl` use the earlier scene-writing format and may reveal later events.
- **Paragraphs** — For fiction, use `masked_context` from `paragraph_questions.jsonl`. For academic passages, mask the target in its context using the positions in `paragraphs.jsonl`.
- **Sentences** — Use the positions in `sentences.jsonl` to mask the target sentence in its paragraph.

Send only the prompt to the model. The full archive contains the original texts and answers. [Files and offsets](METHODS.en.md#output-files-and-source-coordinates) · [Audit records](METHODS.en.md#auditing-and-reporting-a-collection)
