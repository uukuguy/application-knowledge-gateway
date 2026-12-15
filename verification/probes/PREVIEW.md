# 线路标识筛选算子 · 隔离验证

本包只含一个算子 `select_line_ids_by_voltage`。可直接嵌入已有工具，也可通过独立 stdio MCP 服务核对契约。两种用法共享同一份 Python 源码。算子只处理已提供的行，不访问数据库、网关或服务总线，未授予生产执行权。

## 运行前

从可信构建记录取得整个 ZIP 的 SHA-256 并核对。解压到空目录，按 `SHA256SUMS` 核对文件。包内校验值只能检查一致性。两种用法都无需 JDK 或 AKG 源码。

## 嵌入已有 Python 工具

将核对过的 `akg_line_selector.py` 随调用方一起部署。调用方固定模块摘要，控制输入权限，自行定义对外工具的接口。以下示例在解压目录内用 Python 3.12 标准库即可运行。

```python
import json
from pathlib import Path
from akg_line_selector import select_line_ids_by_voltage

case = json.loads(Path("example.json").read_text(encoding="utf-8"))
args = case["params"]["arguments"]
ids = select_line_ids_by_voltage(args["lines"], args["voltage_kv"])
assert ids == case["structuredContent"]["line_ids"] == ["Z", "X", "Z"]
```

函数逐行校验，返回新列表，输入不合法时抛出 `ValueError`。`expected_revision` 用于下方的 MCP 适配层。

## 独立核对 MCP 接口

在隔离环境准备 Python 3.12 和 `mcp==1.30.0` 及其依赖。包中不含 Python 和依赖。让本地 MCP 客户端以 stdio 子进程启动下列命令。将路径替换为核对过的本地文件。进程通过标准输入输出接收协议消息。

```sh
python -I /绝对路径/line-selector.pyz
```

## 验证调用

用 `tools/list` 核对唯一工具的名称和参数，完整契约见 `tool.json`。把 `example.json` 内的 `params` 对象作为 `tools/call` 参数。将返回的 `structuredContent` 与文件中的同名字段逐项比较。四条合成行中三条匹配 110 kV，期望结果为 `["Z","X","Z"]`。工具保留顺序和重复项。替换 `expected_revision` 后应拒绝调用。

输入至多 256 行，每行只含非空的 `line_id` 和整数 `voltage_kv`。标识最多 128 个字符，不含逗号、分号和控制字符。筛选参数 `voltage_kv` 与每行的电压均使用 32 位整数千伏。电压等级编码需先按同版字典核实和换算。把编码冒充千伏值可能得到数量相同、标识不同的错误结果。

本算子只执行等值筛选和标识投影。调用方负责输入授权、字典换算和显示格式。合成验证未覆盖现场应用、国调接口或业务签认。
