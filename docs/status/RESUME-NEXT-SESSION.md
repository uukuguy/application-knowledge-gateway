# Live Session Checkpoint

> Updated: 2026-12-15 14:46. **Session remains active — not a final handoff.**

## 发布基线

2fed2e7 已推送 main。local-dev 2fed2e7-20261215064455 和 dky3-dev 2fed2e7-20261215064515 均健康，previous 分别保留 41520d6-dirty-20261214123127 和 41520d6-dirty-20261215054728。运行 `make check`、`make test-analyzer`、`make test-probes` 共 260 项通过。Chrome 已复验两端节点点击及三个图谱视角。图谱、草稿、工作区、工具示例和配置与各自部署前一致。local-dev 网关首次初始化网络错误，随后连续四次成功。

## 收口结论

[自动发现与识别阶段](../WORKLIST.md#2026-12-14-自动发现与识别阶段收口)技术可行性验证完成。原 Goal 保持关闭，A03 仍为活动工作包。两份 Word 原稿及 CLAUDE.md 本地链接保留在工作区。

原目标的扫描、证据恢复、推断、反例验证、待审入库与图谱复核已在 GOAS 合成场景贯通。人决定转换对象，AKG 负责等值转换。[独立工具验证](../graph-exploration.md#独立-java-mcp-工具)覆盖四类能力，两组各 32、25 例。线路示例已通过隔离网关与 Capstone 客户端调用。当前合成协议不能直接用于生产。后续如另行启动，优先核验真实应用识别质量、指标和上下文、国调总线同窗等值性。

## 独立程序与 P10

[独立程序换版与 P10 离线验收](../tool-release-verification.md)已完成。Data Gateway 5dac501 交付合成制品，AKG Java 和 Python 客户端各通过 3 个回放与 8 个模拟场景。两组 GOAS 工具已验隔离换版、回退和撤销。已恢复原探针 release.py，新演练独立放在 tool_rehearsal.py。

[线路窗口增强实验](../tool-release-verification.md#线路窗口增强实验)按 a4eb69d 新包复验 11 项，隔离网关成功一次、两次拒绝。66 两组留存回放均为空且完整性未知。66 原清单保留，补充清单与现场制品 11/11 匹配，归档差异已关闭。未开通生产，原 Goal 保持关闭。

下一项按 A03.5 取得获准应用的调用依据和非空窗口，核实操作、点结构、端点与异常。仍缺原应用独立参照、额定值来源、盲测、生产权限与审计等价和 S07 签认。

## dky3-dev

当前版本 2fed2e7-20261215064515，HTTP 免登录。[三区目录复核](../tool-release-verification.md#三区目录复核)与新版 P10 合成复验通过。图谱未变，用户确认暂无真实应用或同窗参照。前版 41520d6-dirty-20261213100348。[总线实验](../../verification/national/README.md#总线对象和指标发现)在 66 的 /data/akg-dky3-dev/experiments/independent-20261213-163332/directory。bus-final 归档本轮审计及隔离库，五轮审计 1bbaca7e3dbf，线上图谱 4fb57b5ddfd7，10 项均较高，7 类对象、17 条关联、2 项指标建议。复核覆盖 10 个入口、核验和 AST。指标未绑定，业务语义未签认。原库 before-bus-objects.sqlite3 保留 0910f8e4f9fe 同窗口对照。没有新增现场取数。

## local-dev

版本 2fed2e7-20261215064455。[工作台逐路核对](../tool-release-verification.md#工作台逐路核对)已核对线路候选、设计导出和工程摘要。Chrome 已核对单元组件摘要、固定输入映射、独立工程下载和编辑失效。早期版本记录如下。Chrome 核实 Java 单元、算子下载。Chrome 已核对单元、算子转换、编辑失效和下载。已在 Chrome 复核十项判断与转换参考和复制。画布在鼠标按下、拖动和点选重排期间忽略滚轮。四列血缘保留同列联动并标注上下游层数，横向资源与纵向依赖在同一中心合并展示，见[关系透视](../graph-exploration.md#同列节点之间的依赖)，关联组按上游、焦点、下游置顶并重编为首页，整体水平居中，无同列依赖时点选保持原位，Chrome 已核对跨页、保留缩放和双击。旧实验 43 份已在仓库外备份并移出，独立目录投影保留。[新流程及审计](../../verification/probes/README.md#无人工列契约的发现入库)只导入本轮 10 份 GOAS 合成草稿。重放不新增。[跨包图谱](../graph-exploration.md#跨包调用与计算候选)与隔离预览一致，5 包、40 处跨包调用，10 个模型候选与 4 个取数调用分开，未发布。Chrome 逐入口核对图谱、核验和 AST。静态条款 81，33 组样本，9 较高、B09 低，[两轮算子边界审计](../../verification/probes/README.md#算子边界独立复核)由 AKG 内置模型完成。原 9 张表内容保持一致。B02 误判保留，禁止人工修正或用展示规则覆盖模型结果。历史运行回执与算子预览未迁移。禁止按模型角色直接删减入口。

核心 108、分析 52、探针 100、独立模拟器 4、总线 7、GOAS 血缘 11 项通过。

## 继续条件

[异地扫描](../offline-discovery.md)使用 `make field-tool`，默认 v1，FACTS=1 为 v2，LOGIC=1 为 v3，QUERY_POLICY 为 v4，COLLECTIONS=1 为 v5，FUNCTIONS=1 为 v6，STATES=1 为 v7，ORDERED_ROWS=1 为 v8。按完整签名定位，不加载目标类。`make derive-logic` 与 `make compare-logic` 核查同版逻辑及传递影响。

国调 SDK 已取候选版本，仍有 3 处动态调用缺口。local-dev 未安装国调总线。[S07](../s07.md)仍缺现场生效应用及内部依赖、实现版本对应、配置与视图、权限、同日独立参照、预留盲测与签认。

## Don't go down these paths again (ruled out)

- **Native SVG `dblclick` listener on re-rendered `<g>` nodes**: `handleNodeClick` replaces `svg.innerHTML` on click #1, destroying the target `<g>` before click #2 so Chromium never emits `dblclick`. Keep manual `lastClickId`/`lastClickAt` detection in `handleNodeClick` and `preserveCamera: true` on single-click.
- **`data:image/svg+xml` in CSS `background-image` or inline `style=`/`onclick=`**: blocked by strict `Content-Security-Policy: default-src 'self'` (`workbench/server.py`) and failed by `tests/test_workbench.py::test_static_assets_csp_hygiene`. Use pure CSS `::after` chevrons instead.
- **Auto-grouping units from title substrings (e.g., `"省间通道"`)**: misclassifies individual business units as groups. Only form group folders from explicit `logic_ir.group`; keep ungrouped units flat.
- **Hard-coding `model:<name>` selectors in tests**: graph entity vertex IDs use `kind + ":" + digest(identity)` (e.g., `model:<hash>`). Match by `data-vertex^="model:"` plus label text.
