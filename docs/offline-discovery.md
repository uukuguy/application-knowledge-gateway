# 总线锚点逆向发现与异地交接

现场只需单文件 `akg-scan.pyz`、Python 3.12+ 和含 javap 的 JDK（实测 JDK 25）。AKG 端需要本仓库和 Python 环境，无需原始应用、Java 或扫描现场的目录结构。现场扫描与静态接收均无网络请求。可选的模型推断单独联网。仓库根目录执行 `make field-tool` 生成 `dist/akg-scan.pyz`。

## 现场扫描

在授权目录选定一个应用包作为入口。按固定顺序逐个列出允许分析的依赖。下面的文件名来自合成样例。换成实际制品时保持入口在首位。

```sh
python3 -I akg-scan.pyz goas-web.jar \
  --dep goas-common.jar --dep goas-domain.jar \
  --dep goas-repository.jar --dep goas-service.jar -o field.json
```

工具离线读取类文件，分批调用 javap，不启动应用、不加载目标类。输出必须是新文件。记录终端打印的整包 SHA-256，另经可信渠道交给接收方。摘要只能检验一致性，不能证明来源身份。

`akg.field/1` JSON 含制品文件名及摘要、类摘要与所属制品、方法签名及修饰符、显式调用位置、重复定义和跳过项。**这些名称与调用关系仍可能敏感**。按现场规则审查是否可带离。仅传递获准的 JSON，不传原 JAR、源码、配置、行数据、反汇编或凭据。禁止把现场包、报告或派生建议放入版本库。内外摘要绑定原始字节，不要格式化或修改换行。

## 在 AKG 环境发现

以下命令从仓库根目录执行，WORK 指向仓库外的授权目录。SHA 使用现场独立交付的 64 位十六进制值。示例中的接口属于电科院量测编译参照，国调现场须另核签名。

```sh
: "${WORK:?指定授权目录}" "${SHA:?指定现场摘要}"
python3 -m analyzer.receive "$WORK/field.json" --sha256 "$SHA" \
  --list-owner dcloud/bigdata/measure/DevMeasureHis > "$WORK/observed.txt"
```

核对观测清单与获准的 SDK 契约，挑选取数方法写入 `anchors.txt`，一行一条完整 JVM 签名。可先用合成样例的 `verification/goas/anchors.txt`。总线类未知时从契约确定 owner。列出的方法可能包含非取数操作。

```sh
python3 -m analyzer.receive "$WORK/field.json" --sha256 "$SHA" \
  --anchors "$WORK/anchors.txt" --external dcloud/ --external com/alibaba/ \
  > "$WORK/report.json"
python3 -m analyzer.review --report "$WORK/report.json" > "$WORK/review.json"
```

`--external` 仅声明已核实的非业务包前缀。示例排除 SDK 辅助类和 JSON 库，锚点仍按全签名匹配。不得用宽泛前缀掩盖缺失的应用依赖。退出码 2 表示输入错误或证据不足。先检查标准错误及报告 gaps。缺库要回现场补扫，冲突要查清实际依赖版本。嵌套包和多版本类不自动选择。存在未解析的动态调用时报告标注调用者和偏移，可作为不完整候选审查。

[识别模块](../analyzer/discover.py)从入口制品声明的方法出发限定可达范围，再从每个锚点按反向调用图计算最短距离。直接调用点深度为零。保留同一方法的不同偏移、多源分支和循环，制品和类摘要由 caller 的 owner 反查。候选规则选择没有上游调用者的公共返回值方法，或被非构造 void 方法消费的公共返回值方法。后者覆盖报表组合。site_ids 是从零开始的调用点索引，dependencies 包括传递依赖。调用图不证明路径曾执行。框架注入、反射、动态分派、仅有副作用的业务入口和跨层转发会带来漏报或误报。

## 从双包提出锚点

当应用说明中没有总线类名时，可将获准的 SDK 另扫一份。应用和 SDK 分别保留独立交付的摘要。SDK 的依赖按授权顺序放在它自己的扫描中。不要把扫描工具装进业务应用。下例的外部包前缀和来源只适用于电科院编译参照，现场以实际材料为准。

```sh
# 现场
python3 -I akg-scan.pyz measure.jar -o sdk.json

# 接收端
: "${WORK:?指定受控目录}" "${SHA:?应用扫描摘要}" "${SDK_SHA:?SDK 扫描摘要}"
export PACKAGE="$WORK/field.json" SDK_PACKAGE="$WORK/sdk.json" SHA SDK_SHA
export SDK_ORIGIN=epri_local EXTERNAL="dcloud/ com/alibaba/"
make -s review-sdk-scope > "$WORK/scope.json"
make -s propose-anchors > "$WORK/proposed.txt"
make -s review-sdk-scope ANCHORS="$WORK/anchors.txt" > "$WORK/delta.json"
```

前两条接收命令无需签名清单、业务说明、JDK、模型或网关。第三条在另有选定清单时使用。来源可填 `synthetic`、`epri_local` 或 `site_candidate`，来源声明不能验证制品身份。输出含内部名称，须按扫描包同等保护。

[双包核对](../analyzer/sdk_scope.py)逐个查看从入口制品经显式内部调用抵达的 SDK 方法。完整 JVM 签名在独立 SDK 中唯一声明、为公共抽象实例方法且有返回值时列为待核。每个调用点保留调用者、偏移、所属制品摘要和可达性。构造、无返回值、具体实现、重载不符、重名冲突和不可达方法保留原因。即使 `EXTERNAL` 已声明，未匹配 SDK 的其他非 Java 外部引用仍显示为 `outside_sdk`。未识别的具体代理、反射或动态分派需继续检查。布尔返回的写操作同样可能入选。核实契约和权限后再决定哪些是取数方法。

`proposal` 和 `selection` 分别给出从头重算的报告摘要、入口数、边数与缺口。对照 `difference.lost_entries`、`partial` 和各行 `sites` 可定位丢失入口、缺少的取数路径及其直接调用点。没有提议时返回码 2，仍可查看 JSON 中的未匹配项。提议清单可用于只读 `make discover ANCHORS=…`。导入继续使用显式审定的清单。静态候选、[接口回读范围](../verification/probes/README.md#国调接口和返回值核对)与[可复用算子](../verification/probes/README.md#留出调用类与算子选择)分别判定。

### 签名清单缩小的对照

2026-12-13，以 GOAS v7 扫描 1dc0d7cfe281 和本地电科院 SDK 扫描 49dfd5b00deb 验证按可回读方法限制发现会不会漏掉业务单元。重扫 SDK 整包相同。用 `make compare-bus-anchors` 的发行契约 f7c2abb66d4b 中两条 `readback_supported` 签名作为对照清单。其余输入与前缀固定。

| 清单 | 签名 | 单元 | 调用边 | 发现报告缺口 | 规范报告摘要前缀 |
| --- | ---: | ---: | ---: | ---: | --- |
| 不提供方法名，双包提议 | 4 | 10 | 44 | 0 | 91f0e9c56872 |
| 只选可回读方法 | 2 | 7 | 19 | 0 | f3133cf1d52f |

对照丢失 3 个入口，另有 5 项缺少部分来源。原报告的零缺口只描述给定锚点的覆盖。四签名重建结果与先前显式清单报告相同。`make derive-logic` 原包重放通过，隔离库复用已有 AKG 模型审计，`make import-units` 登记 2 个选中入口和 4 个依赖，重放新增 0。`make screen-operators` 对十项仍只提出一段计算，没有发布工具。另以 `make test-analyzer` 检查重载、同名冲突、错误摘要及未匹配的类。未连接国调总线，未确认现场实现或业务定义。

### 注入接口的待核路径

若入口依赖注入的读取接口，给出全部 SDK 签名也可能无法从显式边找到它。异地侧用 `make field-scan FACTS=1` 或包含事实的更高版本，列全获准的接口和实现依赖。把应用与 SDK 分开扫描。在接收端用上节的 `make review-sdk-scope` 查看 `dispatch`，与 `proposal` 分开复核。无显式提议时命令仍返回 2，`make propose-anchors` 不输出条件签名。

[接收端](../analyzer/dispatch.py)按接口、方法和完整 JVM 描述符匹配公开实例实现。按方法反查可能到达的 SDK 调用，允许桥接、嵌套接口及递归委托。只提供路径集合，不能据此认定这些调用在同一轮执行。核对以下三项。

- `entries` 列出可能的上游返回值入口及条件签名。即使只有一项可选实现，`selected` 仍为空。
- `interfaces` 列出调用点序号、实现方法、类与制品摘要。保留没有可见总线调用的实现。实际选用哪一项需另查生效配置与运行证据。
- `calls` 使用应用扫描包内原始下标和字节码偏移。跳转到实现的假设没有虚构调用点。显式报告、模型推断、入库和算子选择不使用这些假设。

扫描器从 class 文件接口表读取多接口和泛型声明。v1 不含实现事实，老版本漏采的声明需重扫。当前只支持直接声明的接口和当前类列出的实现方法。父类继承、代理、运行时生成的类型、缺失及重复依赖都可能造成遗漏。条件集合为空不能证明没有调用。

2026-12-13，运行 `make test-dispatch`，再从独立目录使用 `akg-scan.pyz` 70a9269c0dd7 扫描[三种实现](../verification/java/Deferred.java)、[递归委托](../verification/java/Layered.java)与合成 SDK 322e97d37849。仅验证程序运行固定合成 Java，不加载交付应用。

| 应用扫描摘要前缀 | 显式入口 | 待核入口 | 接口 | 涉及的原始调用点 | 同值运行对照 |
| --- | ---: | ---: | ---: | ---: | --- |
| fc6631c59b89 | 0 | 1 | 1 | 5 | 三次均返回 14，分别调用整数重载、长整数重载或不走总线 |
| 43763e54cc3f | 0 | 1 | 2 | 7 | 五次均返回 14，两个重载各一次，三次未取数 |

仅改变接口列表时，旧扫描 2830e39a8ca7 只保留本地实现。新扫描与单接口版本 f9a144aa9240 恢复同样的两条候选来源，排除同名类方法和字节重载。缺接口、缺事实、重复类与只有本地实现的对照均未补造路径。GOAS v7 显式报告仍为 91f0e9c56872。另两版只有判断策略经接口分派，均未多提出取数入口。以上结果不能替代现场链路取证。

### 逐次核对注入路径

已有获准的独立运行记录时，用同一应用和 SDK 扫描复核入口到取数点的连续调用栈。扫描器与[核对命令](../analyzer/dispatch_trace.py)均不加载应用。运行记录由应用侧提供，原始资料及下列输出均保留在授权目录。沿用上文双包参数，另行取得记录的文件摘要。

```sh
: "${TRACE:?受控记录路径}" "${TRACE_SHA:?独立交付的文件摘要}"
make -s check-dispatch-trace TRACE="$TRACE" TRACE_SHA="$TRACE_SHA" > "$WORK/checked.json"
```

[合成格式示例](../verification/dispatch_fixture.py)按一份部署、一个入口组装 JSON。只保存核对所需字段，不提供业务入参和响应正文。

| 字段 | 含义 |
| --- | --- |
| `schema`、`sdk_origin` | `akg.dispatch-trace/1`，与双包核对相同的来源声明 |
| `artifacts`、`sdk_artifacts` | 运行登记的全部制品 SHA-256，与两份扫描各自的主包及依赖顺序一致 |
| `entry`、`events` | 待核入口的完整 JVM 签名和 1 至 256 项观察。文件至多 1 MiB |
| 每项的 `event_sha256`、`anchor`、`frames` | 独立观察编号的 SHA-256、实际观察到的 SDK 接口签名和从入口到直接调用者的栈。无栈时填 `null` 与空列表 |
| 每帧的 `method`、`offset`、`class_sha256` | 实际执行方法的完整签名、当前调用指令字节码偏移和该版本类文件的 SHA-256。最多 128 帧，保留递归的重复帧 |

按 `event_sha256` 去重。同一编号下内容冲突时整项待核。不同编号不保证样本独立。逐帧核对类修订、相邻跳转、接口实现和末端重载。返回 `sites` 为按执行顺序排列的应用包原始位置序号，`bindings` 记录实际栈跨过的接口及目标位置。只要有一帧不符就不输出该条路径。没有记录不能判定没有取数。全部相符时返回 0 和 `stack_match`，仅说明已提供的栈与两份扫描相容。缺项及冲突返回 2 和 `inconclusive`，输入无法解析或文件摘要不符时返回 2 且不输出报告。无法核实记录真实性或排除漏采和拼接，不能据此推论参数值、其他分支或业务定义，不改动显式边或工具。

2026-12-13，`make test-dispatch` 仅在固定合成程序里使用[观察器](../verification/java/Witness.java)记录两种 SDK 重载。Temurin 25.0.3 默认运行和解释运行得到相同的描述符及[字节码位置](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/lang/StackWalker.StackFrame.html)。独立命令重放上节两个扫描包，结果如下。

| 输入 | 实测结果 | 核对输出摘要前缀 |
| --- | --- | --- |
| 三个直接注入样例 | 匹配 4 帧、3 帧各一条，未观察到一条 | 149e848427f7 |
| 五个泛型样例 | 匹配 5 帧、6 帧各一条，未观察到三条。6 帧路径的原始位置为 7、13、10、13、12、15 | e88b0b343f36 |
| 两条有效记录加一份重复交付 | 匹配两条，去重一条 | ab9784fe471c |
| 增加同编号不同调用栈及一条空记录 | 匹配一条，冲突与空记录各留一项待核 | d916f99ef6ca |

另测错版制品、依赖顺序、重载替换、缺失桥接帧、布尔偏移等十三项反例，均未返回部分路径。没有现场运行记录，异步、代理和跨线程接续尚未覆盖。

## 复核与入库

review.json 包含候选、调用点、未决项和建议格式。可在获准的 AI 环境或人工复核后生成建议文件，入库时加 `--suggestions "$WORK/notes.json"`。建议绑定报告摘要、精确入口和本单元的调用点编号，只能补充标题和问题。工具本身不向模型发送资料。未填写时以类名和方法名作为待审标题。通过目录 MCP 核对模型及字段、查询 MCP 验证取数应另存依据，禁止把同名字段推断为映射。

```sh
: "${DRAFT_DIR:?指定部署的工作台草稿目录}"
uv run --locked python -m analyzer.receive "$WORK/field.json" --sha256 "$SHA" \
  --anchors "$WORK/anchors.txt" --external dcloud/ --external com/alibaba/ \
  --namespace goas-synthetic --draft-dir "$DRAFT_DIR" > "$WORK/receipt.json"
```

本机 local-dev 通常使用 `$HOME/.config/akg/local-dev/state/local-dev`。首次演练可选仓库外空目录。namespace 应为稳定的应用标识。只有带草稿目录、命名空间和现场摘要才写入。每个直接锚点调用位置投影为可共享的静态取数节点，业务单元保存 Logic IR 草稿和证据引用。完整跨包路径保存在同库 discovery_evidence 表。草稿和导入记录在同一事务提交，重放保护已有人工编辑，变更修订另建草稿。可按知识卡证据 ref 读回原报告。

```sh
python3 -m analyzer.review --draft-dir "$DRAFT_DIR" --revision "$REF"
```

只需导入部分入口时，使用 `make import-units ENTRIES="$WORK/entries.txt"`，每行一条报告中的完整 JVM 入口签名。系统先核验全量报告和审计，再选择指定入口及其调用可达的下游单元。未知签名、重复或空清单会报错。证据表仍保留完整报告。省略 ENTRIES 时导入全部。

导入不会创建执行规则、注册 MCP 服务或授予权限。缺口除已标注的动态调用外均阻止自动入库。单元超过工作台 20 项工具限制时整批拒绝，须复核业务拆分。扫描限制为每包 256 MiB、单类 4 MiB、类合计 128 MiB、10000 个类、1024 个制品，交接文件上限 64 MiB。

## A03.2 与 GOAS v1 实验

2026-12-12，假设显式跨包调用可在不交付 JAR 时恢复，公共返回值边界能识别合成报表中的业务方法。执行 `make test-analyzer` 和 `make discover-goas`。前者用单包、拆包、缺包、双向冲突顺序、改名、错误签名、重载与诱饵做对照。完整拆包恢复 3/3 边，缺包和冲突无候选。后者先构建五包，再在临时目录用独立工具扫描，接收子进程清空 PATH，仅以交接 JSON 和签名表分析。评分程序在报告形成后单独读取答案。

GOAS 的 56 条内部边中有 40 条通向锚点，另有 4 个 SDK 调用点。实测匹配 44/44，入口 10/10，10 组潜在来源均匹配。4 个 invokedynamic 位置未解析。两次扫描输出同摘要。接收端创建 10 份草稿、4 个共享静态取数节点，重复导入新增 0 份，人工改名保留。local-dev 合成导入经图谱 API 和证据回读核实。中文建议由本次助手参考已知场景整理，没有进行独立 AI 盲评。该结果仅覆盖已知合成结构，生产召回率、字段语义及运行等价尚无结论。

## Makefile 快捷入口

`make help` 列出目标。仓库环境可按以下顺序使用。DEPS 和 EXTERNAL 是空格分隔的列表，依赖文件名含空格时使用前文逐项传参的命令。仅在授权现场执行 field-scan。接收侧使用现场独立交付的 SHA，按业务范围复核 observed.txt 后再准备 anchors.txt。

```sh
make field-scan APP=app.jar DEPS="service.jar common.jar" OUT="$WORK/field.json"
export PACKAGE="$WORK/field.json" ANCHORS="$WORK/anchors.txt" REPORT="$WORK/report.json"
make list-anchors OWNER=dcloud/bigdata/measure/DevMeasureHis > "$WORK/observed.txt"
export EXTERNAL="dcloud/ com/alibaba/"
make discover SHA="$SHA" > "$REPORT"
make review-units > "$WORK/review.json"
make import-units SHA="$SHA" DRAFT_DIR="$DRAFT_DIR" NAMESPACE=goas-synthetic > "$WORK/receipt.json"
make show-evidence DRAFT_DIR="$DRAFT_DIR" REF="$REF" > "$WORK/readback.json"
```

REF 取自回执的 import.revision。review-units 只整理证据及建议格式，不发起推理。已有审阅建议时给 import-units 增加 NOTES 参数。

## AKG 的模型推断

接收端可显式调用 [semantic 模块](../analyzer/semantic.py)。必须提供数据目录。每轮输入包括静态证据、命中目录的候选对象及调用链上的关联单元。应用说明可空。CONTEXT 可指向获准的纯文本简述或手册摘录，最多 4000 字符。默认不读取旧草稿、业务答案、测试输出或源码。只按明确的调用链传递下层候选及其未决项。MASK=1 以编号替换应用方法名，保留 JVM 描述符与总线签名，用于测量命名依赖，不能保证脱敏。

**infer-units 会向所选模型服务提交上述资料**。默认使用 local-dev 当前选中的模型，可按部署配置 AKG_ENV 和 AKG_DIR。先核实授权边界与模型去向。以下为合成示例，执行前先运行 make discover-goas。OUT 使用新目录。常规构建、现场扫描、review-units 和回归测试都不调用模型。

```sh
export REPORT=verification/goas/build/discovery.json
export CATALOG=verification/goas/catalog.json
make infer-units OUT="$WORK/no-context"
make infer-units OUT="$WORK/brief" CONTEXT=verification/goas/brief.txt
make infer-units OUT="$WORK/masked" MASK=1
make score-goas-semantics AUDIT="$WORK/no-context/audit.json"
```

audit.json 保留模型、配置修订、请求与提示摘要、每个候选的建议或弃答、调用点、推断依据及未知项。notes.json 是兼容旧工具的建议子集，缺少弃答和模型来源。入库优先用 AUDIT，不能与 NOTES 同用。仍需提供前述 PACKAGE、ANCHORS、SHA、EXTERNAL 和 DRAFT_DIR。新审计文件的推断、评分和入库必须使用同一 CATALOG。旧审计保留原输入校验方式。

```sh
make import-units PACKAGE="$PACKAGE" ANCHORS="$ANCHORS" SHA="$SHA" \
  EXTERNAL="$EXTERNAL" DRAFT_DIR="$DRAFT_DIR" NAMESPACE=goas-llm-blind \
  AUDIT="$WORK/no-context/audit.json" > "$WORK/import.json"
```

入库复核报告修订、推断格式、候选覆盖和引用归属。每项至少引用本单元入口的一个调用点。名称与推断属于待审建议，弃答保留技术入口和待核问题。不同实验应使用独立草稿目录或命名空间。不得用摘要代替签名鉴权，也不能用结构校验代替语义审核。

### 目录与已识别单元

CATALOG 使用电科院目录 MCP 的 discover_business_objects 返回值中的 data 对象，或经核准的同结构快照。仅保留可查询条目的 object_type、label、可选 aliases 和 field_labels。输入中只传命中的投影，不传连接信息、表记录或整份目录。**模型会收到命中词义和关联单元名称**，须先核对模型部署与资料授权。真实目录应存仓库外。合成目录只用于研究，不用于实际应用。遮蔽模式不通过原始方法名检索目录。

[关系推断](../analyzer/contextual.py)从调用点按完整签名重算可达路径，区分调用和被调用，保留最短路径编号。共享同一读取器不能证明单元互调。先推断下层，再把已命名候选的标题、未知项和目录引用传给调用方。循环内同时处理，不能互相证明。提供 KNOWN 时，已有同报告关联单元可作为上下游参考。待审结果保留其推测性质，弃答不作为先验。目录无命中且没有关联命名时只接受弃答。

如需复用已保存的推断，显式选择来源命名空间。只读导出与当前报告摘要一致、有建议且草稿证据仍匹配的条目。核对导出的标题与修订，排除不适合作为先验的内容。不要在盲测中导入已知答案。给新实验选择新的目标命名空间。

```sh
make known-units REPORT="$REPORT" DRAFT_DIR="$DRAFT_DIR" NAMESPACE="$SOURCE_NS" > "$WORK/known.json"
make infer-units REPORT="$REPORT" CATALOG="$CATALOG" KNOWN="$WORK/known.json" OUT="$WORK/next"
```

模型须返回本单元实际使用的目录编号、全部应核对的已识别关系编号和自身调用点。复核或入库重算各批次的路径、可选目录、上下游引用及响应摘要。缺失引用、跨候选引用或修订变化会中止。结构校验不能阻止语义误判，候选关联不授予执行权。

## 可选的实现证据

默认仍生成 akg.field/1。现场显式选择 `--facts` 后生成 akg.field/2，接收端命令相同，旧接收端需先更新。现场打包时需核对数值与业务条件是否允许带离。

```sh
python3 -I akg-scan.pyz app.jar --dep lib.jar --facts -o enriched.json
make field-scan APP=app.jar DEPS=lib.jar FACTS=1 OUT=enriched.json
```

两个命令任选其一。只有附加 `--allow-keys 文件` 或 `KEYS=文件` 才会收集获准的字符串实参。文件每行一个严格匹配的标识符。只支持调用前相邻、直接加载的末位 String 参数。不要将配置、凭据、真实 SQL 或原始记录列入清单。方法名遮蔽不会隐藏显式允许的数据键或 JVM 类型。提交给模型前仍需核对可披露范围。

[观察项提取](../analyzer/facts.py)按完整 JVM 方法签名存储偏移、类别和值。jump 记跳转条件及目标偏移，catch 记异常表保护区间和处理位置。return_if 仅识别局部布尔返回模式。scaled_skip 记录带整数倍数的绝对值比较和跳转，不能推出单位。parse_fallback 要求同一局部数组、相同写入字段和 NumberFormatException 处理模式。possible_implementations 只给直接声明单接口的同签名方法做候选提示，不断言动态分派。证据缺失不能解释为业务规则不存在。当前尚不支持任意字节码的完整数据流、SQL 模板或通用跨方法参数绑定。

`make test-masked-goas` 是 check-goas 中的离线对照，检查三个输入组的入口和调用点一致、应用方法名遮蔽、字符串边界和局部比较模式。显式运行 `make infer-masked-goas OUT="$WORK/new-run"` 才会用合成目录分层调用模型，分别保存 calls、logic、keys 的推断及评分。详情见[遮蔽对照](../verification/goas/README.md#增强证据遮蔽对照)。

## 表达式 AST

已保存的导入草稿可通过同部署的 `/#studio?ast=<草稿ID>` 打开表达式树。草稿 ID 来自该部署的草稿列表，未保存的编辑不会被链接替换。

现场使用 `FACTS=1`，按上面的流程发现并导入。工作台从业务知识图谱打开对应草稿，进入「业务单元设计 → 表达式 AST」。展开比较左右两侧或主路径与回退路径，核对方法签名、方法内偏移、入口与下游关系。点击「待核此项」记录叶节点，或用「加入待核问题」记录整棵树。在「业务定义」中补充问题并显式保存。节点路径以 0 为根，子节点按 0、1 编号，仅在该报告和方法内解释。标记不会修改判定规则或授予执行权。

[共用转换器](../workbench/expressions.py)将三种已匹配的局部观察转换为 `akg.expression/1`。例如 `abs_x*10:lt:y*9:130` 表示当 `abs(x) × 10 < y × 9` 时跳转到偏移 130。不能据此断言业务字段、单位或最终筛选动作。布尔返回只恢复局部比较，解析回退只恢复主备索引和触发异常。单独的跳转、运算或常量不足以拼接成树。变量名不跨树绑定。当前没有完整 Java 源码 AST。

分层推断按本批方法范围附带树，与目录、已识别单元关系共用同一请求摘要。遮蔽时沿用方法代号。旧审计按原输入重放。工作台从原导入记录取证，核对报告摘要、命名空间、入口和草稿标识。另存副本、引用缺失、未启用增强扫描和未命中支持模式都不会补造树。未导入的复杂报告仍受原入库条件约束。

### 操作数来源与人工字段意见

使用新版 `make field-tool` 和 `FACTS=1` 重新采集。[扫描模板](../analyzer/columns.py)保留列表调用、数组下标、Map 键、取值列参数、读写偏移和缺值守卫。只支持当前已验证的字符串数组迭代、静态构表方法和带守卫的整数查表比较。额外赋值、无法匹配的守卫或投影都会留下缺口。旧包可读，缺少这些证据时不会补造来源。

打开导入草稿的「表达式 AST」，展开「追踪 x」或「追踪 y」。下标从 0 开始。总线路径只沿报告内唯一的静态调用继续，遇到分叉、环或超过 64 个调用点时留空。列表调用到总线之间仍是调用关系，未逐条验证包装方法的返回值。确认列含义还需要独立的行格式契约或同版本样例。

通过 `AUDIT` 与 `CATALOG` 导入分层推断时，工作台按路径展示命中的目录对象与字段候选。即使模型放弃命名，也可以复核。核对外部依据后，可在「人工复核意见」中选择字段，或选「未确认字段」撤销。保存后写入知识卡草稿的 `AKG-Operand` 证据，不写入 Logic IR 映射或规则。

默认 `known-units` 只导出已有名称。显式加入字段意见时使用以下命令。输出也包含同一命名空间的已有名称，提交给模型前需核对披露范围。

```sh
make known-units REPORT="$REPORT" DRAFT_DIR="$DRAFT_DIR" NAMESPACE="$NAMESPACE" FIELDS=1 > "$WORK/reviewed.json"
make infer-units REPORT="$REPORT" CATALOG="$CATALOG" KNOWN="$WORK/reviewed.json" MASK=1 OUT="$WORK/new-inference"
```

导出记录包含草稿修订。推断及审计重放核对报告、目录摘要、候选、方法位置、操作数、路径和字段。遮蔽后无法重复匹配目录词项时拒绝复用。意见仅进入对应候选，不沿调用链自动转给上层。导出文件是快照，草稿修改后应重新导出。操作不会自动调用模型、登记正式工具或完成签认。

### 合成指标核验

`make test-metrics-goas` 从五个合成 JAR 重建增强扫描，运行离线正反例。当前核验器只接受 GOAS 合成契约。两个文件分别描述适配器返回行和指标定义，都不包含业务单元标题、阈值或评测答案。

```sh
base=verification/goas
export REPORT="$base/build/masked/keys.json" CATALOG="$base/catalog.json"
export ROWS="$base/row-contract.json" DICTIONARY="$base/metric-dictionary.json"
make verify-metrics DRAFT_DIR=
```

默认只打印核验结果。显式指定已有草稿库 `DRAFT_DIR` 时，按报告与目录摘要在独立表中保存结果，同版本重复执行幂等，遇到冲突拒绝覆盖。图谱可按指标编码精确反查。按字段名仍是目录候选范围。AST 展开操作数可查看合成口径、列号和两份证据的摘要。原草稿、模型审计和执行权限不变。后补的核验结果不能证明旧模型见过指标。

对新推断同时指定 `ROWS` 和 `DICTIONARY`，例如在上述环境中运行 `make infer-units MASK=1 KNOWN= CONTEXT= OUT="$WORK/new-run"`。仅投影当前单元中两侧调用路径和目录命中均一致的指标对。原始合成契约留在本地审计中，重放时重新核对。省略两项沿用原推断。模型调用与核验入库分别触发。

[核验器](../analyzer/metrics.py)核对完整签名、适配层与读取层 JAR 摘要、获准的数据键、行下标、关联键标识域、目录字段、指标唯一性、量纲和单位。不自动换算单位。标识域一致只说明合成约定允许关联，不能证明每行都能匹配。未证明包装方法的数据流、实际分支或现场计量口径。

### 有界返回值表达式

`make field-scan APP=app.jar DEPS="a.jar b.jar" LOGIC=1 OUT=values.json` 使用 `--logic` 生成 `akg.field/3`，包含 `--facts`。如需批准过的字符串参数，另加 `KEYS=identifiers.txt`。现场应核对数值、分隔符和条件是否允许带离。默认扫描和单独的 `--facts` 保持旧格式。接收端依据完整描述符和方法内偏移重新关联调用点编号、唯一可见的总线路径及依赖候选。对没有唯一来源的调用保留未决项。

[返回值分析](../analyzer/returns.py)只还原受支持的正常返回表达式，按操作数顺序保留参数、整数运算、数组列、条件选择、部分 Java 库函数和调用结果。一般字符串只留下位置。方法内至多追踪 512 步，展开树至多 192 个节点、26 层。未支持的循环、异常处理或超限会记下理由和偏移。未解析的方法不能视为恒等映射，正常返回表达式也不证明所有分支都能到达。工作台「表达式 AST」中按入口、下游展示，核查时应结合 [反例实验](../verification/goas/README.md#返回值和减法方向)。

### 合成返回值量纲与模型命名

`LOGIC=1` 报告采用 `akg.grounded/1`。模型可读本层公式、调用关系、相关目录和下游推测，回复限于名称建议或弃答、问题、未决项及所用词项。系统从扫描证据重算公式、入口引用和依赖引用，复放时逐项校验。缺少本层可解释操作或目录线索不允许命名。AST 摘要不执行代码，模型推测和弃答理由都应人工复核。

[返回值量纲实验](../verification/goas/README.md#循环取值与返回值量纲)采用 `akg.synthetic-rows/2` 和 `akg.synthetic-metrics/2`。两份文件需同时标记合成且范围一致。字典只约束已识别的取值位置。无依据不传播单位，不自动进行数值换算。合成专用命令如下，第二步会调用所选模型，输出使用新的本地私有目录。

```sh
make test-values-goas
export REPORT=verification/goas/build/returns/report.json
export CATALOG=verification/goas/values/catalog.json
export ROWS=verification/goas/values/row-contract.json
export DICTIONARY=verification/goas/values/metric-dictionary.json
make verify-metrics
make infer-units MASK=1 OUT="$HOME/.local/share/akg/goas/value-review"
```

### 多路集合与范围核对

`make field-scan COLLECTIONS=1` 或单文件工具的 `--collections` 启用 `akg.field/5`，包含逻辑与观察记录，可同时指定查询策略。只识别受限的逐行取键、短路合取、列表合并和包含或排除判断。按完整 JVM 签名、操作数方向、实参和集合写入位置验证。未知分支、额外写入或无法关联的辅助调用保留缺口。扫描包不含源码、未批准的字符串内容或行数据。

[合成对照](../verification/goas/README.md#多路集合与命名范围)使用 `verification/goas/sets/` 下的 catalog.json、row-contract.json 和 metric-dictionary.json。取数键清单仍须显式传入 KEYS。按已有流程将三份合成材料分别作为 CATALOG、ROWS、DICTIONARY 传给 `make infer-units MASK=1`，接收端用 `make verify-metrics` 复核。属性证据独立于量纲检查，图谱按实际使用的合成字段编码反查。入口参数和辅助方法参数均从 0 计。

`akg.result-scope/1` 区分提供返回列的对象与只参与筛选的对象。多路合并时检查建议是否引用全部依据，列出的对象是否只覆盖子集。标签重合按最长匹配，无法区分时要求复核。无对象名时检查是否概括合并或去重操作。仅对命中冲突的候选重新询问一次。审计保留初答、复核请求摘要和终答，回放不调用模型。复核仍冲突就不采用该名称，也不把它作为已识别的下游单元传递。标题初筛仅能发现显式范围冲突，无法排除同义词误判、无依据的上位概念或业务含义偏差。模型弃答时仍可在图谱、表达式 AST 和证据核验页检查合并规则。

### 动态函数与消费位置

`make field-scan FUNCTIONS=1` 或单文件工具的 `--functions` 启用 `akg.field/6`，包含 v5 的证据。现场工具只读类文件和静态反汇编，按方法和字节码偏移核对调用点、常量池、[引导记录](https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-4.html#jvms-4.7.23)与 [LambdaMetafactory](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/lang/invoke/LambdaMetafactory.html) 的受支持签名。核对捕获的参数、静态目标和实际消费位置。回调独立记录，不增加普通显式调用数。接收端不需要 JDK。

支持特定的 List.stream 过滤、逐行投影和拼接，以及 TreeMap 的 Map.merge 数值合并。拼接只保留冒号、逗号和分号三种标点标识。仅能定位函数目标时显示 `bound_only`，不能支持的目标为 `unsupported`。二者均保留缺口。只有完整匹配返回路径才标为 `consumed`。这不证明分支曾在生产执行。

运行 `make prepare-functions-goas`，使用 `verification/goas/build/functions/` 内生成的三份合成材料，按[多路集合](#多路集合与范围核对)的步骤核对。运行 `make test-functions-goas` 检查变体和反例，`make verify-functions-goas` 独立复算基线。指定 DRAFT_DIR 和 NAMESPACE 时只给同一报告和工具修订的草稿登记[合成结果](../verification/goas/README.md#动态函数与列角色)。AST 可由消费位置跳到对应的回调表达式。不推断任意函数对象、并行流、反射或业务编码的换算规则。

### 参数化查询

现场只有在允许导出指定表和字段标识符时才使用 `--query-policy`。此选项启用 `akg.field/4`，包含 v3 的逻辑证据。命令示例使用独立的合成制品。先在开发环境运行 `make test-queries`，以下命令从仓库根目录执行并写入新的输出路径。

```sh
python3 -I dist/akg-scan.pyz verification/queries/build/base/app.jar \
  --dep verification/queries/build/base/lib.jar \
  --query-policy verification/queries/policy.json -o "$WORK/transfer.json"
```

也可用 `make field-scan` 设置 `QUERY_POLICY`。[样例策略](../verification/queries/policy.json) 以完整 JVM 描述符指定接口。仅支持首参为常量查询、后续 1–12 个参数为 int 或 String、返回 String 的接口。仅识别单表、显式列序、全部条件为 AND 连接的“字段与 ? 比较”。导出获准的表、列、比较符、调用位置和策略摘要。字符串原文与参数取值不作为查询证据导出。v3 原有数值证据、类名和方法签名仍需现场审查。

接收端按返回值使用路径追踪每个占位符。序号从 1 起，方法参数从 0 起。转换或多源无法消歧时记录缺口。模型推断需有同一目录的 `query_source` 指明来源和字段标签。查询投影只发标签、比较符、调用点与参数编号。缺字段、映射多义或查询不完整时该路径所涉候选禁止命名。图谱、扫描恢复与表达式 AST 可核对位置和名称，目录显示顺序不能推导实际返回串格式。见[四版合成对照](../verification/queries/README.md)。

## 从报告派生 Logic IR

`make derive-logic REPORT=... [PACKAGE=... SHA=...]` 将 v3 或 v4 发现报告投影为只读的 `akg.recovered-logic/1`，按规则生成 `akg.recovered-card/1` 及 `akg.unit-checks/1`。输入是原始发现报告，不接受含入库回执的输出。指定原始扫描包和独立交付的整包摘要后，AKG 重新校验并按报告锚点和排除范围重建报告，逐字节规范化比对。未提供时标为 `report_only`。重放证明包、锚点、报告三者一致，仍需另核来源身份和锚点是否完整。

每条规则包含稳定标识、类型、结构、显示文本及位置。方法描述符、制品名、制品与类摘要保留在 origins 中。通过 source.method 查表，按 offset 复核方法内偏移。查询保留选取列和参数位置，回退保留条件和真值、假值次序。跨过另一业务单元时只记录依赖，下层规则由下层单元负责。工作台用同一投影显示只读规则，人工规约与判定规则保持独立。

### 变更影响

```sh
make test-queries
BASE=verification/queries/build
make derive-logic REPORT="$BASE/base/report.json" > "$WORK/base-logic.json"
make compare-logic BEFORE="$BASE/base/report.json" \
  AFTER="$BASE/exclusive/report.json" > "$WORK/impact.json"
```

可同时传入 BEFORE_PACKAGE、BEFORE_SHA、AFTER_PACKAGE、AFTER_SHA 核实两端来源。主包文件名、锚点集合、外部包前缀、集合扫描模式或查询策略不同时拒绝自动对齐。业务入口按完整签名匹配，不靠近似名称合并。结构摘要排除偏移、临时候选编号、调用点编号及显示标签。比较结果分别保留规则变化、已证返回值的影响、可能影响、未能评估、仅制品变化和观测内容相同。新增与移除单列。合并新旧两版依赖，按每个起点给出一条最短路径。证据不完整时不能以空列表推定相同。即使结果相同也不能授予执行权或主张业务等价。

### 证据核验

从业务知识图谱的单元详情选「证据核验」，或在业务单元设计中打开同名标签。核验按代码证据、目录、合成验证、现场验收分层。只有经过同一报告重放的导入才有原包核验记录。可用相同入库命令复核旧版本。与既有建议冲突时不更新。按命名空间、入口、报告及工具修订隔离，既有人工草稿不会被写回。

`make verify-queries` 重新编译并运行仓库内的合成查询标靶，对照只使用内存样例的受限 IR 解释器。指定 DRAFT_DIR 和 NAMESPACE 可把各样例摘要单独登记到相符的合成草稿。该命令不接受外来 JAR 或执行请求中的代码。页面按逐例摘要复算匹配数，不将模型命名、合成对拍或静态证明升级成现场结论。见[实验记录](../verification/queries/README.md#逻辑版本与核验)。

`make verify-sets-goas` 按同一方式对合成五包应用的多路集合做独立对拍。只有入口、报告、命名空间、工具修订和规则摘要均匹配时才能登记，重复登记不改草稿。

### 独立目录核对

[采集器](../analyzer/snapshot_catalog.py)只使用 local-dev 当前配置的 local-integration 网关及已发布的电科院目录 MCP。单独调用时由 uv 提供 Python MCP SDK 1.30.0。工作台、扫描工具、运行包和离线测试均无需该依赖。以下命令需要授权的本机历史 SQLite 副本。SNAPSHOT 必须指向仓库外的新文件。目录版本与网关契约在采集前后都要一致，服务没有保证跨请求的事务快照。

```sh
export AKG_DIR="$HOME/.config/akg/local-dev"
export DRAFT_DIR="$AKG_DIR/state/local-dev"
export SNAPSHOT="$WORK/catalog.json"
make snapshot-catalog TYPES="common_station substation plant line line_end load section generator"
make compare-catalog REPORT="$WORK/report.json" AUDIT="$WORK/model/audit.json" \
  CATALOG=verification/goas/build/functions/catalog.json NAMESPACE=goas-llm-functions
```

先按原批次导入待审草稿并运行 `make verify-metrics`。上例假设 WORK 为私有目录，已有这一批次的报告、审计和按 `make prepare-functions-goas` 生成的原合成目录。每次只需为现场实际允许核对的对象指定 TYPES。采集工具只调用发现、契约和元数据接口。保留对象类型、中文名、字段标签、类型类别、单列主键、引用类别及来源摘要。物理标识仅取摘要。无明细、SQL 或连接配置。文件仍按授权范围保管。

[对照程序](../analyzer/compare_catalog.py)离线重放原模型审计和合成字段契约，不调用模型，不把历史副本内容写入推断输入。按命名空间、报告和原草稿定位，核对完整工具修订、来源及验证版本。[匹配](../workbench/catalog_review.py)只用返回路径中有列证据的字段。对象名一致或名称尾部包含原对象名时列为候选。对象代码相同而名称冲突、多对象歧义或无命中时不画独立目录边。字段名可带所属对象名前缀。标识与 ID 的替换仅限单列主键。多个候选列不自动选取。编码引用、一般引用、标签不全、未命中、类型与单位待核分别记录。

草稿不变，投影与引用追加至单独两张表。重复相同输入不新增记录。更换投影要用 `PREVIOUS` 传上次返回的完整 projection 摘要。原始审计、工具或字段依据变化时，需要复核原批次。当前引用有误或新投影损坏时不显示以前的候选。摘要校验保护版本关联，不能证明外部文件来源可信。目录列同名无法证明真实网关返回顺序、样本分支、实际单位或生产权限。详见[图谱核对](graph-exploration.md#电科院目录的独立核对)。

## 状态分支和码表

`make field-scan STATES=1` 启用 `akg.field/7`。单文件工具的 `--states` 包含 v6。未指定 `CODES` 时字符串保留为不透明叶。指定 `CODES=verification/goas/states/approved-codes.txt` 只适合仓库合成标靶。现场需单独审定有序的短码清单。中间包只含整张码表的摘要、长度和获准项的位置。顺序变更须重新核对。不能据此授予状态码业务含义。

范围限于逐行读列、文本比较、整数守卫、按键写入有序表及受支持的纯辅助方法。改成另一种写法或替换写入操作可能无法恢复。运行 `make prepare-states-goas` 用 build/states 下的三份合成契约，按[多路集合](#多路集合与范围核对)流程生成并核验建议。缺少同版合成码表时不命名状态操作。重放按原策略版本，形式错误仅修正一次，错误引用直接失败。[八版反例](../verification/goas/README.md#状态分支与逐键写入)验证分支差异。静态公式无法证明某次调用经过哪些分支。

## 按原顺序追加的循环

`make field-scan ORDERED_ROWS=1` 或单文件的 `--ordered-rows` 启用 `akg.field/8`，包含 v7。v1 至 v7 仍可接收，不会据此自动补出缺失的循环。新增内容是受限循环的局部位置、列号和跳转关系，仍须按现场规则审查。

[循环识别](../analyzer/ordered_rows.py)限于接收一个整数、返回 List 的实例方法。要求新建 ArrayList，按 List 的迭代器依次读取 String 数组，按一个整数字段与入参比较，用同一行另一列追加后直接返回。比较按列在左统一方向。接收端重新核对签名、条件跳转目标、读列、解析和追加位置，持有报告和独立摘要时还可从原包重放。实际调用取数、任意控制流、异常处理及副作用不在支持范围内。去重、提前退出、排序等变体保留缺口。

`make screen-operators` 对同版合成行契约和目录做字段核验，比较定义时保留条件、投影、单位、顺序和重复项。参见[三种调用方的复用实验](../verification/probes/README.md#普通循环与同一算子)。静态匹配不授权执行。

在筛选结果中，`candidates` 为可复核的静态计算，`template.matches` 单列与[已选模板和两项字段角色](../verification/probes/README.md#字段角色与工具修订)一致的候选修订。图谱的静态取数节点记录来源，不能据其数量推导独立工具数量。

## 跨包比较算子定义

`make compare-operator-scans SCANS=/授权目录/scans.json` 在接收端重放多份扫描，逐份核对报告、合成目录、行契约和指标字典，再按算子定义及两列的语义角色分组。输入是 JSON 文件，示例如下。所有路径相对清单目录并位于其中。使用经独立渠道收到的实际整包摘要。可传 1 到 64 条记录，单条也可核查一个类中的多处调用。

```json
{
  "schema": "akg.operator-scans/1",
  "scans": [
    {
      "package": "a/field.json",
      "sha256": "替换为第一份整包的 64 位十六进制 SHA-256",
      "report": "a/report.json",
      "catalog": "a/catalog.json",
      "rows": "a/rows.json",
      "dictionary": "a/dictionary.json"
    },
    {
      "package": "b/field.json",
      "sha256": "替换为第二份整包的 64 位十六进制 SHA-256",
      "report": "b/report.json",
      "catalog": "b/catalog.json",
      "rows": "b/rows.json",
      "dictionary": "b/dictionary.json"
    }
  ]
}
```

`scans` 保存传输包、发现报告及三份字段依据的摘要，另列未选入口和缺口。相同的五项摘要只记一次。`groups` 按完整 JVM 签名计算入口数，按类名计算调用类数，类摘要与入口共同标识实现版本。修改锚点、重打包、变更代码或字段依据后仍可逐条回看对应的候选修订。任何包无法重放或字段核验失败时不输出部分结果。

| 结果 | 含义 |
| --- | --- |
| `single_entry` | 一个入口，可能有多份记录 |
| `same_caller` | 同一类内有多个入口 |
| `multiple_callers` | 至少两个调用类分别有可通过扫描缺口检查的依据。仍需检查公共读取层及业务场景 |
| `incomplete_coverage` | 缺口影响跨类判断，或仅有不完整报告 |
| `binding_conflict` | 相同类字节与入口被赋予不同算子标识，相关组都需要复核 |

缺口检查沿用待审导入的规则，动态调用的局部限制仍需读具体报告。静态计数不证明应用独立或实际执行。命令不取数、不运行目标应用或模型，也不发布工具。详见[重复交付及反例](../verification/probes/README.md#跨包复核和重复交付)。

另外执行 `make verify-operator-coverage SCANS=/授权目录/scans.json` 可将同一清单与[独立的合成运行对照](../verification/probes/README.md#按候选修订核对合成运行证据)逐项核对。输出 `akg.operator-scan-trials/1`，`trial` 是本次固定合成程序的参照，`sources` 仅在报告和候选均相同时标明匹配的批次，`matched_entries` 按入口去重。其余定义单列。重新打包、覆盖不全或字段冲突时不得沿用其他修订的结果。工具归档只在临时目录构建，不运行交付方的代码。

### 留出调用类复核

要检查另一个调用类能否复用某段计算，先将两侧的扫描条目分别写入上面的清单。每份清单都要能独立重放。

```sh
make compare-operator-scans SCANS=/授权目录/basis.json HOLDOUT=/授权目录/other.json
make verify-operator-coverage SCANS=/授权目录/basis.json HOLDOUT=/授权目录/other.json
```

第一条只做静态分析。接收端先在 `SCANS` 中按计算、字段角色与单位分组，保留至少两个不同调用类都有完整依据且没有绑定冲突的定义。支持的逻辑形态限于单一读取、一个整数比较和按原顺序返回一列。方法名、已选工具模板、运行回执和模型建议不参与选择。候选列表及未选原因一起计算 `proposal_sha256`，随后才读取 `HOLDOUT`。

两侧的根制品摘要和业务入口类名均不得重叠，包括未提取的入口。换扫描参数、改文件名或重打包不能当成新调用类。允许共用读取方法，命中时列出 `shared_readers`。结果 `akg.operator-holdout/1` 按定义列出下列情况。

| 状态 | 复核依据 |
| --- | --- |
| `new_caller_match` | 新调用类中存在同一逻辑和字段角色，附完整来源的报告与候选修订 |
| `no_static_match` | 本次可检查范围内未找到，不外推到未扫描的制品 |
| `incomplete_coverage` | 仍有锚点等覆盖缺口，不能排除遗漏 |
| `binding_conflict` | 同一实现存在互相冲突的字段依据，暂缓受影响的定义 |

第二条先重做静态复核，再将命中的定义与已支持的算子比对。输出 `akg.operator-holdout-trials/1`。其中 `assessment` 为第一条 JSON 内容的规范化摘要，`proposal_sha256` 对应同一批候选。仅在定义及角色吻合时重建固定合成对照，分别检查 `basis` 和 `holdout` 的每个来源。单个来源的 `batch` 为空表示没有同一报告、同一候选修订的运行依据。已命中但无适配实现的定义为 `unsupported_definition`。参与对照的两侧来源全部匹配、部分匹配、全部缺失分别显示为 `all_matched`、`partial`、`missing`。

两条命令均不新建业务草稿、注册工具或执行外来应用。调用类轮换只检验[合成用例上的复用假设](../verification/probes/README.md#留出调用类与算子选择)。业务需要、现场权限和独立盲测须另行确认。

## 运行时对照与提炼

扫描报告可以给出可达的路径。实际访问顺序、回退时机和逐行回调需另行验证。[合成观察实验](../verification/probes/README.md)只运行已知源码生成的合成制品，在普通 JVM、观测 JVM、恢复逻辑间核对输出、异常和可比较路径。历史副本通过独立后端提供输入，和合成输入分开记录。另以同值异路径反例检查逐行判据。

[展示与算子边界](../verification/probes/README.md#算子边界与同文异值)按 `map` 回调实际返回的元素验证有序列表。已恢复的逗号、冒号和分号拼接保留在应用侧，由各自的候选修订记录，未知格式继续保留缺口。

[算子筛选](../analyzer/distill.py)使用已消费的调用点与对应列、条件、单位和输出域匹配显式模板。对合成应用的十个入口，仅提取整数千伏等值筛选和标识投影。独立归档不含总线调用、应用入口或制品。当前实现范围和[图谱查看方法](graph-exploration.md#运行时对照与独立算子)分别记录，现场验收仍按 S07 执行。

[国调锚点核对](../verification/probes/README.md#国调接口和返回值核对)使用应用与 SDK 两个独立扫描包，分别校验传输摘要。make compare-bus-anchors 比较完整调用签名与发行包路由。make check-bus-read 仅在原授权环境检查同一短窗的桥接请求、响应和返回页。合成 rows 与原始量测的对象、指标和单位不能自动映射。

## 从取数方法定位匿名列

这里的匿名列只表示不知道第几列对应哪个目录字段。输出仍含类名和完整签名，须保留在授权环境内。先用 `--functions`、`--states` 或 `--ordered-rows` 收集所需的返回树和调用点，并按上文生成报告。

```sh
umask 077
make inspect-reads REPORT="$WORK/report.json" PACKAGE="$WORK/field.json" SHA="$SHA" >"$WORK/usage.json"
```

[接收端](../analyzer/reader_usage.py)重放原包和报告，校验调用位置、回调消费及返回树。它与[工作台](../workbench/reader_usage.py)共用列定位逻辑。不要求 `ROWS`、`DICTIONARY`、`CATALOG`、模型或 JDK。位置从 0 开始。按报告、读取层和适配层制品、完整方法、总线锚点、调用路径及编码分组。带参数的取数方法按各调用点分开。位置相同不保证运行时查询了同一对象。

- `readers[].columns[].uses` 给出当前列参与的投影、条件、分组、匹配或计算。保留原始调用点和可定位的偏移。若只能定位到给定列参与的运算，则只记录运算偏移。整数宽度按实际读取方式记录。
- `selector_shapes` 记录可分离的单参数整数筛选及有序投影。入口、读取方法与显示拼接均不生成工具。确认量纲和字段角色仍需其他证据。
- `gaps` 区分未知返回或动态实现、未定位取数路径和本层没有直接读列。未恢复的调用、动态选列、任意格式或异常路径仍可能遗漏。旧包缺失的指令不能从相邻入口补齐。

2026-12-13，GOAS v7 同版报告 `91f0e9c56872` 在不提供业务词典时，得到 11 个取数方法的 26 个列位置及 37 处用途。B02 只有一处筛选，B10 仅消费下层结果。再关闭所有允许的取数键和状态码，扫描 `2691e9e32f8f` 的数量相同。[两批样本核对](../verification/probes/README.md#从匿名列核对目录投影)只为待核位置提出有限解释。另见[同一筛选在两种参照下的推断](../verification/probes/README.md#遮蔽列序推断与参照冲突)。保持八组 Java 输入输出不变，替换参照配对后模型改变了业务名称。
