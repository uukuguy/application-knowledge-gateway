# Application Knowledge Gateway

English · [简体中文](README.zh-CN.md)

Application Knowledge Gateway (AKG) helps agents explain how a specific version of a grid application turns source data into a business result. It links definitions, filters and exceptions to implementation evidence and checks reconstructed results against independent application outputs.

**The workbench opens on the [business knowledge graph](http://127.0.0.1:18789/#graph).** Trace JAR call sites to candidate MCP tools, promote a tool into a business knowledge unit, then map its inputs and outputs to data models. Logic IR records the unit’s data access, repair, computation, assembly and source lineage. A knowledge card presents that definition to readers.

**Research preview · 0.1.0** — The first pilot, S07, asks which transmission channels a specific application counted as valid for power transfers between two provinces on a given date. An AC line, a grid section and a DC system can all be candidates. The application’s rules determine which ones count and how to handle overlaps. The current knowledge card lists those candidates and open questions. It returns `executable=false` and cannot produce an approved inventory.

## Try the offline example

From the repository root, use Python 3.12 or later, uv and Make. The core package has no third-party runtime dependencies. The example needs no credentials or running gateway.

```sh
make install
uv run akg card S07
uv run akg registration
```

The card includes the required inputs, unknowns and evidence references in Chinese. Registration prints the Data Gateway provider contract for `describe_application_knowledge`. Printing it does not install a provider.

Compare two synthetic inventories with the same row count.

```sh
uv run akg compare verification/reference.json verification/changed.json
```

Expect **exit code 1** and status `different`. X1 changed status, X2 is missing and X3 is new. A sample match returns 0, an inconclusive comparison also returns 1, and invalid input returns 2. Even a match applies only to the supplied sample.

## Development deployments

Run `make import-local-config` to import private service settings from the adjacent Capstone installation, then `make local-dev` for the persistent [local-dev workbench](http://127.0.0.1:18789/#settings). The service settings page supports gateway and model selection, restoring defaults and checking service metadata. Local defaults are **local-integration** and **deepseek-flash**.

Use `make dky3-bundle` to prepare the offline **dky3-dev** image without connecting to the intranet. Its defaults are **dky3-trial** and **deepseek-v41 on 8015**. The HTTP development workbench allows access without login on the trusted intranet. See the [deployment guide](deploy/README.md) for installation, credentials and rollback. Comparisons run on the selected workbench server. They do not call either service.

## Local workbench

For a temporary source session on the same port, stop the persistent instance first or use another port. Run `make workbench` from the checkout and open [AKG Workbench](http://127.0.0.1:18789/). Select **list_records** and choose **升格为业务单元**. Inspect the synthetic call path, add a field mapping and save. Return to the graph and select the model to see which units reference it. [Offline candidate extraction](docs/architecture.md#业务知识图谱) requires a JDK. Only import a reviewed JSON proposal. A static candidate has no runtime binding.

Small graphs open in four columns. Select **聚焦脑图** to follow one node at a time. Larger graphs open in this view automatically. Each side shows up to six neighbors per page. Select a mapped model and filter by exact field name and input or output role to find related units. See the [synthetic scale experiment](docs/graph-exploration.md).

Run `make field-tool` to build the [offline JAR scanner](docs/offline-discovery.md). Review imported candidates in the graph and select **表达式 AST** to inspect recovered return values, query parameters and unresolved paths. Only explicitly enabled evidence is collected. Static links and model suggestions grant no execution rights.

For four synthetic GOAS computations, the [independent Java export](docs/graph-exploration.md#独立业务程序与取数适配) separates business logic from the SDK adapter. Run `make verify-independent-mcp` with the prepared GOAS drafts to compare standalone replay and MCP calls against the original synthetic application. Live bus access remains unverified. Use `make verify-tool-release` with the same drafts to rehearse updates, rollback and revocation. The [P10 client checks](docs/tool-release-verification.md) exercise a separate synthetic service. The line selector still needs verified measurement and rating mappings.

Run `make verify-goas-gateway` for the [synthetic line-window experiment](docs/tool-release-verification.md#线路窗口增强实验). It counts returned records via an isolated gateway. Both on-site replays were empty with unknown completeness.

The [runtime experiment](verification/probes/README.md) follows ten synthetic entry points. Open **证据核验** to inspect reads, branch outcomes and callback arguments. Open [蒸馏结果](docs/graph-exploration.md#蒸馏结果与工具修订) in the graph to review each tool revision, its source units and the reasons other candidates were excluded. Only the independently checked line selector has a private MCP preview. It accepts supplied rows and has no production authorization.

In [业务单元设计](http://127.0.0.1:18789/#studio), start with a blank unit, a copy of S07 or the **DEMO-01** synthetic example. Edit the business question, sources, evidence and rules in the form or JSON, then preview the card. Save and reopen drafts in **草稿库**. Everyone using this deployment shares the drafts. Only use information approved for sharing.

With **DEMO-01** open in **执行测试**, run the current draft against synthetic JSON inputs. Expand a decision to inspect the conditions. The example matches all four expectations. Change the second rule from 纳入 to 排除 and rerun to see one mismatch. Cases and results are cleared when switching drafts or reloading. Exported reports include inputs. Drafts cannot replace S07 or invoke business tools.

[通道候选关系](http://127.0.0.1:18789/#s07) maps S07 candidate tables to the business question and outstanding checks. Select a node for details, search with Ctrl K or ⌘ K, or export the knowledge card. Checklist marks last until reload and never grant execution rights.

Choose **样本对拍** to compare built-in examples or two authorized local [S07 snapshots](docs/s07.md) (JSON, 2 MiB combined). The loopback server compares them in memory. Exported reports contain field values. Keep them in an authorized directory. Stop with Ctrl+C. The workbench runs from source, outside the wheel, without a gateway or JDK.

## How the projects work together

- **AKG** analyzes authorized Java artifacts offline. The research plan connects data access and result processing in a versioned representation called Logic IR. The first deliverable is a knowledge card. An executable tool requires independent comparison, equivalent access controls and business approval.
- **Data Gateway** hosts the AKG provider through its existing MCP endpoint in the pilot. It controls read access, budgets and evidence. Integration has been tested in isolation with synthetic data.
- **Capstone** selects a definition, asks for clarification when needed and checks the result. A reduction in exploration effort remains a research question.

Keep original application archives, credentials, production configuration, samples and raw comparison reports in an authorized environment outside the repository. Only the lightweight Python package ships in the wheel.

## Development

| Command | Purpose |
| --- | --- |
| `make status` | Check the worklist and show the current package and next experiment. |
| `make check` | Run the core and synthetic tests, then build the wheel. |
| `make test-analyzer` | Compile and inspect a synthetic Java example. Requires a JDK with `javac` and `javap`. |
| `make check-goas` / `make test-queries` | Check the [five-JAR application](verification/goas/README.md) and [query variants](verification/queries/README.md) with synthetic data. |
| `make verify-sets-goas` | Compare the [synthetic multi-source filter](verification/goas/README.md#多路集合与命名范围) with Java on 32 inputs. A matching result leaves the business name and approval open. |
| `make verify-states-goas` | Compare 109 distinct synthetic inputs for six returns. [State codes](verification/goas/README.md#状态分支与逐键写入) require the matching fixture dictionary. No production authority. |
| `make verify-functions-goas` | Replay [three synthetic Java pipelines](verification/goas/README.md#动态函数与列角色) on 12 inputs each. Inspect the callbacks in the AST. Units and field positions apply only to the fixture. |
| `make test-probes` / `make probe-fixture` / `make distill-operator` | Compare recovered logic with a fixed synthetic Java program. Build a [single-operator ZIP](verification/probes/README.md#单算子验证包) with its MCP contract and a tested example. The build needs JDK 25. Import the selector with the Python 3.12 standard library, or test the same code over stdio with `mcp==1.30.0`. |
| `make inspect-reads REPORT=… PACKAGE=… SHA=…` | [Trace reader positions](docs/offline-discovery.md#从取数方法定位匿名列) without a row contract or metric dictionary. [Inspect other uses](docs/graph-exploration.md#取数列与调用链) in the graph or AST. |
| `make verify-field-alignment` / `make probe-fields-local LIMIT=12` | [Check column assignments on two batches](verification/probes/README.md#从匿名列核对目录投影). The first runs fixed synthetic Java. The second uses the three scan arguments above and local historical backends for a same-source control. Neither establishes site mappings or creates tools. |
| `make discover-reviewed OUT=…` | [Run synthetic GOAS discovery](verification/probes/README.md#无人工列契约的发现入库) with the configured local-dev model in a new external directory. Add `REPLAY=1` to reuse audited responses offline. Stages drafts only. |
| `make verify-logic-evidence` / `make inspect-graph-groups DRAFT_DIR=…` | [Replay cumulative Logic IR evidence and inspect reversible graph grouping](verification/probes/README.md#累计证据与发现分级). The first runs fixed synthetic Java. The second reads a local draft snapshot without changing it. |
| `make prepare-position-trial` / `make compare-position-inference` | [Compare three masked inference runs](verification/probes/README.md#遮蔽列序推断与参照冲突) on the same eight synthetic Java results. Changing how reference values pair with IDs changes the proposed business meaning. Leave the field mapping open. |
| `make probe-operator-local LIMIT=12` | [Check the Python function in process](verification/probes/README.md#仅用后端和计算函数) using both authorized local SQLite backends. Verify ordered IDs by looking up matching codes. No JVM, gateway or MCP calls. Use `BACKEND_RELEASE` for approved wheels and `EXPECTED_CHECK` to [replay the graph summary](verification/probes/README.md#用图谱摘要复跑). |
| `make probe-local` / `make compare-probe-sources` | Read bounded samples from authorized local SQLite backends and compare five synthetic implementations with one operator using pseudonymous line IDs. The optional comparison repeats the same projections via the local gateway. |
| `make prepare-runtime-evidence` / `make compare-runtime-inference` | Replay [matched blinded runs](verification/probes/README.md#遮蔽推断与运行证据) with and without synthetic trial summaries. Model calls are explicit. Results carry no execution rights. |
| `make verify-argument-links` | Test [object identity across arguments](verification/probes/README.md#不同实参之间的对象归属) on 16 synthetic inputs and two broken joins. |
| `make verify-decisions` | Bind [thresholds and short-circuit paths](verification/probes/README.md#短路顺序和阈值归属) to typed inputs and check 238 cases across four synthetic revisions. |
| `make verify-thresholds` | Generate [boundary cases](verification/probes/README.md#从比较式生成反例) from the expression and field bindings. Check results and branch direction on four synthetic Java revisions. |
| `make verify-operator-boundary` | Verify the [ordered IDs before text formatting](verification/probes/README.md#算子边界与同文异值). Three different lists can render as the same string. |
| `make verify-operator-coverage SCANS=… [HOLDOUT=…]` | [Match each revision](verification/probes/README.md#按候选修订核对合成运行证据) with fresh synthetic JVM and MCP trials. With a holdout, check both sides separately. Submitted applications never run. |
| `make compare-operator-scans SCANS=… [HOLDOUT=…]` | [Replay scans](docs/offline-discovery.md#跨包比较算子定义) and flag conflicting field bindings. Optionally propose recurring definitions without a tool template and [check a separate set of callers](docs/offline-discovery.md#留出调用类复核). Read-only. |
| `make verify-predicate-use` | [Trace the caller’s nonempty-set argument](verification/probes/README.md#调用方只用非空标记时). Check hidden errors after the first match and different integer widths on the same synthetic column. |
| `make screen-predicates` / `make verify-predicates` | [Isolate an integer comparison](verification/probes/README.md#从集合处理中提取数值判定) inside a synthetic collection operation. Check missing references, overflow and equal ratios with different JVM results. No tool is registered. |
| `make screen-operators` / `make verify-operator-reuse` | [Screen candidates](verification/probes/README.md#跨入口复用与反例) using a replayed scan and synthetic fields. Compare one operator with [Stream and ordered loop implementations](verification/probes/README.md#普通循环与同一算子) and test near matches. Use `ORDERED_ROWS=1` with `make field-scan` for loops. |
| `make test-s07-intake` / `make check-s07-intake` | [Check S07 evidence locally](docs/s07.md#登记与双包核对) against build artifacts, deployed scope, direct call sites and two inventories. Only holdout metadata is used. |
| `make check-dispatch-trace` | [Check supplied stacks](docs/offline-discovery.md#逐次核对注入路径) against both scans, including observed overloads, duplicate events and conflicting observations. Missing stacks stay unresolved. |
| `make test-dispatch` | [Review injected readers](docs/offline-discovery.md#注入接口的待核路径) separately from explicit calls. Equal results may come from different overloads or a local implementation. |
| `make review-sdk-scope` / `make propose-anchors` | [Find provisional service signatures](docs/offline-discovery.md#从双包提出锚点) from two checked scans and compare missing or partially covered units. Read semantics require separate review. |
| `make compare-bus-anchors` / `make test-bus-probe` / `make check-bus-read` | [Compare application calls with SDK declarations](verification/probes/README.md#国调接口和返回值核对) and exercise a released backend with synthetic replies. The separate on-site checker reads existing private evidence offline. |
| `make snapshot-catalog` / `make compare-catalog` | [Compare observed columns](docs/offline-discovery.md#独立目录核对) with authorized local-dev metadata. Names and code references remain provisional. Only acquisition needs the catalog MCP. |
| `make derive-logic REPORT=…` / `make compare-logic BEFORE=… AFTER=…` | [Recover review rules and compare revisions](docs/offline-discovery.md#从报告派生-logic-ir). Open **证据核验** to review coverage and gaps. |
| `make integration` | Test the wheel with a prepared sibling Data Gateway environment. Override the path with `GATEWAY`. |

The [design and research plan](docs/research-plan.md), [architecture and integration guide](docs/architecture.md), [S07 evidence protocol](docs/s07.md) and [worklist](docs/WORKLIST.md) are maintained in Chinese. See [AGENTS.md](AGENTS.md) for repository conventions.
