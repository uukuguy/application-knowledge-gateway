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

Use `make dky3-bundle` to prepare the offline **dky3-dev** image without connecting to the intranet. Its defaults are **dky3-trial** and **Qwen4-35B-A3B on 8016**. See the [deployment guide](deploy/README.md) for installation, credentials and rollback. Comparisons run on the selected workbench server. They do not call either service.

## Local workbench

For a temporary source session on the same port, stop the persistent instance first or use another port. Run `make workbench` from the checkout and open [AKG Workbench](http://127.0.0.1:18789/). Select **list_records** and choose **升格为业务单元**. Inspect the synthetic call path, add a field mapping and save. Return to the graph and select the model to see which units reference it. [Offline candidate extraction](docs/architecture.md#业务知识图谱) requires a JDK. Only import a reviewed JSON proposal. A static candidate has no runtime binding.

Small graphs open in four columns. Select **聚焦脑图** to follow one node at a time. Larger graphs open in this view automatically. Each side shows up to six neighbors per page. Select a mapped model and filter by exact field name and input or output role to find related units. See the [synthetic scale experiment](docs/graph-exploration.md).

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
| `make integration` | Test the wheel with a prepared sibling Data Gateway environment. Override the path with `GATEWAY`. |

The [design and research plan](docs/research-plan.md), [architecture and integration guide](docs/architecture.md), [S07 evidence protocol](docs/s07.md) and [worklist](docs/WORKLIST.md) are maintained in Chinese. See [AGENTS.md](AGENTS.md) for repository conventions.
