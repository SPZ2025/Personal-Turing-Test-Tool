# Personal Turing Test

**Turn a book into writing prompts you can check against the original.** Leave out a sentence, hide a whole paragraph, or give a writer just the events of a scene. Then read the two versions side by side.

[Download source](https://github.com/SPZ2025/Personal-Turing-Test-Tool/archive/refs/heads/main.zip) · [Quick start](#quick-start) · [Bring your own book](#bring-your-own-book) · [Inside the ZIP](#inside-the-project-zip) · [How we select examples](#how-we-select-examples-from-a-book) · [Methods](METHODS.en.md) · [中文](README.md)

## Try one here

A library starts opening on Sundays. The trustees want to know whether new readers are coming in or the regulars have simply changed days. Here’s a paragraph from *The Sunday register*, one of the included samples. We’ve hidden the sentence the workbench picked. What would you put in the gap?

> The comparison had a limit. School holidays fell in the middle of the trial and altered the number of children in the room.
>
> **[Add one sentence here.]**
>
> Neither adjustment could establish what each reader would have done under another schedule. Together they explained why a single crowded afternoon offered weak evidence for a permanent change.

<details>
<summary><strong>Read the missing sentence</strong></summary>

> The librarian therefore kept a separate series for adults and compared children of school age with their own visits over the same weeks of the previous year.

Did you catch the clue in “Neither adjustment”? It tells you to look for two changes. You still have to decide which two the librarian would make.

</details>

That little clue gets at a question we keep coming back to. When a model sounds uncannily like a particular author, how much did the surrounding text do for it? What would it write if all it knew was who was in the room and what happened?

The workbench prepares material for these comparisons and keeps a link back to each source. You decide how to judge the writing. A close match alone can’t tell you whether a model used context, recalled the passage or picked up the author’s style.

![The local workbench opens with a choice between your own files and three sample chapters.](docs/images/library-en.png)

## Quick start

The workbench runs on your computer and opens in a browser. **You can preview candidates and review texts by hand without an API key.** The first setup requires internet access to download Python packages and a local E5 model (about 490 MB) for counting tokens and helping split academic texts.

Install [Python 3.10 or later](https://www.python.org/downloads/) (we test with 3.11). [Download and extract the project](https://github.com/SPZ2025/Personal-Turing-Test-Tool/archive/refs/heads/main.zip). Find the folder containing both `requirements.txt` and `Start-Workbench.cmd`, then open the instructions for your system.

<details>
<summary><strong>Windows · Install and start</strong></summary>

In File Explorer, type `powershell` in the folder’s address bar and press Enter. Run these lines one at a time.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
```

Double-click **`Start-Workbench.cmd`**. If the launcher asks for Python, choose the file `.venv\Scripts\python.exe`. If it asks for the model, choose the folder `models\multilingual-e5-small`.

If no browser opens, paste the full address from the launcher window into your browser. Next time, just double-click the launcher.

</details>

<details>
<summary><strong>macOS or Linux · Install and start</strong></summary>

Open a terminal in the project folder and run these commands in order.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
.venv/bin/python -B workbench.py --model-path models/multilingual-e5-small
```

Open the address printed in the terminal. On later visits, run just the last line from the project folder. If the port is busy, append ` --port 0` to that line and open the new address.

</details>

Leave the window open while you work. Press **Ctrl+C** there when you’re done. By default, the workbench keeps source texts, progress and reading notes in `.apt-bench/workbench` under your home directory. Return to **My projects** to pick up where you left off.

### Try the sample

To find the librarian’s sentence from the example above, follow these steps.

1. Choose **English** in the top right, then **Try a sample**. If you already have a project, click the book logo at the top left to return to the illustrated home page. You can pause the illustration at its lower right.
2. Change **Text type** from **Academic and argumentative** to **Fiction and narrative**. For this exercise, we’re reading the library notes as a narrative.
3. The sample opens in **Candidate preview**. Choose **Generate preview**. You can skip API keys and reviews.
4. Open **Browse candidates → Sentences**. You’ll see the original sentence in context. This is a reading view with the answer visible.

Want to try writing a paragraph yourself? Choose **Prompt only** on the project overview. What would you put at `[MASK]`? Once you’ve written it, choose **Exit and reveal answer** to compare it with the original.

<details>
<summary>Try the paragraph here</summary>

![A paragraph prompt from the reading room sample. The green MASK shows where your paragraph goes.](docs/images/prompt-en.png)

Finished writing? [Compare your version with the second paragraph of The Sunday register](examples/upload/chapter-01.en.txt).

</details>

This preview yields one passage, one paragraph and one sentence. All three can come from the same chapter. For a dataset with writing tasks, go back to the overview and choose **Create reviewed project**.

> **Why might the reviewed project have fewer items?** The sample has three chapters. Two are held back for training. If you keep the remaining chapter as a whole passage, there’s no text left to draw paragraphs or sentences from. Both counts will be zero. Try a larger collection if you need all three kinds of material. [How the workbench sets text aside](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

## Bring your own book

Save one story or chapter per UTF-8 `.txt` or `.md` file. Its filename becomes the chapter title. Start each paragraph on a new line. If you copied text from a PDF, join lines that wrap in the middle of a paragraph. You can also paste a single text. [Sample TXT](examples/upload/chapter-01.en.txt) · [Multiple works and JSONL](WORKBENCH.en.md#files-to-prepare)

Under **Import text → Choose files**, add chapters from one work by one author. Enter the title and author, check the order and text, and choose **Save and set up project**. Select **Reviewed project**, check the text type and review language, then choose **Create project**.

| Material | How the workbench selects text | What you can ask a writer to do |
|---|---|---|
| Fiction and narrative essays | A passage is a whole story or chapter. From the other available text, the workbench takes excerpts of 600–1,000 E5 tokens, aiming for about 800 including the missing paragraph. It randomly masks a complete paragraph of 100–200 tokens with at least 100 tokens on each side. Paragraph selection is automatic. | Fill the gap or retell a scene given the people, events and what each person knows. [See the letter at the dock](fiction_method.en.md) |
| Academic and argumentative writing | The workbench looks for passage boundaries within sections, then draws paragraphs and sentences from unused material. | Complete a line of reasoning or write a fresh argument about the same question. [See the Sunday opening example](tools/argument_aware/README.en.md) |

### Reviewed extraction

Choose **Review materials** on the overview. Check whether the passage starts and ends cleanly, how each academic paragraph fits its surroundings, and what each sentence adds. Fiction projects skip paragraph review. Choose **Locate in full chapter** to read further.

Choose **Go to decision** to enter a decision and a reason. When the counter reads “Filled 1/1”, there’s one more step. Choose **Go to submission**, then **Submit this group**. Look for “Group submitted” before leaving. Drafts stay in this tab only. Refreshing or closing it discards them. Reading marks and notes are for your own reference.

<details>
<summary>See the import and review screens</summary>

![Check the order of the chapters, title and source text before import.](docs/images/import-en.png)

![Read the candidate and record a decision and a reason.](docs/images/boundary-en.png)

![Compare the selected sentence with its paragraph in the candidate preview.](docs/images/review-en.png)

</details>

### Writing tasks

If you keep any passages, choose **Create tasks for all passages** on the overview. Connect a model or have independent contributors submit the analysis, task and review separately. Only approved prompts go into the package. If no passages qualify, the workbench skips this stage and you can download the other results.

### Work with an independent reviewer

You can keep going without a model connection. Choose **External response** during review or **Copy packet and import response** during task creation. Use **Copy instructions and materials** to send the packet to the reviewer for that step. Paste their JSON into the response box and check any flagged fields or IDs. **Packets may include source text. Use Copy prompt for a blind paragraph test.**

### Connect a model

On a review or writing page, choose **Connect model**. Enter the provider’s `/v1` base URL or full Chat Completions endpoint, model name and any required key. Check the address and choose **Save connection**. These settings last until the local workbench service stops. **Tabs on the same service share one connection.** Check the destination beside the run button. If another tab changed the connection, the workbench pauses so you can check the new settings. You’ll need to run the step again after confirming.

- **Run this step with the model** sends the current material and instructions to the configured service and submits the returned answer. Check that you’re comfortable sharing these excerpts with that service.
- **Run remaining writing steps** sends each subsequent task, including revisions. Keep the page open. Choose **Pause after this step** when needed.

If you get stuck, try the [startup checks](WORKBENCH.en.md#start-the-workbench) or [troubleshoot a model connection](WORKBENCH.en.md#troubleshoot-a-model-connection).

## Inside the project ZIP

Choose **Download project ZIP** when the reviewed project is complete. Open `manifest.json` first for the counts and the IDs of passages without approved prompts. Each line in a `.jsonl` file is one record.

**Share only the prompt for a blind test. The full ZIP includes the answers and source chapters.**

| Goal | Start with | What to use |
|---|---|---|
| Ask a model to fill in a fiction paragraph | `paragraph_questions.jsonl` | New fiction projects include this file. Send only `masked_context`, with `[MASK]` in place of the paragraph. Use `sample_id` to look up the original in `paragraphs.jsonl`. |
| Ask for a full piece | `tasks.jsonl` | Send the approved prompt. To check the original, look up `task_line` (starting at 1) in `task_index.jsonl` and match `passage_id` to `sample_id` in `passages.jsonl`. |
| Read the originals | `passages.jsonl`, `paragraphs.jsonl`, `sentences.jsonl` | These records contain the answers. Hide the sentence yourself for a sentence test. Use `unit_id` and `source_spans` to locate the text in `source_units.jsonl`. |
| Set aside text for training or retrieval | `training_reserve.jsonl` | Whole chapters held out and screened for duplicates. This file can be empty. Keep it separate from `remaining_text.jsonl`, which can include the same chapters and text used as context. |

The preview page lets you browse candidates. For a fiction preview exported through the CLI or the [run download API](WORKBENCH.en.md#api), find the masked prompts in `pools/paragraph_questions.jsonl`.

## How we select examples from a book

Think back to the opening exercise. School holidays have changed the number of children visiting the library. The next sentence begins “Neither adjustment.” **Which two adjustments could the librarian have made?** The words on either side of the gap tell you what the missing sentence has to accomplish. You still get to decide how to do it.

We look for that balance when we read a candidate in context. Then we read the questions together. A clue in one question can turn out to be the answer to another.

### Where does the author change the subject?

When a chapter is too long to use as one passage, where should a reader stop? We started by using [multilingual E5](https://arxiv.org/abs/2402.05672) to represent each paragraph as a vector and compare it with the next. But an author might make a claim and then tell a story. The vocabulary changes abruptly, and cutting there could separate the claim from its best illustration.

We widened the view. Within an academic section, we usually compare two paragraphs on either side of a possible cut. Plot the similarity between the two sides as you move through the section and you’ll see dips. Following an idea from Hearst’s [TextTiling](https://aclanthology.org/J97-1003/), we smooth the curve and measure how far it falls from the nearby peaks on both sides. A similarity score that stands out in a steady stretch of argument might be quite ordinary amid a series of digressions.

**What would a cut leave for the next passage?** Imagine a section of 1,600 tokens. Cutting at the deepest dip might leave just 450 tokens, below the minimum of 500. Drawing on work on [vector-based segmentation](https://arxiv.org/abs/1503.05543) and [offline change-point detection](https://arxiv.org/abs/1801.00718), we use dynamic programming to compare ways of dividing the whole section. The score accounts for how closely the parts of each passage hang together, how sharply the subject changes at each cut and how close each passage comes to 800 tokens. [See the scoring rule](METHODS.en.md#scoring-academic-passage-boundaries).

In an [early experiment](https://github.com/SPZ2025/Personal-Turing-Test-Tool/blob/f361f846efa8cdde86a1383af71cdcdabf605d41/README.en.md#how-we-select-examples-from-a-book), we hid the chapter headings in Bertrand Russell’s *The Problems of Philosophy*. At the settings used in that comparison, smoothed dip depth recovered more chapter boundaries than raw distances between windows. We treat this as an exploratory observation from one book. The repository lacks the full settings and per-chapter results for that experiment. You can [run the current splitter on the bundled samples](METHODS.en.md#join-three-chapters-and-check-the-cuts) to see which boundaries it finds and which it misses.

### What can a reader infer when the original is hidden?

“This point is especially important” is a complete sentence. If the previous paragraph explained what “this point” meant, a reader starting here would be lost. That’s why reviewed projects have a separate **boundary review**. For an academic passage, the reviewer checks the surrounding prose for unresolved references at the start and missing conditions at the end. For fiction, we keep the whole story or chapter and check for truncation, damaged text and stray editorial material. A story can open mid-conversation or end in suspense. This review covers the two edges. Coherence and self-containment across the entire piece would need separate assessment.

| What the writer receives | What the writer can decide |
|---|---|
| **A writing brief** | [Academic prompts](tools/argument_aware/README.en.md) preserve the question and relationships to examine, leaving the evidence and conclusion open. [Fiction prompts](fiction_method.en.md) preserve the characters, sequence of actions and who knows what, leaving dialogue and description open. Prompt construction and review follow passage selection. |
| **A text with a missing paragraph** | Academic projects favor whole paragraphs with prose on both sides. Reviewers check what the paragraph says and how it connects to its neighbors. Fiction projects draw at most one eligible whole paragraph at random per window of available prose, without semantic review. |
| **A paragraph with a missing sentence** | The researcher masks an interior sentence. Reviewers ask what information it contributes. In the opening exercise, the librarian makes two specific adjustments. A sentence announcing “We will discuss three points” would give only an outline. |

**Try counting the tokens in *The Sunday register*.** In a fiction preview of the [English sample](examples/studio_sample.en.jsonl), the chapter contains 608 E5 tokens. The selected paragraph accounts for 139, with 101 before it and 368 after it. The target window of about 800 includes the missing text. The writer gets the two sides with `[MASK]` in between. [Check the paragraph against the source](METHODS.en.md#trace-a-prompt-back-to-its-source).

### Could one question give away the answer to another?

Yes. In that paragraph exercise, the text **after** the gap contains the exact sentence about the librarian’s adjustments that we hid at the top of this page. The two gaps occupy different positions. A reader who attempts the paragraph first has already seen the answer to the sentence question.

**Reviewed projects select passages first, then paragraphs, then sentences.** We check source positions for overlap and compare the text after normalizing case and whitespace. We exclude targets that match or contain one another. For paragraph questions, we also check each pair in both directions. Neither full answer can appear in the other question’s context. Fiction projects keep sentence selection outside the entire window of each selected paragraph. Previews keep the checks within each pool and allow reuse across pools. Three preview candidates can therefore make poor independent test items.

**Training chapters need a separate check.** Before selecting items, the workbench tries to concentrate extraction in consecutive chapters of one work. With multiple chapters it can use up to half the available prose tokens. Whole chapters outside that range enter `training_reserve.jsonl` only after duplicate checks. We report any shortfalls and leave the reserve alone. [See quotas, reserves and checks](METHODS.en.md#quotas-and-training-reserve).

### What can these tasks tell us about imitation?

In the [example at the dock](fiction_method.en.md), the brief already tells the writer that the sister hides a letter and directs her father’s attention to a rope. Reproducing those actions shows that the model followed the brief. It still gets to decide whether A-Xiu speaks and how much space to give the gesture of hiding the letter. To study how a model invents a plot, we would need another set of prompts that also leaves the next action open.

**Report what the model saw alongside the results.** Names and events can identify a work. Duplicate checks across questions cannot rule out prior exposure during pretraining. A close match alone cannot tell us how much came from inference, recall or imitation.

## Documentation

| To check… | Start here |
|---|---|
| Selection, segmentation and duplicate checks | [Rules and flowchart](METHODS.en.md) · [Scoring code](tools/segmentation_project/algorithm.py) · [Fiction sampler](fiction_sampling.py) |
| Sample provenance and reporting | [Source coordinates](METHODS.en.md#output-files-and-source-coordinates) · [Audit records](METHODS.en.md#auditing-and-reporting-a-collection) |
| Import, review and writing tasks | [Workbench guide](WORKBENCH.en.md) · [Writing tools](tools/README.en.md) |
| Reproducing an extraction or integrating the workbench | [Command line](METHODS.en.md#command-line-reproduction) · [REST API](WORKBENCH.en.md#api) |
