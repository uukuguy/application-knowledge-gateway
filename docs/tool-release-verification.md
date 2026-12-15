# 独立业务程序换版与 P10 离线验收

2026-12-14 · AKG 41520d6 工作树 · Data Gateway 5dac501 · 仅合成实验

**结论**　同一计算可以独立执行，也可通过 MCP 调用。工具说明变更能复用原计算与适配代码。切换前要重新验证新工具修订。Java 与 Python 独立调用方均可使用 P10 的合成量测操作。当前线路筛选程序还缺两处取数依据，不能改接该操作后宣称业务等值。

## 哪些内容已交付

在 [local-dev 业务知识图谱](http://127.0.0.1:18789/#graph) 选择「潮流达额定九成的线路集合」，打开「转换为 MCP 工具」。可分别查看独立程序、合成总线适配、输入映射与组件摘要。下载工程后见 contract.json 与 README.txt。选择和下载不会注册工具。演练在仓库外临时目录运行，结束即销毁，不提供常驻发布后台。

| 变更 | 检查与处理 |
| --- | --- |
| 只改工具说明 | 程序、取数适配、宿主摘要不变，工具修订变化。新修订必须重新验证，旧工具仍可调用直到切换 |
| 变更计算条件 | 程序摘要变更。独立回放先与原应用结果对照，失败则无可切换证据 |
| 变更总线方法、请求映射、协议或锚点 | 适配摘要变更。逐次比较实际读取方法、键、顺序、返回值。即使最终输出相同也可拦截错误取数 |
| 部署文件变化 | 重新检查源文件、编译类、SDK、宿主、契约和网关注册描述的安装摘要。错配时拒绝选择该版本 |
| 切换、回退和撤销 | 只允许切到同一入口、已验证、未撤销且安装内容一致的修订。切换核对预期当前版本，撤销活动修订后停止解析，不自动回退 |

[工程生成器](../workbench/java_conversion.py)记录组件标识。[隔离演练](../verification/probes/tool_rehearsal.py)在临时 SQLite 中记录证据和切换历史。[演练入口](../verification/probes/release_check.py)只从固定 GOAS 审计生成样本，拒绝从 MCP 请求指定代码。撤销适用于演练选择器后续调用，不能终止已运行进程或控制已下载的副本。生产发布目录、跨实例切换和持续撤权未验收。

## 原应用、独立程序与 MCP 对照

假设为分离取数后各分支仍能保持原计算与读取顺序。原应用只在独立合成参照进程运行。审计摘要前缀 91f0e9c56872。运行时用 REPLAY 指向离线回放目录 replay-9w5_3mpj，UNIT 为所选线路单元 ID，OUT 为独立输出目录。

```sh
export UV_OFFLINE=1
make check
make test-probes
make verify-java-conversion
make verify-independent-mcp
make verify-independent-mcp CONVERSION_DIR="$REPLAY/independent/stage"
make verify-tool-release
make verify-tool-release CONVERSION_DIR="$REPLAY/independent/stage"
CAPSTONE_SRC=../capstone/packages/capstone-agent/src make integration
CAPSTONE_SRC=../capstone/packages/capstone-agent/src make independent-mcp-demo UNIT="$UNIT" OUT="$OUT"
```

- 原 JAR 适配回归覆盖 10 单元、9 算子，29 例与 62 次合成读取，1 个入口仍有缺口。[独立程序对照](graph-exploration.md#独立业务程序与取数适配)两组分别通过 32 例与 25 例，覆盖 62 次与 49 次读取，分别有 12 和 11 个入口未覆盖。样本有重叠，共四类能力。
- 换版只取其中的线路筛选单元。每个有效版本对拍 6 例与 12 次读取。第一组 7e37d9378824 → e39e7b0ffd31 → 7e37d9378824，第二组 efbeba21a057 → 01c965024a04 → efbeba21a057。重开演练库后仍可经 stdio 调用。回退后撤销两个版本，活动指向为空。
- 仅在反例中改变阈值和总线方法。前者出现结果差异，后者出现读取差异，均没有取得验证记录。另覆盖未验切换、旧证据、过期更新、跨入口、修改编译类和撤销后回退。
- 独立线路工具经隔离 Data Gateway 与 Capstone HTTP 客户端调用通过。local-dev 41520d6-dirty-20261214111036 已在 Chrome 核对两个源码视图入口、组件摘要、输入映射和下载，修改标题后原确认失效。下载包 SHA-256 为 `a70deb85022c57d7f468c30a4926a30aab5394c10e99c7f34a2cd5c6117af00c`。

## P10 独立调用方验收

[需求 v0.2](bus-access-service.md)保留评审时点的文本。采用 Data Gateway 的 bus-access-p10-v0.2.0 合成发行包和独立构建的 data-gateway 1.1.0 wheel。后者只供隔离模拟签发端使用。调用方无需读取邻仓源码或加载厂商 JAR。清单与 wheel 的摘要从受信任交付记录取得。相同版本号重新打包可能导致摘要变化，须重新核验。

```sh
export BUS_BUNDLE GATEWAY_WHEEL TOOL_ZIP
export BUS_MANIFEST_SHA256=7b459fae3b483be0e01c95fb73d1b05ef79e4a4e859ad0293b424c7badaeb358
export GATEWAY_WHEEL_SHA256=8a5cdb29b945359c789ffc875a90a644a5cc201245d0aa4de3650c172c118578
make inspect-bus-contract
make verify-bus-clients
make verify-bus-mock
```

BUS_BUNDLE 指向包含 manifest.json 的目录，GATEWAY_WHEEL 指向签发端 wheel，TOOL_ZIP 指向从工作台导出的 GOAS 合成工程。[静态预检](../verification/probes/bus_contract.py)只报告差距，命令成功表示完成检查，能否绑定须另读 binding_ready。

[验证入口](../verification/probes/bus_clients.py)先检查清单与逐文件摘要，再将制品放入空目录。[Java 调用方](../verification/probes/java/BusClientReplay.java)只依赖客户端 JAR。[Python 调用方](../verification/probes/bus_client_replay.py)只安装客户端 wheel，运行环境的 PATH 中没有 Java。两端实际构造的请求与夹具逐字段核对，比较原始类型化负载、完整性和异常。回放成功、源异常、未命中三种情况一致。成功样本回报零源调用，负载摘要为 `353c88ffb7697001ff2387632fc103224bd277d8d23c01ad5a05c4ec7da5eb11`。

[隔离模拟服务](../verification/probes/bus_mock.py)仅在回环地址使用临时授权。两端各通过 8 个场景，覆盖成功、源异常、完整空集、完整性未知的空集、明确截断、冲突信号、质量异常及不支持的类型。源完整性为 complete 仍可能有无法恢复类型的字段，业务程序需要的字段一旦不可恢复就不能据此认定等值。

## P10.1 与 P10.2 正式交接复核

2026-12-14 收到 Data Gateway 5dac501 交接清单后，直接以交付目录为输入重新运行 `make verify-bus-mock`。发行清单摘要与前述记录一致，逐项校验 11 个文件的大小和 SHA-256。三个可执行制品、操作描述及兼容矩阵与交接清单一致。操作修订为 `0.2.0-synthetic.1`，规范摘要为 `e2ad4f3e02789403070f10633b1edfe1c2d0d7b38697c065289e51b978135a1f`。

本次新增服务端计数断言。在临时模拟服务中，启动后、Java 运行后、Python 运行后分别读取 `GET /v1/mock/stats`，实测 `source_call_count` 为 0、8、16。每端执行全部八个场景，包含异常场景。Data Gateway 的四次调用基准只覆盖每端成功和源异常两例。回放单独执行，未调用真实总线。

交付包的 INSTALL-AND-VERIFY.md 给出了启动命令，未列出委托签发与统计查询步骤。复验时另用独立的 Data Gateway wheel 在隔离环境签发临时委托，仅统计查询携带模拟服务的管理令牌。此结论只覆盖合成制品接收与调用方复验。

## 工作台逐路核对

2026-12-14 · local-dev 41520d6-dirty-20261214123127 · 合成操作 0.2.0-synthetic.1

从业务知识图谱选择可独立转换的 GOAS 业务单元或计算算子，打开「转换为 MCP 工具 → 核对接口与实现 → 总线接入核对」。下载设计 JSON 的 bus_check 可带回现场核对。该信息只用于审阅，不修改可执行包和已审修订。

工作台随包携带[合成操作描述](../workbench/config/acline-dev-measure-synthetic-v1.json)。[核对逻辑](../workbench/bus_contract.py)检查固定摘要，按完整 JVM 签名寻找候选，通过实际调用位置回查计算表达式，标记筛选值、比较基准、乘积两侧、分段输入和备用读取。界面显示的列号从 1 开始，指 GOAS 合成行。调用位置为审计报告内的调用索引。描述缺失或变动时不显示候选。当前交付包未提供某方法并不代表现场总线缺少它。

验证假设为工作台和离线命令给出相同的候选及缺口，增加审阅信息不改变已生成程序。复用上文两组草稿和命令。按各入口的合成输入计数，包含在多个入口重复使用的输入，不代表实际调用次数。

| 草稿 | 单元 / 算子 | 输入 | 方法候选 | 已具备现场绑定 |
| --- | --- | --- | --- | --- |
| local-dev | 4 / 4 | 18 | 6 | 0 |
| 国调离线回放 | 4 / 2 | 13 | 5 | 0 |

Chrome 实测线路筛选的两路输入。36 → 20 对应第 1 列关联、第 3 列取筛选值，39 → 19 对应第 1 列关联、第 2 列取比较基准。设计 JSON 与 `make inspect-bus-contract` 的操作、修订、参数和逐路缺口一致。更新前后工程 ZIP 摘要均为 a70deb85022c 前缀。两组独立 MCP 回归各通过 32、25 例。`make check` 通过 108 项。66 工作台就绪检查连接失败，未访问现场总线。

## 三区目录复核

2026-12-15 · AKG 41520d6 工作树 · Data Gateway 10f676a · dky3-dev

复核目标是判断恢复内网后，现有目录能否补齐线路筛选的两路输入。先在 66 用 SQLite 在线备份并检查完整性，再运行 `make dky3-bundle` 和 `bash deploy/publish.sh`。新版本 41520d6-dirty-20261215054728 就绪，升级前后 /api/graph 规范化摘要均为 abe9faa85a8f 前缀，45 节点、77 条边。/api/conversion 仅请求 design，4 个单元和 4 个计算算子共 18 路合成输入，6 路有候选方法，无现场绑定。网关仍为 dky3-trial，模型配置为 deepseek-v41，本轮没有调用模型或改写图谱。

从 66 的网关目录服务读取 577 个对象类型、1,240 条指标和 10 项量测方法声明。[目录投影](../verification/national/site_bus_catalog.py)摘要 5a8331eb76fd 与 12 月 13 日归档相同。按 AclineDevMeasure 的模型关联到 22 条交流线路、3 条交流线端指标。其中 8 条名称包含“限额”。属性目录的 35 个字段名称均未命中“额定”“限额”“载流”“容量”“电流”“功率”。全目录 7 条名称含“额定”的指标均为电网对象下的储能指标。当前路由未声明 PwrgridMeasure。上述检索不能排除不同命名或应用自有配置，不能据此替代额定值。

原机备份、只读复核脚本和结果保存在 66 的 `/data/akg-dky3-dev/experiments/akg-review-20261215-135102`。在该目录执行以下命令可复查，不读取设备实时值。

```sh
docker exec -i akg-dky3-dev-workbench-1 python - < catalog.py
docker exec -i akg-dky3-dev-workbench-1 python - < fields.py
```

Data Gateway 10f676a 更新了同版号 P10 合成包。按更新后的逐文件清单校验，独立构建签发端 wheel 后复跑上文 `make verify-bus-mock`。本次清单 SHA-256 为 `7150859093d885e080a6003ec0fb052636977d1f693a9ba5b97394070744b4fa`，签发端 wheel SHA-256 为 `bdb5f5b8607b00dbe6d5a16abdba78bdd94d277700355f1c9af6da8857be37be`。两端各通过 3 个回放和 8 个模拟场景，计数 0 → 8 → 16。验收限定在本地隔离环境，未更新三区 Data Gateway 实例。

66 实验 SDK 摘要 c0b056c73ed9 与本地候选相同。用户确认目前无真实应用和同窗参照。内网就绪未授予生产取数权限，P10.3 与 S07 联合对照保持待验。

## 生产接入前仍需的证据

1. INPUT_0 的 AclineDevMeasure 与此次操作匹配到方法候选。GOAS 只提供合成键 lines 和行字符串。没有现场证据把对象、指标、数据源、窗口与采样参数映射到八个请求字段，也缺少类型化响应到线路业务字段的转换依据。
2. INPUT_1 的 PwrgridMeasure 使用合成键 ratings。交付包没有这一操作。应先查真实应用如何取得额定值，再决定接入哪项能力。禁止用相近方法、物理表或人工填值代替。
3. P10.3 和 S07 仍需获准的应用、SDK、相同权限和数据窗口、独立参照、盲测与业务签认。现有工作台和 Capstone 验证使用 GOAS 模拟绑定。P10 调用方单独验收，未将两条链拼为生产工具。

## 线路窗口增强实验

2026-12-15，A03.5 联合复验。假设是单次量测读取能在移除应用 JAR 和厂商 SDK 后保留请求、返回记录数及完整性状态。实验只统计单对象源列表长度，重复点、右端点和空值记录都计入。它不判定是否满窗，也不补造线路额定值。

### 输入与复现

Data Gateway a4eb69d（归档 81cbe6b）的同名 v0.2.0 发行包，11 个文件的大小和 SHA-256 均与交接表相符。操作 national_bus.acline_dev_measure.read 仍为 0.2.0-synthetic.1。设置 BUS_BUNDLE 指向发行包副本，GATEWAY_WHEEL 指向本轮独立构建的 1.1.0 wheel，SDK_DIR 指向获准 SDK 目录，OUT 指向仓库外尚不存在的目录。使用离线依赖缓存，重建 wheel 时需独立核准摘要。

```sh
export BUS_MANIFEST_SHA256=9ec7c9b0feee4b8e1347c7a808e41eb1e4c890ace6604ab0ae8079948c1e9323
export GATEWAY_WHEEL_SHA256=bdb5f5b8607b00dbe6d5a16abdba78bdd94d277700355f1c9af6da8857be37be
make verify-bus-mock
make verify-goas-gateway
```

第二条包含 `make verify-goas-window`。见[构建与扫描](../verification/goas/window/build.py)、[独立对照](../verification/goas/window/verify.py)和[网关验证](../verification/goas/window/gateway.py)。输出保留 scan.json、report.json 与独立程序。现场回放只在授权目录执行，不随合成命令取数。

### 分层结果

- 空目录下 Python 和 Java 各通过 3 个离线回放、8 个隔离模拟场景，模拟源累计调用 0 → 8 → 16。
- 五个 GOAS JAR 保留原类字节，静态候选由 10 增至 11。新增 LineReport.window 经 LineAnalysis、LineRepository、LineReader 到 DevMeasureHis.AclineDevMeasure，共四条调用边。扫描摘要 d0bc962bf4d5。未做 LLM 命名或图谱入库。
- 合成参照用代理核验一次 SDK 调用及 8 个参数，仅按回执的对象和列表长度重建返回。独立 Java 复编同一份 LineCount 源码并校验类字节，适配器为手写实验代码。独立进程只需程序和 P10 客户端。合成回放经 stdio MCP 返回 5 条、complete。对象不匹配、缺字段、回放未命中均拒绝。此对照不证明自动转写任意 JAR 或逐点值等价。
- 隔离 Data Gateway MCP 绑定程序和描述摘要，正常调用签发一次委托并返回 5 条。越界得到 bus_access_scope_exceeded，进入处理器后、委托前撤权得到 authorization_view_changed。拒绝响应可含诊断信息，校验业务结果未返回。准入、成功、越界、撤权后的源调用累计 0 → 1 → 1 → 1。
- 66 上只读、断网回放 Data Gateway P10.3 留存的两个样本。两份原生编码的 8 个字段和方法后缀均符合客户端请求，载荷摘要 ce7f6cc22ae7、e123e07d7b8c 与交接一致。现场对象键是 JSON 文本、成功码是整数，合成夹具使用类型化映射键和字符串成功码。两种表示均经同版独立 MCP 处理。已映射对象和未映射反例均为 0 条、unknown，空列表无法判定对象有效或数据完整。未新增现场调用。脱敏复验记录在 66 的 `/data/akg-dky3-dev/experiments/goas-window-20261215-141330/summary.log`。
- 66 留存清单摘要 7150859093d8 仍对应旧包，实际客户端和服务 JAR 摘要 75b0db59b95a、b3ff007d1b8d 与新包一致。Data Gateway 已在原目录同级的 `p10.3-20261215-manifest-supplement/` 补存新版清单与说明。2026-12-15 14:27 AKG 在 66 只读复核，使用 `stat` 和 `sha256sum -c` 确认补充目录权限 0700、两文件权限 0600，原清单摘要未变，补充清单摘要与上文发行包一致。原目录 11/11 份制品的大小及摘要均匹配新版清单，归档差异关闭。

下一项需获准生效应用的真实调用依据与已知非空窗口，确认操作、点结构、端点与 4004 等异常。若方法不同则另行评审。原线路筛选还缺第二路额定值。独立原应用同窗对照、盲测、生产授权与审计等价、[S07 签认](s07.md)仍待完成。未改常驻服务或正式注册。
