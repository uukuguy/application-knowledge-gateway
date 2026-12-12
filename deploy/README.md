# AKG 工作台开发部署

两套部署使用独立 Compose 项目、配置目录和选择记录。镜像仅交付工作台、AKG 必需模块、公开预设、合成快照及一份合成 JAR 的静态路径摘要。正式 AKG wheel 仍仅含运行包。服务配置用于连接检查，不会为 S07 启用业务直调，也不会自动将清单交给模型。

| 部署 | 入口 | 缺省数据网关 | 缺省 LLM |
| --- | --- | --- | --- |
| local-dev | http://127.0.0.1:18789/ | 本机联调 local-integration，宿主 18001 | commercial-deepseek-flash |
| dky3-dev | https://192.168.72.66:18789/ | 三区试用 dky3-trial，66 的 18007 | intranet-qwen4-35b-a3b-8016，69 的 8016 |

## 本机常驻部署

需要 Docker、Compose v2（支持 up --wait）、Bash 和 Python 3。使用独立的 `akg-local-dev` 项目，容器重启策略为 unless-stopped。源码版 `make workbench` 使用同一缺省端口，同时运行时另选端口。

```sh
make import-local-config
make local-dev
curl -fsS http://127.0.0.1:18789/health/ready
docker compose -p akg-local-dev ls
```

导入步骤按需执行，读取 `CAPSTONE_ROOT`（默认 `../capstone`）的 `.capstone-agent/auth/data-gateway` 和 `deploy/local.env`。仅更新 AKG 的私有副本。变更凭据后重新导入并重建。没有 Capstone 时可直接部署，缺少凭据的连接标明缺配置。宿主机默认使用 `~/.config/akg/local-dev/`，可用绝对路径 `AKG_DIR` 覆盖。端口可用 `AKG_PORT` 覆盖。容器访问宿主机环回服务经 `host.docker.internal`，需要容器运行环境支持该名称。

草稿库保存在运行目录的 `state/<环境>/drafts.sqlite3`，首次打开草稿库或保存时创建。重建容器保留草稿。同一环境的使用者共享草稿与编辑权限。源码与常驻版若指向同一个目录，也会共享数据。需要隔离演练时另设 `AKG_DIR` 和端口。切勿将数据库、测试报告或私有配置打入镜像或提交仓库。

## 内网离线交付

断网阶段仅在本机运行以下命令，生成 Linux amd64 镜像、安装脚本、Compose 文件和校验清单。构建机需已缓存指定 Python 基础镜像或可下载该镜像。

```sh
make dky3-bundle
cat dist/dky3-dev.latest
```

网络恢复且准备发布时，运行 `bash deploy/publish.sh` 传输最新已构建包，或用 `make dky3-dev` 重新打包并发布。默认目标为 `root@192.168.72.66`，以 `AKG_SSH_TARGET` 调整 SSH 登录目标。也可将最新目录复制到目标机，在该目录执行 `bash install.sh`。目标机须有 Docker、Compose、Bash、OpenSSL（支持 -addext）、sha256sum 和 Python 3。安装时校验摘要，加载本地镜像，全程禁用拉取。首次部署需确认 18789 端口和子网可用。两环境默认子网分别为 `10.231.248.0/28` 和 `10.231.248.16/28`，可用 `AKG_SUBNET` 调整。

- 独立项目 `akg-dky3-dev`，发行目录 `/data/akg-dky3-dev/releases/`，运行目录 `/data/akg-dky3-dev/runtime/`。首次部署从同机 `capstone-dky3-dev` 的 general-pi 只读挂载定位网关种子，或显式设置 `AKG_GATEWAY_DIR`。缺少种子时保留无凭据目录，需补配后复验。已有私有配置不覆盖。不读取 stable 或 canary 环境。
- 首次安装在目标机生成 HTTPS 证书和独立开发账号 `akg` 的随机密码。仅部署管理员可在运行目录的 `private/password` 获取密码。先从可信终端核对安装时输出的证书 SHA-256 指纹，再信任证书。可预置 `private/server.crt` 和 `private/server.key`。默认仅绑定指定内网 IP，开发账号由本实例共享。此方案仅供开发环境。
- 验收时检查 `/health/ready` 的环境和发行标识，未登录请求 `/api/settings` 应返回 401。登录后核对缺省服务，分别检查 MCP 初始化与模型目录。不要用本地模拟验收代替现场结果。
- 启动失败且存在旧镜像记录时，脚本尝试重启旧镜像。手动回退时在发行目录执行 `AKG_DIR=/data/akg-dky3-dev/runtime bash start.sh dky3-dev "$(cat /data/akg-dky3-dev/runtime/previous)"`。保留原端口、地址与子网覆盖。回退不覆盖私有配置和持久选择，仍需验证兼容性。

## 服务预设与选择

模型目录取自 Capstone `850e5011` 的 `configs/runtime/workbench-llm-profiles.json`。保留九个模型预设的标识、上下文预算、请求策略及两个缺省项。运行不依赖 Capstone 源码。更新时比较[预设快照](../workbench/config/workbench-llm-profiles.json)与上游，核验两种缺省及模型修订。

- 在工作台的「服务配置」选择网关和模型，再保存。选择按部署共享，原子写入 `state/<环境>.json`，优先于缺省值。恢复缺省后需保存。无效 ID 拒绝加载，不跟随其他服务。两套环境均不允许通过浏览器指定任意连接地址或读取密钥。
- 网关先读 `private/instances.json`（capstone-gateway-seeds/1），再按单连接 `private/connection.json`、[无凭据预设](../workbench/config/gateways.json)的顺序回退。多实例以 selected_id 为准，dky3-dev 存在 dky3-trial 时优先选它。标准目录包括本机联调、本机研发、合成验证、内网联调、三区试用。私有连接使用 streamable-http 和 Authorization 请求头。
- 模型端读取 `private/llm.json` 的键值，服务进程环境变量优先。支持 `DEEPSEEK_API_KEY`、`CAPSTONE_LOCAL_QWEN_BASE_URL`、`OPENAI_BASE_URL`、`OPENAI_MODEL` 和 `OPENAI_API_KEY`。私有文件权限 0600，存放在仓库外。内网安装不复制开发机凭据。需要更新时在对应主机用 `python3 import_capstone.py <私有目录> --gateway-dir <网关目录> --llm-env <键值文件>` 选择性导入，按环境重启。导入器仅解析简单键值，不执行变量展开。
- 「已配置」表示所需字段齐备。点击检查只向选中服务发出 MCP initialize 或 GET /models，响应不包含原始服务数据。目录未列出模型时不能证明生成不可用。对拍文件仅交给当前工作台处理，导出报告含字段值。
