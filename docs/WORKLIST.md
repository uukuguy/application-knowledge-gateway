# AKG 研发工作包

[整体设计与研究方案](research-plan.md) · [运行边界](architecture.md) · [S07 取证](s07.md) · [事件日志](status/JOURNAL.md)

这里是工作包状态的唯一维护入口。运行 `make status` 核对当前工作包与直接依赖。研发阶段与部署拆分分别决策。

## 工作包

| 编号 | 状态 | 前置包 | 工作范围与协作方 | 验收依据 |
| --- | --- | --- | --- | --- |
| A01 | done | — | AKG 独立运行包、S07 知识与清单对拍 | [核心测试](../tests/test_knowledge.py)和独立 wheel 验证通过，未签认单元不可直调，见日志 0846cb1 |
| A02 | done | A01 | 与 Data Gateway P07 通过版本化制品接入 | [隔离联调](../verification/integration.py)覆盖知识发现、固定依赖、撤权、预算、契约变化和原生查询。AKG 503fb8e 与网关 fcc6bb9 通过合成演练 |
| A03 | active | A02 | R1–R2，离线应用分析、Logic IR 草案、S07 现场取证 | 按下表复核调用链、规则依据、真实版本、权限、同日输入与输出。记录未覆盖项及其影响 |
| A04 | planned | A03 | R3–R5，与网关、Capstone 和业务方验证独立复现与使用收益 | 逐项对拍、保留集盲测、依赖失效和撤权演练、权限等价、签认及三组对照。未通过时报告差异，暂停相关直调 |
| A05 | planned | A04 | R6，第二个应用或智能体复用，登记多口径 | 至少一个独立使用方复现结果，比较工时、增量规则和换版复验成本，保留口径冲突及适用范围 |
| A06 | planned | A05 | R6，应用与数据交叉验证，联合业务方追踪差异 | 至少一项真实差异有业务确认、处置记录和整改后复验，能追溯两次输入及定义版本 |

## 当前实验

### 2026-12-14 自动发现与识别阶段收口

按用户确认，当前 Goal 的技术可行性验证完成。GOAS 合成应用已贯通总线锚点、异地扫描、目录与指标候选、调用链与 Logic IR 恢复、分层推断、反例验证、待审入库及 local-dev 图谱复核。见[内网实验](../verification/national/README.md#总线对象和指标发现)和[业务判断与工具转换](graph-exploration.md#业务判断与工具转换)。

扩展成果包括[四类独立 MCP 工具](graph-exploration.md#独立-java-mcp-工具)的合成对照。工具由人选定，AKG 负责等值转换。A03 保持 active，S07 现场验收仍待完成，未切换 A04。

### 2026-12-14 独立程序与总线客户端离线验证收口

A03.5 已完成[独立程序换版与 P10 离线验收](tool-release-verification.md)。GOAS 程序与适配分离，两组对照 32、25 例通过。隔离换版、错误绑定拦截、回退、撤销及 Capstone 调用已验。Data Gateway P10.1、P10.2 已交付合成制品，AKG 独立 Java 与 Python 调用方各通过 3 个回放和 8 个模拟服务场景。local-dev 已更新。两条验证链分别成立，当前 GOAS 线路工具不能直接绑定 P10。

2026-12-14 [工作台逐路核对](tool-release-verification.md#工作台逐路核对)已部署 local-dev。两组草稿各 18、13 路输入，6、5 路匹配合成操作候选，均未取得现场绑定依据。66 就绪检查无法连接。

2026-12-15 [三区目录复核](tool-release-verification.md#三区目录复核)完成。dky3-dev 已更新，目录与离线归档一致，暂无线路额定值绑定依据。新版 P10 合成包独立复验通过。用户确认目前没有真实业务应用和同窗参照。

2026-12-15 [线路窗口增强实验](tool-release-verification.md#线路窗口增强实验)复验 a4eb69d。隔离 MCP 返回 5 条，两份现场留存回放均为 0 条、unknown。66 补充清单与现场制品 11/11 匹配，归档差异关闭。操作保持 synthetic。

下一项：A03.5 取得获准应用的调用依据和非空窗口，核实操作、点结构、端点与异常。仍缺原应用独立参照、额定值来源、盲测、生产权限与审计等价和 S07 签认。

| 子项 | 进展 | 可复核产物与完成条件 |
| --- | --- | --- |
| A03 发现质量 | 合成全链路已部署，待独立校准 | [新链路](../verification/probes/README.md#无人工列契约的发现入库)保留 10/10 入口，9 较高、1 低，B01 误分辅助。早期[判重对照](../verification/probes/README.md#内置模型复核完整度与判重)和[累计回放](../verification/probes/README.md#累计证据与发现分级)作为基线。按[分级设计](research-plan.md#发现质量与-logic-ir-完整度)和[降噪指标](research-plan.md#图谱降噪与发现评测)，下一次离线实验加独立清单消费与纯展示反例、跨批重复正例，冻结后独立标注算子与分级，统计查准、召回和误合并。 |
| A03.1 单包和拆包对照 | 已测基线 | [合成样例](../verification/java/Example.java)单包得到 3 条边，拆包独立扫描为 0 和 1。见[实验记录](s07.md#拆包对照实验) |
| A03.W 本地研究工作台 | 首版通过接口与模拟页面验证 | [工作台](architecture.md#本地研究工作台)查阅 S07 候选关系、来源与证据清单。三种演练及本地 JSON 对拍复用核心比对器 |
| A03.W2 知识卡构建与测试 | 本机合成验证通过 | [构建与测试](architecture.md#知识卡构建与执行测试)覆盖空白卡、复制 S07、双向编辑、预览、持久草稿、修订冲突和逐条件试运行。Chrome 修改规则后 4/4 变为 3/4。自动提取与真实直调未覆盖 |
| A03.W3 业务知识图谱 | 合成链与人工映射通过 | [取数列与调用链](graph-exploration.md#取数列与调用链)已部署，20 份草稿可按同版同列反查。 [判定片段与调用方](graph-exploration.md#调用方的求值顺序)已部署，区分单次比较、集合处理和实参求值。 [复跑命令](graph-exploration.md#后端直测与完整对照)已部署并实测。换后端、改采样量、空摘要和错误格式均拒绝。 [后端直测](graph-exploration.md#后端直测与完整对照)按批次和模块摘要复核，仅筛选单元显示。 [两种调用示例](graph-exploration.md#同一算子的两种用法)实调及修订隔离通过。 [调用与契约入口](graph-exploration.md#调用与契约入口)区分静态候选、已有引用和隔离算子，四种范围及草稿往返通过。 [蒸馏结果](graph-exploration.md#蒸馏结果与工具修订)已部署，十份筛查对应一个隔离算子和九项未提取原因。 [返回值依赖](graph-exploration.md#返回值依赖与版本隔离)核对四条边、跨批次与工具版本隔离。 [目录候选反查](graph-exploration.md#目录对象与指标证据)已部署。[回调与字段反查](graph-exploration.md#回调与字段反查)复核 35/37 份有对象线索，[电科院独立目录](graph-exploration.md#电科院目录的独立核对)新增三条待核边，[状态与实参](graph-exploration.md#状态与三项输入)更新后 41/43 份有对象线索，真实指标绑定待核。 [图谱实验](architecture.md#业务知识图谱)验证单 JAR 静态路径、工具升格、Logic IR 草稿、字段反查与孤立候选。自动还原及变更复验仍归 A03.3–4 |
| A03.W4 大图浏览 | 合成万级验证通过 | [显示策略与实验](graph-exploration.md)覆盖聚焦、分组、范围隔离和字段反查。[跨包投影](graph-exploration.md#跨包调用与计算候选)已在 local-dev 核对 5 个合成包与 40 个调用点，[算子独立复核](../verification/probes/README.md#算子边界独立复核)保留 10 个模型候选和 5 条结果依赖，B02 误判原样保留，尚无发布回执。后续验证频繁更新的索引成本与有向影响路径 |
| A03.D 工作台部署与配置 | 本机已验证，内网仅准备 | [部署说明](../deploy/README.md)覆盖两环境的网关与模型预设。内网恢复后再做目标机登录、缺省项、MCP 握手与模型目录验收 |
| A03.G 模拟应用 | v1 离线通过 | [GOAS 标靶与对照](../verification/goas/README.md)含五包、四个量测锚点及十个合成单元。电科院侧接口编译通过，目录和查询 MCP 核对 8 表 22 字段，B01/B02 限量试读通过。国调制品待内网复验。自动发现另测 |
| A03.2 跨包调用定位 | 合成对照通过 | [跨包实验](offline-discovery.md)验证 3/3 条边，缺库与两种冲突顺序均停止。 固定显式依赖列表，逐条记录制品摘要、调用方、偏移、目标和层数。完整样例恢复 3 条边，重载与诱饵零误报，缺库或冲突不静默选取 |
| A03.F 现场扫描与 AKG 识别 | 双包和注入对照通过 | [接口分派](offline-discovery.md#注入接口的待核路径)两组各找回一个待核入口。[运行记录](offline-discovery.md#逐次核对注入路径)四份栈匹配，四次无栈保留未知。 [自动提议](offline-discovery.md#签名清单缩小的对照)从 v7 与独立 SDK 恢复相同报告。仅用可回读签名丢失 3 个入口，另 5 项来源不全。 [异地交接](offline-discovery.md)还原 44 条相关边、10 个候选及 4 个静态取数节点。local-dev 草稿回读通过，动态边与真实应用待核 |
| A03.L 模型语义识别 | 目录及关系对照完成 | local-dev 已核验 AST 直达入口和推断来源，仅留七批 AKG 推断结果。[状态操作初筛](../verification/goas/README.md#状态分支与逐键写入)实调后五项建议、五项弃答。[动态函数实验](../verification/goas/README.md#动态函数与列角色)中八项建议、两项弃答，仅按签名选入三份。B07 的[多路命名复核](../verification/goas/README.md#多路集合与命名范围)拦下范围过窄的初答，模型复核后弃答。[独立查询对照](../verification/queries/README.md#模型对照与工作台)另有三个建议。[返回集合与判定](../verification/goas/README.md#返回集合和辅助判定)新增 4 建议和 6 弃答。 [分层推断](../verification/goas/README.md#目录与已识别单元分层推断)核实 3 个直接依赖及 1 个间接依赖，上层操作仍有误判。 [无先验对照](../verification/goas/README.md#无先验语义识别实验)已实调模型，遮蔽后 9/10 弃答。需复杂新样例与业务复核 |
| A03.3 取数与加工 | 局部证据通过 | [匿名列](offline-discovery.md#从取数方法定位匿名列)不提供行契约和指标字典，定位 11 个取数方法、26 列、一处筛选。[两批对照](../verification/probes/README.md#从匿名列核对目录投影)排除等频错配、换列及丢重复行，同值列仍弃答。历史同源输入只核对编码差异。 [调用方复核](../verification/probes/README.md#调用方只用非空标记时)三版各 16 组，单独提前结束均漏 5 组错误，定位同一合成列的 32 位和 64 位读取。 [数值片段](../verification/probes/README.md#从集合处理中提取数值判定)五版 105 组加两组同值对照通过。换乘数保持比例也能改变 JVM 分支。只保留精确运算范围，未增加工具。 [两版后端复跑](../verification/probes/README.md#用图谱摘要复跑)经只读发行包目录独立重放，八组有序结果一致，同计数不跨版本继承。 [留出调用类](../verification/probes/README.md#留出调用类与算子选择)三次轮换命中同一逻辑，五处修订同版匹配。两个变体提出四项，基线只支持一项。重打包后不可沿用原回执。 [输入边界](../verification/probes/README.md#字符上限与传输上限)按字符校验标识，仅在 Java 对照时检查整段字节数。 [后端直测](../verification/probes/README.md#仅用后端和计算函数)禁用子进程和网络，复核两组后端及八组有序输出。 [独立验证包](../verification/probes/README.md#单算子验证包)可直接导入一个标准库函数，同一模块提供 stdio 验证。两种调用 60 正、15 反，八组历史输入换版结果一致。 [字典对照](../verification/probes/README.md#编码看起来像千伏时)合成电压编码互换后两次命中数相同，选中标识完全不同。 [应用展示边界](../verification/probes/README.md#算子边界与同文异值)三种拼接 18 组、三组同文异值和八组历史输入均核对，[图谱示例](graph-exploration.md#拼接前的列表和调用示例)已实调。 [跨包对照](../verification/probes/README.md#按候选修订核对合成运行证据)十份同定义修订中五份同版匹配，两份缺锚点、三份无同版对照。 [字段角色](../verification/probes/README.md#字段角色与工具修订)两类同形异义反例均在构建和启动时拒绝，独立模板仅匹配一个工具。 [实参间归属](../verification/probes/README.md#不同实参之间的对象归属)十六组与两项断键反例通过，复查发现两处标量归属错误。 [短路对照](../verification/probes/README.md#短路顺序和阈值归属)四版合成 238 组。条件换序 38 组同码异路径，错换实参 22 组。旧审计中阈值错归可检出，[图谱已部署](graph-exploration.md#短路路径和实参来源)。 [历史投影](../verification/probes/README.md#后端样本跨入口核对)三批八组在五个合成入口和同一算子逐项一致，等量错序可检出。[图谱](graph-exploration.md#历史样本和先前对照)保留旧版与当前后端差异。 [跨包复核](../verification/probes/README.md#跨包复核和重复交付)六组对照，重复扫描不增加入口数，字段冲突可定位。 [普通循环](../verification/probes/README.md#普通循环与同一算子)五处表达式 240/240，两处与同一算子各 48 组一致，[复用回执](graph-exploration.md#普通循环与算子复用)已部署。 [四版阈值反例](../verification/probes/README.md#从比较式生成反例)42/42 一致。表述冲突复核保留弃答，[边界和归属](graph-exploration.md#比较边界和标量归属)已部署。 [实参核对](../verification/probes/README.md#判定方法的实参与反例)三项参数 5 对单项差异、1 对同值异路径。三轮实调仍有归属风险，仅回执部署。 [运行证据遮蔽对照](../verification/probes/README.md#遮蔽推断与运行证据)同版三轮静态建议 22 次、加合成运行证据 23 次，上层问题仍混淆实参。 [算子复用](../verification/probes/README.md#跨入口复用与反例)另一个合成应用两处实现各 24 组一致，四个近似项均未合并。 [国调契约](../verification/probes/README.md#国调接口和返回值核对)本地四个抽象接口中两项可做合成回读，实际 SDK 和应用路径待核。 [运行时对照](../verification/probes/README.md#中间结果和同值反例)十入口 32 组均有局部路径对照，五个同值反例均检出，历史输入两项。保留一个独立算子，[图谱回执](graph-exploration.md#运行时对照与独立算子)已部署。 [状态分支](../verification/goas/README.md#状态分支与逐键写入)八版六输出 3072/3072，按输入去重的基线 109 组通过。[状态与实参](graph-exploration.md#状态与三项输入)已部署。 [四处动态调用](../verification/goas/README.md#动态函数与列角色)五版 180/180。[独立核对](graph-exploration.md#电科院目录的独立核对)从 8 对象 192 列识别三项字段候选、一项编码引用与两项同名缺口。[多路集合](../verification/goas/README.md#多路集合与命名范围)五版 120/120，另验 8 个边界，辅助谓词变化可定位。[循环与量纲](../verification/goas/README.md#循环取值与返回值量纲)独立复算 B06，拒绝 kV 与 MW 相减。 [返回值对照](../verification/goas/README.md#返回值和减法方向)通过两版 16 组输出与 8 项失败，模型对绝对值范围仍有误述。 [合成指标核验](../verification/goas/README.md#b05-合成指标核验)覆盖 B05、B10 和单位冲突。 [表达式树](../verification/goas/README.md#表达式树复核)复核 B05 入口与 B10 下游。[操作数血缘对照](../verification/goas/README.md#b05-操作数血缘对照)覆盖改列、缺值、守卫变化和字段意见重放。 [增强证据](../verification/goas/README.md#增强证据遮蔽对照)定位 90/91 与解析回退，业务命名未改善。 [四版查询](../verification/queries/README.md)核对时间边界、跨方法参数、主备回退与减法，144 项匹配。动态文本和未识别参数保留缺口 |
| A03.4 最小 Logic IR | 四版合成通过 | [版本与核验](../verification/queries/README.md#逻辑版本与核验)检查来源定位、卡片投影、影响路径、未决项和无执行权。三类改动的接收端原包重放通过，现场版本待核 |
| A03.5 现场证据 | 三区总线对象与指标发现已验证，待生效应用 | [独立 Java MCP 工具](graph-exploration.md#独立-java-mcp-工具)已在两组合成审计验证 4 类。[Java 原逻辑复用](graph-exploration.md#java-原逻辑复用)两组各 10 个单元完成合成调用对照。[MCP 工具转换](graph-exploration.md#从图谱转换-mcp-工具)已从两组审计各转换 5 类业务能力，Capstone 隔离联调通过。[业务判断与工具转换](graph-exploration.md#业务判断与工具转换)已在 local-dev 复核。[业务工具离线预览](../verification/national/README.md#业务工具离线预览)从 9 个业务候选中编译 1 项，合成 JVM 与 MCP 六组一致。[Logic IR 六维完整度](../verification/national/README.md#logic-ir-六维完整度)10 个入口已复核，16 个分支点覆盖 32 个方向，列义仍待独立核查。[算子边界复核](../verification/national/README.md#离线算子边界复核)已核三份审计，15 个边界的静态与补证对照待复网推断。[禁网交接](../verification/national/README.md#断网交接复核)三份图谱一致，42 号单读点缩至 51 项仍无指标提名。[三区双模型对照](../verification/national/README.md#三区双模型对照)五轮复核和初筛已分开验证，Qwen 更快但三种提示均无指标提名。[按阶段配置双模型](architecture.md#按阶段配置双模型待实现)待实现并验证全链路。[业务元数据扩展](../verification/national/README.md#业务元数据扩展)已核对 577 类对象、1240 项指标和引用模型的 579 个字段。[离线复核](../verification/national/README.md#国调目录离线复核)已断网复现，初筛指标集合重跑变化 6/11，固定对象响应后 1/11。[同镜像对照](../verification/national/README.md#同镜像指标初筛对照)分开判断后变化 3/11，存在漏报，未切换。[总线发现](../verification/national/README.md#总线对象和指标发现)在 66 由 AKG 生成 7 类对象、17 条关联、2 项指标建议。10 项均评较高，字段和粒度仍为部分。本轮无实测量测，旧窗口 10 点仅覆盖 UNKNOWN。待核单位、质量、其余路由及生效应用、权限、同日独立参照与盲测。见[登记反例](s07.md#合成登记反例)和[取证协议](s07.md) |
| A03.6 真实规则复核 | 待 A03.4 和 A03.5 | 将真实调用、各分支和权限依据映射至定义，列出可比窗口、阻断项与未覆盖路径。无真实参照不能关闭 A03 |

## 推进规则

- 包状态使用 `planned`、`active`、`blocked`、`done`。同一时间仅推进一个主包。前置包列只写工作包编号，无前置写“—”。外部条件列入验收说明。
- 每项实验完成后更新对应证据、阻碍和“下一项”，在日志追加结论。材料未到时可推进独立合成实验。所有可做项用尽才将主包标为 `blocked`，注明恢复条件。
- 切换主包前复核验收依据。同步修改当前实验、结构快照的活动包标记及恢复检查点。“下一项”以包编号或子项编号和空格开头。全部完成时删除该行，将活动包标记设为 `none`。证据不足时保留未决状态，不能以测试数量或时间估算代替验收。
- S07 无法获得可比样本时，可另立经过确认的替代试点。独立记录该单元的依赖与验收，S07 继续仅供查阅。
