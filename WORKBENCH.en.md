# Local workbench and REST API

[中文](WORKBENCH.md) · [Project guide](README.en.md)

## Files to prepare

**For most projects, supply the original text as one UTF-8 `.txt` file per chapter. A standalone article can be a single file.** For example, a work called *Reading Room Notes* could have files named `01 The Sunday register.txt` and `02 The missing returns.txt`. Under **Import text → Choose files**, select both files together, enter *Reading Room Notes* as the work title and enter the author’s name. The filename without its extension becomes the chapter title. Start each file with the first paragraph of prose. A new line starts a new paragraph, and blank lines also work. [Download an English TXT sample to import](examples/upload/chapter-01.en.txt)

| What you have | What to supply |
|---|---|
| One or more chapters of one work by the same author | Supply UTF-8 `.txt`, `.md` or `.markdown` files, one chapter per file. You can select several together. Markdown headings may mark sections within a chapter. Import other works or authors separately. |
| One chapter or article already on the clipboard | Choose **Paste text**, enter the title and author, and paste the body. |
| A Word file, PDF, scan or ZIP | Copy or export the body of a Word document or PDF as UTF-8 text. Use OCR first for scans and rejoin lines hard-wrapped within the same paragraph. Extract ZIPs before selecting the chapter files. |
| A chapter dataset covering several works or authors | Select one UTF-8 `.jsonl` or `.ndjson` file on its own. Each physical line contains one chapter object, including its author and work title. |

Each JSONL chapter needs six nonempty string fields. `scholar_id` identifies the author. `document_id` and `document_title` identify and name the work. `unit_id` and `unit_title` identify and name the chapter. `text` contains the full chapter. Each chapter ID must be unique within the file. Use the same work ID, work title and author for all chapters of a work. Write line breaks inside the JSON string as `\n` so each chapter object stays on one line. [Download a multi-chapter JSONL example](examples/studio_sample.en.jsonl)

After import, the workbench extracts passages, paragraphs and sentences from the source. To create writing tasks, start from the accepted passages of a reviewed extraction.

## First-time setup

Install Python 3.10 or later, extract the project and open a terminal in the directory containing `requirements.txt`. The commands below create an environment for this project and download the text segmentation model into its `models` folder. If you already have the dependencies and model, go straight to starting the workbench. [Get Python](https://www.python.org/downloads/) · [E5 model files](https://huggingface.co/intfloat/multilingual-e5-small/tree/main)

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
```

Double-click `Start-Workbench.cmd`. The launcher finds the Python environment and model installed above. If prompted, choose the environment’s `python.exe` file or the E5 directory containing `tokenizer.json` and the model weights.

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
.venv/bin/python -B workbench.py --model-path models/multilingual-e5-small
```

Open the address printed in the terminal. Once you have the environment and model, only the last command is needed on subsequent launches.

If an existing environment reports `'tokenizers.Tokenizer' object has no attribute 'encode'`, close the workbench. In the updated project directory, rerun the `pip install -r requirements.txt` line for your system above, then restart the workbench. This installs the [compatible tokenizer version](requirements-core.txt). You can reuse the existing E5 model.

## Start the workbench

To check your setup, run `.\Start-Workbench.cmd --check` in PowerShell on Windows or `.venv/bin/python -B start_workbench.py --check` on macOS or Linux. The checks cover Python and packages, E5 files and a local port or existing session. Follow the advice under any `[!]` entry. This runs without starting the workbench or running inference.

On Windows add `--copy` to copy a summary that omits private paths, source text and keys. With the Python command you can add `--model-path YOUR_MODEL_DIRECTORY --port 8000` to check a particular setup. If your port is busy, use `workbench.py --port 0` to choose a free one.

The workbench runs on your own computer. On the GitHub repository home page, choose **Code → Download ZIP** and extract the project. On your first run, follow the [setup instructions](#first-time-setup).

On Windows, double-click **Start-Workbench.cmd** in the extracted folder and select your Python environment and local E5 model when prompted. The launcher selects an available port and opens the workbench in your browser. **Use that page to upload texts, run extractions, review results and export them.** If the browser does not open automatically, copy the full address from the launcher window into your browser. Keep the launcher window open while working.

Use Python 3.10+ with the [project dependencies](requirements.txt). On other platforms, or to choose your own workspace and port, run the following command.

```sh
python -B workbench.py --model-path "/path/to/multilingual-e5-small" --data-dir "./data/workbench" --port 8000
```

When you run the command, open the address printed in the terminal. The example above requests port `8000`. You can also omit the model when launching from the command line to try uploading, previewing inputs or browsing existing results. Press Ctrl+C in the launcher or terminal window when you finish. Uploaded texts, run progress and annotations are saved in your local data directory. Each directory serves one running workbench at a time.

## Using the workspace

A project uses one author’s chapters from a single input dataset. Use the project overview to move from extraction to writing tasks and return to the same project under **My projects** after a break.

Choose the book logo at the top left to return to the illustrated home page. Select any workflow step to jump to its guide. The button at the lower right of the illustration pauses or resumes it. The browser remembers your choice and honors your system’s reduced motion setting.

Once you have projects, opening the workbench takes you to the projects that need attention first. Choose **Show excerpt** to check the source, then **Read chapter** to see the full text.

| Project stage | Your action | When to continue |
|---|---|---|
| Prepare the source | Choose or drop chapter files. Check their order, author and text, then choose **Save and set up project**. Choose the author and genre and create the project. | After local E5 prepares the first candidates, the project is ready for review. |
| Review the materials | Choose **Review materials** in the project overview. Academic projects review passages, paragraphs and sentences in order. New fiction projects draw paragraphs automatically between the passage and sentence reviews. You can decide by hand, run the current group with a model or submit a response prepared elsewhere. | Processing continues after each submission. When all three stages finish, the overview shows the selected counts. |
| Create writing tasks | Choose **Create tasks for all passages**. [Academic tasks](tools/argument_aware/README.en.md) start with an argument map. [Fiction scene prompts](fiction_method.en.md#scene-writing) start with a scene map. Complete construction, review and any revisions through a connected model or external responses. | When all inputs have been processed, approved tasks enter the package. Passages that yield no approved task remain in the passage file. Projects with zero accepted passages skip this stage. |
| Check and download | Check the counts for passages, paragraphs, sentences, tasks and training chapters in the project overview. Choose **Download project ZIP**. | After unzipping, read `manifest.json` for totals and `task_index.jsonl` to match tasks to passages. |

When a group contains several candidates, choose one under **Jump to item** and click **Locate** to go to its heading. Each passage opens in full. Choose **Read surrounding context** to check its boundaries or **Locate in full chapter** to see it in the source. Choose **Back to this item** to finish recording your decision and reason. When the group is complete, choose **Submit this group**.

Use **Go to decision** and **Back to reading** to move between the text and the form. The counter shows completed entries. **Go to submission** takes you to the submit button. Drafts stay in this tab only. The workbench requests a browser warning if you leave with unsent responses or unsaved notes. Some browsers suppress warnings, so look for the submission receipt. **Large text** enlarges the prose. Your browser remembers this preference.

Choose **Candidate preview** to explore the material. You can start a reviewed project from the same source later. In the reader, choose **Locate in full chapter** to check the source. On narrow screens, open **Contents** to search and filter. Reading marks and notes are for your own reference.

For [fiction continuation](fiction_method.en.md#fiction-continuation), choose a cutoff in a complete story or chapter from `passages.jsonl`. Send only the instruction and the opening. The fiction scene prompts from **Create tasks for all passages** can reveal later events.

New fiction previews and reviewed projects with sampled paragraphs offer **Prompt only**. Choose **Copy prompt** to copy the passage with `[MASK]`. **Share the copied text with the writer.** The local page can reveal the answer, and the full ZIP includes source chapters. [Project ZIP contents](README.en.md#inside-the-project-zip)

Without a model connection, writing tasks open on **Copy packet and import response**. Choose **Copy instructions and materials**, then ask an independent reviewer to return JSON for this step. The example shows only the first entry. Include every ID in the actual response. An error at `results[0].id` refers to the first entry’s ID. Academic tasks also require an independent reviewer identity and the model name.

## Author quotas and the training reserve

In fiction mode, an author's stories and nonfiction prose can share a JSONL input. Optionally add `"literary_form": "fiction"` to a story record and `"literary_form": "prose"` to an essay. Both count toward the same author quotas. Among windows with comparable capacity, the sampler favors fiction. Eligible fiction passages take priority, followed by prose. Paragraphs, sentences and training chapters use the same criteria for both forms. Unmarked records remain eligible, and the tool does not infer the form from the title. Prose-only inputs work too.

Count the E5 body-text tokens of the selected author in this input. Each 500,000 tokens targets 40 passages, 60 paragraphs and 80 sentences. Round each proportional target to the nearest integer (ties up), attempting at least one of each for a nonempty short input. Extraction favors consecutive whole chapters of one work. For multi-chapter inputs, the extraction budget is half the tokens. A single input chapter can be used in full. Eligibility and overlap rules still apply; the report lists any shortfall. Quick extraction returns three independent pools. Reviewed extraction allocates passages first, then paragraphs and sentences.

**For new fiction projects, supply one story or chapter per record.** Each passage uses the full body of a record. The sampler excludes the training reserve and selected passages, then hides at most one whole paragraph in each window of about 800 E5 tokens. Sentence questions avoid these windows. If you import one story and accept it as a passage, no text remains for paragraph or sentence questions in a reviewed project. Use the preview to inspect all three candidate types independently in the same work. [Fiction sampling rules](METHODS.en.md#fiction-and-narrative)

The final ZIP includes two views of the remaining material. They can contain the same text, so keep their units separate when reporting totals.

- **Remaining stretches of text** are stored in `remaining_text.jsonl`. For each chapter the workbench subtracts the source spans of accepted passages, paragraphs and sentences, and retains the remaining continuous stretches that contain non-whitespace text. Some of this text may have appeared as background during review.
- **Whole chapters reserved for training** are stored in `training_reserve.jsonl`. Only chapters outside the window qualify. A chapter containing an exported target or its full context is excluded at any length. The workbench also excludes outside chapters copied in full inside a sampled chapter and keeps one copy of identical reserve chapters.

Other paragraphs in the window and incidental review excerpts need at least 15 letters or numbers, including Chinese characters, to count as evidence. A lone quotation mark, an ellipsis or a short reply cannot disqualify an entire chapter on its own. Matching is exact after Unicode NFKC normalization, case folding and whitespace removal. Punctuation counts toward the match but not the length threshold. These rules affect only the reserve. Source files and selected samples stay intact. A single-chapter project can have zero reserved chapters. Check for cross-author or cross-edition duplication separately when combining datasets.

## API

Open **API explorer** in the workbench footer to send a request and inspect the response. For the request parameters and response formats, select **OpenAPI 3.1 JSON** at the top of the explorer.

The prefix is `/api/v1`. Upload raw UTF-8 JSONL bytes using `POST /datasets?name=chapters.jsonl` with `application/x-ndjson`. The maximum upload size is published at `GET /health`. Other writes expect JSON. For example:

```json
{"kind":"corpus","dataset_id":"<dataset_id>","author":"<scholar_id>","genre":"academic","mode":"reviewed","prompt_language":"en"}
```

Send this to `POST /runs` with the dataset ID and author from the upload. An accepted creation request returns HTTP 202. Use the corpus run ID as the project ID. You can reuse an `Idempotency-Key` when retrying an identical creation request.

Read `stage` from `GET /runs/{id}/delivery` to decide what to do next.

| `stage` | Next API call |
|---|---|
| `corpus` | Check the corpus run status. Fetch and process its jobs when it is `waiting_review`. |
| `tasks_needed` | Send `{}` to `POST /runs/{id}/delivery/tasks`. This starts or reuses a writing-task run covering all accepted passages in this project. |
| `tasks` | Use `task_run_id` to fetch and process its jobs or resume an interrupted run. Return to the project status endpoint. |
| `ready` | Download `GET /runs/{id}/delivery/download` and save the response body as a ZIP. |
| `preview` | This run contains candidate pools. Start a reviewed project from the same dataset for final delivery. |

| Resource | Operations |
|---|---|
| Service and datasets | GET health, GET/POST datasets, GET datasets/{id} |
| Source chapters | GET datasets/{id}/units, GET datasets/{id}/units/{unit_id} |
| Runs | GET/POST runs, GET runs/{id}, POST runs/{id}/resume |
| Reviews | GET runs/{id}/jobs, GET …/jobs/{job}, POST …/jobs/{job}/claim, PUT …/jobs/{job}, POST …/jobs/{job}/execute |
| Results | GET runs/{id}/results/{kind} or …/{kind}/{item_id} |
| One masked fiction paragraph | `GET /runs/{id}/paragraph-questions?offset=0` or use `?sample_id=…`. Returns `offset`, `total` and an `items` array containing only `masked_context` per entry |
| Human annotations | GET runs/{id}/annotations, PUT …/annotations/{kind}/{item_id} |
| Sampling budget and reserve statistics | GET runs/{id}/sampling |
| Session model | GET, PUT, DELETE model-connection |
| Project status | GET runs/{id}/delivery |
| Start or reuse the writing-task run for the project | POST runs/{id}/delivery/tasks |
| Verify the package before a browser download and get error details | POST runs/{id}/delivery/prepare |
| Final project ZIP | GET runs/{id}/delivery/download |
| Source of a candidate in the current corpus review | `GET /runs/{id}/jobs/{job}/source?candidate_id=…` |
| Full text of each candidate in a pending passage review batch | `GET /runs/{id}/jobs/{job}/passages` |
| Opening excerpt for the selected author | `GET /datasets/{id}/excerpt?author=…` |

Scripts that consume individual engine runs can still fetch `GET /runs/{id}/download` or request `selection=accepted` or `selection=training` for a subset. Use `/delivery/download` for the complete project package.

Run states are queued, running, waiting_review, completed, failed and interrupted. Optional time-limited leases protect a job while a reviewer works; submit the lease token in `X-Review-Token`. Replaying an identical accepted submission is safe. Conflicting submissions get HTTP 409. Results support `q`, `offset` and `limit` (1–100). Encode sample IDs as one URL path component. For project results, use `passages`, `paragraphs` or `sentences` for a corpus run and `tasks` for a task run. Annotation decisions are accept, reject and flag with an optional note. The final project ZIP carries a manifest and an index linking approved tasks to corpus passages.

## Optional model service

Tabs share the service connection. The browser checks the connection version on every execution, including each step in a sequence. A change pauses sending. Confirm the new connection, then run the step again. Scripts can read `destination`, `model` and `version` from `GET /model-connection` and pass that version as `connection_version` in the execute request body. On `409 model_connection_changed`, check the recipient again. Legacy clients that omit the field use the current connection.

On the review page, select **Connect model** (or **Use model** once connected), open the model settings and enter your provider’s address. You can also pass `--endpoint URL --model MODEL_NAME` at startup with an optional `--key-env YOUR_KEY_VARIABLE`. For example, the base URL `https://provider.example/models/v1` expands to `https://provider.example/models/v1/chat/completions`. A full Chat Completions URL can be entered directly.

To save a remote HTTP address in the browser, confirm that the access key and job contents may travel without encryption. REST clients do this by including the JSON boolean `"allow_remote_http": true` in that `PUT /api/v1/model-connection` request. HTTPS and loopback addresses can omit the field. Saving the settings keeps them in memory.

**Run this step with the model** sends the current job to the provider, with the key if configured. **Run remaining writing steps** sends successive requests, including revisions. Keep the page open and choose **Pause after this step** to stop. Manual review and external responses work without a model connection.

This workbench targets a single local operator. Generation runs are queued and executed serially. Deploying a shared Internet-facing service would also require authentication, authorization and tenant isolation.

### Troubleshoot a model connection

| What you see | What to check |
|---|---|
| You cannot save a remote HTTP address | Check the scheme, host and port against the provider’s address. Enter the key in the separate key field. Confirm plain-text transmission again after changing the address. |
| The heading says **(saved)**, but the provider has received no request | Saving stores settings for this session. Open a pending batch and choose **Run this step with the model**. |
| Execution reports a failed model request or an invalid response | Compare the previewed URL and model name with the provider’s settings. Check the provider logs for the request, then inspect authentication and the response body. The workbench reads the job-specific JSON from `choices[0].message.content`. Both a connection failure and an invalid response can produce this message. |
