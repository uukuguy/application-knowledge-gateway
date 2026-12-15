# 产品和架构

[整体设计与研究方案](research-plan.md)说明目标架构与实验条件。本文记录 0.1 的实现和联调边界。[研发工作包](WORKLIST.md)跟踪交付与未决项。

[独立业务程序与取数适配](graph-exploration.md#独立业务程序与取数适配)已在 GOAS 合成工程中分离。[总线访问服务契约](bus-access-service.md)规定分工和验收条件。[独立程序换版与 P10 离线验收](tool-release-verification.md)覆盖合成客户端和模拟服务，真实应用映射与生产发布仍待验证。[工作台逐路核对](tool-release-verification.md#工作台逐路核对)基于固定的合成契约与计算表达式，只读结果随设计 JSON 导出。

目标是让 Capstone 能回答某个应用在某个版本下如何定义业务对象、选择数据、处理例外及验证结果。先支持查阅，完成独立复现与业务确认后再允许执行。产品效果以盲测清单准确性、未决项识别和取数成本衡量。

## 责任和信任边界

| 责任方 | 输入和产物 |
|---|---|
| AKG 离线侧 | 经授权的应用与配置，按摘要定位方法和依赖。提取输入、过滤、补值、组装、权限及未覆盖分支，保存对拍证据 |
| AKG 运行侧 | 只交付经审核的知识投影与适配器。0.1 仅安装 Python wheel，无数据库连接、模型、后台服务或独立 MCP |
| Data Gateway | 在现有 MCP 中按注册、发布及授权展示能力，执行只读请求和预算检查。业务应用的行级权限仍需单独证明 |
| Capstone | 根据用户意图选择定义，澄清所需参数，保留未证实项，独立验证结果 |

[异地扫描与入库](offline-discovery.md)分现场与 AKG 两端。独立 pyz 仅导出调用元数据，接收端按显式总线签名重建候选并关联算子，在部署草稿库按修订归档静态证据。[注入接口](offline-discovery.md#注入接口的待核路径)的候选实现与显式边分开。已有运行栈时可[逐项核对](offline-discovery.md#逐次核对注入路径)。草稿和建议不进入正式注册清单。

[取数列视图](graph-exploration.md#取数列与调用链)与[离线识别](offline-discovery.md#从取数方法定位匿名列)共用只读投影。按扫描版本、取数方法、调用位置和列号展示静态用途。核对列与目录的[样本实验](../verification/probes/README.md#从匿名列核对目录投影)在验证进程内运行。历史同源输入不作为单元命名、字段映射或工具发布的依据。[遮蔽列序实验](../verification/probes/README.md#遮蔽列序推断与参照冲突)单独使用合成两批样本，按同一取数方法和调用位置向模型提供条件列及输出列候选。冲突在隔离图谱标注，保留各自推断审计。

[运行时对照](../verification/probes/README.md)位于验证目录。仅在独立进程中运行固定合成标靶和观察副本，按字节码位置复核逻辑。local-dev 可以直接使用两个本地只读后端，网关对照单独选择。工作台读取已核对的摘要，没有运行标靶或任意 JAR 的接口。[单算子验证包](../verification/probes/README.md#单算子验证包)只交付经过筛选、独立实现和反例验证的计算。复用时还需检查[调用方如何消费结果](../verification/probes/README.md#调用方只用非空标记时)，特别是前后实参、后续行和同一读列的不同类型约束。已有 Python 工具可直接导入标准库模块，隔离 stdio 服务用同一源码复核 MCP 契约。生产取数仍归 Data Gateway。

[跨包复核](offline-discovery.md#留出调用类复核)先从调用链、表达式和同版目录中提出重复的计算定义，可用另一批调用类检验。这个步骤不加载 MCP 模板。运行核验再对照已支持的实现与各自的来源修订。重复的静态定义可以没有对应工具，多个入口也可以共用同一个算子。

## 开发环境与服务配置

工作台提供 local-dev 和 dky3-dev 两种独立开发部署。环境、私有配置、服务选择与回退见[部署说明](../deploy/README.md)。服务配置页仅展示经筛选的元数据。连接检查不调用业务工具或模型生成。工作台镜像和网关加载的正式 wheel 分别交付。

[模型推断](offline-discovery.md#akg-的模型推断)由接收端 CLI 显式触发，复用部署的模型选择。必须提供数据目录，按调用链分层传递已识别的候选单元及其不确定项，可补充简述、手册摘录或同报告的已命名单元。模型依据、未知项和引用随待审草稿保存，目录提示不自动变为字段映射。

[状态分支](offline-discovery.md#状态分支和码表)把获准码表的位置与条件及辅助方法实参对应，标题初筛按操作和引用范围复核。不能从静态表达式推断执行次数。

### 按阶段配置双模型（待实现）

AKG 计划支持单模型和双模型两种运行方式。默认沿用部署选定的单模型。启用双模型时，从当前部署可用的模型配置中选择两项，按阶段指定由哪一项执行。未指定的阶段沿用默认模型。dky3-dev 保持内网运行，当前默认 DeepSeek-v41。

根据[三区双模型对照](../verification/national/README.md#三区双模型对照)，建议先验证以下分工。现有实验分别运行了两个模型，同一任务内跨模型传递结果仍待验证。

| 推断阶段 | 建议模型 |
| --- | --- |
| 初步逻辑解释、公式归纳、业务单元判重 | Qwen4-35B-A3B（8016） |
| 对象和指标发现、运行时补证复核、算子边界初审与复核 | DeepSeek-v41（8015） |

执行前固定各阶段的模型配置及修订。逐阶段记录实际模型、输入和响应摘要、上游审计引用、耗时与重试。图谱可追溯每个判断的来源。模型不可用时显式报告失败，保留已完成的证据，避免静默换模或跨网调用。

验收时用同一 GOAS 扫描、目录和观测对照双模型与单模型全链路。比较端到端耗时、Logic IR 完整度、对象和指标漏报、误报及算子冗余，核对混合审计能否断网复现。

## 本地研究工作台

[多路集合](offline-discovery.md#多路集合与范围核对)按筛选、检索和返回区分字段角色。多源标题冲突只复核一次，未采用的名称不向上层传递。核验页将标题初筛、合成对拍和现场口径分开。

业务单元设计的[表达式 AST](offline-discovery.md#表达式-ast)与分层推断复用局部树。草稿详情按原始导入关系派生只读证据。启用[参数化查询](offline-discovery.md#参数化查询)时显示入口实参、取数条件及目录对应，按使用字段反查。[操作数追踪](offline-discovery.md#操作数来源与人工字段意见)核对列表列号、关联键、守卫和候选总线路径。显式导出的字段意见可供同报告同目录推测复用。人工选择的疑点写入业务定义，独立于可试运行的 Logic IR 规则。

`make workbench` 启动独立于运行包的中文图谱、单元设计与比对工作台，默认地址为 `http://127.0.0.1:18789/`。可用 `uv run --locked python -m workbench.server --port 18790` 更换本机端口。源码模式仅供单机授权环境使用。界面不访问生产源、不加载 Java 制品，也没有业务签认或直调入口。

- `GET /api/workspace` 返回正式知识卡与合成演练输入。S07 试点页中的关联表示候选关系，待核问题按主题归类。查阅标记仅存于当前页面内存。
- `POST /api/compare` 接收 `reference` 和 `candidate`，复用 CLI 的比对器。仅接受 JSON 请求体，最大 2 MiB，不读取请求指定的文件路径。输入报告不落盘。下载时由使用者选择授权位置。
- 以等行数差异、独立复现和覆盖不全三组样本核验 `different`、`sample_match`、`inconclusive`。三种结果均不可执行。测试见[工作台回归用例](../tests/test_workbench.py)。

### 业务知识图谱

首页 `#graph` 按 JAR 制品、算子与调用、业务知识单元和数据模型展示依赖。[计算候选与跨包来源](graph-exploration.md#跨包调用与计算候选)只读投影，候选不计入已有独立回执的算子。四类节点各有独立目录，共用同一张图。选择节点高亮上下游，可筛选合成示例、知识契约和已保存草稿。节点下方列出直接关联与字段方向。单元内部的 Logic IR 提供取数规约、修补规约、计算组装、规则、模型映射与工具血缘，知识卡预览从这份定义生成。

工作台与四类目录通过 `POST /api/graph/view` 读取分页投影。小图提供总览，大图聚焦直接关联，模型可按字段和输入输出方向反查。见[操作与规模对照](graph-exploration.md)。

**离线提取**在有 JDK 的授权环境中运行。以下命令仅在临时目录编译合成源码。核对生成内容后，可用首页的「导入工具候选」选择 JSON。切勿把现场签名和制品带出其授权范围。

```sh
umask 077
out=$(mktemp -d)
uv run --locked python -m verification.tool_example > "$out/candidate.json"
echo "$out/candidate.json"
```

对已获授权的单个归档，使用经确认的总线锚点、业务入口完整签名和人工指定的工具标识。先按 [S07 离线实验](s07.md)核实路径与覆盖范围。原始扫描报告留在离线侧。

```sh
uv run --locked python -m analyzer.candidate "${AKG_JAR:?}" \
  --anchor "${AKG_ANCHOR:?}" --entry "${AKG_ENTRY:?}" \
  --provider "${AKG_PROVIDER:?}" --name "${AKG_TOOL:?}" > "${AKG_PROPOSAL:?}"
```

[候选生成器](../analyzer/candidate.py)在扫描覆盖范围内只接受一条可连通到锚点的路径。缺边或同一方法有多个可选调用点时停止。候选包含签名、字节码偏移、类和制品摘要、跳过项数量。路径摘要用于检查内容一致性，不能证明来源真实性。工作台不接收 JAR，不反射加载代码，不根据方法名猜业务逻辑。候选还缺契约参数、运行绑定及发布审核。

| 接口 | 行为 |
| --- | --- |
| `POST /api/tool-candidate` | 校验 `akg.tool-candidate/1` 的路径连续性和摘要，只接受不可执行候选。校验后在编辑器创建未保存的单元 |
| `GET /api/tool-example` | 返回由[公开合成路径](../verification/tool-candidate.json)与手工标注组成的 LAB-01，供复制研究 |
| `GET /api/graph` | [按请求生成图谱](../workbench/graph.py)，合并本地注册契约、公开演示及当前部署草稿。无实时网关发现。只读，不发布工具 |

[蒸馏结果](graph-exploration.md#蒸馏结果与工具修订)只统计匹配到隔离 MCP 回执的算子。图谱与资产目录保留静态调用和契约，均可查看未提取的单元及原因。

制品按 SHA-256 合并。工具按提供方、名称、修订与路径信息识别。手工映射按限定模型名共享，记录字段和输入输出方向。待核候选表按单元隔离，使用虚线。草稿以持久 ID 独立存在，保存后重新进入图谱即更新。线上可见性和执行权不受图谱操作影响。

**合成对照**以 `verification/java/Example.java` 为输入，显式链为 `list → load → rows → query(String)`。LAB-01 的工具名及 `fixture.Record.value` 映射是演示标注。S07 来自本地知识契约，未关联示例 JAR。空草稿库显示 9 个节点和 7 条关系。Chrome 导入相同候选，添加 `fixture.Record.value → name` 并保存后，显示 10 个节点和 9 条关系，反查模型得到两个单元。未提取真实 SQL、总线实现或业务分支。复核见[图谱用例](../tests/test_graph.py)与[分析器用例](../verification/test_analyzer.py)。

### 知识卡构建与执行测试

在「业务单元设计」新建空白单元、复制只读 S07 或使用 DEMO-01 合成示例。表单和 JSON 编辑同一份草稿，预览展示业务定义、按序规则、候选表、来源与待核问题。规则依据可记录证据引用或待验证假设。静态工具候选可带入源码血缘，其余业务含义由分析员补充。S07 副本不携带合成规则。

| 接口 | 行为 |
| --- | --- |
| `POST /api/validate` | 校验草稿的 `knowledge` 与 `logic_ir`（工作台内部格式 `akg.logic-ir/1`）。旧版顶层 `rules` 可读取，编辑器在下次保存时转入 `logic_ir.rules`。固定知识模式、结构版本和六项取证要求。业务编号、版本和名称必填。草稿最大 128 KiB |
| `GET /api/drafts`、`GET /api/drafts/<id>` | 读取部署内草稿摘要列表、指定草稿及内容修订 |
| `POST /api/drafts` | 提交 `document`、`id` 和 `revision`，后两者同为 null 时新建。更新须匹配现有摘要，冲突返回 409。每份草稿保留最新内容，需要并存的版本使用「另存为」 |
| `POST /api/simulate` | 直接读取当前 `document` 和 1 至 100 组 `cases`，每组含扁平对象 `input` 和预期 `expected`。返回草稿与用例摘要、逐条件轨迹、实际结论和预期比对。用例和报告不写入草稿库 |

[规则解释器](../workbench/drafts.py)最多处理 30 条有序规则，每条 1 至 12 个条件。文本相等与不等、数值大小、为空或有值均由固定算子实现。每条规则按逻辑与求值，任一条件为假就继续下一条。若没有假值但缺失字段、空串、null 或无效数值使比较无法判断，立即返回待核。显式空值判断可处理缺失。首条全真规则返回纳入、排除或待核，无命中也待核。调整用例或定义会清空上次结果。导出报告包含输入、规则与轨迹，只能保存在授权目录。

**合成对照**以 DEMO-01 的正向、反向、停用和缺受端四组输入运行。第二条规则的结果从纳入改成排除，其余内容不变，预期仅正向样本发生差异。Chrome 实测由 4/4 变为 3/4，缺受端仍待核。通过 `make test` 复核[判定及存储边界](../tests/test_drafts.py)和[接口隔离](../tests/test_workbench.py)。此实验只检验编辑内容能否实际驱动判断，未覆盖应用有效期、权限或原系统口径。任何结果均为 `executable=false`。独立清单对拍仍走「样本对拍」。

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

## 逐项核验的设计依据

离线识别从总线锚点定位入口。[Logic IR 投影与变更复核](offline-discovery.md#从报告派生-logic-ir)在源码侧运行。每一项判断记录适用版本与证据，显示本项已核、不匹配、待核、暂不支持或已截断。模型给出的标题和问题不参与核验结果计算。现场证据缺失时，工作台保留待核项和核查方式。

设计参考 REA 的公开实现 4acbc17e9058。其[核验记录](https://github.com/morluto/rea/blob/4acbc17e9058441e635265adefe10b968f2d8fe8/src/domain/evidenceCompletionLedger.ts)将每项结论关联至证据，按明细计算是否全部通过。[未决项测试](https://github.com/morluto/rea/blob/4acbc17e9058441e635265adefe10b968f2d8fe8/src/application/investigation/EvidenceLedger.residualUnknown.test.ts#L387)核对不同证据类型能否消除疑问。[函数比较测试](https://github.com/morluto/rea/blob/4acbc17e9058441e635265adefe10b968f2d8fe8/src/domain/functionComparison.test.ts#L230)检查未覆盖维度不会被误当作相同。

AKG 只借鉴判断方法，独立实现。REA 的[目标说明](https://github.com/morluto/rea/blob/4acbc17e9058441e635265adefe10b968f2d8fe8/docs/reference/supported-targets.md)列有 Android APK 分析。此次只阅读公开代码和测试，未运行或引入 REA，未验证它对本项目多 JAR 业务语义的支持。AKG 保持现场离线采集、AKG 侧识别和 Data Gateway 授权取数的边界。
