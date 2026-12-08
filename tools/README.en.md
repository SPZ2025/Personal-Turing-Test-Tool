# Corpus and writing tools

[中文](README.md) · [Workbench](../README.en.md) · [Selection methods](../METHODS.en.md)

You can complete the full workflow in the [workbench](../WORKBENCH.en.md). Use this guide to inspect passage boundaries, task design and model instructions.

| What you have | What to try |
| --- | --- |
| A collection of chapters | [Validate the input and preview the splits](../METHODS.en.md#command-line-reproduction). The [segmenter](segmentation_project/segmenter.py) finds possible boundaries and the [algorithm](segmentation_project/algorithm.py) chooses a partition within the token limits. |
| Accepted academic passages | [Build a task around a central question](argument_aware/README.en.md) and check whether the task gives away the author's answer. |
| Accepted fiction or personal essays | [Build a task around a scene](../fiction_method.en.md) and check the characters, actions and limits of the reader's knowledge. |

## Inspect model instructions

Run this command from the **repository root** to build a prompt catalog from local files. It needs neither a corpus nor a model connection.

```sh
python -B tools/build_prompt_catalog.py --out runs/prompts.html
```

Open `runs/prompts.html` in your browser to inspect the Chinese and English instructions. Start with the criteria for passages, paragraphs and sentences, then follow the task prompts for your chosen genre. For the exact instructions used in a past run, inspect its saved job files.
