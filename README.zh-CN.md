# Application Knowledge Gateway 应用级知识网关

[English](README.md) · 简体中文

Application Knowledge Gateway（AKG）帮助智能体解释特定版本的电网业务应用如何将原始数据加工为业务结果。它将业务定义、筛选条件和例外处理关联到实现依据，再用原应用独立留存的输出来核对复现结果。

**研究预览版 0.1.0** 的首个试点 S07 关注一个具体问题。按指定应用在某个业务日采用的口径，甲省向乙省送电的有效通道有哪些？交流线路、断面和直流系统都可能是候选对象。哪些应当纳入、重叠时如何去重，取决于原应用的规则。目前知识卡列出候选对象和待核问题，返回 `executable=false`，不能提供经核准的通道清单。

## 离线体验

在仓库根目录使用 Python 3.12 或更高版本、uv 和 Make。核心包没有第三方运行依赖。示例无需凭据，也无需启动网关。

```sh
make install
uv run akg card S07
uv run akg registration
```

知识卡用中文列出输入、未知项和证据引用。注册命令打印 Data Gateway 的 `describe_application_knowledge` 提供方契约，执行该命令不会安装提供方。

可以比较两份行数相同的合成清单。

```sh
uv run akg compare verification/reference.json verification/changed.json
```

预期**退出码为 1**，状态为 `different`。X1 的状态发生变化，X2 缺失，X3 新增。样本匹配返回 0，无法判定也返回 1，输入无效返回 2。匹配结论仅适用于本次样本。

## 开发部署

执行 `make import-local-config` 导入相邻 Capstone 的私有服务配置，再执行 `make local-dev` 启动常驻 [local-dev 工作台](http://127.0.0.1:18789/#settings)。在「服务配置」中选择网关和模型、恢复缺省或检查服务元数据。本机缺省为**本机联调**和 **deepseek-flash**。

执行 `make dky3-bundle` 准备 **dky3-dev** 离线镜像，无需连接内网。内网缺省为**三区试用**和 **Qwen4-35B-A3B（8016）**。安装、凭据和回退方式见[部署指南](deploy/README.md)。对拍在当前工作台服务端执行，不调用网关或模型。

## 本地工作台

临时源码版与常驻版共用默认端口，请先停止常驻版或另选端口。在仓库根目录运行 `make workbench`，打开 [AKG 工作台](http://127.0.0.1:18789/)。首页展示 S07 候选表、业务问题和待核规则。点击节点查阅详情，按 Ctrl K 或 ⌘ K 搜索，也可导出知识卡。证据清单的勾选仅表示本次已查阅，刷新后清除，不授予执行权限。

进入**样本对拍**，选择内置演练或两份获准使用的本地 [S07 快照](docs/s07.md)（JSON 合计不超过 2 MiB）。服务仅绑定本机回环地址，在内存中比对。导出报告含字段值，请保存在授权目录。按 Ctrl+C 停止服务。工作台从源码运行，不进入 wheel，无需网关或 JDK。

## 项目分工

- **AKG** 离线分析获准使用的 Java 制品。研究方案以版本化的业务逻辑中间表示 Logic IR 关联取数与结果加工。先交付知识卡，业务直调还需通过独立对拍、权限等价核验和业务签认。
- **Data Gateway** 在试点中通过现有 MCP 入口加载 AKG 提供方，负责只读访问、预算和证据。双方已使用合成数据在隔离环境联调。
- **Capstone** 选择定义、澄清歧义并复核结果。应用知识能否减少探索成本仍需实验验证。

原始应用制品、凭据、生产配置、现场样本和原始对拍报告只放在仓库外的授权环境。wheel 仅交付轻量 Python 运行包。

## 研发验证

| 命令 | 用途 |
| --- | --- |
| `make status` | 检查工作包记录，显示当前工作包和下一项实验。 |
| `make check` | 运行核心与合成演练测试，构建 wheel。 |
| `make test-analyzer` | 编译并检查合成 Java 示例，需要含 `javac` 与 `javap` 的 JDK。 |
| `make integration` | 在相邻 Data Gateway 的开发环境中验证 wheel，可用 `GATEWAY` 指定路径。 |

继续阅读[整体设计与研究方案](docs/research-plan.md)、[架构与联调](docs/architecture.md)、[S07 取证协议](docs/s07.md)和[研发工作包](docs/WORKLIST.md)。仓库协作规则见 [AGENTS.md](AGENTS.md)。
