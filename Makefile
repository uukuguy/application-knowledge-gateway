.PHONY: help status install test build check integration
help:
	@echo "离线示例    independent-mcp-demo UNIT=线路筛选节点ID OUT=仓库外目录 （合成总线、隔离网关）"
	@echo "窗口联调    verify-goas-gateway （线路窗口参数加 GATEWAY_WHEEL 和 GATEWAY_WHEEL_SHA256）"
	@echo "线路窗口    verify-goas-window SDK_DIR=已核准SDK目录 BUS_BUNDLE=P10发行目录 OUT=仓库外新目录"
	@echo "总线模拟    verify-bus-mock （回放参数加 GATEWAY_WHEEL 和 GATEWAY_WHEEL_SHA256）"
	@echo "总线回放    verify-bus-clients BUS_BUNDLE=合成制品目录 BUS_MANIFEST_SHA256=可信清单摘要"
	@echo "总线预检    inspect-bus-contract BUS_BUNDLE=合成制品目录 TOOL_ZIP=独立工程ZIP"
	@echo "工具更新    verify-tool-release [CONVERSION_DIR=GOAS 草稿库目录] （隔离换版、回退和撤销）"
	@echo "独立 MCP    verify-independent-mcp [CONVERSION_DIR=GOAS 草稿库目录] （隔离编译，无原业务 JAR）"
	@echo "Java 等值   verify-java-conversion [CONVERSION_DIR=GOAS 草稿库目录] （原逻辑、合成总线逐次对拍）"
	@echo "工具转换    verify-conversion [CONVERSION_DIR=GOAS 草稿库目录] （合成 JVM、stdio、隔离 Data Gateway）"
	@echo "业务工具    goas-capabilities （离线静态审计、合成 JVM 与 MCP 对拍，需要 JDK 25）"
	@echo 'IR 完整度   goas-ir [OFFLINE_DIR=仓库外快照目录] （六维证据、合成 JVM 分支对照，需要 JDK 25）'
	@echo '离线复核    goas-offline 或 goas-offline-site [OFFLINE_DIR=仓库外快照目录] （独立 SQLite 目录、审计回放、隔离草稿）'
	@echo '三区独立    goas-site-bundle （仅打包代码及合成输入，构建、目录检索、模型推断、验证均在三区运行）'
	@echo '合成发现    discover-reviewed OUT=仓库外新目录 [BASELINE=旧审计目录 | REPLAY=1] （内置模型、累计证据、判重、算子边界复核、隔离入库）'
	@echo '模型复核    review-discovery OUT=仓库外新目录 [REPLAY=1] （合成分级和判重，复核时不调用模型）'
	@echo '图谱去重    inspect-graph-groups DRAFT_DIR=... （只读试算，保留修订）'
	@echo '累计证据    verify-logic-evidence （合成 JVM 分批重放，检查静态 IR 保留和分支覆盖）'
	@echo '列序推断    prepare-position-trial OUT=仓库外新目录  infer-units MASK=1 [POSITION_TRIAL=... POSITION_SHA=...]  compare-position-inference （仅合成对照）'
	@echo '字段对照    verify-field-alignment （合成） probe-fields-local [LIMIT=12] （同下字段发现参数，本地历史同源对照）'
	@echo '字段发现    inspect-reads REPORT=... PACKAGE=... SHA=... （回放匿名列、调用位置及计算片段）'
	@echo '跨包复核    compare-operator-scans SCANS=仓库外清单 [HOLDOUT=留出清单] （静态分组与复用假设） verify-operator-coverage SCANS=仓库外清单 [HOLDOUT=留出清单] （按修订核对合成运行证据）'
	@echo '边界反例    verify-thresholds  verify-decisions  verify-argument-links  verify-operator-boundary （合成 JVM 对照）'
	@echo '判定片段    screen-predicates （同下筛选参数） verify-predicates  verify-predicate-use （首项命中与实参顺序）'
	@echo '筛选与复用  screen-operators REPORT=... PACKAGE=... SHA=... CATALOG=... ROWS=... DICTIONARY=... （合成字段契约） verify-operator-reuse'
	@echo '接口分派    test-dispatch  check-dispatch-trace TRACE=... TRACE_SHA=... （另需双包参数，逐次核对调用栈）'
	@echo '锚点发现    review-sdk-scope [ANCHORS=已选签名]  propose-anchors （同下双包参数，可选 EXTERNAL）'
	@echo '总线核对    test-bus-probe  compare-bus-anchors PACKAGE=... SHA=... SDK_PACKAGE=... SDK_SHA=... SDK_ORIGIN=epri_local|site_candidate|synthetic'
	@echo 'S07 登记   check-s07-intake （同上双包参数，另需 REPORT MANIFEST MANIFEST_SHA REFERENCE CANDIDATE） test-s07-intake'
	@echo '现场回读    check-bus-read EVIDENCE=... SHA=... （仅本地授权回执，无网络）'
	@echo '动态探查    probe-fixture  probe-local  compare-probe-sources [OUT=仓库外新目录 DRAFT_DIR=... LIMIT=12]'
	@echo '算子直测    probe-operator-local [LIMIT=12] [BACKEND_RELEASE=后端包目录] [EXPECTED_CHECK=直测摘要] （本地 SQLite 和 Python，无 JVM 或 MCP 通信）'
	@echo '候选算子    distill-operator [OUT=仓库外新目录] （同一 Python 算子、stdio 适配、已验证示例） test-probes'
	@echo '目录核对    snapshot-catalog TYPES="..." SNAPSHOT=... （local-dev 元数据） compare-catalog REPORT=... AUDIT=... CATALOG=... SNAPSHOT=... DRAFT_DIR=... NAMESPACE=...'
	@echo '查询实验    test-queries （独立合成应用、参数与条件变更）'
	@echo '合成对拍    verify-queries [DRAFT_DIR=... NAMESPACE=stock-llm-values]'
	@echo '集合对拍    verify-sets-goas [DRAFT_DIR=... NAMESPACE=goas-llm-sets]'
	@echo '状态对拍    prepare-states-goas  test-states-goas  verify-states-goas [DRAFT_DIR=... NAMESPACE=goas-llm-states]'
	@echo '函数对拍    prepare-functions-goas  test-functions-goas  verify-functions-goas [DRAFT_DIR=... NAMESPACE=goas-llm-functions]'
	@echo '逻辑提取    derive-logic REPORT=... [PACKAGE=... SHA=...]'
	@echo '变更复核    compare-logic BEFORE=... AFTER=... [BEFORE_PACKAGE=... BEFORE_SHA=... AFTER_PACKAGE=... AFTER_SHA=...]'
	@echo '血缘实验    test-values-goas  test-returns-goas  test-lineage-goas  test-metrics-goas  verify-metrics REPORT=... CATALOG=... ROWS=... DICTIONARY=... [DRAFT_DIR=...]'
	@echo '遮蔽实验    test-masked-goas（离线） infer-masked-goas OUT=...（调用模型）'
	@echo '国调实验    build-pulse OUT=外部目录 SDK=现场接口包 FASTJSON=依赖包，discover-pulse OUT=同目录 SHA=扫描摘要 [REPLAY=1]'
	@echo '国调同版    compare-goas-national OUT=新目录 BASELINE=GOAS审计 SDK=国调接口包 FASTJSON=依赖包 SDK_JAR_SHA=摘要 FASTJSON_SHA=摘要'
	@echo '模拟应用    test-goas  discover-goas  discover-goas-advanced  check-goas'
	@echo '现场工具    field-tool  field-scan APP=... DEPS="a.jar b.jar" OUT=field.json [FACTS=1 | LOGIC=1 | QUERY_POLICY=...] [COLLECTIONS=1] [FUNCTIONS=1] [STATES=1] [ORDERED_ROWS=1] [CODES=...] [KEYS=...]'
	@echo 'AKG 端      list-anchors PACKAGE=... OWNER=...  |  discover PACKAGE=... ANCHORS=...'
	@echo '推断对照    compare-runtime-inference REPORT=... CATALOG=... STATIC_AUDIT=... RUNTIME_AUDIT=...'
	@echo '合成运行    prepare-runtime-evidence OUT=仓库外新目录，推断附加 MASK=1 RUNTIME=... RUNTIME_SHA=...'
	@echo '模型推断    infer-units REPORT=... OUT=... CATALOG=... [ROWS=... DICTIONARY=...] [KNOWN=...] [CONTEXT=简述或手册片段] [MASK=1] [AKG_ENV=local-dev]'
	@echo '已有单元    known-units REPORT=... DRAFT_DIR=... NAMESPACE=... [FIELDS=1] > known.json'
	@echo '模型入库    import-units ... AUDIT=... [CATALOG=...]  |  score-goas-semantics REPORT=... AUDIT=...'
	@echo '复核建议    review-units REPORT=...  |  show-evidence DRAFT_DIR=... REF=...'
	@echo '草稿入库    import-units PACKAGE=... ANCHORS=... SHA=... DRAFT_DIR=... NAMESPACE=... [ENTRIES=完整入口签名清单]'
	@echo '可选参数    EXTERNAL="dcloud/ com/alibaba/"  NOTES=... 或 AUDIT=... [CATALOG=...]（仅入库）'
	@echo 'local-dev  import-local-config  dky3-bundle  dky3-dev'
	@echo 'status  workbench  install  test  build  check  test-analyzer  integration (requires Data Gateway)'
status:
	@python3 tools/project_status.py
install:
	uv sync --locked
test:
	uv run --locked python -m unittest discover -s tests
build:
	uv build --wheel
check: status test build
GATEWAY ?= ../data-gateway
PROBE_WHEELS ?= $(CURDIR)/dist/probe-backends
PROBE_SDK = uv run --locked --with mcp==1.30.0
.PHONY: probe-backends probe-operator-local probe-local probe-fixture compare-probe-sources distill-operator test-probes
probe-backends:
	@mkdir -p "$(PROBE_WHEELS)"
	@for kind in catalog query; do \
		uv build --wheel --out-dir "$(PROBE_WHEELS)" "$(GATEWAY)/services/epri-$$kind-mcp" || exit 1; \
	done

LOCAL_PROBES = probe-operator-local probe-local compare-probe-sources probe-fields-local
ifeq ($(origin BACKEND_RELEASE),undefined)
$(LOCAL_PROBES): probe-backends
BACKEND_RELEASE = $(PROBE_WHEELS)
endif
# Keep the supplied release read-only. Stop before invoking uv if either pin fails.
$(LOCAL_PROBES): export BACKEND_RELEASE := $(BACKEND_RELEASE)
$(LOCAL_PROBES): export PROBE_WHEELS := $(PROBE_WHEELS)
$(LOCAL_PROBES): PIN_BACKENDS = \
	catalog=$$(python3 -I -S verification/probes/release.py "$${BACKEND_RELEASE:?set BACKEND_RELEASE}/epri_catalog_mcp-0.1.2-py3-none-any.whl" --cache "$${PROBE_WHEELS:?set PROBE_WHEELS}"); \
	query=$$(python3 -I -S verification/probes/release.py "$$BACKEND_RELEASE/epri_query_mcp-0.1.2-py3-none-any.whl" --cache "$$PROBE_WHEELS");
$(LOCAL_PROBES): BACKEND_SDK = --with "$$catalog" --with "$$query"
probe-local: PROBE_MODE = sqlite
compare-probe-sources: PROBE_MODE = contrast
probe-fixture: PROBE_MODE = fixture
distill-operator: PROBE_MODE = operator
probe-operator-local:
	@set -ef; set -- --limit "$${LIMIT:-12}"; \
	if [ "$${EXPECTED_CHECK+x}" ]; then set -- "$$@" --expected-check "$$EXPECTED_CHECK"; fi; \
	$(PIN_BACKENDS) uv run --locked $(BACKEND_SDK) python -m verification.probes.embedded "$$@"

probe-local probe-fixture compare-probe-sources distill-operator: field-tool
	@set -ef; umask 077; \
	if [ -z "$$OUT" ]; then \
	  parent="$$HOME/.local/share/akg/probes"; mkdir -p "$$parent"; \
	  OUT="$$(mktemp -d "$$parent/run.XXXXXXXX")/results"; \
	fi; \
	printf 'Experiment directory %s\n' "$$OUT"; \
	set -- "$(PROBE_MODE)" --out "$$OUT" --limit "$${LIMIT:-12}"; \
	if [ -n "$$DRAFT_DIR" ]; then set -- "$$@" --draft-dir "$$DRAFT_DIR"; fi; \
	$(PIN_BACKENDS) $(PROBE_SDK) $(BACKEND_SDK) python -m verification.probes.run "$$@"

test-probes: field-tool
	$(PROBE_SDK) python -m unittest discover -s verification/probes -t . -p 'test_*.py'

.PHONY: screen-operators verify-operator-reuse verify-thresholds verify-decisions verify-argument-links compare-operator-scans verify-operator-coverage verify-operator-boundary
verify-operator-boundary:
	@$(MAKE) -s field-tool >&2
	@$(PROBE_SDK) python -m verification.probes.consumers

SCAN_ARGUMENTS = set -ef; set -- --scans "$${SCANS:?set SCANS}"; \
	if [ -n "$$HOLDOUT" ]; then set -- "$$@" --holdout "$$HOLDOUT"; fi
verify-operator-coverage:
	@$(MAKE) -s field-tool >&2
	@$(SCAN_ARGUMENTS); $(PROBE_SDK) python -m verification.probes.scan_trials "$$@"

compare-operator-scans:
	@$(SCAN_ARGUMENTS); uv run --locked python -m analyzer.operator_compare "$$@"

verify-argument-links: field-tool
	@uv run --locked python -m verification.probes.argument_links

verify-decisions: field-tool
	@uv run --locked python -m verification.probes.decisions

verify-thresholds: field-tool
	@uv run --locked python -m verification.probes.thresholds

.PHONY: inspect-reads probe-fields-local verify-field-alignment prepare-position-trial compare-position-inference
compare-position-inference:
	@uv run --locked python -m verification.probes.position_compare \
	  --report "$${REPORT:?set REPORT}" --catalog "$${CATALOG:?set CATALOG}" \
	  --baseline "$${STATIC_AUDIT:?set STATIC_AUDIT}" --first "$${FIRST_AUDIT:?set FIRST_AUDIT}" --second "$${SECOND_AUDIT:?set SECOND_AUDIT}"

prepare-position-trial: field-tool
	@uv run --locked python -m verification.probes.position_inference --out "$${OUT:?use a new private OUT directory}"

probe-fields-local:
	@set -ef; $(PIN_BACKENDS) uv run --locked $(BACKEND_SDK) python -m verification.probes.local_fields $(READER_ARGS) --limit "$${LIMIT:-12}"

verify-field-alignment:
	@$(MAKE) -s field-tool >&2
	@uv run --locked python -m verification.probes.field_trials

READER_ARGS = --report "$${REPORT:?set REPORT}" --package "$${PACKAGE:?set PACKAGE}" --sha "$${SHA:?set SHA}"
inspect-reads:
	@set -ef; uv run --locked python -m analyzer.reader_usage $(READER_ARGS)

.PHONY: screen-predicates verify-predicates verify-predicate-use
verify-predicate-use:
	@$(MAKE) -s field-tool >&2
	@uv run --locked python -m verification.probes.predicate_use

verify-predicates:
	@$(MAKE) -s field-tool >&2
	@uv run --locked python -m verification.probes.predicates

screen-predicates: DISTILL_MODE = --predicates
screen-operators screen-predicates:
	@set -ef; uv run --locked python -m analyzer.distill $(DISTILL_MODE) \
	  --report "$${REPORT:?set REPORT}" --package "$${PACKAGE:?set PACKAGE}" --sha "$${SHA:?set SHA}" \
	  --catalog "$${CATALOG:?set CATALOG}" --rows "$${ROWS:?set ROWS}" --dictionary "$${DICTIONARY:?set DICTIONARY}"

verify-operator-reuse: field-tool
	@$(PROBE_SDK) python -m verification.probes.reuse

NATIONAL_SDK = $(PROBE_SDK) --with "$$(python3 -I -S verification/probes/release.py "$(PROBE_WHEELS)/data_gateway-1.1.0-py3-none-any.whl")"
.PHONY: national-backend test-bus-probe compare-bus-anchors check-bus-read
national-backend:
	@mkdir -p "$(PROBE_WHEELS)"
	@uv build --wheel --out-dir "$(PROBE_WHEELS)" "$(GATEWAY)"

test-bus-probe: national-backend
	$(NATIONAL_SDK) python -m unittest verification.probes.bus_trial

compare-bus-anchors: national-backend
	@set -ef; $(NATIONAL_SDK) python -m verification.probes.bus_anchors $(FIELD_PAIR)

check-bus-read:
	@python3 -I -S verification/probes/bus_readback.py --evidence "$${EVIDENCE:?set EVIDENCE}" --sha "$${SHA:?set SHA}"

integration: build
	$(GATEWAY)/.venv/bin/python -I verification/integration.py dist/application_knowledge_gateway-0.1.0-py3-none-any.whl

.PHONY: snapshot-catalog compare-catalog
snapshot-catalog:
	@set -ef; uv run --locked --with mcp==1.30.0 python -m analyzer.snapshot_catalog --types $${TYPES:?set TYPES} --out "$${SNAPSHOT:?set SNAPSHOT}"

compare-catalog:
	@set -ef; set -- --report "$${REPORT:?set REPORT}" --audit "$${AUDIT:?set AUDIT}" --catalog "$${CATALOG:?set CATALOG}" \
	  --snapshot "$${SNAPSHOT:?set SNAPSHOT}" --draft-dir "$${DRAFT_DIR:?set DRAFT_DIR}" --namespace "$${NAMESPACE:?set NAMESPACE}"; \
	if [ -n "$$PREVIOUS" ]; then set -- "$$@" --previous "$$PREVIOUS"; fi; \
	uv run --locked python -m analyzer.compare_catalog "$$@"

.PHONY: test-queries verify-queries
test-queries: field-tool
	uv run --locked python -m unittest verification.queries.test_queries verification.queries.test_logic

verify-queries: field-tool
	@set -ef; set --; \
	if [ -n "$$DRAFT_DIR" ]; then set -- --draft-dir "$$DRAFT_DIR" --namespace "$${NAMESPACE:-stock-llm-values}"; fi; \
	uv run --locked python -m verification.queries.trials "$$@"

.PHONY: derive-logic compare-logic
derive-logic:
	@set -ef; set -- "$${REPORT:?set REPORT}"; \
	if [ -n "$$PACKAGE$$SHA" ]; then set -- "$$@" --package "$${PACKAGE:?set PACKAGE}" --sha256 "$${SHA:?set SHA}"; fi; \
	uv run --locked python -m analyzer.logic "$$@"

compare-logic:
	@set -ef; set -- "$${BEFORE:?set BEFORE}" --against "$${AFTER:?set AFTER}"; \
	if [ -n "$$BEFORE_PACKAGE$$BEFORE_SHA$$AFTER_PACKAGE$$AFTER_SHA" ]; then \
	set -- "$$@" --package "$${BEFORE_PACKAGE:?set BEFORE_PACKAGE}" --sha256 "$${BEFORE_SHA:?set BEFORE_SHA}" \
	--after-package "$${AFTER_PACKAGE:?set AFTER_PACKAGE}" --after-sha256 "$${AFTER_SHA:?set AFTER_SHA}"; fi; \
	uv run --locked python -m analyzer.logic "$$@"

.PHONY: test-analyzer
test-analyzer:
	uv run --locked python -m unittest verification.test_analyzer verification.test_discovery verification.test_sdk_scope verification.test_dispatch verification.test_s07_intake verification.test_semantic verification.test_facts verification.test_contextual verification.test_returns

.PHONY: workbench
workbench:
	uv run --locked python -m workbench.server

.PHONY: local-dev dky3-bundle dky3-dev import-local-config
local-dev:
	bash deploy/build.sh local-dev
dky3-bundle:
	bash deploy/build.sh dky3-dev
dky3-dev: dky3-bundle
	bash deploy/publish.sh
CAPSTONE_ROOT ?= ../capstone
import-local-config:
	python3 deploy/import_capstone.py "$${AKG_DIR:-$$HOME/.config/akg/local-dev}/private" --gateway-dir "$(CAPSTONE_ROOT)/.capstone-agent/auth/data-gateway" --llm-env "$(CAPSTONE_ROOT)/deploy/local.env"

.PHONY: test-goas
test-goas:
	python3 verification/goas/evaluation/verify.py

.PHONY: field-tool discover-goas
field-tool:
	python3 tools/build_field.py
discover-goas: test-goas field-tool
	uv run --locked python -m verification.goas.evaluation.transfer

.PHONY: discover-goas-advanced check-goas field-scan list-anchors discover review-units import-units show-evidence
discover-goas-advanced: test-goas field-tool
	uv run --locked python -m verification.goas.evaluation.advanced
.PHONY: test-lineage-goas
test-lineage-goas: test-goas field-tool
	uv run --locked python -m verification.goas.evaluation.lineage
.PHONY: test-returns-goas
test-returns-goas: test-goas field-tool
	uv run --locked python -m verification.goas.evaluation.returns
.PHONY: test-values-goas
test-values-goas: test-returns-goas
	uv run --locked python -m unittest verification.goas.evaluation.test_values verification.goas.evaluation.test_selection
check-goas: discover-goas discover-goas-advanced test-masked-goas test-lineage-goas test-metrics-goas test-values-goas test-sets-goas test-functions-goas test-states-goas

# Only explicit JARs and external prefixes. No shell expansion of wildcard patterns.
field-scan: field-tool
	@set -ef; set -- "$${APP:?set APP}" -o "$${OUT:?set OUT}"; \
	if [ "$$FACTS" = 1 ]; then set -- "$$@" --facts; fi; \
	if [ "$$LOGIC" = 1 ]; then set -- "$$@" --logic; fi; \
	if [ "$$COLLECTIONS" = 1 ]; then set -- "$$@" --collections; fi; \
	if [ "$$FUNCTIONS" = 1 ]; then set -- "$$@" --functions; fi; \
	if [ "$$STATES" = 1 ]; then set -- "$$@" --states; fi; \
	if [ "$$ORDERED_ROWS" = 1 ]; then set -- "$$@" --ordered-rows; fi; \
	if [ -n "$$CODES" ]; then set -- "$$@" --allow-codes "$$CODES"; fi; \
	if [ -n "$$QUERY_POLICY" ]; then set -- "$$@" --query-policy "$$QUERY_POLICY"; fi; \
	if [ -n "$$KEYS" ]; then set -- "$$@" --allow-keys "$$KEYS"; fi; \
	for dep in $${DEPS:-}; do set -- "$$@" --dep "$$dep"; done; \
	python3 -I dist/akg-scan.pyz "$$@"

.PHONY: review-sdk-scope propose-anchors
FIELD_PAIR = --package "$${PACKAGE:?set PACKAGE}" --sha "$${SHA:?set SHA}" \
	  --sdk-package "$${SDK_PACKAGE:?set SDK_PACKAGE}" --sdk-sha "$${SDK_SHA:?set SDK_SHA}" --sdk-origin "$${SDK_ORIGIN:?set SDK_ORIGIN}"

.PHONY: check-s07-intake test-s07-intake
check-s07-intake:
	@set -ef; uv run --locked python -m analyzer.s07_intake $(FIELD_PAIR) \
	  --report "$${REPORT:?set REPORT}" --manifest "$${MANIFEST:?set MANIFEST}" --manifest-sha "$${MANIFEST_SHA:?set MANIFEST_SHA}" \
	  --reference "$${REFERENCE:?set REFERENCE}" --candidate "$${CANDIDATE:?set CANDIDATE}"
.PHONY: test-dispatch check-dispatch-trace
check-dispatch-trace:
	@set -ef; python3 -m analyzer.dispatch_trace $(FIELD_PAIR) \
	  --trace "$${TRACE:?set TRACE}" --trace-sha "$${TRACE_SHA:?set TRACE_SHA}"
test-dispatch:
	uv run --locked python -m unittest verification.test_dispatch

test-s07-intake:
	uv run --locked python -m unittest verification.test_s07_intake

review-sdk-scope propose-anchors:
	@set -ef; set -- $(FIELD_PAIR); \
	for prefix in $${EXTERNAL:-}; do set -- "$$@" --external "$$prefix"; done; \
	if [ "$@" = propose-anchors ]; then set -- "$$@" --signatures; \
	elif [ -n "$$ANCHORS" ]; then set -- "$$@" --anchors "$$ANCHORS"; fi; \
	python3 -m analyzer.sdk_scope "$$@"

list-anchors:
	@python3 -m analyzer.receive "$${PACKAGE:?set PACKAGE}" --list-owner "$${OWNER:?set OWNER}"

discover import-units:
	@set -ef; set -- "$${PACKAGE:?set PACKAGE}" --anchors "$${ANCHORS:?set ANCHORS}"; \
	for prefix in $${EXTERNAL:-}; do set -- "$$@" --external "$$prefix"; done; \
	if [ -n "$$SHA" ]; then set -- "$$@" --sha256 "$$SHA"; fi; \
	if [ "$@" = import-units ]; then \
	  : "$${SHA:?set SHA}"; \
	  set -- "$$@" --namespace "$${NAMESPACE:?set NAMESPACE}" --draft-dir "$${DRAFT_DIR:?set DRAFT_DIR}"; \
	  if [ -n "$$AUDIT" ]; then set -- "$$@" --audit "$$AUDIT"; fi; \
	  if [ -n "$$CATALOG" ]; then set -- "$$@" --catalog "$$CATALOG"; fi; \
	  if [ -n "$$NOTES" ]; then set -- "$$@" --suggestions "$$NOTES"; fi; \
	  if [ -n "$$ENTRIES" ]; then set -- "$$@" --entries "$$ENTRIES"; fi; \
	fi; \
	uv run --locked python -m analyzer.receive "$$@"

review-units:
	@python3 -m analyzer.review --report "$${REPORT:?set REPORT}"
show-evidence:
	@python3 -m analyzer.review --draft-dir "$${DRAFT_DIR:?set DRAFT_DIR}" --revision "$${REF:?set REF}"

.PHONY: discover-reviewed
discover-reviewed: field-tool
	@$(PROBE_SDK) python -m verification.probes.discovery_run --stage --out "$${OUT:?set OUT}" $(if $(BASELINE),--baseline "$$BASELINE") $(if $(ATTACH),--attach "$$ATTACH") $(if $(filter 1,$(REPLAY)),--replay)

.PHONY: review-discovery
review-discovery: field-tool
	@uv run --locked python -m verification.probes.model_review --out "$${OUT:?set OUT}" $(if $(filter 1,$(REPLAY)),--replay)

.PHONY: inspect-graph-groups
inspect-graph-groups:
	@uv run --locked python -m verification.probes.graph_groups --db "$${DRAFT_DIR:?set DRAFT_DIR}/drafts.sqlite3"

.PHONY: verify-logic-evidence
verify-logic-evidence: field-tool
	@$(PROBE_SDK) python -m verification.probes.accumulation

.PHONY: prepare-runtime-evidence compare-runtime-inference infer-units
compare-runtime-inference:
	@uv run --locked python -m verification.probes.contrast $(if $(filter 1,$(CUMULATIVE)),--cumulative) \
	  --report "$${REPORT:?set REPORT}" --catalog "$${CATALOG:?set CATALOG}" \
	  --static "$${STATIC_AUDIT:?set STATIC_AUDIT}" --runtime "$${RUNTIME_AUDIT:?set RUNTIME_AUDIT}"

prepare-runtime-evidence: field-tool
	@$(PROBE_SDK) python -m verification.probes.hints --out "$${OUT:?set OUT to a new private directory}"

infer-units:
	@set -ef; set -- --report "$${REPORT:?set REPORT}" --out "$${OUT:?set OUT}" --environment "$${AKG_ENV:-local-dev}"; \
	set -- "$$@" --catalog "$${CATALOG:?set CATALOG}"; \
	if [ -n "$$ROWS$$DICTIONARY" ]; then set -- "$$@" --rows "$${ROWS:?set ROWS}" --dictionary "$${DICTIONARY:?set DICTIONARY}"; fi; \
	if [ -n "$$KNOWN" ]; then set -- "$$@" --known "$$KNOWN"; fi; \
	if [ -n "$$CONTEXT" ]; then set -- "$$@" --context "$$CONTEXT"; fi; \
	if [ "$$MASK" = 1 ]; then set -- "$$@" --mask; fi; \
	if [ -n "$$RUNTIME$$RUNTIME_SHA" ]; then set -- "$$@" --runtime "$${RUNTIME:?set RUNTIME}" --runtime-sha "$${RUNTIME_SHA:?set RUNTIME_SHA}"; fi; \
	if [ -n "$$POSITION_TRIAL$$POSITION_SHA" ]; then set -- "$$@" --position-trial "$${POSITION_TRIAL:?set POSITION_TRIAL}" --position-sha "$${POSITION_SHA:?set POSITION_SHA}"; fi; \
	uv run --locked python -m analyzer.semantic "$$@"

.PHONY: score-goas-semantics
score-goas-semantics:
	@uv run --locked python -m verification.goas.evaluation.semantics "$${REPORT:?set REPORT}" "$${AUDIT:?set AUDIT}"

.PHONY: test-masked-goas infer-masked-goas
test-masked-goas: test-goas field-tool
	uv run --locked python -m verification.goas.evaluation.masked
infer-masked-goas: test-masked-goas
	@set -ef; : "$${OUT:?use a fresh OUT directory}"; \
	for mode in calls logic keys; do \
	  report="verification/goas/build/masked/$$mode.json"; \
	  echo "$$mode"; \
	  $(MAKE) infer-units CATALOG=verification/goas/catalog.json KNOWN= MASK=1 CONTEXT= REPORT="$$report" OUT="$$OUT/$$mode"; \
	  $(MAKE) score-goas-semantics CATALOG=verification/goas/catalog.json REPORT="$$report" AUDIT="$$OUT/$$mode/audit.json"; \
	done

.PHONY: known-units
known-units:
	@python3 -m analyzer.known $(if $(filter 1,$(FIELDS)),--fields) --report "$${REPORT:?set REPORT}" --draft-dir "$${DRAFT_DIR:?set DRAFT_DIR}" --namespace "$${NAMESPACE:?set NAMESPACE}"

.PHONY: verify-metrics test-metrics-goas
verify-metrics:
	@set -ef; set -- --report "$${REPORT:?set REPORT}" --catalog "$${CATALOG:?set CATALOG}" --rows "$${ROWS:?set ROWS}" --dictionary "$${DICTIONARY:?set DICTIONARY}"; \
	if [ -n "$$DRAFT_DIR" ]; then set -- "$$@" --draft-dir "$$DRAFT_DIR"; fi; \
	uv run --locked python -m analyzer.metrics "$$@"
test-metrics-goas: test-masked-goas
	uv run --locked python -m unittest verification.goas.evaluation.test_metrics

.PHONY: test-sets-goas verify-sets-goas prepare-functions-goas
prepare-functions-goas:
	uv run --locked python -m verification.goas.evaluation.function_inputs

.PHONY: prepare-states-goas test-states-goas verify-states-goas
prepare-states-goas:
	uv run --locked python -m verification.goas.evaluation.state_inputs

test-states-goas: test-goas field-tool prepare-states-goas
	uv run --locked python -m unittest verification.goas.evaluation.test_states

verify-states-goas: test-goas field-tool prepare-states-goas
	@set -ef; set --; \
	if [ -n "$$DRAFT_DIR" ]; then set -- --draft-dir "$$DRAFT_DIR" --namespace "$${NAMESPACE:-goas-llm-states}"; fi; \
	uv run --locked python -m verification.goas.evaluation.state_trials "$$@"

.PHONY: test-functions-goas verify-functions-goas
test-functions-goas: test-goas field-tool prepare-functions-goas
	uv run --locked python -m unittest verification.goas.evaluation.test_functions verification.goas.evaluation.test_catalog

verify-functions-goas: test-goas field-tool prepare-functions-goas
	@set -ef; set --; \
	if [ -n "$$DRAFT_DIR" ]; then set -- --draft-dir "$$DRAFT_DIR" --namespace "$${NAMESPACE:-goas-llm-functions}"; fi; \
	uv run --locked python -m verification.goas.evaluation.function_trials "$$@"

test-sets-goas: test-goas field-tool
	uv run --locked python -m unittest verification.goas.evaluation.test_sets

verify-sets-goas: test-goas field-tool
	@set -ef; set --; \
	if [ -n "$$DRAFT_DIR" ]; then set -- --draft-dir "$$DRAFT_DIR" --namespace "$${NAMESPACE:-goas-llm-sets}"; fi; \
	uv run --locked python -m verification.goas.evaluation.set_trials "$$@"

.PHONY: build-pulse discover-pulse
build-pulse: field-tool
	bash verification/national/build.sh
	python3 -m verification.national.controls

discover-pulse:
	@$(PROBE_SDK) python -m verification.national.discover "$${OUT:?set OUT}" --sha "$${SHA:?set SHA}" $(if $(BASELINE),--baseline "$$BASELINE") $(if $(filter 1,$(REPLAY)),--replay)

.PHONY: compare-goas-national
compare-goas-national: field-tool
	@$(PROBE_SDK) python -m verification.national.goas
	@bash verification/national/build-goas.sh

.PHONY: goas-site-bundle
goas-site-bundle:
	python3 -m verification.national.package_site

.PHONY: goas-offline goas-ir
OFFLINE_DIR ?= $(HOME)/.local/share/akg/offline/a222f781f2c5
OFFLINE_WHEEL = service_bus_simulator-$(if $(wildcard $(OFFLINE_DIR)/business-metadata.json),0.2.1,0.1.0)-py3-none-any.whl
goas-offline goas-ir:
	@cd "$(OFFLINE_DIR)" && if test -f LOCAL_SHA256SUMS; then shasum -a 256 -c LOCAL_SHA256SUMS; fi
	@uv run --offline --locked --with "$(OFFLINE_DIR)/$(OFFLINE_WHEEL)" python -m verification.national.offline "$(OFFLINE_DIR)" $(if $(filter goas-ir,$@),--completeness)

.PHONY: goas-offline-site
goas-offline-site:
	@bash verification/national/replay-container.sh "$(OFFLINE_DIR)"

.PHONY: goas-capabilities
goas-capabilities:
	@UV_OFFLINE=1 $(PROBE_SDK) python -m verification.probes.capability_trial "$(OFFLINE_DIR)"

.PHONY: verify-conversion
CONVERSION_DIR ?= $(HOME)/.config/akg/local-dev/state/local-dev
verify-conversion:
	@PYTHONPATH="$(CURDIR):$(CURDIR)/src" "$(GATEWAY)/.venv/bin/python" -m verification.probes.conversion_check "$(CONVERSION_DIR)"

.PHONY: verify-java-conversion
verify-java-conversion: field-tool
	@UV_OFFLINE=1 $(PROBE_SDK) python -m verification.probes.java_equivalence "$(CONVERSION_DIR)"

.PHONY: verify-goas-gateway
verify-goas-gateway: verify-goas-window
	@set -eu; test "$$(shasum -a 256 < "$${GATEWAY_WHEEL:?set GATEWAY_WHEEL}" | cut -d " " -f1)" = "$${GATEWAY_WHEEL_SHA256:?set GATEWAY_WHEEL_SHA256}"; \
	uv venv --offline --python 3.12 "$$OUT/issuer"; \
	uv pip install --offline --python "$$OUT/issuer/bin/python" "$$GATEWAY_WHEEL"; \
	"$$OUT/issuer/bin/python" -I verification/goas/window/gateway.py "$$OUT" "$$BUS_BUNDLE"

.PHONY: verify-goas-window
verify-goas-window: field-tool
	@UV_OFFLINE=1 uv run --locked python -m verification.goas.window.build
	@UV_OFFLINE=1 $(PROBE_SDK) python -I verification/goas/window/verify.py "$$OUT" "$$SDK_DIR/measure-data-service.jar" "$$SDK_DIR/lib/fastjson-1.2.30.jar" "$$BUS_BUNDLE/artifacts/bus-access-client-0.2.0.jar" workbench/java_provider.py "$$BUS_BUNDLE/fixtures/acline-dev-measure-synthetic-v1"

.PHONY: verify-bus-mock
verify-bus-mock:
	@UV_OFFLINE=1 uv run --locked python -m verification.probes.bus_clients "$${BUS_BUNDLE:?specify synthetic bundle}" "$${BUS_MANIFEST_SHA256:?specify trusted manifest SHA-256}" "$${GATEWAY_WHEEL:?specify issuer wheel}" "$${GATEWAY_WHEEL_SHA256:?specify trusted wheel SHA-256}"

.PHONY: verify-bus-clients
verify-bus-clients:
	@UV_OFFLINE=1 uv run --locked python -m verification.probes.bus_clients "$${BUS_BUNDLE:?specify synthetic bundle}" "$${BUS_MANIFEST_SHA256:?specify trusted manifest SHA-256}"

.PHONY: inspect-bus-contract
inspect-bus-contract:
	@UV_OFFLINE=1 uv run --locked python -m verification.probes.bus_contract "$${BUS_BUNDLE:?specify synthetic bundle}" "$${TOOL_ZIP:?specify GOAS export}"

.PHONY: verify-tool-release
verify-tool-release: field-tool
	@UV_OFFLINE=1 $(PROBE_SDK) python -m verification.probes.release_check "$(CONVERSION_DIR)"

.PHONY: verify-independent-mcp
verify-independent-mcp: field-tool
	@UV_OFFLINE=1 $(PROBE_SDK) python -m verification.probes.java_equivalence "$(CONVERSION_DIR)" --independent

.PHONY: independent-mcp-demo
independent-mcp-demo:
	@PYTHONPATH="$(CURDIR):$(CURDIR)/src" "$(GATEWAY)/.venv/bin/python" -m verification.probes.independent_demo "$(CONVERSION_DIR)" "$${UNIT:?select GOAS synthetic line screening node}" "$${OUT:?new output directory outside repository}"
