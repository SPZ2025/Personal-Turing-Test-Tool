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

**Where should an academic passage end?** An author may switch vocabulary to illustrate a claim. A cut based on adjacent paragraphs alone could separate the example from the claim. We compare windows on both sides of a possible cut with [multilingual E5](https://arxiv.org/abs/2402.05672) and measure the depth of dips in the smoothed similarity curve, following [TextTiling](https://aclanthology.org/J97-1003/). Dynamic programming selects cuts within each section by balancing topic shifts, cohesion within passages and passage length. [Scoring and reproducible examples](METHODS.en.md#scoring-academic-passage-boundaries)

**How are fiction paragraphs chosen?** In reviewed runs, we select whole stories or chapters for continuation and draw paragraph tasks from the remaining material. We group consecutive paragraphs into windows of 600–1,000 E5 tokens, aiming for 800 including the missing text. Each window supplies at most one randomly chosen whole paragraph of 100–200 tokens, with at least 100 tokens on each side. Fiction paragraphs skip semantic review. [Sampling rules](METHODS.en.md#fiction-and-narrative)

**Can one question reveal another answer?** In the sample preview, the missing sentence above is visible in the context of a paragraph task. Reviewed selection takes passages first, then paragraphs, then sentences, excluding targets that overlap, match or contain one another. We check each pair of paragraph tasks for answers in the other’s context. Fiction sentences also have to fall outside the full windows used for paragraph tasks. [Check the source positions](METHODS.en.md#trace-a-prompt-back-to-its-source)

## Quick start

[Install Python and the local E5 model](WORKBENCH.en.md#first-time-setup). Supply one chapter or standalone work per record, with each paragraph on its own line. [Sample input](examples/studio_sample.en.jsonl) · [Command line](METHODS.en.md#command-line-reproduction) · [Workbench instructions](WORKBENCH.en.md#using-the-workspace)

## Inside the project ZIP

- **Academic passages** — Find the prompt in `tasks.jsonl` and match it to the source using `task_line` and `passage_id` in `task_index.jsonl`.
- **Fiction passages** — Choose a cutoff in the full text from `passages.jsonl`. Fiction prompts in `tasks.jsonl` use the earlier scene-writing format and may reveal later events.
- **Paragraphs** — For fiction, use `masked_context` from `paragraph_questions.jsonl`. For academic passages, mask the target in its context using the positions in `paragraphs.jsonl`.
- **Sentences** — Use the positions in `sentences.jsonl` to mask the target sentence in its paragraph.

Send only the prompt to the model. The full archive contains the original texts and answers. [Files and offsets](METHODS.en.md#output-files-and-source-coordinates) · [Audit records](METHODS.en.md#auditing-and-reporting-a-collection)
