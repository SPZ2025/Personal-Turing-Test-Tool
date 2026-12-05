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

## 启动工作台

工作台在你自己的电脑上运行。在 GitHub 仓库首页选 **Code → Download ZIP**，解压整个项目。首次使用请先完成[安装](#首次安装)。

在 Windows 上，双击解压目录里的 **Start-Workbench.cmd**，标准安装会自动识别 Python 环境和本地 E5 模型。启动器会选一个可用端口，并在浏览器里打开工作台。**上传原文、生成、审阅和导出都在这个页面完成。** 如果浏览器没有自动打开，把启动窗口里显示的完整网址复制到浏览器。使用期间请保持启动窗口开启。

需要 Python 3.10+ 和 [项目依赖](requirements.txt)。工作台支持在其他平台运行，也可以自行指定模型、资料库与端口。

```sh
python -B workbench.py --model-path "/path/to/multilingual-e5-small" --data-dir "./data/workbench" --port 8000
```

从命令行启动时，打开终端打印的网址。上例手动指定了端口 `8000`。使用命令行时也可以暂时省略模型，先试上传和预检，或浏览已有结果。结束使用时，在启动窗口按 Ctrl+C。上传的原文、运行进度和标注保存在本机数据目录中，每个目录同时供一个工作台实例使用。

## 从输入到结果

选择文件或将章节拖入导入区。多次添加的章节会合并在列表中。用「上移」「下移」调整章序，移除选错的文件，再核对预览并保存。审阅时，切换条目后回到同一条可以继续编辑备注。关闭或刷新网页前，请点击「保存备注」。

1. 在「导入原文」载入准备好的材料，查看预览里的章名、章数和正文，再点「保存并选择生成方式」。也可以从首页点「用示例体验」。
2. 在「提取语料」选择作者和文体。选「快速提取」会生成篇幅、段落和句子候选，供你自己挑选。选「逐项审核」会先审篇幅，再审剩余材料里的段落和句子。
3. 点「开始提取」后可以去处理其他作品，到「提取记录」按作品名查找进度。运行中断时，可在进度页从断点继续。
4. 进入「审阅成果」，用篇幅、段落、句子标签切换材料。可以在整章中高亮目标位置，标为保留、待复核或排除，并写备注。「导出我保留的材料」提供可阅读的文稿、结构化记录和对应原文；完整 ZIP 包含本次运行的全部生成材料和批注。
5. 如果选择逐项审核，页面会在需要判断时提供审核表单。审核完成并有入选篇幅后，可以从进度页生成写作任务。小说支持按题面盲写；学术和小说都由独立模型分阶段构题，或导入各环节独立完成的答卷。在构题页面的「设置审核与构题模型」可连接兼容服务，密钥仅存于本次本机服务的内存。可以只执行一步，或保持页面打开连续执行。

## 按作者分配规模与训练原文

新提取按同一份输入内所选作者的 E5 正文 tokens 计算。每 500,000 tokens 对应 40 条篇幅、60 条段落、80 条句子，各类按比例四舍五入；非空小样本每类至少尝试 1 条。程序优先从同一作品的连续整章取材。多章输入的提取预算为总 tokens 的一半；仅一章时允许使用整章。筛选器保持原有长度、上下文、去重和质量要求，并报告不足。快速版的三类候选池可分别挑选；逐项审核版按篇幅、段落、句子先后占用原文。

完成后在「处理进度」查看目标、实际、缺口和留量，点「下载训练留用整章」可取回原文 JSONL 和统计。训练章来自提取窗口外；本作者输入内，与已暴露目标、上下文或自然段出现规范化精确重复的章节会被排除。留量可能低于一半。需要跨作者、跨版本划分训练集，或排查改写和近重复时，仍需在合并资料库时处理。RAG、LoRA 可各自使用这份留用原文；此包没有擅自将两种用途二次划分。早先运行继续使用原来冻结的规则。

## 接口约定

需要试用 API 时，在已启动的工作台左侧展开 **高级工具 → API 调试台**，可以发送请求并查看响应。要从自己的程序调用 API，点击调试台顶部的 **OpenAPI 3.1 JSON**，即可查看各接口的参数和返回格式。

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
| 查阅标注、保存单条结论 | `GET /runs/{id}/annotations` · `PUT /runs/{id}/annotations/{kind}/{item_id}` |
| 获取配额和训练留量 | `GET /runs/{id}/sampling` · `GET /runs/{id}/download?selection=training` |
| 配置本机服务会话的模型 | `GET /model-connection` · `PUT /model-connection` · `DELETE /model-connection` |
| 下载完整成果或已保留材料 | `GET /runs/{id}/download` · `GET /runs/{id}/download?selection=accepted` |

切分请求示例：

```json
{"kind":"corpus","dataset_id":"<上传返回的 id>","author":"author_demo","genre":"academic","mode":"pools","prompt_language":"zh"}
```

构题请求示例：

```json
{"kind":"tasks","parent_run_id":"<已完成的审核版运行 id>","prompt_language":"zh","limit":5,"write":false}
```

创建返回 HTTP 202。状态依次可见 `queued`、`running`、`waiting_review`、`completed`，另有 `failed` 与 `interrupted`。相同创建请求可携带同一 `Idempotency-Key` 安全重试。自愿领取派单后用 `X-Review-Token` 提交；租期过后可重新领取。相同已接受响应可以重放，不同响应会收到冲突。人工标注 PUT 对应一条记录，更新时覆盖该条的上一次结论。

`kind` 可取 `passages`、`paragraphs`、`sentences`，构题运行使用 `tasks` 或小说盲写的 `drafts`。标注正文如 `{"decision":"flag","note":"核对段首指代"}`。常见错误返回 `{"error":{"code":"...","message":"..."}}`。先区分 409（状态冲突）、413（超出上传上限）、415（媒体类型）和 422（输入或审核结果不符合契约）。

## 可选模型服务

在审核页填写服务商提供的地址，或启动时传入 `--endpoint URL --model MODEL_NAME`，密钥可通过 `--key-env YOUR_KEY_VARIABLE` 读取。例如，基础地址 `https://provider.example/models/v1` 会补成 `https://provider.example/models/v1/chat/completions`。如果服务商给出了完整的 Chat Completions 路径，可以直接填入。

在页面上保存远程 HTTP 地址时，需要勾选明文传输确认。通过 `PUT /api/v1/model-connection` 配置时，在该次请求中使用 JSON 布尔值 `"allow_remote_http": true`。使用 HTTPS 或本机回环地址时可省略该字段。「保存连接」只保存本次会话的设置。点击「用模型执行当前环节」才会把该组材料发送到模型服务，并在需要时携带密钥。手工审核和外部答卷也可以直接提交。

本工作台按单机个人使用设计。后台串行执行生成运行，查询和不同运行的审阅可并发。多人公网身份、角色、租户隔离和公网部署不在这一版本的运行配置内。

### 模型连接排查

| 遇到的情况 | 先检查什么 |
|---|---|
| 远程 HTTP 地址保存不了 | 确认协议、主机和端口与服务商给出的一致，密钥填在单独的密钥框。勾选明文传输确认。修改地址后需要重新勾选。 |
| 标题显示「已保存」，服务端还没收到请求 | 保存只登记本次配置。打开待审核的一组材料，点「用模型执行当前环节」。 |
| 点击执行后显示模型请求或答卷出错 | 对照页面预览的请求路径和服务端实际模型名，查看服务端日志是否收到请求。收到请求后，检查鉴权及响应正文。工作台从 `choices[0].message.content` 读取当前派单要求的 JSON；连接失败和答卷格式不符都可能触发这条提示。 |
