# 篇幅切分工具的来源

工作台使用 `segmentation_project/` 切分篇幅。它调用随项目提供的 `segmentation_split_toll` 中的 E5 后端，从使用者选择的本地模型目录加载模型。[工作台切分入口](segmentation_project/segmenter.py) · [E5 后端](segmentation_split_toll/backend.py)

`segmentation_split_toll/` 中的五个文件取自上游的同一提交，包括 `__init__.py`、`algorithm.py`、`backend.py`、`segmenter.py` 和 `profile.json`。[上游源码与固定提交](https://github.com/SPZ2025/segmentation_split_toll/tree/7318947431d30add87122b95fa79bc7cd149b15d)

要了解工作台如何依据章内结构、目标长度和语义变化选择切口，请阅读当前的选取方法。篇幅长度常量和切口评分各有对应的实现。[取材与审核](../METHODS.md#取材与审核) · [篇幅长度](../source_utils.py) · [切口评分](segmentation_project/algorithm.py)
