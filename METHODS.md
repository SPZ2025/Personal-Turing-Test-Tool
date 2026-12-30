# 语料选取方法

[项目首页](README.md) · [工作台与 REST API](WORKBENCH.md) · [English](METHODS.en.md)

## 取材与审核

输入中的每条记录是一章或一篇独立文章。每个自然段另起一行。学术项目按 Markdown 标题划分小节，目标与上下文都留在同一小节内。新建的小说项目去掉 Markdown 标题，按原顺序连接各节正文，整条记录构成一个篇幅候选。未用 Markdown 标记的“第二节”仍算正文。已有项目继续使用创建时的规则。

**快速提取**输出三个独立候选池，各池内去重，跨池可以取自相同原文位置。小说预览也按下文的窗口和自然段规则抽取段落。**逐项审核**依次确定三类成品，入选目标之间排除原文区间重叠，以及统一大小写和空白后全文相同或相互包含的情况。

```mermaid
flowchart TD
    A["作者的章级原文"] --> B["集中选取用于提取的整章"]
    A --> R["窗口外整章，核对重复后留作训练"]
    B --> D["快速提取"]
    D --> P["三个独立候选池，供使用者挑选"]
    B --> E["逐项审核"]
    E --> F["审核篇幅边界，选定篇幅"]
    F --> G["小说：从剩余篇章分出约 800 tokens 的窗口，自动抽段"]
    F --> I["学术：从剩余正文提名并审核段落"]
    G --> H["从剩余位置选句子并审核"]
    I --> H
```

### 小说与叙事

1. **篇幅题用完整短篇或整章。** 每条入选记录保留全部正文，不设 800 tokens 的切分目标。[篇幅审核](prompts/fiction_boundary.md)只查首尾有无截断、排版损坏或编者说明混入。章节可以承接前文，小说可以留下悬念。入选篇幅仍须经过场景分析、构题和独立审核才能产出写作任务。
2. **先取上下文，再抽整段。** 排除训练留用章和已入选的篇章后，程序用固定随机种子在剩余作品和章节间轮转。在同一小节内按原顺序拼接连续的完整自然段，遇到场景分隔符就断开。各窗口互不重叠，长度为 600–1,000 个 E5 tokens，尽量接近 800。这个长度包括要挖去的段落。
3. **每个窗口至多一题，自动入选。** 从窗口内部随机抽取一个 100–200 tokens 的完整自然段，前文、后文各至少 100 tokens。中文和英文都按这套规则抽段，允许对白和代词。没有合格整段就跳过该窗口，不从长段中截取几句补足。段落无需人工或模型审核。句子仍须审核，选句时避开已用的整个段落题窗口。

### 学术取材与两种文体的选句

| 类型 | 脚本如何选 | 逐项审核判断什么 |
|---|---|---|
| **学术篇幅** | 目标约 800 个 E5 tokens，偏好 600–1,000，允许 500–1,200。500–1,000 的整章或整节直接成为候选。较长正文先考虑段界，必要时增加完整句界，用 E5 语义信息和动态规划选择切口。 | 只审核边界。开头的指代、转折能否从篇内理解？结尾有没有截断论证或枚举？无法确认边界可用时排除。 |
| **学术段落** | 从未入选的篇幅中选，包括边界未通过、重复或超出配额的篇幅。未形成篇幅候选的正文区间也能提供上下文。目标必须是单行，前后均有正文，100–300 tokens，偏好 100–200。优先完整自然段，其次取同一自然段内连续的完整句。 | 判断观点是否明确，前后能否衔接。每个父文本最多审核 20 个候选，第一条合格就停。 |
| **句子** | 仅在自然段中间选完整原句，每段最多一条。过滤乱码、排版标记和纯结构预告。优先 30–50 tokens，同段候选再按与 40 的距离排序。不同位置出现相同的规范化自然段，也只用一次。 | 阅读句子所在的完整自然段，判断它具体贡献了什么信息。“分为以下三类。”缺少实质内容。以“例如”开头且给出具体例子的原句可保留，连同连接词一起导出。按通过数分批补选。 |

两种文体都在**送审或导出前**检查段落答案泄露。比较任意两个提名段落时，A 的目标全文不能出现在 B 的背景中，B 的目标全文也不能出现在 A 的背景中。[学术审核重点](prompts/academic.md) · [小说审核重点](prompts/fiction.md)

## 配额与训练留量

每 **50 万个 E5 正文 tokens** 的目标为 **40 篇幅、60 段落、80 句子**。例如 25 万 tokens 对应 20 / 30 / 40。各类按比例四舍五入，非空小样本每类至少尝试一条。符合条件的材料不足时，报告记录实际产量和缺口，训练留用章不会用于补足配额。

系统尽量从同一作品的连续整章取材。多章输入的提取预算为正文 tokens 的一半，单章输入可使用整章。窗口外的整章还会与本作者已暴露的文本、上下文及其他留用章核对重复，最终保留的完整章节收录在项目成果包的 `training_reserve.jsonl` 中。成果包还附有扣除三类已选正文后的剩余原文区间。[配额和训练留量](WORKBENCH.md#按作者分配规模与训练原文)

## 输出文件与原文坐标

| 文件 | 内容与用途 |
|---|---|
| `passages.jsonl`、`paragraphs.jsonl`、`sentences.jsonl` | 三类目标的原文在 `text` 中。段落的 `context` 是其所在篇幅或作为背景的正文区间，句子的 `paragraph` 是其所在的完整自然段。 |
| `paragraph_questions.jsonl` | 新建小说项目的独立段落题面，快速预览写入 `pools/paragraph_questions.jsonl`。每行仅有 `sample_id` 和 `masked_context`。盲写只传 `masked_context`，其中原段已替换为 `[MASK]`。作答后按 `sample_id` 在 `paragraphs.jsonl` 中查答案 `text` 和完整背景 `context`。 |
| `source_units.jsonl` | 项目输入中所选作者的完整原章。用条目的 `unit_id` 找到章节，再按 `source_spans` 还原目标。 |
| `tasks.jsonl`、`task_index.jsonl` | 每条获批任务的题面及其对应篇幅。索引含从 1 起算的题面行号 `task_line` 和篇幅编号 `passage_id`。 |
| `remaining_text.jsonl`、`training_reserve.jsonl` | 前者为扣除三类目标后剩余的原文区间，可能含题目上下文。后者为专门留出的整章，已核对与暴露内容的重复。 |
| `manifest.json` | 各文件的记录数、没有获批任务的篇幅编号，以及原文坐标约定。 |

原文坐标从 0 开始，包含起点、排除终点，按 Unicode 字符计数。篇幅压缩段间多余空行后，一条目标可能对应多个区间。按顺序拼接所有区间即可精确恢复它。段落和句子的背景坐标分别在 `context_source_spans` 和 `paragraph_source_spans`。

```python
# chapter 为按照 item["unit_id"] 找到的原始章节。
original = chapter["text"]
assert "".join(original[start:end] for start, end in item["source_spans"]) == item["text"]
```

学术篇幅依据论证构题，小说篇幅依据场景构题。[学术任务协议](tools/argument_aware/README.md) · [小说场景任务设计](fiction_method.md)

## 命令行复现

命令行接受 UTF-8 JSONL，每行一章，六个非空字符串字段为 `scholar_id`、`document_id`、`document_title`、`unit_id`、`unit_title` 和 `text`。章节编号在文件内唯一，各章共用同一作品编号时，作者和书名须一致。[输入样例](examples/studio_sample.zh.jsonl)

在项目根目录先检查随包的中文示例，输出会列出作者、章节数、标题区间数和自然段数。预检只读取文件，无需 E5。

```sh
python -B pipeline.py validate-input --source examples/studio_sample.zh.jsonl
```

用同一份输入运行快速提取。把模型路径换成本机目录，`--author` 取输入中的 `scholar_id`，`--run` 指向一个尚未创建的目录。

```sh
python -B pipeline.py prepare --author "编写组" --source examples/studio_sample.zh.jsonl --run runs/demo --model-path "/path/to/multilingual-e5-small" --genre academic --prompt-language zh
python -B pipeline.py pools --run runs/demo
python -B browse.py --data runs/demo/pools --port 8001
```

用上述中文示例和默认配置试跑，三个候选池各有一条记录，另有两个整章留作训练。打开只读结果页，即可分别查看篇幅、段落和句子，再对照章级原文。

若走逐项审核，在 `prepare` 后运行 `python -B pipeline.py next --run runs/demo`。它会给出下一条阶段命令，或列出待审核 job。按 job 中的提示词审核，将规定的 JSON 写入它指定的 `output_path`，再运行 `next`。重复至生成 `cascade_dataset.zip`。已有运行也用 `next` 查看断点。[可配置审核客户端](review_client.py)

新建 `--genre fiction` 的逐项审核运行时，`select-passages` 完成后，`next` 跳过 `paragraph-jobs`，提示运行 `select-paragraphs`，然后进入 `sentence-jobs`。运行目录里，`remaining_passages.jsonl` 保存未入选的整篇或整章，`paragraph_contexts.jsonl` 单独保存段落题窗口，`audit/paragraph.jsonl` 为空。

界面语言与模型指令语言可分别选择。命令行中 `--genre` 可取 `academic` 或 `fiction`，`--prompt-language` 可取 `zh` 或 `en`。输入、文体、指令语言和代码版本随运行记录保存。要比较配置，请使用不同运行目录。

## 项目结构

| 想查什么 | 从哪里读起 |
|---|---|
| 章级输入、Markdown 标题和原文坐标 | [input_data.py](input_data.py) 解析输入与标题，[source_utils.py](source_utils.py) 定位自然段并还原字符区间。 |
| 篇幅在哪里切开 | [segmenter.py](tools/segmentation_project/segmenter.py) 构造候选切点，[algorithm.py](tools/segmentation_project/algorithm.py) 在 token 约束下选取切点。 |
| 配额、提名、去重与审核轮次 | [sampling.py](sampling.py) 分配配额和训练章，[fiction_sampling.py](fiction_sampling.py) 为小说段落题取上下文和整段，[sentence_utils.py](sentence_utils.py) 识别句界与格式杂质，[pipeline.py](pipeline.py) 生成并校验候选，[incremental.py](incremental.py) 管理段落与句子的审核轮次。 |
| 审核提示词与任务字段 | [中文提示词](prompts/) 和 [英文提示词](prompts/en/) 按阶段和文体组合。语料审核答卷由流水线代码校验。写作任务另有 [学术 JSON Schema](tools/argument_aware/schemas/apt_task_v1_1.schema.json) 和 [小说 JSON Schema](schemas/apt_fiction_task_v1.schema.json)。 |
| 网页、REST API 与写作任务入口 | [workbench_ui.js](workbench_ui.js) 实现用户操作，[workbench.py](workbench.py) 提供本地服务，[workbench_spec.py](workbench_spec.py) 定义 API 契约，[task_stage.py](task_stage.py) 调度两种文体的写作任务。 |

想对照阅读实际派给模型的中英文指令，可在项目根目录运行 `python -B tools/build_prompt_catalog.py --out runs/prompts.html`，用浏览器打开生成的 HTML。回归测试命令为 `python -B -m unittest discover -s tests -v`。
