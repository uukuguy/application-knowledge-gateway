# Application Knowledge Gateway

把已有应用的业务定义、数据依赖和验证依据交给智能体复用。首个业务单元 S07「获取省间通道」目前提供可检索的候选对象和证据缺口。未确认生产规则，不能返回有效通道清单。

## 本地使用

Python 3.12 及以上，使用 uv。核心包无第三方运行依赖。

```sh
make install
uv run akg card S07
uv run akg registration
uv run akg compare verification/reference.json verification/changed.json
```

最后一条命令预期报告 3 项差异并返回退出码 1。仅样本匹配时返回 0，参数或输入结构错误返回 2。输出含比较字段值，应保存在授权环境内。

`make check` 独立测试和构建。跨仓验证见[协作约定](docs/architecture.md)。[S07 资料与对拍](docs/s07.md)说明证据要求。[工作包](docs/WORKLIST.md)记录验收边界。

`make test-analyzer` 单独验证 JDK 离线分析。扫描入口和局限见 [S07 调用点定位](docs/s07.md#离线定位调用点)。`make integration` 在临时环境验证 wheel 与网关的兼容性。
