# Local workbench and REST API

[中文](WORKBENCH.md) · [Project guide](README.en.md)

## Files to prepare

**For most projects, supply the original text as one UTF-8 `.txt` file per chapter. A standalone article can be a single file.** For example, a work called *Reading Room Notes* could have files named `01 The Sunday register.txt` and `02 The missing returns.txt`. Under **Import texts → Choose files**, select both files together, enter *Reading Room Notes* as the work title and enter the author’s name. The filename without its extension becomes the chapter title. Start each file with the first paragraph of prose. A new line starts a new paragraph, and blank lines also work. [Download an English TXT sample to import](examples/upload/chapter-01.en.txt)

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

## Start the workbench

The workbench runs on your own computer. On the GitHub repository home page, choose **Code → Download ZIP** and extract the project. On your first run, follow the [setup instructions](#first-time-setup).

On Windows, double-click **Start-Workbench.cmd** in the extracted folder and select your Python environment and local E5 model when prompted. The launcher selects an available port and opens the workbench in your browser. **Use that page to upload texts, run extractions, review results and export them.** If the browser does not open automatically, copy the full address from the launcher window into your browser. Keep the launcher window open while working.

Use Python 3.10+ with the [project dependencies](requirements.txt). On other platforms, or to choose your own workspace and port, run the following command.

```sh
python -B workbench.py --model-path "/path/to/multilingual-e5-small" --data-dir "./data/workbench" --port 8000
```

When you run the command, open the address printed in the terminal. The example above requests port `8000`. You can also omit the model when launching from the command line to try uploading, previewing inputs or browsing existing results. Press Ctrl+C in the launcher or terminal window when you finish. Uploaded texts, run progress and annotations are saved in your local data directory. Each directory serves one running workbench at a time.

## Using the workspace

Choose chapter files or drop them onto the import form. Add files in batches, move chapters up or down, or remove a file before saving. During review, you can switch items and return to a note you were editing in the same tab. Click **Save note** before refreshing or closing the page.

1. Open **Import texts** and load your source. Check the chapter titles, chapter count and text in the preview, then choose **Save and choose extraction method**. You can also start with **Try a sample** from the workspace.
2. Choose an author and genre. **Quick extraction** produces passages, paragraphs and sentences for you to review. **Reviewed extraction** reviews passages first and then selects paragraphs and sentences from the remaining material.
3. Start the extraction and follow it in the activity history. You can visit other works while processing continues and resume an interrupted extraction from its progress page.
4. Open the results, switch material types, inspect the highlighted location in the chapter and mark each item to keep, exclude or revisit. Export your kept materials for a reading copy, structured records and linked source text. The complete ZIP includes all outputs and annotations.
5. For reviewed extraction, the workbench presents a decision form when a judgment is needed. Once passages are selected, you can create writing tasks. Fiction also supports blind drafting. Both genres use a fresh context per stage. Use the model settings on the task page or import independently completed responses. Credentials are kept in memory for the local session. Run one step or keep the page open to run successive steps.

## Author quotas and the training reserve

Count the E5 body-text tokens of the selected author in this input. Each 500,000 tokens targets 40 passages, 60 paragraphs and 80 sentences. Round each proportional target to the nearest integer (ties up), attempting at least one of each for a nonempty short input. Extraction favors consecutive whole chapters of one work. For multi-chapter inputs, the extraction budget is half the tokens. A single input chapter can be used in full. Eligibility and overlap rules still apply; the report lists any shortfall. Quick extraction returns three independent pools. Reviewed extraction allocates passages first, then paragraphs and sentences.

Open progress for actual counts and the separate download of training chapters. The ZIP contains the reserve JSONL and a sampling report. Chapters outside the extraction window are checked against exposed targets, contexts and paragraphs for normalized exact matches within this author's input. Exclusions can reduce the usable reserve below half. Check for cross-author copies, near duplicates or overlapping versions when combining different inputs. The reserve is source text for RAG or LoRA; a further split between these uses is up to the researcher. Earlier runs retain their frozen rules.

## API

To try an API call, open **Advanced tools → API explorer** in the sidebar of the running workbench. You can send a request and inspect the response there. To use the API from your own program, select **OpenAPI 3.1 JSON** at the top of the explorer for the request parameters and response formats.

The prefix is `/api/v1`. Upload raw UTF-8 JSONL bytes using `POST /datasets?name=chapters.jsonl` with `application/x-ndjson`. The maximum upload size is published at `GET /health`. Other writes expect JSON. For example:

```json
{"kind":"corpus","dataset_id":"<uploaded ID>","author":"author_demo","genre":"academic","mode":"pools","prompt_language":"en"}
```

Send this to `POST /runs`. For writing tasks send `{"kind":"tasks","parent_run_id":"<completed reviewed run>","limit":5,"write":false}`. An accepted request returns 202 and a run ID. Reuse an `Idempotency-Key` for safe retries of the same creation request.

| Resource | Operations |
|---|---|
| Service and datasets | GET health, GET/POST datasets, GET datasets/{id} |
| Source chapters | GET datasets/{id}/units, GET datasets/{id}/units/{unit_id} |
| Runs | GET/POST runs, GET runs/{id}, POST runs/{id}/resume |
| Reviews | GET runs/{id}/jobs, GET …/jobs/{job}, POST …/jobs/{job}/claim, PUT …/jobs/{job}, POST …/jobs/{job}/execute |
| Results | GET runs/{id}/results/{kind} or …/{kind}/{item_id} |
| Human annotations | GET runs/{id}/annotations, PUT …/annotations/{kind}/{item_id} |
| Sampling budget and training reserve | GET runs/{id}/sampling, GET runs/{id}/download?selection=training |
| Session model | GET, PUT, DELETE model-connection |
| Complete or kept-only export | GET runs/{id}/download, GET runs/{id}/download?selection=accepted |

Run states are queued, running, waiting_review, completed, failed and interrupted. Optional time-limited leases protect a job while a reviewer works; submit the lease token in `X-Review-Token`. Replaying an identical accepted submission is safe. Conflicting submissions get HTTP 409. Results support `q`, `offset` and `limit` (1–100). Encode sample IDs as one URL path component. Output kinds are passages, paragraphs, sentences, tasks and fiction drafts. Annotation decisions are accept, reject and flag with an optional note. ZIP layout follows the native engine and adds annotations.json.

## Optional model service

Enter the provider’s address on the review page, or pass `--endpoint URL --model MODEL_NAME` at startup with an optional `--key-env YOUR_KEY_VARIABLE`. For example, the base URL `https://provider.example/models/v1` expands to `https://provider.example/models/v1/chat/completions`. A full Chat Completions URL can be entered directly.

To save a remote HTTP address in the browser, confirm that the access key and job contents may travel without encryption. REST clients do this by including the JSON boolean `"allow_remote_http": true` in that `PUT /api/v1/model-connection` request. HTTPS and loopback addresses can omit the field. Saving the settings keeps them in memory. **Run this step with the model** sends the current batch to the provider, with the key if configured. Human reviewers and external tools can also submit a response directly.

This workbench targets a single local operator. Generation runs are queued and executed serially. Deploying a shared Internet-facing service would also require authentication, authorization and tenant isolation.

### Troubleshoot a model connection

| What you see | What to check |
|---|---|
| You cannot save a remote HTTP address | Check the scheme, host and port against the provider’s address. Enter the key in the separate key field. Confirm plain-text transmission again after changing the address. |
| The heading says **(saved)**, but the provider has received no request | Saving stores settings for this session. Open a pending batch and choose **Run this step with the model**. |
| Execution reports a failed model request or an invalid response | Compare the previewed URL and model name with the provider’s settings. Check the provider logs for the request, then inspect authentication and the response body. The workbench reads the job-specific JSON from `choices[0].message.content`. Both a connection failure and an invalid response can produce this message. |
