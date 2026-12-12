# 产品和架构

[整体设计与研究方案](research-plan.md)说明目标架构与实验条件。本文记录 0.1 的实现和联调边界。[研发工作包](WORKLIST.md)跟踪交付与未决项。

目标是让 Capstone 能回答某个应用在某个版本下如何定义业务对象、选择数据、处理例外及验证结果。先支持查阅，完成独立复现与业务确认后再允许执行。产品效果以盲测清单准确性、未决项识别和取数成本衡量。

## 责任和信任边界

| 责任方 | 输入和产物 |
|---|---|
| AKG 离线侧 | 经授权的应用与配置，按摘要定位方法和依赖。提取输入、过滤、补值、组装、权限及未覆盖分支，保存对拍证据 |
| AKG 运行侧 | 只交付经审核的知识投影与适配器。0.1 仅安装 Python wheel，无数据库连接、模型、后台服务或独立 MCP |
| Data Gateway | 在现有 MCP 中按注册、发布及授权展示能力，执行只读请求和预算检查。业务应用的行级权限仍需单独证明 |
| Capstone | 根据用户意图选择定义，澄清所需参数，保留未证实项，独立验证结果 |

## 本地研究工作台

`make workbench` 启动独立于运行包的中文查阅与比对界面，默认地址为 `http://127.0.0.1:18789/`。可用 `uv run --locked python -m workbench.server --port 18790` 更换本机端口。仅供单机授权环境使用，不暴露到局域网。界面不访问生产源、不加载 Java 制品，也没有业务签认或直调入口。

- `GET /api/workspace` 返回正式知识卡与合成演练输入。图中的关联表示候选关系，待核问题按主题归类。查阅标记仅存于当前页面内存。
- `POST /api/compare` 接收 `reference` 和 `candidate`，复用 CLI 的比对器。仅接受 JSON 请求体，最大 2 MiB，不读取请求指定的文件路径。输入报告不落盘。下载时由使用者选择授权位置。
- 以等行数差异、独立复现和覆盖不全三组样本核验 `different`、`sample_match`、`inconclusive`。三种结果均不可执行。测试见[工作台回归用例](../tests/test_workbench.py)。

## 交付规则

两仓独立版本和测试。AKG 通过 `akg registration` 生成注册契约 v1。知识内容的规范 JSON 摘要进入工具描述和返回数据，调用方可传 `expected_revision`。摘要用于识别变更。软件发布方仍须验证安装包来源、摘要及批准范围。不得根据用户提供的路径加载运行代码。更换 wheel 需同步生成契约、重启、重新验收。旧版回退也复核授权与依赖。

本期没有自动晋级路径。后续 Logic IR 必须记录单元、版本、分支条件、数据依赖、作用范围和证据引用。仅当实现依据、行为验证、业务签认齐备且应用级权限等价，才可将固定计划和审核过的算子交给网关。在此之前，模拟执行只允许存在于隔离验收中。

原始材料放在仓库外的授权受控目录。提交前核对实际文件清单，不能依赖 Git 忽略规则。禁止将应用 JAR、业务清单和配置提交或打入 wheel。

## 可复验的双仓协作

在平级仓库执行，允许用 GATEWAY 指定网关路径。网关需已安装开发环境。Capstone 仅作为可选调用方，不修改其代码和实例。

```sh
make check
make integration
CAPSTONE_SRC=../capstone/packages/capstone-agent/src make integration
```

脚本将 wheel 安装到临时目录，从网关的隔离解释器加载。测试通过真实 MCP 协议发现知识卡，检查过期修订，使用测试专用的比对工具调用固定的合成清单来源。变更依赖或收窄权限后不得新增取数。指定 CAPSTONE_SRC 时，额外创建随机回环端口和临时凭据，由 Capstone 原有 DataGatewayMcp 完成发现及三次调用。验收后自动关闭。脚本不安装到已部署实例。

0.1 的正式注册清单仅包含 describe_application_knowledge。适配器工厂比对已安装版本与注册清单，拒绝过期注册。测试中的 compare_fixture_inventory 和 read_fixture_inventory 留在 verification，既不随包发布，也不构成业务权限映射。受控读取 v1 由 data-gateway 的 data_gateway.controlled_read 提供，通过 registration v1 使用。两个仓库都不声明对另一个源码目录的运行依赖。
