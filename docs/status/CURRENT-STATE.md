# Application Knowledge Gateway

- Project route: managed
- Canonical worklist: docs/WORKLIST.md
- Active work package: A03
- Theme-level focus: 从上线应用恢复业务规则，验证独立复现与智能体复用的价值。

## 架构与开放问题

- [线路窗口增强实验](../tool-release-verification.md#线路窗口增强实验)在 verification/goas/window 独立构建五包增量、扫描并经隔离网关执行 Java 程序。保留原 GOAS 对照。

- [工作台逐路核对](../tool-release-verification.md#工作台逐路核对)显示 GOAS 输入用途、操作候选和待确认映射，随设计 JSON 导出。
- [独立程序换版与 P10 离线验收](../tool-release-verification.md)使用独立客户端制品、临时模拟服务与 GOAS 工具演练库。工作台只显示组件修订与下载，未开放生产发布。
- [独立业务程序与取数适配](../graph-exploration.md#独立业务程序与取数适配)分开导出，业务程序可只用 Java 标准库和合成回放入口验证。
- [独立 Java MCP 工具](../graph-exploration.md#独立-java-mcp-工具)优先按计算计划生成独立 Java 源码，当前限四类 GOAS 合成逻辑。
- [Java 原逻辑复用](../graph-exploration.md#java-原逻辑复用)以人工选择的签名导出 MCP 适配工程，部署端准备原 JAR 和授权总线实例，工作台不加载目标类。
- [MCP 工具转换](../graph-exploration.md#从图谱转换-mcp-工具)从业务单元或计算算子设计、试运行、打包，每个独立包支持 stdio 和隔离 Data Gateway。
- [业务判断与工具转换](../graph-exploration.md#业务判断与工具转换)在图谱只读汇集业务用途、确认项、依赖与工具转换参考。
- [业务工具离线预览](../../verification/national/README.md#业务工具离线预览)用 `make goas-capabilities` 从静态候选编译双源筛选，隔离合成批次经 stdio 调用，不授予生产执行权。
- [Logic IR 六维完整度](../../verification/national/README.md#logic-ir-六维完整度)用 `make goas-ir` 并列检查静态条款、合成分支和原模型判断。算子提名与完整度分开。

- [国调目录离线复核](../../verification/national/README.md#国调目录离线复核)使用独立 service-bus-simulator wheel 与 SQLite，验证命令按摘要重放内网审计，生成隔离待审图谱。[同镜像复核](../../verification/national/README.md#同镜像指标初筛对照)以现场镜像摘要固定禁网环境，三组初筛审计独立于工作台。[元数据扩展](../../verification/national/README.md#业务元数据扩展)以快照摘要关联对象、指标和模型字段声明。[三区双模型对照](../../verification/national/README.md#三区双模型对照)单独验证对象、指标初筛及五轮业务复核。[离线算子复核](../../verification/national/README.md#离线算子边界复核)独立输出结构证据与复审输入，保留原判断。运行包与 Data Gateway 注册不变。

- [三区工作台](../../deploy/README.md)内网 HTTP 免登录，默认三区试用和 deepseek-v41。[66 独立发现](../../verification/national/README.md#三区独立执行)使用同版 GOAS、独立扫描、[总线业务对象及指标发现](../../verification/national/README.md#总线对象和指标发现)和五轮业务推断，图谱标明推断模型与审计。合成观测与国调真实回执分离，旧本地推断库已归档。

- 四列血缘按依赖方在上、被依赖方在下展示相对层数，[关系透视](../graph-exploration.md#同列节点之间的依赖)横向展示调用与模型，纵向展示返回值依赖，两类关系可独立开关，当前关联组按上游、焦点、下游置顶并重编为首页。[制品依赖](../graph-exploration.md#跨包调用与计算候选)按调用点去重，算子与调用列分开展示内置模型计算候选、取数调用和契约。JAR 连线限本包实现。独立边界复核按草稿修订追加，算子间纵向查看返回值依赖。

- A03 [合成发现链路](../../verification/probes/README.md#无人工列契约的发现入库)由独立扫描、AKG 模型分级、固定 JVM 补证、配对审阅和隔离入库组成。图谱、核验及 AST 读取同版审计与统计。local-dev 当前为 10 份 goas-discovery 草稿，旧实验已备份移出。

- A03 [累计证据与分级试算](../../verification/probes/README.md#累计证据与发现分级)在分析和验证进程中按版本保留静态 IR，单列观测、冲突和候选依据。只读试算图谱折叠，未改变工作台和生产运行包。

- A03.3 [取数列与调用链](../graph-exploration.md#取数列与调用链)从同一报告重建直接列用途和同列反查，独立于人工行契约与模型名称。[两批核对](../../verification/probes/README.md#从匿名列核对目录投影)用合成 Java 及本地 SQLite 同源对照考察可能的列序、编码和整行对应。字段候选无执行权，后端对照不写回工作台。
- A03.3 [调用方复核](../graph-exploration.md#调用方的求值顺序)关联使用集合非空标记的实际实参，沿依赖查找同一字段的 32 位与 64 位解析。保留调用顺序、后续行错误与单次数值比较各自的验证范围。
- A03.3 [独立判定片段](../../verification/probes/README.md#从集合处理中提取数值判定)从合成集合逻辑提取带守卫的比较。只验证精确整数范围内的纯计算，保留 Java 回绕反例。图谱复核两个输入的目录缺口，未增加工具。

- A03.5 [S07 登记核对](../s07.md#登记与双包核对)将独立部署登记、应用及 SDK 扫描、静态调用点和双方清单作离线核对。只输出摘要和缺口。普通清单对拍与登记结果分开。留出窗口只记录元数据，未取得现场盲测。

- A03.F [接口分派](../offline-discovery.md#注入接口的待核路径)按 class 接口表和完整签名查找候选实现，保留可能的本地分支。接收端[核对单次调用栈](../offline-discovery.md#逐次核对注入路径)，按独立观察编号处理重复或冲突。显式报告和算子均不采信推测边。
- A03.F [双包提出锚点](../offline-discovery.md#从双包提出锚点)使用应用、SDK 两份扫描和独立摘要。接收端不依赖业务名称、网关或 JDK。清单缩减时保留入口和取数路径差异，声明有返回值不能证明只读。

- A03.3 [留出调用类复核](../offline-discovery.md#留出调用类复核)先按计算和字段角色选出跨类的复用假设，固定摘要再检查另一批扫描。静态分析不查工具模板。运行核验按提出组和留出组分别匹配同版证据。已知的合成程序只用于对照，不按入口数生成工具。

- [后端直测](../../verification/probes/README.md#仅用后端和计算函数)由两个后端提供历史副本结构化行，取数方负责电压编码换算。单独直测不依赖 JVM 或 MCP 通信。可指定已核准发行包目录并[按图谱摘要复跑](../../verification/probes/README.md#用图谱摘要复跑)，两次逐行对照需要独立证据。完整对照将同批结果绑定至模块和取样依据，[按来源展示](../graph-exploration.md#后端直测与完整对照)。

- A03.3 [单算子验证包](../../verification/probes/README.md#单算子验证包)从固定隔离归档生成，[计算模块](../../verification/probes/akg_line_selector.py)可独立导入，仅用 Python 标准库。stdio 适配层复用同一实现，工具修订绑定模块摘要。独立于 AKG 正式 wheel 和注册清单。图谱从[调用与契约入口](../graph-exploration.md#调用与契约入口)查看蒸馏结果。

- A03.3 [算子边界](../../verification/probes/README.md#算子边界与同文异值)按 Java 回调的有序返回核对筛选结果，拼接留在应用侧。[调用示例](../graph-exploration.md#拼接前的列表和调用示例)只有固定合成输入，工作台无调用权。

- A03.W3 [蒸馏结果](../graph-exploration.md#蒸馏结果与工具修订)从当前范围的草稿及核对过的回执建立只读索引。按逻辑标识计数，按修订核对来源，保留冲突与未提取原因。缓存同时检查 SQLite 主文件与 WAL。

- [运行时对照与蒸馏](../../verification/probes/README.md)在验证目录中重建合成制品，用 Java 观察程序和 Python 独立复算。GOAS 后端读取限本机历史 SQLite。[算子复用](../../verification/probes/README.md#跨入口复用与反例)按条件与返回列确定身份，独立算子只处理已给定的行。工作台按草稿和来源显示回执，正式 wheel 不包含验证程序。[国调核对](../../verification/probes/README.md#国调接口和返回值核对)比对应用与 SDK 扫描，单文件检查器仅回读现场已有的授权证据。

- A03.3 [字段角色与工具修订](../../verification/probes/README.md#字段角色与工具修订)由本机隔离构建、独立归档和工作台共同核对。算子定义与两个字段角色共同决定身份。[实参间的归属](../../verification/probes/README.md#不同实参之间的对象归属)以集合标记和标量有无成员标识为依据。

- A03.3 [短路对照](../../verification/probes/README.md#短路顺序和阈值归属)从同版的参数绑定、量纲、比较与合成码表生成边界，由固定 Java 夹具回读实际顺序。第 6 版命名范围把条件限制到对应实参，不传入生成的整张表。

- A03.3 [后端样本跨入口核对](../../verification/probes/README.md#后端样本跨入口核对)限用本机历史副本，向四个额外入口只传替代标识和整数千伏值。回执按后端版本保留，[图谱](../graph-exploration.md#历史样本和先前对照)区分当前和过去的对照。

- A03.3 [按修订核对合成回执](../../verification/probes/README.md#按候选修订核对合成运行证据)在独立临时目录重建固定程序，按报告及候选摘要与交付清单逐项核对。只执行固定合成源码和隔离算子。

- A03.3 [跨包比较](../offline-discovery.md#跨包比较算子定义)在接收端重放每份扫描，单独计算定义、类、入口与修订。重复交付不增加入口数，保留绑定冲突。

- A03.3 [有序列表循环](../offline-discovery.md#按原顺序追加的循环)使用可选 v8，识别单次读取、整数判断与依序追加。[独立对照](../../verification/probes/README.md#普通循环与同一算子)区分算子标识、候选实现修订与已验证的隔离归档。

- A03.3 [边界反例](../../verification/probes/README.md#从比较式生成反例)从比较指令和同版字段推导小整数对照。静态约束与 JVM 回执分开，调用方按实参继承未决范围。旧版标题审计原样重放。

- A03.3 [合成运行摘要](../../verification/probes/README.md#遮蔽推断与运行证据)将同版路径和等价组给遮蔽推断。按报告、字段契约、探针版本与分层请求重放，模型无历史行或算子授权。[实参核对](../../verification/probes/README.md#判定方法的实参与反例)与图谱共用调用点、来源表达式和等价组配对，间接依赖单列。[中间步骤](../../verification/probes/README.md#中间结果和同值反例)按原位置核对流阶段、合并和累计值，工作台分开保留人读结果与浮点位模式。

- A03.3 [状态码与辅助方法](../offline-discovery.md#状态分支和码表)新增 v7 可选结构、同版合成码表、逐键操作和实参核对。状态文本、运行时分支与正式业务含义分别取证。

- AKG 离线分析制品，维护业务知识、版本和对拍。Data Gateway 负责受控执行和数据证据。Capstone 负责意图、编排和独立复核。
- 运行包位于 `src/akg/`。分析器和演练在 `analyzer/` 与 `verification/`。真实材料留在仓库外的授权环境。[GOAS](../../verification/goas/README.md) 包含五包基线和独立的复杂调用对照，分析输入与评测答案分离。
- [异地扫描](../offline-discovery.md)由现场单文件工具采集 JVM 元数据，可选导出数值比较、异常回退、获准的字符串参数、[授权查询条件](../offline-discovery.md#参数化查询)和[返回值表达式](../offline-discovery.md#有界返回值表达式)，AKG 在无 JDK 环境识别候选、模型推断须用数据目录，沿调用链分批传递已识别单元，生成带引用的待审建议并写入隔离草稿和证据表。[返回值核对](../offline-discovery.md#合成返回值量纲与模型命名)从 AST 投影静态公式，分离模型命名与可验证的数值依据。
- [多路集合](../offline-discovery.md#多路集合与范围核对)区分筛选、查找和返回列。多路名称冲突仅复核一次，复核仍冲突则弃用。支持按入口签名选择待审单元并带入下游依赖。[合成对拍](../../verification/synthetic_trials.py)按单元绑定报告、规则和命名空间，不写入草稿内容。
- [动态函数](../offline-discovery.md#动态函数与消费位置)核对 JVM 引导记录、回调表达式与返回值的消费位置。完整流水线可在无 JDK 环境复核，工作台按回调作用域关联字段与参数。
- [独立目录核对](../offline-discovery.md#独立目录核对)通过 local-dev 的目录 MCP 采集获准的历史副本元数据，按扫描、草稿、字段契约和来源修订隔离。只显示未决候选，不更改推断输入。
- [规则与版本复核](../offline-discovery.md#从报告派生-logic-ir)按方法、条件、调用位置和返回值区分直接变化与传递影响。[逐项核验](../architecture.md#逐项核验的设计依据)保留原包重放、合成对拍与现场验收的证据层级。
- `workbench/` 是源码侧本地研究界面。[业务知识图谱](../architecture.md#业务知识图谱)关联 JAR、工具、业务知识单元与模型。[返回值依赖](../graph-exploration.md#返回值依赖与版本隔离)按现场调用点生成，只读逻辑与人工规则分开。[大图浏览](../graph-exploration.md)按焦点分页，支持模型字段反查。[目录候选](../graph-exploration.md#目录对象与指标证据)按快照隔离，区分推断引用、目录匹配和事后匹配。[合成指标核验](../offline-discovery.md#合成指标核验)结果与草稿分表，供 AST 和图谱反查。[表达式 AST](../offline-discovery.md#表达式-ast)供推断与工作台共用，支持节点待核标记、局部数组和 Map 血缘反查及显式导出人工字段意见。工作台用 Logic IR 维护单元定义、生成卡片预览、试运行合成规则。S07 是独立取证试点。草稿库按部署隔离，独立于网关发布包。
- [开发部署](../../deploy/README.md)包括 local-dev 与 dky3-dev。工作台按部署隔离私有配置与服务选择，网关和模型预设对齐 Capstone。
- 开放问题包括跨制品路径覆盖、Logic IR 的可追溯性、业务与权限等价、版本变化复验和复用收益。

## 入口

[协作规则](../../AGENTS.md) · [研究方案](../research-plan.md) · [架构](../architecture.md) · [S07](../s07.md) · [工作包](../WORKLIST.md) · [恢复记录](RESUME-NEXT-SESSION.md)
