# 学术写作任务

[English](README.en.md) · [工作台首页](../../README.md) · [小说与散文](../../fiction_method.md) · [题面格式](schemas/apt_task_v1_1.schema.json)

**一篇文章已经给出了答案，怎样把它还原成一道值得重新思考的问题？**

[周日阅览室的例子](../../examples/upload/chapter-01.zh.txt)里，图书馆想知道延长开放时间有没有用。进门的人次几乎没变，读者查阅旧报的时间却增加了。让写作者“谈谈图书馆服务”，范围太宽。要求他“用旧报阅览时间说明开放有效”，又提前给了证据和结论。

这道题真正值得追问的是，**一种统计数字能在多大程度上代表一项服务的成效？** 写作者可以自行选取材料，作出判断。

## 一道完整的题

下面是手写示例。实际导出的 `tasks.jsonl` 每行存放一个这样的对象。

```json
{
  "schema_version": "apt_task_v1_1",
  "writing_goal": "评估图书馆延长开放时间的成效。",
  "central_question": "到馆人次在多大程度上能反映读者从延长开放时间中获得的便利？",
  "argumentative_throughline": "从服务希望满足的需求出发，考察统计指标能捕捉到哪些使用行为，以及观察方式如何影响对成效的判断。",
  "conceptual_scope": ["到馆人次", "服务使用", "观察偏差"],
  "constraints": []
}
```

| 字段 | 它回答什么 | 写到哪里为止 |
| --- | --- | --- |
| `writing_goal` | 要完成什么工作？ | 点明评估对象和动作。 |
| `central_question` | 哪个问题仍有待判断？ | 让没读过原文的人也能回答，保留不同结论的可能。 |
| `argumentative_throughline` | 判断依赖哪些关系？ | 交代需求、指标与判断之间的联系，把选材和推导留给写作者。 |
| `conceptual_scope` | 讨论需要哪些概念？ | 只列必要概念，每项出现一次。 |
| `constraints` | 哪些特殊边界不可省略？ | 例如限定适用时期。没有时填 `[]`。 |

`schema_version` 固定为 `apt_task_v1_1`。最后两个字段都可以是空数组。原文只解释一种关系时，题目也可以只要求解释这一种关系。

## 在工作台生成

1. 创建项目时选 **学术与论述**，完成逐项审核。在项目总览点 **为全部篇幅构题**。段落和句子保留在语料中，只有入选篇幅进入构题。
2. 选 **使用模型**，按需[设置连接](../../WORKBENCH.md#可选模型服务)。可以只执行当前环节，也可以点 **连续执行本次构题** 并保持页面打开。已有独立答卷时，选 **导入答卷**。
3. 回到项目总览，点 **下载项目成果包**。`tasks.jsonl` 只收录已批准的题目。要确认某道题用了哪篇原文，请查 `task_index.jsonl`。

> **找回第 3 道题的原文**　找到索引中 `task_line` 为 `3` 的记录，再用它的 `passage_id` 匹配 `passages.jsonl` 的 `sample_id`。有些篇幅可能未通过构题审核，直接取第 3 篇会发生错配。

## 审核时看什么

| 环节 | 本次能看到的材料 | 要做的判断 |
| --- | --- | --- |
| [分析](prompts/zh/analyze.md) | 一篇原文，重做时附纠正意见 | 能否从文中识别中心问题和论证关系？用内部论证图记录证据与限定。 |
| [构题](prompts/zh/construct.md) | 论证图 | 保留关键关系，去掉作者身份、独有例证、具体推导和预设结论。 |
| [审核](prompts/zh/audit.md) | 原文和题面 | 先单看题目能否作答，再与原文核对。审核者看不到论证图或上轮分数。 |
| [修订](prompts/zh/revise.md) | 论证图、当前题面和修改意见 | 若题目泄露答案或字段重复，修改题面。若中心问题识别错误，回到原文重新分析。 |

**通过条件**　可执行性、主线保留、抽象程度、泄漏安全、字段分工五项都须达到 **4/5**，审核者明确批准，且没有高风险泄漏或待修项。最多修订两轮，仍未通过的标为 `needs_human_review`。论证图和审核记录可能包含答案，因此与获批题面分开保存。

<details>
<summary><strong>命令行复现</strong> · 先试一篇，再扩大范围</summary>

在仓库根目录运行。`runs/academic` 代表已完成逐项审核的学术语料目录，包含 `protocol.json`、`passages.jsonl` 和 `source_units.jsonl`。`runs/academic-tasks` 是一个尚未创建的目录。以下两种初始化方式任选其一。

**使用已有语料运行目录**，程序会从协议读取文体和分词器路径。

```sh
python -B pipeline.py tasks init --corpus-run runs/academic --run runs/academic-tasks --limit 1 --prompt-language zh
```

**使用已解压的成果包**，假设文件放在 `data/book`。带 `source_spans` 的篇幅需要对应的 `source_units.jsonl` 来核对正文。`--tokenizer` 指向文件。

```sh
python -B pipeline.py tasks init --source data/book/passages.jsonl --genre academic --tokenizer models/multilingual-e5-small/tokenizer.json --run runs/academic-tasks --limit 1 --prompt-language zh
```

**领取当前任务。** 命令行负责生成任务文件和校验答卷。每次把 `job_path` 指向的完整 JSON 交给独立的新会话。

```sh
python -B pipeline.py tasks next --run runs/academic-tasks
```

**提交答卷。** 将返回的 JSON 存到任务指定的 `output_path`。答卷含原样复制的 `job_id`、`input_hash` 和本阶段的 `result`。下面以首份任务为例，按实际情况替换编号、文件路径、会话标识和模型名。每次提交都要使用新的执行会话标识。

```sh
python -B pipeline.py tasks submit --run runs/academic-tasks --job J000001 --response runs/academic-tasks/responses/J000001.json --actor SESSION_ID --model MODEL_NAME
python -B pipeline.py tasks next --run runs/academic-tasks
```

重复提交和领取，直到 `next` 返回 `"action":"complete"`。中途离开后，同一条 `next` 会找回未完成的任务。每次有效提交都会刷新结果，也可手动重新导出。

```sh
python -B pipeline.py tasks export --run runs/academic-tasks
```

| 运行目录中的文件 | 用途 |
| --- | --- |
| `outputs/tasks.jsonl` | 已批准的题面。 |
| `private/task_index.jsonl`、`private/sources.jsonl` | 按 `task_line` 取得 `fragment_id`，再用它找到来源记录及 `provenance`。 |
| `progress.json`、`private/failed.jsonl` | 查看当前状态、未入选原因和无效答卷记录。 |

根目录的 `tasks init` 默认取前 5 条。要增加数量或切换指令语言，换用新目录并设置 `--limit` 和 `--prompt-language zh` 或 `en`。题面随原文语言。已有运行继续使用初始化时保存的提示词。

直接调用 `python -B tools/argument_aware/pipeline.py init` 时，输入用 `--source` 指定，默认取前 3 条并使用英文提示词。读取篇幅文件时，若省略 `--tokenizer`，程序先查 `APT_E5_MODEL_PATH` 指定的模型目录，再查本机 Hugging Face 缓存中的主版本或唯一版本。

</details>

[方法与审核细则](methodology.md) · [中英文提示词](prompts/) · [学术构题实现](pipeline.py)
