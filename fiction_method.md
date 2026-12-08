# 小说与散文写作任务

[English](fiction_method.en.md) · [工作台首页](README.md) · [学术写作任务](tools/argument_aware/README.md) · [题面格式](schemas/apt_fiction_task_v1.schema.json)

**阿绣把信藏进了袖子。能不能在题目里写“父亲已经看见了信”？** 这取决于原文让读者知道了多少。构题时，人物做过的事要保留，尚未揭晓的事也要留给读者判断。

## 从一段原文到一道题

> 船还没开，阿泉便把一封信塞进妹妹阿绣手里。“等我走了，再交给爹。”父亲放下挑子，转过脸来问她，哥哥留下了什么。阿绣把露在袖口的信角往里一推，指给父亲看刚解下来的缆绳。

这是为说明构题方法写的小例子。阿绣藏了信，父亲问过她。父亲究竟看见了多少，哥哥为什么要等到离开才让她交信，原文都没有说。题面也应把这些问题留在原处。

```json
{
  "schema_version": "apt_fiction_task_v1",
  "scene_premise": "在码头，阿泉即将乘船离开。妹妹阿绣和父亲在场，父亲刚才还挑着担子。",
  "dramatic_pressure": "阿泉托妹妹等他离开后再转交一封信，父亲却在船开前问起哥哥留下的东西。",
  "narrative_progression": [
    "阿泉将信交给阿绣，告诉她何时才能交给父亲。",
    "父亲放下担子问起此事。阿绣藏好露出的信角，把父亲的注意力引向刚解开的缆绳。"
  ],
  "perspective": "通过在场人物的言行呈现经过。父亲是否认出了信、阿泉为何要推迟交信，都没有定论。",
  "writing_constraints": "用白话文写约100字，写到阿绣指向缆绳为止。"
}
```

| 字段 | 它管什么 | 用上面的场景检查 |
| --- | --- | --- |
| `scene_premise` | 开场已知的人物、关系与环境 | 读者知道阿泉和阿绣是兄妹吗？ |
| `dramatic_pressure` | 让下一步行动有分量的处境 | 为什么父亲偏偏在这时发问会让阿绣为难？ |
| `narrative_progression` | 两至三个相互依赖的行动或认识变化 | 谁托付，谁发问，谁转移了话题？ |
| `perspective` | 叙述能进入谁的内心，哪些信息仍然未知 | 能断定父亲已经看穿女儿了吗？ |
| `writing_constraints` | 近似长度、收束位置和可选的成文语言 | 场景应在哪个动作停下？ |

**可以说明用什么语言写。** “用文言文写约 500 字”交代了成文语言和篇幅。“她压低声音”描述人物当时的动作。五个字段都应删去“笔调克制”“多用短句”“模仿某位作者”之类的文风要求，连“文风不限”也省略。未注明语言时，盲写者沿用题面语言。

**散文也适用。** 如果一篇回忆只写一个人重回旧渡口，变化可以是他先认出了石阶，后来才发现河道已经改了。沿着原文保留所见、回忆和认识的先后，无须补出一场争执或另一个人物。

## 在工作台生成

1. 创建项目时选 **小说与叙事**。同一作者的小说与散文可以一起导入。使用 JSONL 时可用 `literary_form` 标注文体。[混合取材规则](WORKBENCH.md#按作者分配规模与训练原文)
2. 完成逐项审核，回到项目总览，点 **为全部篇幅构题**。选择 **使用模型** 后可[设置连接](README.md#接入模型)，单步执行，或保持页面打开并点 **连续执行本次构题**。也可以选 **导入答卷**。
3. 点 **下载项目成果包**。题面在 `tasks.jsonl`。按 `task_index.jsonl` 中从 1 起算的 `task_line` 找到题面，再用 `passage_id` 匹配 `passages.jsonl` 的 `sample_id`。

## 人物和视角怎么核对

| 环节 | 这一环节能看到什么 | 审阅重点 |
| --- | --- | --- |
| [分析场景](prompts/fiction_map.md) | 篇幅原文 | 保留人名和原有称谓，标明观察者、行动者与信息揭示顺序。线索不足时说明原因。 |
| [构题与修订](prompts/fiction_task.md) | 叙事图和长度参考，修订时另有旧题及反馈 | 写清关键变化和行动归属，给对白与描写留下空间。 |
| [独立审核](prompts/fiction_audit.md) | 原文与候选题 | 逐项核对可执行性、场景对应、创作空间与文本边界、视角与知情边界。 |
| [可选盲写](prompts/fiction_write.md) | 已批准的题面 | 写出正文。对照原文检查是否换了人物、提前揭示信息或越过结尾。 |

四项各须达到 **4/5**，且审核者明确接受。程序还会检查常见的显式文风提示。未通过的题目最多修订两轮。分数评价的是题面，盲写成文需要另行比较。

<details>
<summary><strong>命令行复现</strong> · 试做一道题，或生成原文与盲写对照页</summary>

在仓库根目录运行。`runs/novel` 代表已完成逐项审核的小说语料目录，`runs/novel-tasks` 是尚未创建的任务目录。以下两种初始化方式任选其一。

**从语料运行目录开始**，程序从 `protocol.json` 读取文体，从 `passages.jsonl` 取第一篇。

```sh
python -B pipeline.py tasks init --corpus-run runs/novel --run runs/novel-tasks --limit 1 --prompt-language zh
```

**从已解压的成果包开始**，下例同时开启盲写。每条篇幅应有 `sample_id` 和非空 `text`，保留 `scholar_id`、`document_id`、`unit_id` 便于回查。两种初始化方式都可以加上 `--write`。

```sh
python -B pipeline.py tasks init --source data/book/passages.jsonl --genre fiction --run runs/novel-tasks --limit 1 --prompt-language zh --write
```

**逐步处理任务文件。** 把打印出的每个 `jobs/*.json` 交给独立的新会话。答卷写到文件中指定的 `output_path`，顶层包含原样复制的 `input_hash` 和 `results` 数组。每个输入 `id` 恰好对应一条结果。构题时只填写五个内容字段，程序在导出时补上 `schema_version`。

```sh
python -B pipeline.py tasks next --run runs/novel-tasks
```

每轮答卷写好后重复 `next`，直到出现 `Complete`。中途暂停后也用它继续。小说流程自动读取答卷并写出结果，无需另跑 `submit` 或 `export`。

| 文件 | 内容 |
| --- | --- |
| `tasks.jsonl`、`task_index.json` | 已批准的题面及索引。`row` 是从 1 起算的题面行号，`source_key` 的最后一项是篇幅编号。 |
| `failures.json` | `ineligible` 表示场景线索不足，`review_required` 表示修订后仍需复核。 |
| `drafts.json` | 启用 `--write`、有批准题目且全部盲写完成后生成。 |

有了 `drafts.json`，运行下面的命令，在浏览器打开 `runs/novel.html` 即可对照阅读。页面含原文，交给盲写者的材料应限于题面。

```sh
python -B tools/fiction_comparison.py --run runs/novel-tasks --out runs/novel.html
```

`--limit` 默认取前 5 条。切换提示词语言（`zh` 或 `en`）或改用新版提示词时，请新建任务目录。已有目录保留原来的提示词和答卷。

</details>

<details>
<summary><strong>方法参考</strong></summary>

[逆向生成写作指令](https://aclanthology.org/2024.findings-emnlp.414/) · [人物关系与场景约束](https://aclanthology.org/2020.emnlp-main.525/) · [叙事计划与故事状态](https://aclanthology.org/2022.emnlp-main.296/) · [叙事聚焦与信息边界](https://www-archiv.fdm.uni-hamburg.de/lhn/node/18/revisions/18/view.html)

</details>
