# Personal Turing Test Corpus Workbench

[中文](README.md) · [First-time setup](#first-time-setup) · [Try the sample](#try-the-sample) · [Bring your own book](#bring-your-own-book) · [Reviewed extraction](#reviewed-extraction) · [Project story](#how-we-select-examples-from-a-book) · [User guide](WORKBENCH.en.md)

The workbench helps you select **passages, paragraphs and sentences** from scholarly writing or fiction. Download the project from GitHub and run it on your computer. In your browser, you can import chapters, read each result in its original context and export the examples you want to keep.

## What does a result look like?

One chapter in the bundled example follows a librarian trying to protect old newspapers. Here is the sentence that quick extraction picked, in bold, with a sentence from the source on either side.

> A left-handed reader could turn the rest around to make room for a notebook. **On alternate weeks one group of newspapers went on the rests and the other stayed on a table.** The librarian recorded fresh breaks in the sewing each Friday.

To try this as a sentence completion exercise, cover the bold sentence and see what the two neighbors tell you about the experiment. In the workbench, **Locate in full chapter** lets you read further before deciding whether to keep the example. [Read the chapter, “The newspaper rests”](examples/upload/The%20newspaper%20rests.txt)

## First-time setup

On the GitHub repository page, choose **Code → Download ZIP**. Extract the entire archive and open the folder that contains `requirements.txt` and `Start-Workbench.cmd`. Install Python 3.10 or later if you need it. The first setup downloads the required software and a copy of the multilingual E5 model. The workbench uses E5 locally to count tokens and compare nearby paragraphs when splitting a long chapter. [Get Python](https://www.python.org/downloads/)

### Windows

In File Explorer, open the extracted folder, type `powershell` in the address bar and press Enter. Run the following commands one at a time. They create a Python environment inside the project, install its dependencies and download the model.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
```

Double-click **Start-Workbench.cmd**. Two dialogs ask you to locate the Python environment and model you just prepared.

| When the launcher asks for… | Choose… |
|---|---|
| Python environment | The **file** `.venv\Scripts\python.exe`. |
| Local E5 model folder | The **folder** `models\multilingual-e5-small`. Open it to check that `config.json`, `tokenizer.json` and `model.safetensors` are inside. This is the folder created by the third command. |

The launcher opens the workbench in your browser. If the page does not open, copy the full address printed in the launcher window into your browser. Keep the window open while you work. The launcher remembers the two choices, so on subsequent visits you can simply double-click it again.

### macOS and Linux

Open a terminal in the extracted folder and run the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
.venv/bin/python -B workbench.py --model-path models/multilingual-e5-small
```

Open the address printed in the terminal and keep the terminal open while you work. On later visits, run only the last command from the same folder.

## Try the sample

1. In **My library**, choose **Try a sample**. With the interface set to English, this loads the reading-room example and takes you straight to the extraction form.
2. Leave **Quick extraction** selected and click **Extract samples**. This runs locally without an API key. With the bundled three-chapter sample and default settings, expect one passage, one paragraph and one sentence, with two whole chapters available as a training reserve.
3. When the progress page shows the result counts, click **Read and review** and open the sentence tab. Read the sentence about the newspaper rests in context. Expand **Locate in full chapter** to find it in the source.
4. Click **Keep** below the item. This saves your choice and enables **Export kept materials**. If you add a note afterward, click **Save note**. Export and unzip the selection.

| File in the selection ZIP | What to do with it |
|---|---|
| `阅读材料 - Reading copy.txt` | Open this plain-text file to read the items and their context. |
| `materials.jsonl` | Load your selected records and annotations in a script. |
| `source_units.jsonl` | Read the complete original chapters for the selected corpus items. |

## Bring your own book

1. **Prepare the chapters.** Save one chapter or standalone article per UTF-8 `.txt` file. Name each file after the chapter, for example `01 The Sunday register.txt`. Start with the first paragraph of prose and put each new paragraph on a new line. Blank lines between paragraphs are optional. For a Word document or PDF, first export the text and check the paragraph breaks. Use Markdown headings for sections that should stay separate. [Sample chapter](examples/upload/chapter-01.en.txt) · [Other input formats](WORKBENCH.en.md#files-to-prepare)
2. **Check the import.** Under **Import texts → Choose files**, select the chapters of one work by one author. Enter the work title and author, check the chapter titles, count and text in the preview, then click **Save and choose extraction method**.
3. **Choose the run.** Select your author and text type (**Academic and argumentative** or **Fiction and narrative**). Choose **Quick extraction** for three candidate lists that you can review yourself. The lists may draw on the same source text. Choose **Reviewed extraction** when you need distinct targets across all three types or want to build writing tasks from selected passages. Click **Extract samples**.

For every 500,000 source tokens by an author, the workbench aims for 40 passages, 60 paragraphs and 80 sentences. It concentrates extraction in consecutive chapters where possible. The progress page shows how many items qualified and which whole chapters you can download separately for RAG or LoRA. [Sampling and training reserve](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

## Reviewed extraction

After you click **Extract samples**, the workbench uses local E5 to prepare passage candidates. When there is a batch to judge, the progress page shows **Awaiting review**. Click **Review items** to open it. The three stages run in order.

| Stage | What you see and decide |
|---|---|
| Passage | Read the opening, ending and surrounding text. Can the reader tell what the opening refers to? Does the ending cut off a necessary condition, list or exchange? Keep or exclude the passage. |
| Paragraph | In material still available after passage selection, read the candidate and its neighbors. Can you understand its subject and main point? Each unused parent passage can contribute at most one paragraph. |
| Sentence | Read the full source paragraph and the marked candidates from its interior. Keep a sentence that adds a specific claim, explanation, example or action, or choose **None of these candidates qualifies**. Each source paragraph contributes at most one sentence. |

**To review by hand**, record each decision and give a brief reason. Click **Submit this group** when the group is complete. Work through any further groups as they appear. This route uses no API key.

**To use a review model**, expand **Review and writing model settings** on the review page. Enter your provider’s full Chat Completions endpoint URL (often ending in `/v1/chat/completions`), model name and access key if required. Click **Save connection**, then **Run this step with the model**. This sends the current review packet, including the text needed for that judgment, to the configured service. The connection is held in memory for this session. Repeat the action for each subsequent batch you want the model to review. You can also import a completed response under **Advanced · External review response**.

When the run finishes, choose **Read and review** to inspect and export the results. If passages were accepted, the progress page also offers **Create writing tasks from passages**. Choose how many passages to use and the instruction language, then click **Prepare writing tasks**. [Academic writing tasks](tools/argument_aware/README.en.md) · [Fiction writing tasks](fiction_method.en.md)

When you finish working, press **Ctrl+C** in the launcher or terminal window. The workbench saves your sources, run progress and submitted decisions locally. On your next visit, open **Extraction history** to find the run. If it is interrupted, open its progress page and choose **Resume**. If it is awaiting review, choose **Review items** on the progress page to see the pending work.

## How we select examples from a book

### Where does the author change the subject?

When a chapter is too long to use as one passage, where should a reader stop? Our first attempt used multilingual E5 to represent each paragraph as a vector and compare it with the next. An author moving from a claim to a concrete example can change both the vocabulary and the subject matter. Cutting there would separate the claim from its illustration. We widened the view, sliding a window along the chapter and comparing groups of paragraphs on either side to see whether the shift lasted. [Wang et al., Multilingual E5](https://arxiv.org/abs/2402.05672)

Hearst’s TextTiling suggested what to look for in those comparisons. Plot the similarity between the two sides as you move through the text. A dip stands out when the two sides are much less alike there than at nearby positions. We smoothed that curve and used the depth of each dip as evidence for a cut. Work on vector-based segmentation and the change-point methods in `ruptures` also led us to compare whole partitions. Would the paragraphs grouped together by these cuts still develop a common subject? We tested the idea by hiding the chapter headings in Russell’s *The Problems of Philosophy*. At the same parameter settings, the smoothed dips recovered more of the author’s chapter breaks than the raw distances between windows did. [Hearst, TextTiling](https://aclanthology.org/J97-1003/) · [Alemi and Ginsparg, vector-based text segmentation](https://arxiv.org/abs/1503.05543) · [Truong et al., offline change-point detection](https://arxiv.org/abs/1801.00718)

### What can a reader infer when the original is hidden?

Reading the extracted passages revealed another problem. A passage can open with a complete sentence such as “This point is especially important” while leaving the point itself on the previous page. We found the same difficulty in paragraphs and sentences. We introduced a model review in which the reviewer reads the candidate alongside the surrounding text. For a passage, it asks whether the opening reference can be resolved inside the passage and whether the ending cuts off a necessary condition. For a paragraph, it asks whether the paragraph makes clear what it is about. A sentence can refer to something earlier in its own paragraph, provided the reader can tell what the sentence contributes.

A reader trying to fill a gap needs context of their own. If the preceding sentence asks a question and the following one discusses an exception, the missing sentence may well need to explain the general case. We therefore select paragraphs with prose on both sides in the parent passage and sentences from the interior of a paragraph. When we hide the original, those two sides can still tell a reader what belongs in the gap while leaving room to express it in different words.

### Could one question give away the answer to another?

Some problems only became visible when we read the questions together. The easiest to spot was a paragraph selected twice, or a short selection contained within a longer one. A subtler case involved two distinct targets. Reading the background supplied with the first question gave the reader the very paragraph they were supposed to write for the second.

Reviewed extraction checks both source positions and wording to exclude targets that overlap, match or contain one another. Each unused parent passage can contribute one paragraph at most, and each source paragraph can contribute at most one sentence. Before paragraph review, we also check in both directions whether one paragraph question’s full answer appears in the background supplied with another. This lets us keep the context a reader needs to attempt each question on its own terms.

## Go further

- [Selection methods and flowchart](METHODS.en.md) explains length, boundaries and duplicate checks, with links to the code, review prompts and task schemas.
- [Command-line examples](METHODS.en.md#command-line-reproduction) show how to reproduce an extraction and resume a review.
- [REST API](WORKBENCH.en.md#api) documents how to upload, extract, review and export from another application.
