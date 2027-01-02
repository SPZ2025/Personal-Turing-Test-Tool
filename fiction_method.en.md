# Fiction passage tasks

[中文](fiction_method.md) · [PTT question generation](README.en.md) · [Academic passages](tools/argument_aware/README.en.md)

## Fiction continuation

Use one short story or chapter as the source. The code saves its full text in `passages.jsonl`. For continuation experiments, the researcher chooses a cutoff according to how much of the opening the model should see.

1. **Choose the cutoff.** Read from the beginning to a paragraph break. The opening should establish the characters’ situation and leave room for the story to develop. When varying the length of the opening, record each cutoff.
2. **Prepare the prompt.** Give the model the same instruction across items and all the prose from the beginning to the cutoff. Omit author, translator and title metadata, plot summaries and hints about the ending.
3. **Keep the reference separate.** Save the remaining text under the same item ID. For comparison, attach each ending to the same opening.

Example instruction for a short story

> Continue from the last sentence and bring the story to a close. Keep the narrative viewpoint of the opening. Choose your own length. Return only the continuation.

The window of about 800 E5 tokens applies to [paragraph completion](METHODS.en.md#fiction-and-narrative) and includes the answer. Continuation experiments can vary the length of the opening. There is no requirement to split the story in half.

## Scene writing

The repository retains an earlier scene-writing procedure. For fiction, **Create tasks for all passages** produces [five-field prompts](schemas/apt_fiction_task_v1.schema.json) in `tasks.jsonl`, as illustrated below. These prompts can reveal later events, so keep them out of continuation experiments.

**A-Xiu hid the letter in her sleeve. Can the task say that her father had already seen it?** That depends on what the passage lets the reader know. A scene task preserves what the characters did and leaves room for uncertainty about what they noticed.

### From passage to task

> The boat was still tied up when A-Quan slipped a letter into his sister A-Xiu’s hand. “Give it to Father once I’ve gone.” Their father set down his carrying pole, turned to her and asked what her brother had left. A-Xiu tucked the corner of the letter back inside her sleeve and pointed to the mooring rope that had just been cast off.

This short scene was written for the example. A-Xiu hides the letter and her father asks a question. How much he saw and why A-Quan wanted to delay delivery remain uncertain. The task should preserve that uncertainty.

```json
{
  "schema_version": "apt_fiction_task_v1",
  "scene_premise": "A-Quan is about to leave by boat. His sister A-Xiu and their father are on the landing. Their father has been carrying a load on a pole.",
  "dramatic_pressure": "A-Quan wants his sister to deliver a letter after his departure, but their father asks about it while the boat is still there.",
  "narrative_progression": [
    "A-Quan hands A-Xiu a letter and tells her when to pass it on.",
    "Their father puts down his load and asks what she received. A-Xiu conceals the exposed corner of the letter and draws his attention to the loose mooring rope."
  ],
  "perspective": "Show what the people on the landing say and do. Leave open whether the father recognized the letter and why A-Quan wants to wait.",
  "writing_constraints": "Write about 70 words in English. End when A-Xiu points to the rope."
}
```

| Field | What it controls | Check it against the scene |
| --- | --- | --- |
| `scene_premise` | People, relationships and circumstances at the opening | Can we tell that A-Quan and A-Xiu are siblings? |
| `dramatic_pressure` | What makes the next action matter | Why does the timing of the father's question put A-Xiu in a difficult position? |
| `narrative_progression` | Two or three connected actions or changes in understanding | Who entrusts the letter, who asks and who redirects attention? |
| `perspective` | Whose thoughts the narrator can enter and what remains unknown | Can we be certain the father saw through the gesture? |
| `writing_constraints` | Approximate length, stopping point and optional language | Which action should end the passage? |

**The task may name a language.** “Write about 500 characters in Classical Chinese” sets a language and a length. “She lowers her voice” describes a character's action. Omit instructions about tone, diction, sentence length or imitating an author from all five fields, including comments like “any style is fine.”

**Personal essays work too.** A traveler returning to an old ferry crossing might recognize the stone steps before realizing that the river has changed course. Preserve the order of observations, memories and discoveries. A single observer can carry the passage without an invented dispute or an extra character.

### Generate scene prompts in the workbench

1. Choose **Fiction and narrative** when creating the project. Supply one story or chapter per record. Each selected passage uses its full body text. You can import fiction and essays by the same author together. JSONL records can specify `literary_form`. [How mixed collections are sampled](WORKBENCH.en.md#author-quotas-and-the-training-reserve)
2. Review the passages and sentences. New projects draw paragraphs automatically. Select **Create tasks for all passages** on the overview. Choose **Use model** to [connect a model](WORKBENCH.en.md#optional-model-service). Run one step or select **Run remaining writing steps** and leave the page open. You can also import an **External response**.
3. Select **Download project ZIP**. In `task_index.jsonl`, `task_line` gives the one-based line in `tasks.jsonl`. Match `passage_id` to `sample_id` in `passages.jsonl` to retrieve the original.

### Checking characters and viewpoint

| Step | What the session sees | What to check |
| --- | --- | --- |
| [Map the scene](prompts/en/fiction_map.md) | The source passage | Keep names and forms of address. Identify who acts, who observes and when information becomes available. Explain exclusions. |
| [Construct or revise](prompts/en/fiction_task.md) | The scene map and length estimate, plus the previous task and feedback on revision | Assign the right action to each person. Leave room for fresh dialogue and description. |
| [Audit independently](prompts/en/fiction_audit.md) | The passage and candidate task | Check executability, correspondence to the scene, creative latitude and textual boundaries, and fidelity to viewpoint and knowledge. |

Approval requires **at least 4/5 on all four dimensions** and an explicit acceptance. The program also checks for common style instructions. A task can go through two revisions. Once approved, the task is saved with a separate index entry linking it to the original passage.

<details>
<summary><strong>Command line</strong> · Create a task from one accepted passage</summary>

Run these commands from the repository root. Here `runs/novel` is a completed fiction corpus run. Choose a new directory for `runs/novel-tasks`. Use **one** of the initialization commands below.

**From a corpus run**, the program reads the genre from `protocol.json` and takes the first passage in `passages.jsonl`.

```sh
python -B pipeline.py tasks init --corpus-run runs/novel --run runs/novel-tasks --limit 1 --prompt-language en
```

**From an extracted project ZIP**, use the included `passages.jsonl` file. Each passage needs a `sample_id` and nonempty `text`. Keep `scholar_id`, `document_id` and `unit_id` for tracing the source.

```sh
python -B pipeline.py tasks init --source data/book/passages.jsonl --genre fiction --run runs/novel-tasks --limit 1 --prompt-language en
```

**Process the job files.** Give each printed `jobs/*.json` file to a separate fresh session. Save the reply at the job's `output_path`. Copy the original `input_hash` and provide a `results` array with exactly one entry per input `id`. During construction, fill in only the five content fields inside `task`. Export adds `schema_version`.

```sh
python -B pipeline.py tasks next --run runs/novel-tasks
```

Run `next` after each round of replies until it prints `Complete`. The same command resumes work after a break. Fiction runs read replies and write results automatically. Skip `submit` and `export`.

| File | Contents |
| --- | --- |
| `tasks.jsonl` and `task_index.json` | Approved tasks and their index. `row` is a one-based task line. The last entry of `source_key` is the passage ID. |
| `failures.json` | `ineligible` marks insufficient scene evidence. `review_required` marks a task that still needs review after revisions. |

`--limit` defaults to the first five passages. To change instruction languages (`en` or `zh`) or try revised prompts, use a new directory. Existing runs retain their prompts and replies.

</details>

<details>
<summary><strong>Further reading</strong></summary>

[Generating instructions from documents](https://aclanthology.org/2024.findings-emnlp.414/) · [Character relationships and scene constraints](https://aclanthology.org/2020.emnlp-main.525/) · [Narrative planning and story state](https://aclanthology.org/2022.emnlp-main.296/) · [Focalization and access to information](https://www-archiv.fdm.uni-hamburg.de/lhn/node/18/revisions/18/view.html)

</details>
