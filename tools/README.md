# 语料与写作工具

[English](README.en.md) · [工作台首页](../README.md) · [语料选取方法](../METHODS.md)

从章节到写作任务，日常操作都可以在[工作台](../WORKBENCH.md)完成。想单独检查切分结果、阅读模型指令或比较两次盲写，可以从这里开始。

| 我手里有什么 | 接下来做什么 |
| --- | --- |
| 一份章级原文 | [检查输入与试跑切分](../METHODS.md#命令行复现)，或[查看切口如何产生](SOURCE.md)。 |
| 入选的学术篇幅 | [从中心问题构题](argument_aware/README.md)，检查题面是否泄露了作者的答案。 |
| 入选的小说或散文篇幅 | [从场景构题](../fiction_method.md)，核对人物、行动和读者能知道的信息。 |

## 查看模型收到的指令

下列命令都在**仓库根目录**运行。第一条只读取仓库中的提示词，不需要配置生成模型或准备语料。

```sh
python -B tools/build_prompt_catalog.py --out runs/prompts.html
```

用浏览器打开 `runs/prompts.html`。目录包含 **14 组中英文指令**，包括两种文体各三个语料审核环节、四个学术构题环节和四个文学构题环节。要核对某次已有运行实际用过的指令，请查看那次运行中保存的任务文件。

## 对照原文与盲写结果

使用[小说与散文命令行流程](../fiction_method.md)并开启 `--write`。确认任务目录中已有 `drafts.json`，再生成阅读页。

```sh
python -B tools/fiction_comparison.py --run runs/novel-tasks --out runs/novel.html
```

如果用同一批篇幅做了两次盲写，把两次完成的任务目录分别交给 `--left` 和 `--right`。页面只比较两边都有成文、来源编号和原文一致的篇幅。

```sh
python -B tools/compare_fiction_runs.py --left runs/first --right runs/second --out runs/compare.html
```

**对照页含原文。** 盲写前只把获批的题面交给写作者。两次写作均完成后，再打开页面检查是否有人物行动错置、提前揭示或续写过界。
