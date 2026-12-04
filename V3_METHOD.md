# v3.0（2026-11-22）

历史版本记录。当前的配额、训练留量及实际运行规则见 [README.md](README.md)。

## Passage

目标800 E5 tokens，常规600–1000，必要长度例外为500–1200。
例外上下限是本次实施参数，候选标记length_exception并交给边界审核。
原文不足500的章保留原有below_minimum记录。不能安全完整划分的章记录failed及原因。

动态规划继续综合片内语义差异与边界证据，新增偏离800和超出常规范围的代价。
为适应更短篇幅，片内差异按候选原子数归一化，切分代价改为0.15，边界奖励权重0.25，
长度项为2×((tokens−800)/800)²，越出600–1000另按距离/200的平方加罚。
这些权重属于初始实现参数，尚需实际文本审阅校准。

已识别的小节标题映射到清理后坐标，作为候选切口并增加0.5边界证据，最高1。
跨小节合并时仍移除标题并保留来源映射。自然段候选无法形成完整划分时，增加安全句界。
段内切分复用缩写、小数及中文引号处理，不再按字符中点或分号强切。
完整原文切片必须可重建，目标之间保持不重叠。审核仍为基准一。

## Sentence

1. 继续从扣除已选passage与paragraph后的原文位置分批派发，合格去重后补到每作者200条，候选用尽报告缺口。
2. 每个候选依据source_spans及paragraph_source_spans定位，允许同一句文字在段落内重复出现，通过坐标明确目标。每次只遮一个目标，实际生成和审核均使用该完整自然段。
3. `sentence-jobs`先生成`jobs/sentence_probe/`任务，每条候选四个独立槽位。`next`返回缺失任务。四个新上下文agent分别补全，只能看到masked_paragraph、槽位及协议，不包含原句或其他槽位结果。
4. 四个真实结果保存后再运行`sentence-jobs`。格式不合格、生成失败或去掉目标后无上下文，标记失败，熵留空，该轮不可入选。失败响应保留，不以补写或零熵代替。
5. 中文使用显式提供的本地BGE-large-zh-v1.5，CLS池化、L2归一化、余弦距离。最长512 tokens，超长报错，不静默截断。英文默认沿用既有多语言E5。模型只从本地加载。
6. 对四个候选做完全链接层次聚类，在0.05至0.40的八档距离阈值下记录簇与熵。H=−Σpᵢln(pᵢ)/ln(4)。重复结果保留，缺失结果不参与凑齐。仅比较候选，不将原句混入距离矩阵。
7. 新上下文审核者对照上下文、原句及候选，逐句返回Semantic Recoverability、Discourse Function Clarity、Contextual Dependency、Stylistic Freedom四项判断，保留核心命题、功能和证据理由。四项均通过且四个补全有效才能入选。

0.20是参考阈值，尚未经人工校准。低熵可能是共同错误或套话，高熵可能是同义表达。
判定需要区分无效补全、合理语言变化和真正可适配的不同内容或功能，单簇不自动保留。
固定复合篇章功能允许，纯结构提示、无实质内容句子继续排除。
功能等信息用于内部审核，最终句子填空实验的输入仍为正文上下文。

本实现使用现有agent宿主的独立调用，采样参数由宿主控制，保留实际actor与model。
报告中的Qwen3-4B、temperature=0.7、top-p=0.9与max_tokens=128属于原实验配置，
本实现不声称复现其随机采样分布。更换补全模型或嵌入模型后需重新检查阈值。

## 运行

使用现有MSAP解释器，加`-B`。无需安装依赖或下载模型。

```text
PY pipeline.py prepare --author scholar_031 --source source_units.jsonl --run runs/v3_trial --sentence-embedding-path LOCAL_BGE_DIRECTORY
PY pipeline.py next --run runs/v3_trial
```

按AGENTS.md执行返回的阶段或agent任务。中文新运行需在prepare时提供已有BGE目录。
原生补全响应格式如下，candidate_id及input_hash复制对应槽位任务。

```json
{"candidate_id":"槽位ID","input_hash":"输入哈希","text":"一个完整补全句。","status":"ok","actor":"实际独立agent标识","model":"实际型号或native_host_model_unspecified"}
```

运行协议冻结代码、原文、tokenizer、两类审核提示词及盲补全提示词。
补全内容及模型登记保存于results/sentence_probe，矩阵及八档阈值结果缓存于probe_cache，
最终归档包含audit/sentence_probes.jsonl和四项审核记录。修改阈值分析可以复用矩阵，
正式运行策略变更应新建运行。公开仓库只提交程序、提示词、文档和合成测试。

v2.1运行目录与成品继续保留。v3代码对旧协议给出版本不匹配，旧流程可在独立检出v2.1提交后运行。
本次验证使用合成输入与明确标记的合成响应，验证调度、约束和计算，不作为模型质量实验。
