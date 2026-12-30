# Personal Turing Test Corpus Workbench

How would a model fill in a sentence missing from a paragraph? Given only a writing brief, how would it reconstruct an entire passage?

Personal Turing Test turns scholarly writing, fiction and essays into **datasets for completion and writing experiments**. Import one author’s chapters, select passages, paragraphs and sentences, then create writing tasks for accepted passages. The workbench runs locally in your browser and delivers one ZIP with links back to the source chapters.

**[Download source](https://github.com/SPZ2025/Personal-Turing-Test-Tool/archive/refs/heads/main.zip)** · [Quick start](#quick-start) · [Try the sample](#try-the-sample) · [Bring your own book](#bring-your-own-book) · [Inside the ZIP](#inside-the-project-zip) · [Documentation](#documentation) · [中文](README.md)

![The first visit offers a text import, a three-chapter sample and four illustrated links to the guide.](docs/images/library-en.png)

> **First visit?** The images on GitHub are screenshots. Download and extract the project, start the local server using the instructions below, then choose **Try a sample** in your browser. You can review the bundled chapters by hand without an API key.

## Quick start

### First-time setup

Choose **Code → Download ZIP** on GitHub, extract the archive and open the folder containing `requirements.txt` and `Start-Workbench.cmd`. You need Python 3.10 or later. Open the instructions for your operating system below. Both install the project dependencies and download the E5 model used to count tokens and compare nearby paragraphs. [Get Python](https://www.python.org/downloads/)

<details>
<summary><strong>Windows</strong> · Install with PowerShell and open the workbench</summary>

In File Explorer, type `powershell` in the extracted folder’s address bar and press Enter. Run these three commands one at a time.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
```

Double-click **Start-Workbench.cmd**. With the setup above, it finds Python and E5 and opens the workbench. If you keep either one elsewhere, the launcher may ask you to locate it.

1. **Python environment** — Select the file `.venv\Scripts\python.exe` inside the extracted project.
2. **Local model folder** — Select the folder `models\multilingual-e5-small` created by the third command. Inside it you should see `config.json`, `tokenizer.json` and `model.safetensors` among the downloaded files.

The launcher chooses an available local port and opens the workbench in your browser. If the browser does not open, copy the full address printed in the launcher window. Keep the window open while you work. On your next visit, double-click the launcher again. It remembers the Python environment and model folder.

</details>

<details>
<summary><strong>macOS or Linux</strong> · Install and start from a terminal</summary>

Open a terminal in the extracted folder and run the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
.venv/bin/python -B workbench.py --model-path models/multilingual-e5-small
```

Open the address printed in the terminal and keep the terminal open while you work. The final command tells the workbench where to find E5. On later visits, run just that last command from the same folder.

</details>

### Try the sample

Choose **English** or **中文** in the top right, then **Try a sample**. The workbench loads three chapters in the selected language. If you already have projects, choose **Import text → Use a sample text**. On the welcome page, each illustrated step opens the corresponding section of the guide.

| Your goal | What to choose on **Set up project** | What you get |
|---|---|---|
| Inspect the splits | Open **Advanced options**, check **Preview candidates only**, then choose **Generate preview**. | Three independent candidate lists to browse alongside the source. You can reuse the same text for a reviewed project later. |
| Build a complete dataset | Keep the defaults and check **Author** and **Text type**. Open **Selection options** to change **Review language** if needed. Choose **Create project**. | Review each group, create writing tasks and download one project ZIP. |

**For a reviewed project, the main button on the overview shows what to do next.**

1. **Review materials.** Read the candidates in context. [Review by hand](#reviewed-extraction), [connect a model](#connect-a-model) or import an independent reviewer’s response.
2. **Create tasks.** If any passages qualify, choose **Create tasks for all passages**. Use a model or independent responses to complete analysis, task construction and review. [See examples for both text types](#writing-tasks)
3. **Download ZIP.** Check the actual counts, then choose **Download project ZIP**. If no passages qualify, the workbench skips task creation and includes empty passage and task files alongside the other results.

Return to **My projects** to resume. To check which work you’re looking at, choose **Show excerpt → Read chapter**. To reuse an imported work, select it in **Source library** and choose **Create project from this source**.

### Inside the project ZIP

![A completed fiction project with counts for all five categories and a single download button.](docs/images/project-en.png)

Start with `manifest.json` to check the counts. To find the original passage for a writing task, look up its `passage_id` in `task_index.jsonl` and match it to `sample_id` in `passages.jsonl`.

| What you want | Files | How they relate |
|---|---|---|
| Passages, paragraphs and sentences | `passages.jsonl`, `paragraphs.jsonl`, `sentences.jsonl` | Each record is an accepted target. Use `unit_id` to find the source chapter and `source_spans` to reconstruct the target. Paragraphs include their parent context and sentences include their original paragraph. |
| Blind paragraph completion (new fiction projects) | `paragraph_questions.jsonl` (under `pools/` in a quick preview) | Each record has only `sample_id` and `masked_context`. Give the model only `masked_context`, where `[MASK]` marks the missing paragraph. Afterwards, use `sample_id` to find the answer and full context in `paragraphs.jsonl`. |
| Writing tasks | `tasks.jsonl`, `task_index.jsonl` | The first holds approved tasks. In the index, `task_line` is the one-based line number in `tasks.jsonl`, and `passage_id` matches the `sample_id` in `passages.jsonl`. |
| Remaining text | `remaining_text.jsonl` | Nonblank stretches and their source positions after subtracting the three types of targets. These can include context shown during review and whole chapters held back for training. |
| Whole chapters held back for training | `training_reserve.jsonl` | Contains chapters outside the extraction window that passed the duplicate checks. Use this file when you need material held back for RAG or LoRA. |
| Original chapters and inventory | `source_units.jsonl`, `manifest.json` | The chapter file contains the selected author’s full chapters from this input. The manifest lists actual counts and the IDs of passages without an approved task. |

> **For an independent RAG or LoRA corpus, use `training_reserve.jsonl` on its own.** Concatenating it with `remaining_text.jsonl` would duplicate the reserved chapters.

## Bring your own book

Save **one chapter per UTF-8 text file**, or use a standalone article as a single file. Name the file after the chapter, for example `01 The Sunday register.txt`. Start with the first paragraph of prose. Put each paragraph on its own line. Blank lines are optional. For Word or PDF, extract the text first. Markdown headings keep academic passages within a section. A fiction passage omits those headings and keeps all the prose in the story or chapter. [Sample chapter](examples/upload/chapter-01.en.txt) · [Supported formats](WORKBENCH.en.md#files-to-prepare)

Under **Import text → Choose files**, choose or drop chapters from one work by one author. You can add files in batches, reorder chapters and remove individual files. Enter the title and author, check the chapter count and text in the preview, then click **Save and set up project**.

![The second chapter, The missing returns, is selected for a preview alongside the work title and author.](docs/images/import-en.png)

Check the author. Choose **Academic and argumentative** to preserve a line of reasoning. Choose **Fiction and narrative** for scenes, character actions or an observer’s experiences in a personal essay. Select **Create project** to begin extraction.

For every 500,000 source tokens by an author, the workbench targets 40 passages, 60 paragraphs and 80 sentences. It samples consecutive chapters where possible. The workbench reports any shortfall and leaves the training reserve intact. [Sampling and training reserve](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

## Reviewed extraction

A project first uses local E5 to prepare passage candidates. When the overview shows **Materials are ready for review**, choose **Review materials** to open the first group.

**New fiction projects review passages and sentences and select paragraphs automatically.** First select whole stories or chapters. The sampler sets aside those selections and the training reserve, then draws a complete paragraph at random from each eligible stretch of about 800 E5 tokens in the remaining prose. Writing tasks still require independent review. Previews use the same paragraph method with three independent candidate pools. [Fiction sampling rules](METHODS.en.md#fiction-and-narrative)

| Stage | What you see and decide |
|---|---|
| Passage | Check both edges for truncation and locate the passage in its chapter if needed. Fiction may continue a previous chapter or end on a cliffhanger. For academic prose, also check for unresolved opening references or a missing condition at the end. |
| Paragraph | Fiction skips this review. In an academic project, read the candidate and its neighbors in the remaining material. Can you understand its subject and main point? Each unused parent passage can contribute at most one paragraph. |
| Sentence | Read the full source paragraph and the marked candidates from its interior. Keep a sentence that adds a specific claim, explanation, example or action, or choose **None of these candidates qualifies**. Each source paragraph contributes at most one sentence. |

**Review a group by hand**

1. **Find the candidate.** When a group has several items, pick one under **Jump to item** and click **Locate**. The page scrolls to that candidate’s heading. For a single item, scroll straight to the text.
2. **Read in context.** Each passage opens in full. Choose **Large text** to enlarge the prose. Your browser remembers the setting. Expand **Read surrounding context** to check the boundaries or choose **Locate in full chapter** to see the highlighted text. Choose **Back to this item** to return.
3. **Submit the group.** Mark each passage or academic paragraph **Keep** or **Exclude**. For sentences, select the ones that qualify or choose **None of these candidates qualifies**. The progress bar counts an item only when you have entered **both a decision and a reason**. When the group is complete, choose **Submit this group**.

![Manual passage review. The item selector and Locate button sit above the candidate text and the form for recording a decision and its reason.](docs/images/boundary-en.png)

On the same page, choose **Use model** and run the current step to send the group to your model, or choose **External response** to import an independent reviewer’s answer. Switching methods keeps the decisions and reasons you have typed on the page. [Connect a model](#connect-a-model)

Return to **My projects** to continue after a break. **Submit a completed group before refreshing or closing the page** to avoid losing draft decisions. You can later add personal flags and reading notes without changing the project’s output.

![The selected sentence is highlighted in its original paragraph in the reading view.](docs/images/review-en.png)

*In the bundled example, a librarian tests whether wooden rests protect old newspapers. Cover the selected sentence and read the lines on either side. What do they tell you about how the comparison was set up?* [Read the original chapter](examples/upload/The%20newspaper%20rests.txt)

## Writing tasks

If any passages were accepted, select **Create tasks for all passages** on the project overview. Each passage enters task generation. Only approved tasks go into the ZIP. The examples show every field the writer receives.

| Project genre | What the task preserves | Complete example |
| --- | --- | --- |
| Academic and argumentative | The central question and the relationships behind it. The writer chooses the evidence and conclusion. | [Measuring the impact of Sunday opening hours](tools/argument_aware/README.en.md) |
| Fiction and narrative | Characters, actions and who knows what. The writer supplies the dialogue and description. | [A letter at the landing](fiction_method.en.md) |

## Connect a model

To have a model review candidates or create writing tasks, choose **Use model** on the review or writing-task page, then open **Review and writing model settings**. The local E5 model handles segmentation and token counts. Manual reviews and external responses can proceed without a model connection.

1. **Enter the service address.** Paste your provider’s `/v1` base URL or its full Chat Completions endpoint. For example, entering `http://gateway.example:8123/team/v1` shows `http://gateway.example:8123/team/v1/chat/completions` under **Endpoint used for execution**. Your port and path prefix are preserved.
2. **Enter the model name and save.** Use the model name served by the provider and supply an access key if required. For remote HTTP, select the confirmation box if you accept sending the key and batch contents in plain text. Choose **Save connection**. The settings heading now shows **(saved)**. Enter the settings again after restarting the local service.
3. **Choose how much to run.** **Run this step with the model** sends the current job. During task generation, **Run remaining writing steps** sends successive jobs, including revisions, while the page stays open. Select **Pause after this step** to stop. [Troubleshoot a model connection](WORKBENCH.en.md#troubleshoot-a-model-connection)

![Entering a remote HTTP base URL reveals the full request path and an explicit plain-text transmission checkbox.](docs/images/model-en.png)

## How we select examples from a book

The academic workflow illustrates how we developed segmentation and review. New fiction projects check for answers in other paragraph questions’ contexts during automatic selection.

### Where does the author change the subject?

When a chapter is too long to use as one passage, where should a reader stop? Our first attempt used multilingual E5 to represent each paragraph as a vector and compare it with the next. An author moving from a claim to a concrete example can change both the vocabulary and the subject matter. Cutting there would separate the claim from its illustration. We widened the view, sliding a window along the chapter and comparing groups of paragraphs on either side to see whether the shift lasted. [Wang et al., Multilingual E5](https://arxiv.org/abs/2402.05672)

Hearst’s TextTiling suggested what to look for in those comparisons. Plot the similarity between the two sides as you move through the text. A dip stands out when the two sides are much less alike there than at nearby positions. We smoothed that curve and used the depth of each dip as evidence for a cut. Work on vector-based segmentation and the change-point methods in `ruptures` also led us to compare whole partitions. Would the paragraphs grouped together by these cuts still develop a common subject? We tested the idea by hiding the chapter headings in Russell’s *The Problems of Philosophy*. At the same parameter settings, the smoothed dips recovered more of the author’s chapter breaks than the raw distances between windows did. [Hearst, TextTiling](https://aclanthology.org/J97-1003/) · [Alemi and Ginsparg, vector-based text segmentation](https://arxiv.org/abs/1503.05543) · [Truong et al., offline change-point detection](https://arxiv.org/abs/1801.00718)

### What can a reader infer when the original is hidden?

Reading the extracted passages revealed another problem. A passage can open with a complete sentence such as “This point is especially important” while leaving the point itself on the previous page. We found the same difficulty in paragraphs and sentences. We introduced a model review in which the reviewer reads the candidate alongside the surrounding text. For a passage, it asks whether the opening reference can be resolved inside the passage and whether the ending cuts off a necessary condition. For a paragraph, it asks whether the paragraph makes clear what it is about. A sentence can refer to something earlier in its own paragraph, provided the reader can tell what the sentence contributes.

A reader trying to fill a gap needs context of their own. If the preceding sentence asks a question and the following one discusses an exception, the missing sentence may well need to explain the general case. We therefore select paragraphs with prose on both sides in the parent passage and sentences from the interior of a paragraph. When we hide the original, those two sides can still tell a reader what belongs in the gap while leaving room to express it in different words.

### Could one question give away the answer to another?

Some problems only became visible when we read the questions together. The easiest to spot was a paragraph selected twice, or a short selection contained within a longer one. A subtler case involved two distinct targets. Reading the background supplied with the first question gave the reader the very paragraph they were supposed to write for the second.

Reviewed extraction checks both source positions and wording to exclude targets that overlap, match or contain one another. Each unused parent passage can contribute one paragraph at most, and each source paragraph can contribute at most one sentence. Before selecting paragraphs, we also check in both directions whether one paragraph question’s full answer appears in the background supplied with another. This lets us keep the context a reader needs to attempt each question on its own terms.

Quick previews allow the same source positions across pools. Each pool still checks for duplicates, and the paragraph pool checks for answers in other questions’ contexts in both directions.

## Documentation

| If you want to… | Read |
|---|---|
| Import a collection, review results or identify chapters held back for training | [Workbench user guide](WORKBENCH.en.md) |
| See how passages are split and targets are checked for overlap | [Selection methods and flowchart](METHODS.en.md) · [How we designed the method](#how-we-select-examples-from-a-book) |
| Create tasks and inspect review and writing prompts | [Writing tasks](#writing-tasks) · [Tools guide](tools/README.en.md) |
| Reproduce an extraction or call the workbench from another program | [Command-line examples](METHODS.en.md#command-line-reproduction) · [REST API](WORKBENCH.en.md#api) |
