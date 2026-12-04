# Academic writing tasks

[中文指南](README.md) · [Main guide](../../README.en.md)

One task represents the passage's argument in `writing_goal`, `central_question`, `argumentative_throughline`, `conceptual_scope` and `constraints`. A separate field fixes the schema version. [Task schema](schemas/apt_task_v1_1.schema.json)

From the main project directory, use a completed scholarly corpus run as the source. The engine checks the character spans against the submitted chapters and uses the tokenizer recorded by that corpus run.

```sh
python pipeline.py tasks init --corpus-run RUN --run TASK_RUN --limit 5 --prompt-language en
python pipeline.py tasks next --run TASK_RUN
python pipeline.py tasks submit --run TASK_RUN --job J000001 --response RESPONSE.json --actor ACTOR --model MODEL
python pipeline.py tasks next --run TASK_RUN
python pipeline.py tasks export --run TASK_RUN
```

Execute each issued analysis, construction, audit or revision job independently. Return the exact `job_id`, `input_hash` and `result`, then register the actual worker and model at submission. Repeat until all records are approved, ineligible or assigned for human review. Export writes approved tasks to `outputs/tasks.jsonl` and their source bindings to `private/task_index.jsonl`. The analyst uses the same eligibility criteria at every length. The passage must support a central question and a line of reasoning that can be traced in the text.

Use `--source FILE --genre academic --tokenizer PATH` for an existing passage file; provide its corresponding source units for span verification as required by the engine. Prompt instructions can be English or Chinese. The argument map and task follow the source language. Source excerpts remain verbatim, and schema keys and enumeration values stay fixed. To switch prompt languages, initialize a fresh directory. The standalone engine defaults to English. Its tokenizer can be supplied explicitly, via `APT_E5_MODEL_PATH`, or through an identifiable local Hugging Face cache.
