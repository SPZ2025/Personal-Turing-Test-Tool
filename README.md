# Personal Turing Test

**把一本书做成一组写作题。** 你可以让模型补一句、补一段，也可以只给它一份写作任务。等它交卷，再翻回原文，看看你喜欢的那位作者是怎么写的。

[下载源码](https://github.com/SPZ2025/Personal-Turing-Test-Tool/archive/refs/heads/main.zip) · [快速开始](#快速开始) · [用自己的书](#换成自己的书) · [成果包内容](#成果包内容) · [选取方法](METHODS.md) · [English](README.en.md)

## 先试一道，不用安装

下面这几句出自随附的《周日的阅览室》。我们把工作台选中的一句话遮住了。换你来写，你会怎么解释那个下雨的星期日？

> 试行后第一次复盘，馆员特意翻出一个下雨的星期日来讨论。那天来客最少，新桌旁却坐满了人。
>
> **〔在这里补一句〕**
>
> 若只计算这一天的平均等候时间，似乎该把开门时刻永久提前。但把前后两周按同一时段排开，排队只集中在这一个下午。

<details>
<summary><strong>写好了？展开看原句</strong></summary>

> 门卫说，附近几家店铺因雨早早关门，原本在午休时来馆的学徒一起提早到了。

你也许想到了进来避雨的路人。原文让门卫开口，讲起了附近几家店铺的作息。读到这里，再看下句的“把开门时刻永久提前”，就知道馆员为什么会有这个念头了。

</details>

我们做这个工具时，一直想弄清楚一件事。模型写得很像，前后文帮了它多少？如果只告诉它谁在场、发生了什么，它会让谁开口，又会把哪个细节留给读者去猜？

这款语料工作台帮你准备材料，把每道题和原文对应起来。你可以自己设计盲评，也可以比较不同模型的回答。即使模型一字不差地补出了原句，我们仍要追问，它读懂了线索，记住了原文，还是学会了作者的写法？

![工作台首页。左侧可导入自己的原文，或从三章示例开始。](docs/images/library-zh.png)

## 快速开始

工作台在你的电脑上运行，用浏览器操作。**看示例预览、手动审核都不需要大模型 API 密钥。** 首次安装需要联网，除 Python 依赖外，还会下载约 490 MB 的本地 E5 模型，用来计算文本长度和辅助学术篇幅切分。

安装 [Python 3.10 或更高版本](https://www.python.org/downloads/)（项目测试用 3.11），[下载并解压项目](https://github.com/SPZ2025/Personal-Turing-Test-Tool/archive/refs/heads/main.zip)。找到同时放着 `requirements.txt` 和 `Start-Workbench.cmd` 的文件夹，再展开对应系统的步骤。

<details>
<summary><strong>Windows · 首次安装与启动</strong></summary>

在这个文件夹的地址栏输入 `powershell`，按回车。依次运行下面三行，等一行完成后再运行下一行。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
```

双击 **`Start-Workbench.cmd`**。按上面的方法安装，启动器通常能自动找到环境和模型。若弹窗询问，Python 选 `.venv\Scripts\python.exe` 这个文件，模型选 `models\multilingual-e5-small` 这个文件夹。

浏览器没有自动打开时，复制启动窗口里显示的完整网址。下次直接双击启动文件即可。

</details>

<details>
<summary><strong>macOS 或 Linux · 首次安装与启动</strong></summary>

在项目目录打开终端，依次运行以下命令。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
.venv/bin/python -B workbench.py --model-path models/multilingual-e5-small
```

在浏览器打开终端打印的网址。下次只需在项目目录执行最后一行。如果端口已被占用，在最后一行末尾加上 ` --port 0`，再打开新打印的网址。

</details>

用的时候让启动窗口保持打开。结束时回到窗口按 **Ctrl+C**。默认情况下，原文、进度和阅读备注保存在用户主目录下的 `.apt-bench/workbench`。下次启动后，从「我的项目」继续。

### 自己试一次

想找回上面那句门卫的话，按这条路走。

1. 在右上角选「中文」，点 **「用示例体验」**。已有项目时，点左上角的书本标志回到插画首页。想安静地读一会儿，可以按插画右下角的暂停键。
2. 在「设置项目」里把文体从默认的「学术与论述」改成 **「小说与叙事」**。这份观察手记也可以按叙事性散文来读。
3. 示例已选好 **「候选预览」**。点 **「生成预览」**，不用填密钥或提交判断。
4. 点「浏览候选 → 句子」，在《周日的阅览室》里看工作台挑中了哪一句。这里会直接显示原句，适合自己核对。

想自己试写一段？回到项目总览，点 **「只看题面」**。读到 `[MASK]` 时，想想这里少了什么。写完再点「退出并查看原段」，看看你和原作者在哪里想得一样。

<details>
<summary>展开这道题，直接在这里试一试</summary>

![图书馆观察手记的段落题面。绿色的 MASK 标出需要补写的一段。](docs/images/prompt-zh.png)

写完了？[看看《周日的阅览室》的倒数第二段](examples/upload/chapter-01.zh.txt)。

</details>

这份预览里，篇幅、段落、句子各有一条。三类候选可以取自同一章。想做正式数据集，回到总览点 **「使用此原文创建正式项目」**。

> **正式项目里怎么少了两条？** 这份示例有三章，工作台把其中两章留作训练。如果剩下的一章整篇入选，能用的正文就用完了，段落和句子都会是 0。想同时得到三类材料，可以多导入几篇作品或章节。[了解取材与留用规则](WORKBENCH.md#按作者分配规模与训练原文)

## 换成自己的书

每章或每篇短篇存成一个 UTF-8 的 `.txt` 或 `.md` 文件，文件名会成为章名。每个自然段另起一行。从 PDF 复制的文字，先把同一段里被硬换行拆开的句子接回来。只有一篇时也可以粘贴正文。[看一个 TXT 文件](examples/upload/chapter-01.zh.txt) · [多作品和 JSONL 格式](WORKBENCH.md#要准备什么文件)

在 **「导入原文 → 选择文件」** 里加入同一作者、同一作品的章节，填写书名和作者。核对顺序和正文，点「保存并设置项目」。选 **「正式项目」**，核对文体和审核语言，点「创建项目」。

| 手里的材料 | 工作台怎样选 | 可以拿来做什么 |
|---|---|---|
| 小说、叙事性散文 | 篇幅保留完整短篇或整章。从其余可用正文中取约 800 个 E5 tokens 的片段，随机挖去一个 100–200 tokens 的完整自然段，前后各留至少 100 tokens。段落自动抽取，免审核。 | 补写一段，或者根据人物、行动和各自知道的事重新写一篇。[看码头那封信的例题](fiction_method.md) |
| 学术著作、论述文章 | 在小节内寻找合适的篇幅边界，再从未入选的材料里选段落和句子。 | 补全论证，或围绕同一个问题另写一篇。[看周日阅览室的例题](tools/argument_aware/README.md) |

### 逐项审核

在总览点 **「审核语料」**。篇幅看首尾有没有截断，学术段落看前后能否衔接，句子看它补充了哪个事实、观点或动作。小说项目跳过段落审核。需要更多上下文时，点「在全章中定位」。

读完一章，点「到判断区」填写判断和依据。看到「已填 1/1」时，还差一步。点「到提交区」再点 **「提交本组判断」**，看到「本组已提交」就可以离开了。草稿只在当前标签页临时保留，刷新或关闭会丢失。结果页的个人标记和备注只供回看。

<details>
<summary>查看导入和手动审核的界面</summary>

![导入章节后核对文件顺序、书名和正文。](docs/images/import-zh.png)

![在篇幅边界审核页阅读候选、填写判断和依据。](docs/images/boundary-zh.png)

![在候选预览中对照原句和它所在的自然段。](docs/images/review-zh.png)

</details>

### 篇幅构题

有篇幅入选时，在总览点 **「为全部篇幅构题」**。这一步需要接入模型，或由独立的分析者、构题者和审核者分别提交答卷。只有通过审核的题面才进入成果包。如果没有篇幅入选，工作台会跳过构题，其余材料仍可下载。

### 在别处完成审核或构题

没接模型也可以继续。审核时选「导入答卷」，构题时选「复制材料并导入答卷」。点 **「复制本次要求与材料」**，交给本环节的独立审核者。把返回的 JSON 粘贴到答卷框，按提示核对字段和编号。**这份材料可能带有原文。请人补写段落时，请用「复制题面」。**

### 接入模型

在审核页或构题页选「连接模型」，填入服务商给出的 `/v1` 基础地址或完整 Chat Completions 地址、模型名和所需密钥，核对请求地址，点「保存连接」。配置只保留到本次工作台服务结束。**同一服务的多个标签页共用连接。** 发送前请看执行键旁的接收方。如果另一页改过连接，工作台会停下来请你重新核对。确认后还要再点一次执行。

- **「用模型执行当前环节」** 会把当前材料和要求发给配置的服务，返回的答卷将直接提交。请先确认你愿意把这些原文交给该服务。
- **「连续执行本次构题」** 会逐步发送后续任务，包括修订。保持页面打开，需要时点「本环节后暂停」。

遇到问题时，可以先做[启动检查](WORKBENCH.md#启动工作台)，或查看[模型连接排查](WORKBENCH.md#模型连接排查)。

## 成果包内容

正式项目完成后，点 **「下载项目成果包」**。解压后先看 `manifest.json`，里面有实际数量和未产生获批题面的篇幅编号。`.jsonl` 文件每行一条记录。

**盲写时请把题面单独交给模型。完整 ZIP 里有原文和答案。**

| 想做什么 | 先打开 | 怎么用 |
|---|---|---|
| 让模型补写小说段落 | `paragraph_questions.jsonl` | 新建小说项目提供。只发送 `masked_context`，其中 `[MASK]` 标出缺段。用 `sample_id` 到 `paragraphs.jsonl` 找原段。 |
| 让模型写一篇 | `tasks.jsonl` | 发送获批题面。核对时在 `task_index.jsonl` 查 `task_line`（从 1 起），用 `passage_id` 匹配 `passages.jsonl` 的 `sample_id`。 |
| 读原文、查出处 | `passages.jsonl`、`paragraphs.jsonl`、`sentences.jsonl` | 这些文件含答案。句子题要自己遮住原句。用 `unit_id` 和 `source_spans` 回到 `source_units.jsonl` 核对出处。 |
| 给训练或检索留材料 | `training_reserve.jsonl` | 这里是留用且通过重复检查的整章，可能为空。`remaining_text.jsonl` 是扣除目标正文后的余段，可能包含题目上下文和留用章，两份不要直接拼接。 |

预览页供浏览候选。通过命令行或 [运行包接口](WORKBENCH.md#接口约定) 获取小说预览文件时，题面在 `pools/paragraph_questions.jsonl`。

## 方法与文档

<details>
<summary><strong>为什么有的地方适合切一刀，有的地方要多留几段？</strong></summary>

学术文章里，作者刚提出一个观点，下一段就去讲故事。词汇突然变了，故事却可能正是这个观点最好的例子。我们最初用多语言 E5 比较相邻段落，后来把目光放远一点，比较切口两侧的几段，看看话题的变化能不能延续。

这个做法借鉴了 TextTiling。把切口左右的相似度画成曲线，低于两旁的地方会形成一个“谷”。我们还试过遮掉罗素《哲学问题》的章标题，让程序去找作者在哪里换章。在那次对照使用的参数下，平滑后的谷深比直接看窗口距离找回了更多原章界。

另一个麻烦要把题目摆到一起才看得见。一道题精心遮住的段落，可能完整出现在另一道题的背景里。因此，程序会双向核对段落答案和上下文。正式项目还会排除不同类型目标之间的重叠。预览则允许跨类型复用原文，方便比较同一章能出哪些题。

相关工作包括 [Multilingual E5](https://arxiv.org/abs/2402.05672)、[TextTiling](https://aclanthology.org/J97-1003/)、[向量文本分段](https://arxiv.org/abs/1503.05543)和[离线变点检测](https://arxiv.org/abs/1801.00718)。

</details>

[工作台使用手册](WORKBENCH.md) · [取样、去重与提示词](METHODS.md) · [构题工具](tools/README.md) · [命令行复现](METHODS.md#命令行复现) · [REST API](WORKBENCH.md#接口约定)
