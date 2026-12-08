# Corpus and writing tools

[中文](README.md) · [Workbench](../README.en.md) · [Selection methods](../METHODS.en.md)

You can complete the full workflow in the [workbench](../WORKBENCH.en.md). Use the tools below to inspect a particular step or compare drafts.

| What you have | What to try |
| --- | --- |
| A collection of chapters | [Validate the input and preview the splits](../METHODS.en.md#command-line-reproduction). The [segmenter](segmentation_project/segmenter.py) finds possible boundaries and the [algorithm](segmentation_project/algorithm.py) chooses a partition within the token limits. |
| Accepted academic passages | [Build a task around a central question](argument_aware/README.en.md) and check whether the task gives away the author's answer. |
| Accepted fiction or personal essays | [Build a task around a scene](../fiction_method.en.md) and check the characters, actions and limits of the reader's knowledge. |

## Inspect model instructions

Run all commands from the **repository root**. This first command reads the prompt files locally. It needs neither a corpus nor a model connection.

```sh
python -B tools/build_prompt_catalog.py --out runs/prompts.html
```

Open `runs/prompts.html` in your browser. It contains **14 pairs of Chinese and English instructions** covering three selection stages for each genre, four academic stages and four fiction stages. To see the exact instructions used in a past run, inspect that run's saved job files.

## Compare blind drafts with the source

Enable `--write` when following the [fiction and essay CLI guide](../fiction_method.en.md). Once `drafts.json` exists in the task directory, generate a reading page.

```sh
python -B tools/fiction_comparison.py --run runs/novel-tasks --out runs/novel.html
```

To compare two completed runs on the same passages, supply both task directories. The comparison uses the source identifiers shared by the two runs and verifies that the original text matches.

```sh
python -B tools/compare_fiction_runs.py --left runs/first --right runs/second --out runs/compare.html
```

**Comparison pages contain the original passages.** Give the blind writer only the approved task. After both drafts are complete, check who initiated each action, when the reader learned a fact and where the scene ended.
