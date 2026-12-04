# APT-Bench Corpus Workbench

[中文](README.md) · [Prepare your text](#bring-your-own-book) · [Project story](#how-we-select-examples-from-a-book) · [User guide](WORKBENCH.en.md) · [Selection methods](METHODS.en.md)

APT-Bench helps you select **passages, paragraphs and sentences** from scholarly writing or fiction. Start with one plain-text file per chapter. Each result links back to its place in the original, so you can read it in context before keeping it for a reading, sentence completion or writing experiment.

## What does a result look like?

One chapter in the bundled example follows a librarian trying to protect old newspapers. Here is the sentence that quick extraction picked, in bold, with a sentence from the source on either side.

> A left-handed reader could turn the rest around to make room for a notebook. **On alternate weeks one group of newspapers went on the rests and the other stayed on a table.** The librarian recorded fresh breaks in the sewing each Friday.

To try this as a sentence completion exercise, cover the bold sentence and see what the two neighbors tell you about the experiment. In the workbench, **Locate in full chapter** lets you read further before deciding whether to keep the example. [Read the chapter, “The newspaper rests”](examples/upload/The%20newspaper%20rests.txt)

## Try the sample

Download and extract the project. On your first run, you’ll need Python 3.10 or later and a local copy of the `multilingual-e5-small` text segmentation model. The setup guide includes commands for Windows, macOS and Linux. [First-time setup](WORKBENCH.en.md#first-time-setup)

1. **Open the workbench.** On Windows, double-click `Start-Workbench.cmd` and choose your Python executable and model folder when prompted. The launcher opens your browser. On macOS or Linux, use the launch command in the setup guide.
2. **Run the example.** In **My library**, choose **Try a sample**, leave **Quick extraction** selected and click **Extract samples**. No API key is needed. The three sample chapters yield one passage, one paragraph and one sentence, with two whole chapters set aside for training.
3. **Keep a result.** Open **Read and review**, select the sentence tab and read the highlighted text. Choose **Keep**, then **Export kept materials**. Inside the ZIP, open `阅读材料 - Reading copy.txt` to read your selection or `materials.jsonl` to load it in a script. The export includes the original chapter.

## Bring your own book

**Save each chapter as a separate UTF-8 `.txt` file.** A standalone article can be one file, too. Name each file after the chapter, for example `01 The Sunday register.txt`. Begin with the first paragraph of prose and start each new paragraph on a new line. Blank lines are optional. Under **Import text → Choose files**, select the chapters of one work together, then enter its title and author once. [Download a sample TXT](examples/upload/chapter-01.en.txt)

If a chapter has sections, mark them with Markdown headings to keep selections and their context within those sections. You can also import Markdown files or a chapter collection in JSONL. [File formats and examples](WORKBENCH.en.md#files-to-prepare)

Choose **Quick extraction** to pick your own examples from three candidate lists. The lists can draw on the same lines of source text.

Choose **Reviewed extraction** when you need the three kinds of target to occupy distinct positions in the source. It reviews passage openings and endings first, looks for paragraphs in unused material, then selects sentences from the positions still available. You can enter review decisions yourself or connect a model to do the reviews. Accepted passages can also become writing tasks. [Academic writing tasks](tools/argument_aware/README.en.md) · [Fiction writing tasks](fiction_method.en.md)

For every 500,000 source tokens by an author, the workbench aims for 40 passages, 60 paragraphs and 80 sentences. It concentrates extraction in consecutive chapters where possible. The progress page shows how many items qualified and which whole chapters you can download separately for RAG or LoRA. [Sampling and training reserve](WORKBENCH.en.md#author-quotas-and-the-training-reserve)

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
