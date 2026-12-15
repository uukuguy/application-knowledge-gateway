# Application Knowledge Gateway 应用级知识网关

[English](README.md) · 简体中文

Application Knowledge Gateway（AKG）帮助智能体解释特定版本的电网业务应用如何将原始数据加工为业务结果。它将业务定义、筛选条件和例外处理关联到实现依据，再用原应用独立留存的输出来核对复现结果。

**工作台首页是[业务知识图谱](http://127.0.0.1:18789/#graph)。** 从 JAR 调用点定位候选 MCP 工具，将工具升格为业务知识单元，再把输入输出映射到数据模型。Logic IR 记录单元的取数、修补、计算组装与源码血缘。知识卡是这份定义的阅读视图。

**研究预览版 0.1.0** 的首个试点 S07 关注一个具体问题。按指定应用在某个业务日采用的口径，甲省向乙省送电的有效通道有哪些？交流线路、断面和直流系统都可能是候选对象。哪些应当纳入、重叠时如何去重，取决于原应用的规则。目前知识卡列出候选对象和待核问题，返回 `executable=false`，不能提供经核准的通道清单。

## 离线体验

在仓库根目录使用 Python 3.12 或更高版本、uv 和 Make。核心包没有第三方运行依赖。示例无需凭据，也无需启动网关。

```sh
make install
uv run akg card S07
uv run akg registration
```

知识卡用中文列出输入、未知项和证据引用。注册命令打印 Data Gateway 的 `describe_application_knowledge` 提供方契约，执行该命令不会安装提供方。

可以比较两份行数相同的合成清单。

```sh
uv run akg compare verification/reference.json verification/changed.json
```

预期**退出码为 1**，状态为 `different`。X1 的状态发生变化，X2 缺失，X3 新增。样本匹配返回 0，无法判定也返回 1，输入无效返回 2。匹配结论仅适用于本次样本。

## 开发部署

执行 `make import-local-config` 导入相邻 Capstone 的私有服务配置，再执行 `make local-dev` 启动常驻 [local-dev 工作台](http://127.0.0.1:18789/#settings)。在「服务配置」中选择网关和模型、恢复缺省或检查服务元数据。本机缺省为**本机联调**和 **deepseek-flash**。

执行 `make dky3-bundle` 准备 **dky3-dev** 离线镜像，无需连接内网。内网缺省为**三区试用**和 **deepseek-v41（8015）**。内网开发工作台使用 HTTP，免登录共享草稿。安装、网关凭据和回退方式见[部署指南](deploy/README.md)。对拍在当前工作台服务端执行，不调用网关或模型。

## 本地工作台

临时源码版与常驻版共用默认端口，请先停止常驻版或另选端口。在仓库根目录运行 `make workbench`，打开 [AKG 工作台](http://127.0.0.1:18789/)。选择 **list_records**，点击「升格为业务单元」，检查合成调用路径，添加字段映射后保存。回到图谱选择模型，可反查引用它的单元。[离线提取工具候选](docs/architecture.md#业务知识图谱)需要 JDK。只导入审核过的候选 JSON，静态候选没有运行绑定。

小图默认四列总览。选择**聚焦脑图**可逐个追踪节点，大图自动使用此视图。每侧每组最多 6 个邻居。选择已映射的模型，按精确字段名和输入或输出方向反查单元。见[合成规模实验](docs/graph-exploration.md)。

使用 `make field-tool` 构建[异地 JAR 扫描工具](docs/offline-discovery.md)。从图谱中打开已导入的候选，选择**表达式 AST** 核对返回值、取数参数和未恢复路径。附加证据需显式启用。静态关联与模型建议不授予执行权。

四类合成 GOAS 计算支持[独立 Java 导出](docs/graph-exploration.md#独立业务程序与取数适配)，业务逻辑与 SDK 适配分离。准备好 GOAS 草稿后运行 `make verify-independent-mcp`，将独立回放和 MCP 调用与原合成应用对照。尚未验证现场总线。 用同一组草稿运行 `make verify-tool-release` 可演练换版、回退和撤销。[P10 客户端验证](docs/tool-release-verification.md)单独使用合成服务，线路筛选仍缺量测与额定值映射依据。

运行 `make verify-goas-gateway` 可复验[线路窗口增强实验](docs/tool-release-verification.md#线路窗口增强实验)，通过隔离网关统计合成返回记录数。两份现场回放均为空，完整性未知。

[运行时实验](verification/probes/README.md)覆盖合成应用的十个入口。进入**证据核验**可查看读取路径、分支与回调实参。从图谱打开[蒸馏结果](docs/graph-exploration.md#蒸馏结果与工具修订)，按工具修订查看来源及其余单元未提取的原因。只有独立核对过的线路筛选逻辑生成了隔离 MCP 预览。该算子使用调用方提供的行，无生产执行权。

在[业务单元设计](http://127.0.0.1:18789/#studio)中，可从空白单元、S07 副本或 **DEMO-01** 合成示例开始。通过表单或 JSON 编辑业务问题、数据源、证据和规则，预览后保存，随后从「草稿库」重新打开。草稿由本部署使用者共享，只填写获准共享的内容。

打开 **DEMO-01** 后进入**执行测试**，用合成 JSON 输入试运行当前草稿，展开判定依据可查看各条件。示例的四条用例均符合预期。将第二条规则从「纳入」改为「排除」，重新运行可看到一项差异。切换草稿或刷新后清除用例和结果。导出的报告包含输入。草稿不能覆盖正式 S07，也不能调用业务工具。

[通道候选关系](http://127.0.0.1:18789/#s07)展示 S07 候选表、业务问题和待核规则。点击节点查阅详情，按 Ctrl K 或 ⌘ K 搜索，也可导出知识卡。证据清单的勾选仅表示本次已查阅，刷新后清除，不授予执行权限。

进入**样本对拍**，选择内置演练或两份获准使用的本地 [S07 快照](docs/s07.md)（JSON 合计不超过 2 MiB）。服务仅绑定本机回环地址，在内存中比对。导出报告含字段值，请保存在授权目录。按 Ctrl+C 停止服务。工作台从源码运行，不进入 wheel，无需网关或 JDK。

## 项目分工

- **AKG** 离线分析获准使用的 Java 制品。研究方案以版本化的业务逻辑中间表示 Logic IR 关联取数与结果加工。先交付知识卡，业务直调还需通过独立对拍、权限等价核验和业务签认。
- **Data Gateway** 在试点中通过现有 MCP 入口加载 AKG 提供方，负责只读访问、预算和证据。双方已使用合成数据在隔离环境联调。
- **Capstone** 选择定义、澄清歧义并复核结果。应用知识能否减少探索成本仍需实验验证。

原始应用制品、凭据、生产配置、现场样本和原始对拍报告只放在仓库外的授权环境。wheel 仅交付轻量 Python 运行包。

## 研发验证

| 命令 | 用途 |
| --- | --- |
| `make status` | 检查工作包记录，显示当前工作包和下一项实验。 |
| `make check` | 运行核心与合成演练测试，构建 wheel。 |
| `make test-analyzer` | 编译并检查合成 Java 示例，需要含 `javac` 与 `javap` 的 JDK。 |
| `make check-goas` / `make test-queries` | 验证[五包应用](verification/goas/README.md)和[查询变体](verification/queries/README.md)的合成对照。 |
| `make verify-sets-goas` | 对照 Java 验证[多路集合筛选](verification/goas/README.md#多路集合与命名范围)的 32 项合成输入。业务名称和现场签认仍需核实。 |
| `make verify-states-goas` | 对照六个返回的 109 组去重合成输入。[状态码](verification/goas/README.md#状态分支与逐键写入)需要同版合成码表，不授予现场执行权。 |
| `make verify-functions-goas` | 对照 Java 复算[三个合成处理流程](verification/goas/README.md#动态函数与列角色)，各 12 组输入。可在 AST 定位回调。量纲和列序只适用于合成样本。 |
| `make test-probes` / `make probe-fixture` / `make distill-operator` | 用固定合成 Java 程序核对恢复逻辑。构建含 MCP 契约和已验证示例的[单算子验证包](verification/probes/README.md#单算子验证包)。构建需要 JDK 25，直接导入只用 Python 3.12 标准库。可用 `mcp==1.30.0` 通过 stdio 核对同一实现。 |
| `make inspect-reads REPORT=… PACKAGE=… SHA=…` | 不提供行契约或指标字典，重放[取数列及其用途](docs/offline-discovery.md#从取数方法定位匿名列)。在图谱或 AST [按位置反查](docs/graph-exploration.md#取数列与调用链)。 |
| `make verify-field-alignment` / `make probe-fields-local LIMIT=12` | [两批核对列序](verification/probes/README.md#从匿名列核对目录投影)。第一条只运行固定合成 Java，第二条沿用上行三个参数，用本地历史后端构造同源对照。均不确认现场字段或生成工具。 |
| `make discover-reviewed OUT=…` | 用 local-dev 所选模型执行[合成 GOAS 发现](verification/probes/README.md#无人工列契约的发现入库)。指定仓库外新目录，加 `REPLAY=1` 可离线复用审计。只写隔离草稿库。 |
| `make verify-logic-evidence` / `make inspect-graph-groups DRAFT_DIR=…` | [验证 Logic IR 累计证据和图谱可逆分组](verification/probes/README.md#累计证据与发现分级)。前者运行固定合成 Java，后者只读本机草稿快照。 |
| `make prepare-position-trial` / `make compare-position-inference` | 用八组相同的合成 Java 结果[对照三次遮蔽推断](verification/probes/README.md#遮蔽列序推断与参照冲突)。仅改变参照中的标识与值的配对，业务解释随之改变，字段映射保持待核。 |
| `make probe-operator-local LIMIT=12` | [直接调用 Python 函数](verification/probes/README.md#仅用后端和计算函数)，在同一进程使用两个获准的 SQLite 后端，按字典反查电压编码核对标识顺序。无需 JVM、网关或 MCP 调用。可指定 `BACKEND_RELEASE` 发行目录和 `EXPECTED_CHECK` [复跑图谱摘要](verification/probes/README.md#用图谱摘要复跑)。 |
| `make probe-local` / `make compare-probe-sources` | 直接从获准的本地 SQLite 后端限量取样，用替代线路标识逐项对照五处合成实现和一个算子。可选的对照命令再经本机网关读取相同投影。 |
| `make prepare-runtime-evidence` / `make compare-runtime-inference` | [遮蔽对照](verification/probes/README.md#遮蔽推断与运行证据)核对有无合成运行摘要的两次推断。调用模型需单独执行，结果不授予执行权。 |
| `make verify-argument-links` | 用 16 组合成输入和两个断键反例核对[不同实参之间的对象归属](verification/probes/README.md#不同实参之间的对象归属)。 |
| `make verify-decisions` | 把[阈值和短路路径](verification/probes/README.md#短路顺序和阈值归属)绑定到对应实参，核对四版合成程序的 238 组结果。 |
| `make verify-thresholds` | 由表达式和字段绑定生成[边界反例](verification/probes/README.md#从比较式生成反例)，用四版合成 Java 核对结果与分支方向。 |
| `make verify-operator-boundary` | 核对[拼接前的有序标识](verification/probes/README.md#算子边界与同文异值)，检出三组文本相同、列表不同的反例。 |
| `make verify-operator-coverage SCANS=… [HOLDOUT=…]` | 用固定合成 JVM 和同一隔离 MCP 算子[按候选修订核对证据](verification/probes/README.md#按候选修订核对合成运行证据)。指定留出组时分别核对两侧，不执行交付的应用。 |
| `make compare-operator-scans SCANS=… [HOLDOUT=…]` | [跨包重放与比较](docs/offline-discovery.md#跨包比较算子定义)，标出绑定冲突。可在不查工具模板的情况下提出重复定义，再[留出调用类复核](docs/offline-discovery.md#留出调用类复核)。只读。 |
| `make verify-predicate-use` | [核对调用方如何使用集合](verification/probes/README.md#调用方只用非空标记时)，检验首行命中后提前结束漏掉的错误，以及同一合成列在不同实参中的整数范围。 |
| `make screen-predicates` / `make verify-predicates` | [从集合处理中提取数值判定](verification/probes/README.md#从集合处理中提取数值判定)，核对参照缺失、乘法溢出和同一比例的不同 JVM 结果。只做合成验证，不注册工具。 |
| `make screen-operators` / `make verify-operator-reuse` | 用原包和合成字段[筛选可复用逻辑](verification/probes/README.md#跨入口复用与反例)。另用 [Stream 和普通循环](verification/probes/README.md#普通循环与同一算子)及反例核对同一算子。扫描循环用 `make field-scan ORDERED_ROWS=1`。 |
| `make test-s07-intake` / `make check-s07-intake` | [离线核对 S07 登记](docs/s07.md#登记与双包核对)，比对制品、可见范围、调用位置与两份清单。留出集只登记范围。 |
| `make check-dispatch-trace` | [按双包逐帧核对观察记录](docs/offline-discovery.md#逐次核对注入路径)，保留重载与递归位置，去重并识别同一观察的冲突。缺栈保留待核。 |
| `make test-dispatch` | [核对注入接口的待核路径](docs/offline-discovery.md#注入接口的待核路径)，区分返回值相同的不同总线重载和本地实现。推测不写入显式调用报告。 |
| `make review-sdk-scope` / `make propose-anchors` | [从两份扫描提出总线签名](docs/offline-discovery.md#从双包提出锚点)，核对清单缩小时丢失的入口和取数路径。是否为取数方法需另核。 |
| `make compare-bus-anchors` / `make test-bus-probe` / `make check-bus-read` | [核对应用与 SDK 签名](verification/probes/README.md#国调接口和返回值核对)，直接对独立发行后端做合成应答验证。现场脚本离线检查已有授权证据。 |
| `make snapshot-catalog` / `make compare-catalog` | 用获准的 local-dev 元数据[核对实际读列](docs/offline-discovery.md#独立目录核对)。同名列与编码引用仍待核。仅采集步骤使用目录 MCP。 |
| `make derive-logic REPORT=…` / `make compare-logic BEFORE=… AFTER=…` | [派生待核规则并比较版本](docs/offline-discovery.md#从报告派生-logic-ir)。进入**证据核验**查看覆盖和缺口。 |
| `make integration` | 在相邻 Data Gateway 的开发环境中验证 wheel，可用 `GATEWAY` 指定路径。 |

继续阅读[整体设计与研究方案](docs/research-plan.md)、[架构与联调](docs/architecture.md)、[S07 取证协议](docs/s07.md)和[研发工作包](docs/WORKLIST.md)。仓库协作规则见 [AGENTS.md](AGENTS.md)。
