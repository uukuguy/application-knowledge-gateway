# Application Knowledge Gateway

- Project route: managed
- Canonical worklist: docs/WORKLIST.md
- Active work package: A03
- Theme-level focus: 从上线应用恢复业务规则，验证独立复现与智能体复用的价值。

## 架构与开放问题

- AKG 离线分析制品，维护业务知识、版本和对拍。Data Gateway 负责受控执行和数据证据。Capstone 负责意图、编排和独立复核。
- 运行包位于 `src/akg/`。分析器和演练在 `analyzer/` 与 `verification/`。真实材料留在仓库外的授权环境。
- `workbench/` 是源码侧本地研究界面。[业务知识图谱](../architecture.md#业务知识图谱)关联 JAR、工具、业务知识单元与模型。[大图浏览](../graph-exploration.md)按焦点分页，支持模型字段反查。工作台用 Logic IR 维护单元定义、生成卡片预览、试运行合成规则。S07 是独立取证试点。草稿库按部署隔离，独立于网关发布包。
- [开发部署](../../deploy/README.md)包括 local-dev 与 dky3-dev。工作台按部署隔离私有配置与服务选择，网关和模型预设对齐 Capstone。
- 开放问题包括跨制品路径覆盖、Logic IR 的可追溯性、业务与权限等价、版本变化复验和复用收益。

## 入口

[协作规则](../../AGENTS.md) · [研究方案](../research-plan.md) · [架构](../architecture.md) · [S07](../s07.md) · [工作包](../WORKLIST.md) · [恢复记录](RESUME-NEXT-SESSION.md)
