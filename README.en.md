# Personal Turing Test Corpus Workbench

Build a writing or text-completion experiment from **passages, paragraphs and sentences** in a book. Import a chapter of scholarly writing or fiction, read each selection in context and export it with the original chapter. The workbench runs on your computer and opens in your browser.

[**Quick start**](#quick-start) · [Download ZIP](https://github.com/SPZ2025/Personal-Turing-Test-Tool/archive/refs/heads/main.zip) · [Reviewed extraction](#reviewed-extraction) · [Connect a model](#connect-a-model) · [Documentation](#documentation) · [中文](README.md)

![A sentence selected from the newspaper-rests chapter in the English review workspace](docs/images/review-en.png)

*In the bundled example, a librarian tests whether wooden rests protect old newspapers. Cover the selected sentence and read the lines on either side. What do they tell you about how the comparison was set up?* [Read the original chapter](examples/upload/The%20newspaper%20rests.txt)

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

![The empty library offers two starting points, Try a sample and Import text.](docs/images/library-en.png)

1. **Run it.** In **My library**, choose **Try a sample**. This loads the example for your interface language. Leave **Quick extraction** selected and click **Extract samples**. The sample runs locally without an API key.
2. **Read one result.** The three-chapter sample yields one passage, one paragraph and one sentence with the default settings. Two whole chapters remain available for training. Click **Read and review**, open the sentence tab and expand **Locate in full chapter** to see where the sentence came from.
3. **Export it.** Click **Keep** below an item. This saves your decision and enables **Export kept materials**. For a note added later, click **Save note**. Export the selection and unzip it.

| File in the selection ZIP | What to do with it |
|---|---|
| `阅读材料 - Reading copy.txt` | Open this plain-text file to read the items and their context. |
| `materials.jsonl` | Load your selected records and annotations in a script. |
| `source_units.jsonl` | Read the complete original chapters for the selected corpus items. |

## Bring your own book

Save **one chapter per UTF-8 text file**, or use a standalone article as a single file. Name the file after the chapter, for example `01 The Sunday register.txt`. Start with the first paragraph of prose. Put each paragraph on its own line. Blank lines are optional. For Word or PDF, extract the text first. Use Markdown headings for sections that should stay separate. [Sample chapter](examples/upload/chapter-01.en.txt) · [Supported formats](WORKBENCH.en.md#files-to-prepare)

Under **Import texts → Choose files**, choose or drop chapters from one work by one author. You can add files in batches, reorder chapters and remove individual files. Enter the title and author, check the chapter count and text in the preview, then click **Save and choose extraction method**.

![The second chapter, The missing returns, is selected for a preview alongside the work title and author.](docs/images/import-en.png)

Select the author, choose **Academic and argumentative** or **Fiction and narrative**, and pick a mode.

| Mode | What you get |
|---|---|
| **Quick extraction** | Three candidate lists to browse and mark yourself. The lists can draw on the same source material. |
| **Reviewed extraction** | Passages, paragraphs and sentences selected in order, with distinct targets across all three. Accepted passages can also become writing tasks. |

Click **Extract samples**. For every 500,000 source tokens by an author, the workbench aims for 40 passages, 60 paragraphs and 80 sentences. It samples consecutive chapters where possible. The progress page shows what qualified and which whole chapters you can download for RAG or LoRA. [Sampling and training reserve](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

## Reviewed extraction

With **Reviewed extraction** selected, the workbench first uses local E5 to prepare passage candidates. When the progress page shows **Awaiting review**, it has a batch ready for a decision. Click **Review items**.

| Stage | What you see and decide |
|---|---|
| Passage | Read the opening, ending and surrounding text. Can the reader tell what the opening refers to? Does the ending cut off a necessary condition, list or exchange? Keep or exclude the passage. |
| Paragraph | In material still available after passage selection, read the candidate and its neighbors. Can you understand its subject and main point? Each unused parent passage can contribute at most one paragraph. |
| Sentence | Read the full source paragraph and the marked candidates from its interior. Keep a sentence that adds a specific claim, explanation, example or action, or choose **None of these candidates qualifies**. Each source paragraph contributes at most one sentence. |

**Review by hand.** Mark each passage or paragraph **Keep** or **Exclude**, or select the qualifying sentences. Give a brief reason and click **Submit this group**. The workbench advances to the next batch or stage. You can do all three stages by hand without an API key.

![Read the passage ending, choose whether to keep or exclude the candidate, and enter the reason for the decision.](docs/images/boundary-en.png)

You can also review each batch with your own language model, or import a completed response under **Advanced · External review response**. [Connect a model](#connect-a-model)

When the run finishes, choose **Read and review** to inspect and export the results. If passages were accepted, the progress page also offers **Create writing tasks from passages**. Choose how many passages to use and the instruction language, then click **Prepare writing tasks**. [Academic writing tasks](tools/argument_aware/README.en.md) · [Fiction writing tasks](fiction_method.en.md)

When you finish working, press **Ctrl+C** in the launcher or terminal window. The workbench saves your sources, run progress and submitted decisions locally. On your next visit, open **Extraction history** to find the run. If it is interrupted, open its progress page and choose **Resume**. If it is awaiting review, choose **Review items** on the progress page to see the pending work.

## Connect a model

To have a model review candidates or create writing tasks, open **Review and writing model settings** on the review or writing-task page. Quick extraction uses the local E5 model, so you can skip this section when trying the sample.

1. **Enter the service address.** Paste your provider’s `/v1` base URL or its full Chat Completions endpoint. For example, entering `http://model.example:8080/v1` shows `http://model.example:8080/v1/chat/completions` under **Endpoint used for execution**. Your port and path prefix are preserved.
2. **Enter the model name and save.** Use the model name served by the provider and supply an access key if required. For remote HTTP, select the confirmation box if you accept sending the key and batch contents in plain text. Choose **Save connection**. The settings heading now shows **(saved)**. Enter the settings again after restarting the local service.
3. **Run a batch.** Choose **Run this step with the model** to send the current job to the endpoint and validate the response. Repeat when the next batch is ready. [Troubleshoot a model connection](WORKBENCH.en.md#troubleshoot-a-model-connection)

![Entering a remote HTTP base URL reveals the full request path and an explicit plain-text transmission checkbox.](docs/images/model-en.png)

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

## Documentation

| If you want to… | Read |
|---|---|
| Import a collection, review results or download a training reserve | [Workbench user guide](WORKBENCH.en.md) |
| See how passages are split and targets are checked for overlap | [Selection methods and flowchart](METHODS.en.md) · [How we designed the method](#how-we-select-examples-from-a-book) |
| Create writing tasks from accepted passages | [Scholarly writing](tools/argument_aware/README.en.md) · [Fiction](fiction_method.en.md) |
| Reproduce an extraction or call the workbench from another program | [Command-line examples](METHODS.en.md#command-line-reproduction) · [REST API](WORKBENCH.en.md#api) |
