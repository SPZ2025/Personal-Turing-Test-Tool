# 学术任务分支

[English guide](README.en.md)

本目录随语料流水线分发原 Argument-Aware v1.1 引擎、方法、提示词和 JSON Schema。最终 Task 含 schema_version、writing_goal、central_question、argumentative_throughline、conceptual_scope、constraints。详细字段解释见[方法规范](methodology.md)。

在主项目目录执行。RUN 指已完成的语料目录，TASK_RUN 指新的任务工作目录。原文通过同一目录的 source_units.jsonl 和 source_spans 回取校验，tokenizer 路径从语料协议读取。

```sh
python pipeline.py tasks init --corpus-run RUN --run TASK_RUN --limit 5 --prompt-language zh
python pipeline.py tasks next --run TASK_RUN
python pipeline.py tasks submit --run TASK_RUN --job J000001 --response RESPONSE.json --actor ACTOR --model MODEL
python pipeline.py tasks next --run TASK_RUN
python pipeline.py tasks export --run TASK_RUN
```

按 next 返回的 job 派发独立分析、构题、审核或修订，模型写回 job_id、input_hash、result。各阶段的执行身份和实际模型名由 submit 登记。全部处理完后，export 写出 outputs/tasks.jsonl 和 private/task_index.jsonl。审核不合格样本另记。分析者根据中心问题和可由原文支持的论证关系判断资格。各长度的输入遵循同一语义标准。已有成品可以通过 --source FILE --genre academic --tokenizer PATH 初始化。

`--prompt-language zh` 或 `--prompt-language en` 选择分析、构题、审核和修订的指令语言。论证图描述和最终任务沿用原文语言。证据短引逐字取自原文，JSON 字段名、枚举值和 `apt_task_v1_1` 版本值固定。初始化会把所选提示词及其文件哈希写入运行目录。后续 next、submit 和 export 沿用该目录的协议，切换语言需新建目录。既有 v1.1 运行沿用已冻结的英文提示词。

直接运行内置引擎时，可以从主项目目录执行以下命令。此入口默认使用英文提示词。

```sh
python -B tools/argument_aware/pipeline.py init --source passages.jsonl --run TASK_RUN --tokenizer /path/to/tokenizer.json --prompt-language en
```

也可通过 `APT_E5_MODEL_PATH` 指定本地 multilingual-e5-small 模型目录。独立入口在未指定路径时读取本地 Hugging Face 缓存中的 main 版本或唯一已缓存版本；有多个版本且无法确定 main 时，需显式提供 tokenizer 路径。
