# 篇幅切分工具

此目录的 `segmentation_split_toll` 是上游 Python API 所需文件的原样副本，供本项目直接导入，不安装到 conda 环境。

- 仓库：https://github.com/SPZ2025/segmentation_split_toll
- 固定提交：`7318947431d30add87122b95fa79bc7cd149b15d`
- 版本：1.0.0
- 文件：`__init__.py`、`algorithm.py`、`backend.py`、`segmenter.py`、`profile.json`
- 复用 MSAP 现有依赖和固定修订的本地 E5 缓存；运行时使用 `-B`，禁止下载模型。

`segmentation_project/` 是项目派生版，复用上游E5Backend与原文坐标切片。
v3以800 tokens为目标，常规600–1000，必要例外500–1200，参数位于source_utils.py。
派生算法新增目标长度项、归一化片内代价与小节边界奖励，调整切分代价。
候选细分改为安全完整句界，保护引号与括号，无法完整划分时记录失败。
具体参数见根目录V3_METHOD.md。上游原样副本保留其历史2000–8000范围。
