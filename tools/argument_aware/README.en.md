# Academic writing tasks

[中文](README.md) · [Workbench](../../README.en.md) · [Fiction and essays](../../fiction_method.en.md) · [Task schema](schemas/apt_task_v1_1.schema.json)

**How do you turn a passage back into a question once you know the author's answer?**

In the [Sunday reading room example](../../examples/upload/chapter-01.en.txt), the library almost matches Saturday attendance after opening on Sundays. The board wants to know if anyone gained access. Some regulars may simply have changed the day they visit.

“Discuss public libraries” would lose the problem. Asking the writer to reproduce the librarian's comparison of card records would give away the method. The task can keep the relationship worth investigating and let the writer decide what counts as evidence.

## A complete task

This hand-written example shows one record. The exported `tasks.jsonl` stores each object on a single line.

```json
{
  "schema_version": "apt_task_v1_1",
  "writing_goal": "Evaluate the effect of extending library opening hours.",
  "central_question": "How much can attendance figures tell us about whether readers gained access to the library?",
  "argumentative_throughline": "Relate the access needs that longer hours are intended to meet to the behavior captured by attendance measures. Consider how the choice of comparison affects what can be inferred.",
  "conceptual_scope": ["attendance", "access to services", "comparison period"],
  "constraints": []
}
```

| Field | Question it answers | Where to stop |
| --- | --- | --- |
| `writing_goal` | What work should the writer do? | Name the action and its object. |
| `central_question` | What remains open to judgment? | Make it answerable without the passage. Allow more than one conclusion. |
| `argumentative_throughline` | Which relationships matter to that judgment? | Connect needs, measures and inference. Leave the evidence and detailed reasoning open. |
| `conceptual_scope` | Which concepts define the problem? | List each essential concept once. |
| `constraints` | What special limits must the writer observe? | Include a historical period if it matters. Otherwise use `[]`. |

The version is always `apt_task_v1_1`. Both arrays may be empty. If the passage explains a single relationship, the task can stay that narrow.

## Generate tasks in the workbench

1. Choose **Academic and argumentative** when creating the project. Complete reviewed extraction, then select **Create tasks for all passages** on the overview. Paragraphs and sentences stay in the corpus. Only accepted passages enter this step.
2. Choose **Use model** and [connect a model](../../WORKBENCH.en.md#optional-model-service). Run one step or select **Run remaining writing steps** and leave the page open. Choose **External response** to import a reply from an independent session.
3. Return to the overview and select **Download project ZIP**. Only approved tasks appear in `tasks.jsonl`. Use `task_index.jsonl` to trace them to their passages.

> **Find the passage behind task 3.** Find `task_line` equal to `3` in the index and match its `passage_id` to `sample_id` in `passages.jsonl`. A passage can fail task review, so the third task may come from a later passage.

## What reviewers check

| Step | What the session sees | Decision |
| --- | --- | --- |
| [Analyze](prompts/analyze.md) | One passage and any request to correct the analysis | Can the reader identify a central problem and an argument? Record evidence and qualifications in a private argument map. |
| [Construct](prompts/construct.md) | The argument map | Preserve the relationships. Remove identifying details, distinctive examples, detailed inferences and the author's answer. |
| [Audit](prompts/audit.md) | The passage and task | Read the task on its own, then check it against the passage. The reviewer does not receive the map or earlier scores. |
| [Revise](prompts/revise.md) | The map, task and requested changes | Fix leakage or redundancy in the task. If the central problem was misread, return to the passage for a fresh analysis. |

**Approval requires at least 4/5 in each dimension** — executability, retention of the main argument, abstraction, leakage safety and distinct field roles. The reviewer must approve with no high-risk leakage or outstanding repair. After two unsuccessful revisions, the record goes to `needs_human_review`. The argument map and audit records can reveal the answer, so the workbench keeps them separate from approved tasks.

<details>
<summary><strong>Command line</strong> · Try one passage first</summary>

Run these commands from the repository root. Here `runs/academic` is a completed academic corpus run containing `protocol.json`, `passages.jsonl` and `source_units.jsonl`. Choose a new directory for `runs/academic-tasks`. Use **one** of the following initialization commands.

**From an existing corpus run**, the protocol supplies the genre and tokenizer location.

```sh
python -B pipeline.py tasks init --corpus-run runs/academic --run runs/academic-tasks --limit 1 --prompt-language en
```

**From an extracted project ZIP**, place the files in `data/book`. Keep `source_units.jsonl` beside passages with `source_spans` so the program can verify their text. Point `--tokenizer` at the file.

```sh
python -B pipeline.py tasks init --source data/book/passages.jsonl --genre academic --tokenizer models/multilingual-e5-small/tokenizer.json --run runs/academic-tasks --limit 1 --prompt-language en
```

**Request the next job.** The CLI issues files and checks replies. Give only the complete JSON at `job_path` to a fresh session for each job.

```sh
python -B pipeline.py tasks next --run runs/academic-tasks
```

**Submit the reply.** Save it at the job's `output_path`. The reply must contain the original `job_id` and `input_hash`, plus the stage-specific `result`. The example uses the first job. Substitute the actual ID, response path, unique session identifier and model name. Each submission needs a fresh actor.

```sh
python -B pipeline.py tasks submit --run runs/academic-tasks --job J000001 --response runs/academic-tasks/responses/J000001.json --actor SESSION_ID --model MODEL_NAME
python -B pipeline.py tasks next --run runs/academic-tasks
```

Repeat until `next` returns `"action":"complete"`. The same command retrieves unfinished work after a break. Each valid submission refreshes the outputs. To rebuild them manually, run the following command.

```sh
python -B pipeline.py tasks export --run runs/academic-tasks
```

| File in the task run | Purpose |
| --- | --- |
| `outputs/tasks.jsonl` | Approved tasks. |
| `private/task_index.jsonl` and `private/sources.jsonl` | Look up `fragment_id` by `task_line`, then find the source record and its `provenance`. |
| `progress.json` and `private/failed.jsonl` | Inspect current states, reasons for exclusion and invalid response events. |

The root command defaults to the first five passages. To change the batch size or instruction language, use a new directory with `--limit` and `--prompt-language en` or `zh`. Tasks follow the source language. Existing runs keep the prompts saved at initialization.

Calling `python -B tools/argument_aware/pipeline.py init` directly takes `--source` and defaults to three passages with English prompts. When reading a passage file without an explicit `--tokenizer`, the program checks the model directory in `APT_E5_MODEL_PATH`, then the local Hugging Face cache for the main or only available revision.

</details>

[Detailed methodology in Chinese](methodology.md) · [Bilingual prompts](prompts/) · [Academic task code](pipeline.py)
