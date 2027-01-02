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

**为什么段落题的窗口约为 800 个 tokens？** 我们想让读者既看到前因，也能从后文看到缺段带来的变化。把整段控制在 100–200 个 tokens，一个接近 800 的窗口就能把大部分篇幅留给线索。仅限制总长仍可能抽到紧贴开头的段落，所以两侧还各设了 100 个 tokens 的下限。窗口放宽到 600–1,000，可以顺着自然段收尾。这里的数字是构题时的取舍，尚未验证为所有文体和语言的最优值。

1. **篇幅取材以完整短篇或整章为单位。** 每条入选记录保留全部正文，不设 800 tokens 的切分目标。[篇幅审核](prompts/fiction_boundary.md)只查首尾有无截断、排版损坏或编者说明混入。章节可以承接前文，小说可以留下悬念。做[小说续写](fiction_method.md#小说续写)时，从入选篇章开头连续取前文，余下的原文留作对照。
2. **先取上下文，再抽整段。** 排除训练留用章和已入选的篇章后，程序用固定随机种子在剩余作品和章节间轮转。在同一小节内按原顺序拼接连续的完整自然段，遇到场景分隔符就断开。各窗口互不重叠，长度为 600–1,000 个 E5 tokens，尽量接近 800。这个长度包括要挖去的段落。
3. **每个窗口至多一题，自动入选。** 从窗口内部随机抽取一个 100–200 tokens 的完整自然段，前文、后文各至少 100 tokens。中文和英文都按这套规则抽段，允许对白和代词。没有合格整段就跳过该窗口，不从长段中截取几句补足。段落无需人工或模型审核。句子仍须审核，选句时避开已用的整个段落题窗口。

**先确定哪些窗口可用，再从中抽段。** [小说抽段程序](fiction_sampling.py)先按各段的 token 数规划窗口，优先覆盖尽量多的正文，覆盖量相同时让各窗口长度尽量接近 800。随后按拼接后的实际正文复核长度，用种子 `20261208` 打乱作品、章和窗口的访问次序，在作品和章节间轮转。窗口中已有 `[MASK]`、目标段在窗口内重复出现，或目标与已选材料冲突时，都不能用该组合出题。正式项目导出前会按保存的配置重放抽取并比对结果。

### 学术取材与两种文体的选句

| 类型 | 脚本如何选 | 逐项审核判断什么 |
|---|---|---|
| **学术篇幅** | 目标约 800 个 E5 tokens，偏好 600–1,000，允许 500–1,200。500–1,000 的整章或整节直接成为候选。较长正文先考虑段界，必要时增加完整句界，用 E5 语义信息和动态规划选择切口。 | 只审核边界。开头的指代、转折能否从篇内理解？结尾有没有截断论证或枚举？无法确认边界可用时排除。 |
| **学术段落** | 从未入选的篇幅中选，包括边界未通过、重复或超出配额的篇幅。未形成篇幅候选的正文区间也能提供上下文。目标必须是单行，前后均有正文，100–300 tokens，偏好 100–200。优先完整自然段，其次取同一自然段内连续的完整句。 | 判断观点是否明确，前后能否衔接。每个父文本最多审核 20 个候选，第一条合格就停。 |
| **句子** | 仅在自然段中间选完整原句，每段最多一条。过滤乱码、排版标记和纯结构预告。优先 30–50 tokens，同段候选再按与 40 的距离排序。不同位置出现相同的规范化自然段，也只用一次。 | 阅读句子所在的完整自然段，判断它具体贡献了什么信息。“分为以下三类。”缺少实质内容。以“例如”开头且给出具体例子的原句可保留，连同连接词一起导出。按通过数分批补选。 |

**审核者能看到多少？** [篇幅边界审核任务](pipeline.py)给出候选开头至多 1,000 个字符和结尾至多 900 个字符。学术项目另附小节内切口前后各至多 500 个字符，小说整篇不附相邻章节。这些是字符数，与取材所用的 E5 token 数分开计算。参见[学术边界要求](prompts/cascade_boundary.md)和[小说边界要求](prompts/fiction_boundary.md)。

两种文体都在**送审或导出前**检查段落答案泄露。比较任意两个提名段落时，A 的目标全文不能出现在 B 的背景中，B 的目标全文也不能出现在 A 的背景中。[学术审核重点](prompts/academic.md) · [小说审核重点](prompts/fiction.md)

### 学术篇幅的切口怎样计分

假设两个切口左右的相似度都是 0.70。第一个切口附近的峰值是 0.90 和 0.85，第二个是 0.72 和 0.71。前一个谷深为 0.35，后一个只有 0.03。这个算例用的是平滑后的假设值，用来说明为什么同样的相似度会给出不同的切分依据。

[切分器](tools/segmentation_project/segmenter.py)逐节处理。正文不足 500 个 E5 tokens 时不产生篇幅候选，500–1,000 时整节进入候选。超过 1,000 才比较切法，1,001–1,200 仍有可能整节保留。仅靠段界无法让每篇都满足长度限制时，才加入避开未闭合引号和括号的句界。仍无解就记录 `no_feasible_partition`。程序按原文子串分别计数，不用各段长度相加代替整篇计数。

1. **比较切口两侧。** [本地 E5](tools/segmentation_split_toll/backend.py) 把相邻可切位置之间的文字编码成单位向量。每侧各取两个单元，求两组平均向量的余弦相似度。单元通常是自然段，补入句界时可以短于一段。
2. **量出相对落差。** 对相似度做三点居中平均，边缘只用有效值。从每个位置向左右走到各自最近的峰顶，取两边落差之和。用本节谷深的中位数和绝对中位差（MAD）计算 `E = clip((谷深 − 中位数) / (1.4826 × MAD + 0.000001), −3, 3) / 3`。任一侧凑不足两个单元时，`E = 0`，该处仍可切。
3. **一起选择切口。** [动态规划](tools/segmentation_project/algorithm.py)要求每篇长度 `L` 在 500–1,200 之间。每篇的代价为单元向量到篇内均值的平均平方距离，加上 `2 × ((L − 800) / 800)² + (d / 200)²`。`d` 是 `L` 到区间 [600, 1,000] 的距离，区间内为零。每个内部切口另计 `0.15 − 0.25 × E`。整节总代价最小的划分胜出，同分优先少切。

这里的谷深借鉴了 [Hearst 的 TextTiling](https://aclanthology.org/J97-1003/)。[向量分段研究](https://arxiv.org/abs/1503.05543)和[离线变点检测综述](https://arxiv.org/abs/1801.00718)讨论了如何比较完整划分。上面的窗口宽度、代价权重和长度范围是本项目的设计选择。复算请使用 `segmentation_project`，随包的上游通用分段器另有一套长度和权重。

早期我们曾遮掉罗素《哲学问题》的章标题。在那次单书对照中，平滑谷深比直接比较窗口距离找回了更多章界。仓库仅保留了[当时的定性记录](https://github.com/SPZ2025/Personal-Turing-Test-Tool/blob/f361f846efa8cdde86a1383af71cdcdabf605d41/README.md#我们怎样从一本书里选出实验材料)，缺少完整参数和逐章结果，不能据此估计当前版本的准确率。

### 把三章连起来试一次

平时每章独立输入。这里特意去掉章名，按文件顺序用一个换行连接三章正文，只运行学术切分器，看看它会把哪里当作边界。安装好[本地模型](WORKBENCH.md#首次安装)后，在项目根目录用 Python 运行下面的代码。模型放在别处时，替换 `model_path`。

```python
import json
import sys
from pathlib import Path

sys.path.insert(0, "tools")
from segmentation_project import LargeTextSegmenter

splitter = LargeTextSegmenter(model_path="models/multilingual-e5-small", device="cpu", batch_size=16)
for lang in ("zh", "en"):
    path = Path(f"examples/studio_sample.{lang}.jsonl")
    chapters = [json.loads(line)["text"] for line in path.read_text(encoding="utf-8-sig").splitlines()]
    text = "\n".join(chapters)
    result = splitter.segment(text)
    assert "".join(f.text for f in result.fragments) == text
    print(lang, [len("\n".join(chapters[:i])) + 1 for i in (1, 2)])
    print([(f.start, f.end, f.token_count) for f in result.fragments])
```

下面是随包样例在 CPU 上的实测结果，使用 `intfloat/multilingual-e5-small` 修订 `614241f622f53c4eeff9890bdc4f31cfecc418b3`。位置按拼接后的字符串从 0 起算，章界取下一章首字符的位置。

| 输入 | 两个原章界（字符） | 选中的切口（字符） | 切出的两篇（E5 tokens） |
|---|---|---|---|
| [中文三章](examples/studio_sample.zh.jsonl) | 1,062 和 1,540 | 1,062 | 790 和 906 |
| [英文三章](examples/studio_sample.en.jsonl) | 2,921 和 3,819 | 3,722 | 781 和 559 |

中文恰好保留了第一处章界，英文切在第二处章界之前 97 个字符。两份样例的第二章都短于 500 个 tokens，按原章界切成三篇会违反长度限制。这个例子可以核对正式代码如何处理长度和边界之间的冲突。它没有比较两种算法，也不能用来估计真实书籍的章界找回率。

## 配额与训练留量

每 **50 万个 E5 正文 tokens** 的目标为 **40 篇幅、60 段落、80 句子**。例如 25 万 tokens 对应 20 / 30 / 40。各类按比例四舍五入，非空小样本每类至少尝试一条。符合条件的材料不足时，报告记录实际产量和缺口，训练留用章不会用于补足配额。

系统尽量从同一作品的连续整章取材。多章输入的提取预算为正文 tokens 的一半，单章输入可使用整章。窗口外的整章还会与本作者已暴露的文本、上下文及其他留用章核对重复，最终保留的完整章节收录在项目成果包的 `training_reserve.jsonl` 中。成果包还附有扣除三类已选正文后的剩余原文区间。[配额和训练留量](WORKBENCH.md#按作者分配规模与训练原文)

**为什么不从每章抽一点？** 如果每章都给出过题面或审核材料，想留出一整章做检索对照就很困难。[取材程序](sampling.py)先按各章长度、可用段落和有内部句子的自然段估计供给，比较预算内连续章节能覆盖多少需求，优先照顾最难凑够的一类。估计值只用于规划范围。能否入选还取决于实际切分、去重和相应的审核。

[留用章核对](sampling.py)限于本次取材的同一作者。程序用 Unicode NFKC 规范化、折叠大小写并移除空白。入选目标和导出的完整背景无论多短，都不能完整出现在留用章中。取材范围内的其他原段和额外审核片段至少含 15 个字母或数字（含汉字）才参与这项检查。留用章也不能整章出现在取材章中，整章相同的留用材料只保留一份。

这些规则针对原文位置与可比对的文字。不同题型仍可能共用部分背景，例如一道学术句子题的答案可能出现在另一道段落题的背景中。程序也不检查跨作者复用、语义改写或模型预训练语料。需要严格隔离时，应再按实际发给模型的全部内容核对，或按作品分组。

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

[学术篇幅题](tools/argument_aware/README.md)和[旧版场景写作题](fiction_method.md#场景写作题)使用 `tasks.jsonl`。准备小说续写题时，从 `passages.jsonl` 取完整正文，按[续写规则](fiction_method.md#小说续写)另存前文和原作后文。

### 从一条题面查回原文

用[中文三章](examples/studio_sample.zh.jsonl)在「小说与叙事」下做候选预览。命令行可用下方 `prepare` 命令，改成 `--genre fiction`，为 `prepare` 和 `pools` 指定同一个新目录。示例是为演示流程编写的观察手记。按本地 E5 计数，三章合计 1,696 tokens，取材预算 848，实际取了《周日的阅览室》790 tokens，其余两章共 906 tokens 留用。

1. 在 `pools/paragraph_questions.jsonl` 找到 `CF000001`。用 `sample_id` 到 `pools/paragraphs.jsonl` 取回目标。它来自 `library-zh-1`，原章字符区间为 `[754, 910)`，以“另一张卡片上”开头。把 `masked_context` 里的 `[MASK]` 换回 `text`，应逐字等于 `context`。
2. 在 `pools/sentences.jsonl` 找到门卫说的那句话。它占原章的 `[631, 666)`，恰好落在上一题可见的前文里。预览允许这种跨池复用。若正式项目已把这一章整篇选走，后续两类题就不能再用它。

### 怎样复核一批实验材料

复核时把 **原文 → 候选 → 入选目标 → 获批题面** 分开统计。一个通过边界审核的篇幅仍可能因重复或配额而落选，一个入选篇幅也可能没有获批的写作任务。

| 要核对的决定 | 可以查什么 |
|---|---|
| 用了哪一版书和程序 | 记录作品、版本、译者、清理与分章方式、输入顺序和实际 E5 权重修订。`protocol.json` 保存输入、分词器与相关代码的哈希、文体和提示词等。小说抽段的种子在 `fiction_sampling.seed`。 |
| 哪些章用于取材，缺了多少题 | `sampling_report.json` 中的 `extraction_unit_ids`、`targets`、`selected`、`shortfall` 和 `excluded_reasons`。按作者和题型分别报告实得数，另列留用和因重复排除的章数。 |
| 哪些材料经过审核 | `split_status.jsonl` 记录切分结果。正式运行的 `audit/` 和 `verification.json` 记录审核判断和最终核对结果。小说自动抽段标记为 `semantic_review: unreviewed`。建议记录审核者或所用模型版本，说明复现时沿用原答卷还是重新审核。 |
| 最终给写作者看了什么 | 在项目成果包的 `manifest.json` 核对数量，用 `task_index.jsonl` 匹配导出的写作任务。续写另记篇幅编号和切口。保留实际发送的题面，注明是否提供作者名、范文、检索结果或其他上下文。 |

**文件放在哪里？** 工作台的项目成果包便于核对题面和原文。表中的运行记录请另取正式语料的[单次运行包](WORKBENCH.md#接口约定)（`GET /api/v1/runs/{id}/download`），或查看命令行正式运行的 `cascade_dataset.zip`。公开报告前留意原文、审核摘录和本机路径。

**样本覆盖的范围。** 连续章取材会集中在书的一部分，整段长度和两侧余量也会影响哪类文字能入选。比如大量短对白组成的场景，可能没有一个段落达到 100 tokens。在输入、配置、代码和运行环境相同时，固定种子可以重放抽取，不能让全书每段都有同等机会。比较作者或模型时，建议同时列出入选作品、章节覆盖和各题型长度分布。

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
