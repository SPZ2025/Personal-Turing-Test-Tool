# 本地工作台与 REST API

[English](WORKBENCH.en.md) · [项目指南](README.md)

## 要准备什么文件

**通常只需交付原文。一章一个 UTF-8 的 `.txt` 文件，一篇独立文章也可以直接作为一个文件。** 例如，《阅览室观察手记》有两章，可以交付 `01 周日的阅览室.txt` 和 `02 夜间还书口.txt`。在「导入原文 → 选择文件」一次选中两份，填写作品名「阅览室观察手记」和作者「编写组」。网页会把文件名去掉扩展名后作为章名。每个文件从第一段正文开始，每个自然段另起一行，段间也可留空行。你可以先用[可上传的中文 TXT 样例](examples/upload/chapter-01.zh.txt)试一次。

| 你手上的材料 | 怎样交付 |
|---|---|
| 同一作者、同一作品的一章或多章 | 保存为 UTF-8 的 `.txt`、`.md` 或 `.markdown`，每个文件一章，可多选。章内的小节标题可以用 Markdown 保留。换作品或作者时另行导入。 |
| 一篇文章或一章，正文已复制 | 选「粘贴原文」，填标题、作者并粘贴正文。 |
| Word、PDF、扫描件或 ZIP | 将 Word、PDF 中的正文复制或另存为 UTF-8 文本，扫描件先做文字识别。同段中因版面宽度而产生的硬换行先合并。ZIP 先解压，再选章节文件。 |
| 已有多作者、多作品的章级数据 | 单独上传一个 UTF-8 的 `.jsonl` 或 `.ndjson`。每个物理行写一条章节对象，作者与书名直接从记录中读取。 |

JSONL 的每章需有六个非空字符串字段。`scholar_id` 标识作者，`document_id` 和 `document_title` 标识作品及其名称，`unit_id` 和 `unit_title` 标识章节及其名称，`text` 是整章正文。整份文件里的 `unit_id` 各不相同；同一作品各章使用相同的作品编号、书名和作者。把正文内的换行写为 `\n`，让一个章节对象占一行。[可上传的多章 JSONL 样例](examples/studio_sample.zh.jsonl)

导入后，工作台从原文提取篇幅、段落和句子。要生成写作任务，可在逐项审核完成后使用入选篇幅构题。

## 首次安装

请先安装 Python 3.10 或更高版本，解压项目，在包含 `requirements.txt` 的目录打开终端。下面的命令会为这个项目单独创建 Python 环境，并把切分模型下载到项目的 `models` 文件夹。已有可用环境和模型时，可以直接启动工作台。[Python 下载](https://www.python.org/downloads/) · [E5 模型文件](https://huggingface.co/intfloat/multilingual-e5-small/tree/main)

**Windows（PowerShell）**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
```

双击 `Start-Workbench.cmd`。启动器会自动找到刚安装的 Python 环境和 E5 模型。若提示手动选择，Python 选环境里的 `python.exe` 文件，模型选含 `tokenizer.json` 和权重的目录。

**macOS 或 Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small', allow_patterns=['*.json', '*.model', 'model.safetensors'])"
.venv/bin/python -B workbench.py --model-path models/multilingual-e5-small
```

打开终端打印的网址。环境和模型只需准备一次，之后再次使用时执行最后一行即可。

如果已有环境报错 `'tokenizers.Tokenizer' object has no attribute 'encode'`，请关闭工作台，在更新后的项目目录中重新执行上方对应系统的 `pip install -r requirements.txt` 那一行，再启动工作台。该命令会安装[与取材流程兼容的分词器版本](requirements-core.txt)，无需重新下载 E5 模型。

## 启动工作台

想知道还缺哪一步？Windows 在项目目录的 PowerShell 运行 `.\Start-Workbench.cmd --check`，macOS 或 Linux 运行 `.venv/bin/python -B start_workbench.py --check`。依次检查 Python 和依赖、E5 文件、本地端口或已有会话。看到 `[!]`，先处理它下面那条提示。检查不会启动工作台或运行推理。

Windows 在检查命令后加 `--copy` 可以复制诊断摘要，里面不含私有路径、原文或密钥。使用自定义目录或固定端口时，可在 Python 版检查命令后加 `--model-path 你的模型目录 --port 8000`。端口被占用时，用 `workbench.py --port 0` 自动选一个空闲端口。

工作台在你自己的电脑上运行。在 GitHub 仓库首页选 **Code → Download ZIP**，解压整个项目。首次使用请先完成[安装](#首次安装)。

在 Windows 上，双击解压目录里的 **Start-Workbench.cmd**，标准安装会自动识别 Python 环境和本地 E5 模型。启动器会选一个可用端口，并在浏览器里打开工作台。**上传原文、生成、审阅和导出都在这个页面完成。** 如果浏览器没有自动打开，把启动窗口里显示的完整网址复制到浏览器。使用期间请保持启动窗口开启。

需要 Python 3.10+ 和 [项目依赖](requirements.txt)。工作台支持在其他平台运行，也可以自行指定模型、资料库与端口。

```sh
python -B workbench.py --model-path "/path/to/multilingual-e5-small" --data-dir "./data/workbench" --port 8000
```

从命令行启动时，打开终端打印的网址。上例手动指定了端口 `8000`。使用命令行时也可以暂时省略模型，先试上传和预检，或浏览已有结果。结束使用时，在启动窗口按 Ctrl+C。上传的原文、运行进度和标注保存在本机数据目录中，每个目录同时供一个工作台实例使用。

## 从输入到结果

一次项目处理一份输入中所选作者的原文。项目总览串起取材与构题，离开后从「我的项目」打开同一个项目即可继续。

点左上角的书本标志可以回到插画首页。点击「项目流程」中的任一步，指南会直接定位到相应说明。插画右下角可以暂停或播放，浏览器会记住偏好。若系统已开启「减少动态效果」，页面会自动保持静止。

有项目后，再次打开工作台会优先显示需要你处理的项目。点击「查看原章摘录」可以核对书名和出处，再点「阅读此章」查看完整原文。

| 项目阶段 | 你要做什么 | 什么时候进入下一步 |
|---|---|---|
| 准备原文 | 导入或拖入章节，核对章序、作者和正文，点「保存并设置项目」。选择作者和文体并创建项目。 | 本地 E5 准备好第一组候选后，项目显示待审核。 |
| 审核语料 | 在项目总览点「审核语料」。学术项目依次审核篇幅、段落和句子。新建小说项目在篇幅入选后自动选段，接着审核句子。可以手工判断、用模型执行或提交外部答卷。 | 每次提交一组后继续处理。三类语料选定后，总览显示实际入选数量。 |
| 构建写作任务 | 从总览点「为全部篇幅构题」。[学术篇幅](tools/argument_aware/README.md)先分析论证，[小说场景写作题](fiction_method.md#场景写作题)先分析场景，再构题、审核并按需修订。可以使用模型或导入独立答卷。 | 所有篇幅处理完才可交付。无法形成合格任务的篇幅仍留在篇幅文件里。没有入选篇幅时跳过这一阶段。 |
| 核对与下载 | 在项目总览核对篇幅、段落、句子、任务及训练留用整章五项数量，点「下载项目成果包」。 | 解压后先读 `manifest.json`，再用 `task_index.jsonl` 核对题面与篇幅。 |

手动审核时，一组有多条候选就可以在「跳至本组材料」选择条目，点「定位」跳到该条标题。每条篇幅默认展示完整正文。要核对切口，展开「查看前后文」。要看整章，点「在全章中定位」，读完点「返回本条」继续填写判断和依据。整组填完后点「提交本组判断」。

「到判断区」和「回到阅读处」可以在长文与表单之间跳转。「已填」统计已同时填写判断和依据的条目。点「到提交区」后仍需提交。草稿只在当前标签页临时保留。手填判断、外部答卷和未保存备注有改动时，工作台会请求浏览器在离页前提醒你。部分浏览器可能不弹窗，请以提交回执为准。点击「大字阅读」可以放大正文，浏览器会记住字号偏好。

只想试一试时，在设置页选「候选预览」。之后可以用同一份原文创建正式项目。查看出处时进入材料阅读页，展开「在全章中定位」。窄屏的检索和筛选放在「目录」里。个人标记和备注供回看使用，不会改变审核结果。

做[小说续写](fiction_method.md#小说续写)时，从 `passages.jsonl` 的完整篇章中另选切口，只把开头连续的原文和统一指令交给模型。「为全部篇幅构题」生成的小说场景题可能给出后续情节。

新建的小说项目抽到段落后，预览和正式项目的总览都有「只看题面」。点「复制题面」只复制带 `[MASK]` 的正文。**给写作者发复制出的文字。** 本机网页仍可退出查看答案，完整 ZIP 还含原章。[成果包文件对照](README.md#成果包内容)

未连接模型时，构题页默认显示「复制材料并导入答卷」。先点「复制本次要求与材料」，再请独立审核者根据该环节的要求返回 JSON。页面只示意第一条记录，实际需要包含每个编号。若提示 `results[0].id`，请检查第一条记录的编号。学术构题需另填独立审核者标识和实际模型名。

## 按作者分配规模与训练原文

在小说模式下，同一作者的小说与散文可以一起上传。使用 JSONL 时，可在小说的章记录中加上 `"literary_form": "fiction"`，在散文中加上 `"literary_form": "prose"`。两类正文一起计算配额。取材条件相当时优先覆盖小说，在符合要求的篇幅中先选小说，再用散文补足。段落、句子和训练留用对两者采用相同规则。未标注文体的正文照常参与，不通过篇名猜测文体。只上传散文也可以运行。

新提取按同一份输入内所选作者的 E5 正文 tokens 计算。每 500,000 tokens 对应 40 条篇幅、60 条段落、80 条句子，各类按比例四舍五入；非空小样本每类至少尝试 1 条。程序优先从同一作品的连续整章取材。多章输入的提取预算为总 tokens 的一半；仅一章时允许使用整章。原文不足时报告会列出缺口。快速版的三类候选池可分别挑选；逐项审核版按篇幅、段落、句子先后占用原文。

**新建小说项目时，一篇短篇小说或一章对应一条输入。** 篇幅题使用整条记录的正文。段落题从其余可用原文中抽取，排除训练留用章和入选篇章，每个约 800 个 E5 tokens 的窗口最多挖去一个完整自然段。句子题避开这些窗口。例如，只导入一篇小说且整篇入选，正式项目就没有余下原文可出段落题或句子题。若只想查看同一篇作品的三类候选，可选快速预览。[小说选取规则](METHODS.md#小说与叙事)

最终 ZIP 同时保留以下两种原文。它们有重合，统计剩余文本时应分别使用各自的计量单位。

- **剩余原文区间**保存在 `remaining_text.jsonl`。按章从原文坐标中扣除已入选的篇幅、段落和句子，保留其余含非空白内容的连续区间。一个入选段落前后的背景文字仍可能出现在这里。
- **训练留用整章**保存在 `training_reserve.jsonl`，只取窗口外的完整章节。窗口外章节只要包含任一导出目标或其完整上下文，无论长短都会被排除。被取材章完整包含的外部章节也会排除，留用章之间全文相同的只保留一份。

取材窗口里的其他自然段和送审片段，至少含 15 个汉字、字母或数字才参与比对。单独一行引号、省略号或简短应答不会导致整章落选。系统先做 Unicode NFKC 规范化，忽略大小写和空白，再做精确匹配。标点不计入 15 字门槛，但参与匹配。规则只影响留用章，不删原文，也不改变入选样本。单章项目的留用量可能为零。合并不同作者或版本前还需单独检查跨来源重复。

## 接口约定

需要试用 API 时，点击工作台页脚的 **API 调试台**，可以发送请求并查看响应。要从自己的程序调用 API，点击调试台顶部的 **OpenAPI 3.1 JSON**，即可查看各接口的参数和返回格式。

前缀为 `/api/v1`。上传使用 `Content-Type: application/x-ndjson`，文件内容直接作为请求体；`?name=chapters.jsonl` 是显示名称。其余写入使用 JSON。路径中的样本 ID 应按单个 URL 路径段编码。分页使用 `offset` 和 `limit`（1–100），搜索用 `q`。

| 操作 | 接口 |
|---|---|
| 检查本机服务、模型配置 | `GET /health` |
| 上传、列举、获取数据集 | `POST /datasets` · `GET /datasets` · `GET /datasets/{id}` |
| 列举章节、读取单章原文 | `GET /datasets/{id}/units` · `GET /datasets/{id}/units/{unit_id}` |
| 创建运行、列表、状态、恢复 | `POST /runs` · `GET /runs` · `GET /runs/{id}` · `POST /runs/{id}/resume` |
| 查看待办、读取单项、限时领取 | `GET /runs/{id}/jobs` · `GET /runs/{id}/jobs/{job}` · `POST /runs/{id}/jobs/{job}/claim` |
| 提交结果、调用已配置模型 | `PUT /runs/{id}/jobs/{job}` · `POST /runs/{id}/jobs/{job}/execute` |
| 分页或单条查看结果 | `GET /runs/{id}/results/{kind}` · `GET /runs/{id}/results/{kind}/{item_id}` |
| 在待审核候选的原章定位 | `GET /runs/{id}/jobs/{job}/source?candidate_id=…` |
| 阅读当前篇幅审核组的完整候选正文 | `GET /runs/{id}/jobs/{job}/passages` |
| 只取一条小说段落题面 | `GET /runs/{id}/paragraph-questions?offset=0`，也可改用 `?sample_id=…`。返回 `offset`、`total` 和只含 `masked_context` 的条目列表 `items` |
| 读取所选作者的首章摘录 | `GET /datasets/{id}/excerpt?author=…` |
| 查阅标注、保存单条结论 | `GET /runs/{id}/annotations` · `PUT /runs/{id}/annotations/{kind}/{item_id}` |
| 取材配额与训练留量统计 | `GET /runs/{id}/sampling` |
| 配置本机服务会话的模型 | `GET /model-connection` · `PUT /model-connection` · `DELETE /model-connection` |
| 查看项目阶段、语料与任务计数 | `GET /runs/{id}/delivery` |
| 为同一项目启动或继续全部篇幅的构题 | `POST /runs/{id}/delivery/tasks` |
| 网页下载前核验文件，取得可显示的错误原因 | `POST /runs/{id}/delivery/prepare` |
| 下载项目最终 ZIP | `GET /runs/{id}/delivery/download` |

先向 `POST /runs` 提交正式项目的提取设置。把数据集和作者替换成上传结果中的值。

```json
{"kind":"corpus","dataset_id":"<dataset_id>","author":"<scholar_id>","genre":"academic","mode":"reviewed","prompt_language":"zh"}
```

以返回的取材运行 ID 作为项目 ID。读取 `GET /runs/{id}/delivery` 的 `stage` 来确定下一步。

| `stage` | 程序应执行的操作 |
|---|---|
| `corpus` | 检查取材运行的状态。在 `waiting_review` 时读取并处理它的待办。 |
| `tasks_needed` | 向 `POST /runs/{id}/delivery/tasks` 发送 `{}`。重复调用可复用同一项目中覆盖全部篇幅的构题运行。 |
| `tasks` | 用返回的 `task_run_id` 查看、处理构题待办或恢复中断，之后回到项目状态接口。 |
| `ready` | 调用 `GET /runs/{id}/delivery/download`，将响应体写入 ZIP 文件。 |
| `preview` | 此运行只包含候选池。要下载最终包，使用同一数据集启动 `reviewed` 项目。 |

已有脚本仍可用 `GET /runs/{id}/download` 获取单次运行的底层产物，或用 `selection=accepted` 和 `selection=training` 获取相应子集。面向使用者的完整交付由 `/delivery/download` 提供。

创建返回 HTTP 202。状态依次可见 `queued`、`running`、`waiting_review`、`completed`，另有 `failed` 与 `interrupted`。相同创建请求可携带同一 `Idempotency-Key` 安全重试。自愿领取派单后用 `X-Review-Token` 提交；租期过后可重新领取。相同已接受响应可以重放，不同响应会收到冲突。人工标注 PUT 对应一条记录，更新时覆盖该条的上一次结论。

查询正式项目时，语料运行的 `kind` 可取 `passages`、`paragraphs`、`sentences`，构题运行使用 `tasks`。标注正文如 `{"decision":"flag","note":"核对段首指代"}`。常见错误返回 `{"error":{"code":"...","message":"..."}}`。先区分 409（状态冲突）、413（超出上传上限）、415（媒体类型）和 422（输入或审核结果不符合契约）。

## 可选模型服务

标签页共享本次服务的连接。网页会在单步和连续执行的每次请求中带上连接版本，版本变更时暂停发送。确认新连接并重新载入后，需要再次点击执行。脚本可从 `GET /model-connection` 读取 `destination`、`model` 和 `version`，将该版本作为 `connection_version` 放入执行接口的 JSON 请求体。收到 `409 model_connection_changed` 时先重新核对接收方。旧客户端省略此字段时，服务按当前连接执行。

在审核页选择「连接模型」（连接后显示「使用模型」），打开「设置审核与构题模型」并填写服务商提供的地址。也可以在启动时传入 `--endpoint URL --model MODEL_NAME`，通过 `--key-env YOUR_KEY_VARIABLE` 读取密钥。例如，基础地址 `https://provider.example/models/v1` 会补成 `https://provider.example/models/v1/chat/completions`。如果服务商给出了完整的 Chat Completions 路径，可以直接填入。

在页面上保存远程 HTTP 地址时，需要勾选明文传输确认。通过 `PUT /api/v1/model-connection` 配置时，在该次请求中使用 JSON 布尔值 `"allow_remote_http": true`。使用 HTTPS 或本机回环地址时可省略该字段。「保存连接」只保存本次会话的设置。

「用模型执行当前环节」向服务发送当前任务及所需密钥。「连续执行本次构题」会逐步发送后续任务，包括修订。请保持页面打开，需要停下时点「本环节后暂停」。手工审核和导入答卷均可跳过模型连接。

本工作台按单机个人使用设计。后台串行执行生成运行，查询和不同运行的审阅可并发。多人公网身份、角色、租户隔离和公网部署不在这一版本的运行配置内。

### 模型连接排查

| 遇到的情况 | 先检查什么 |
|---|---|
| 远程 HTTP 地址保存不了 | 确认协议、主机和端口与服务商给出的一致，密钥填在单独的密钥框。勾选明文传输确认。修改地址后需要重新勾选。 |
| 标题显示「已保存」，服务端还没收到请求 | 保存只登记本次配置。打开待审核的一组材料，点「用模型执行当前环节」。 |
| 点击执行后显示模型请求或答卷出错 | 对照页面预览的请求路径和服务端实际模型名，查看服务端日志是否收到请求。收到请求后，检查鉴权及响应正文。工作台从 `choices[0].message.content` 读取当前派单要求的 JSON；连接失败和答卷格式不符都可能触发这条提示。 |
