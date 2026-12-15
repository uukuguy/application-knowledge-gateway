# SGAI 家族前端统一品牌与设计系统规范（Precision Grid Instrument）

> **定位**：SGAI（电网调度与可验证自治产品家族）跨仓库前端视觉、品牌标识、交互语法与认知安全徽章主规范。
> **覆盖家族成员**：[CAPSTONE](../../capstone/docs/design/sgai-family-ui-design-guide.md) · **AKG（本仓）** · [Data-Gateway](../../data-gateway/docs/SGAI家族前端统一设计说明.md) · [CAPSTONE-SUPERVISION](../../capstone-supervision/docs/specs/sgai-family-ui-design-guide.md)

---

## 1. 品牌策略：一底盘、一光点、四精密仪

SGAI 四款产品服务于同一套工程链路（业务规则提取 → 受控数据契约 → 智能体编排 → 合规监督审查），但在多标签并行操作时又必须瞬间区分当前所处系统。因此确立 **Precision Grid Instrument（精密电网工程台）** 家族准则：

1. **一底盘（Shared Chassis）**：四款应用共享同一套温润克制的 **Editorial Warm Paper（科研编辑暖纸）** 浅色画布（`#f4f3ed` / `#f6f5ef` / `#fffef9`）、`48px` 粘性半透明顶栏、**深岩青（Slate-Teal `#101e26`）三态可折叠侧栏（`224px` 展开 / `56px` 紧凑 / `0px` 完全收起）**、一致的**三段分层品牌头**（顶行 `SGAI` 眉标 + 右上 `[◧][×]`、中行全宽 `28×28px` 徽标 + `15.5px` 加粗中文主标题、底行 `10px` 全英文大写副标题 + 通栏 `1px` 分割线）、顶栏常驻 `≡` 汉堡展开/收起按钮、圆角、阴影与 `130ms–220ms` 克制工程动效；预留完整的 `[data-theme="dark"]` 调度室暗色变量层。
2. **一光点（Shared Brand Pulse）**：全家族统一使用 **电网薄荷 `#6AD7C3`**（`--sg-brand-pulse`）作为唯一共享品牌光点——出现在四枚徽标外框与核心高光、暗色导航激活指示条与在线运行心跳灯上，一眼辨识「同门出品」。
3. **四精密仪（Per-Product Calibrated Accent）**：每个产品拥有一个低饱和、高对比、符合自身职责的专属工程主色（`--sg-accent`），确保四窗口并排时不撞色、不混淆。

### 四产品品牌矩阵

| 产品 | 统一中文主标题 (`15.5px`, `800`) | 英文副标题 | 家族角色 | 专属主色 (`--sg-accent`) | Hover / Deep | 柔和底色 (`--sg-accent-soft`) | 徽标隐喻 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **CAPSTONE** | **智能体工作台** | `CAPSTONE · AGENT WORKBENCH` | 智能体编排与研判母体 | **森林青 Forest Emerald** `#245B47` | `#1D392D` | `#EAF1EC` | **Keystone Grid**：旋转 2×2 拱心石矩阵 |
| **AKG** | **应用知识网关** | `AKG · KNOWLEDGE GATEWAY` | 应用业务知识图谱与 Logic IR 工作台 | **深靛青 Slate Indigo** `#2C4E7E` | `#1F3B63` | `#EAF0F7` | **Knowledge Triad**：三点等边知识图谱（薄荷顶点核心 + 双白节点连线，兼具字母 A 轮廓） |
| **Data-Gateway** | **业务数据网关** | `BUSINESS DATA GATEWAY` | 受控取数与 MCP 契约网关 | **港湾青 Harbor Teal** `#136B73` | `#0D535A` | `#E8F4F5` | **Conduit Gate**：双轨数据总线 + 中央薄荷校验菱门 |
| **CAPSTONE-SUPERVISION** | **调度监管智能体** | `CAPSTONE · SUPERVISION` | 调度监管案卷与三库治理台 | **普鲁士钢蓝 Prussian Steel** `#1A4B7A` | `#12385C` | `#EAF1F8` | **Shielded Pulse**：精密护盾 + 电网脉动折线 + 薄荷节点 |

---

## 2. 统一 Design Tokens 契约

本仓已落地为 [`workbench/static/tokens.css`](../workbench/static/tokens.css)，其余三仓按相同变量名与色值实现。

### 2.1 共享中性色与壳层（Light 默认）

| Token | 色值 | 用途 |
| --- | --- | --- |
| `--sg-bg-canvas` | `#f4f3ed` | 页面总画布（Editorial Warm Paper，长时间审阅不刺眼） |
| `--sg-bg-stage` | `#f6f5ef` | 矢量导图/图谱画布基底 |
| `--sg-bg-surface` | `#fffef9` | 卡片、面板、抽屉、弹窗温润象牙纸面 |
| `--sg-bg-subtle` | `#f6f7f2` | 表头、次级分区、表单辅助条带 |
| `--sg-bg-sunken` | `#eceee6` | 分段控件槽、代码与 JSON 块底色 |
| `--sg-bg-topbar` | `rgba(253, 253, 249, 0.94)` | `48px` 粘性顶栏背景（配合 `backdrop-filter: blur(10px)`） |
| `--sg-ink` | `#15251e` | 一级标题与正文主色（深墨绿灰，对比度 > 13:1） |
| `--sg-ink-secondary` | `#374a42` | 次级说明、表格正文、副标题 |
| `--sg-ink-muted` | `#5d6a62` | 辅助标签、空态说明、时间戳 |
| `--sg-border` | `#d6dcd0` | 标准面板与表格分割线 |
| `--sg-border-strong` | `#c2cbc0` | 输入框默认描边、交互控件边框 |

### 2.2 共享深岩青导航壳层与三态宽度规范（Slate-Teal Rail）

- **标准尺寸**：展开 **`224px`**（`--sg-rail-w`）、紧凑 **`56px`**（`--sg-rail-compact-w`）、完全收起 **`0px`**（全幅画布）；桌面/窄屏折叠断统一为 `1100px`（`<= 1100px` 切换为浮层抽屉）。
- **三段分层品牌头排版**（总高约 `102px`，底部统一通栏 `1px` `--sg-rail-border` 分割线，CAPSTONE 的 `WORKSPACE` 选择器置于底线下方独立成区）：
  1. **顶栏工具行 `.rail-bar`**（`min-height: 26px; margin-bottom: 8px`）：左侧放置极淡家族眉标 **`SGAI`**（`10px; font-weight: 700; letter-spacing: 0.22em; color: rgba(147, 170, 180, 0.56)`），右侧放置 `26×26px` 双控钮（紧凑切换 `PanelLeftClose/Open` + 关闭 `×`）；
  2. **全宽品牌主行 `.brand-row`**（`gap: 10px`，独占 `196px` 宽度无按钮遮挡）：`28×28px` 徽标（`border-radius: 7px`）+ 中文主标题（`15.5px; font-weight: 800; font-synthesis-weight: auto; letter-spacing: 0.04em; white-space: nowrap; color: #ffffff; -webkit-text-stroke: 0.38px currentColor`，兼顾 macOS 苹方字重强化）；
  3. **满宽副标题 `.brand-sub`**：统一纯英文大写（`10px; font-weight: 600; letter-spacing: 0.08em`）；
  4. **紧凑态 `56px`**：隐藏 `SGAI` 眉标、关闭钮与主副标题，`.rail-head` 纵向居中展示顶部 `[◧]` 与下方 `28×28px` 徽标；顶部工具栏最左侧常驻 **三横 `≡` 汉堡按钮** 用于随时完整展开/收起侧栏。

| Token | 色值 | 用途 |
| --- | --- | --- |
| `--sg-rail-bg` | `#101e26` | 左侧主导航固定深岩青基底（与 CAPSTONE 同一色值） |
| `--sg-rail-bg-hover` | `#182c37` | 导航项悬停底色 |
| `--sg-rail-bg-active` | `#1f3947` | 当前激活导航项底色（配合左 `3px` `--sg-brand-pulse` 指示条） |
| `--sg-rail-border` | `rgba(255, 255, 255, 0.12)` | 导航内部分割线 |
| `--sg-rail-ink` | `#d7e4e8` | 默认导航项文字与图标 |
| `--sg-rail-ink-muted` | `#93aab4` | 分组标题、副标题与版本脚注 |
| `--sg-rail-ink-strong` | `#f3f7f5` | 激活文字与品牌名 |
| `--sg-brand-pulse` | `#6ad7c3` | 家族共享光点（激活左条、在线灯、徽标高光） |

### 2.3 调度室暗色模式（`[data-theme="dark"]`）

| Token | Light | Dark (`[data-theme="dark"]`) |
| --- | --- | --- |
| `--sg-bg-canvas` | `#f5f6f3` | `#0a1418` |
| `--sg-bg-surface` | `#ffffff` | `#102026` |
| `--sg-bg-subtle` | `#f9faf8` | `#14272e` |
| `--sg-bg-sunken` | `#eef1ed` | `#0c191e` |
| `--sg-bg-topbar` | `rgba(255, 255, 255, 0.92)` | `rgba(12, 24, 29, 0.92)` |
| `--sg-ink` | `#142229` | `#eaf0ee` |
| `--sg-ink-secondary` | `#4c5e68` | `#a4b6be` |
| `--sg-ink-muted` | `#6e808a` | `#7b919b` |
| `--sg-border` | `#dce2df` | `#20363e` |
| `--sg-border-strong` | `#c2ccc7` | `#2f4c56` |

### 2.4 排版、圆角、阴影与动效

```css
--sg-font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
--sg-font-mono: "JetBrains Mono", "SF Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
--sg-radius-sm: 6px;
--sg-radius-md: 10px;
--sg-radius-lg: 14px;
--sg-shadow-sm: 0 1px 2px rgba(16, 30, 38, 0.04);
--sg-shadow-md: 0 4px 14px rgba(16, 30, 38, 0.06);
--sg-shadow-lg: 0 18px 48px rgba(16, 30, 38, 0.16);
--sg-ease: cubic-bezier(0.2, 0, 0, 1);
--sg-dur-fast: 140ms;
--sg-dur-base: 200ms;
```

- **表格与计数一律启用** `font-variant-numeric: tabular-nums`。
- **必须响应** `@media (prefers-reduced-motion: reduce)` 关闭非必要过渡与加载动画。

---

## 3. 家族统一 SVG 徽标标准（64×64 同源宝石青绿底板）

为彻底消除早期部分徽标底色偏黑、在浏览器标签页与侧栏里明度不一致的问题，四款产品徽标采用**完全一致的宝石青绿底板（Jewel Teal-Emerald）与边框材质**，仅通过居中白色（`#FFFEF9`）与薄荷光点（`#7CEAD6`）符号区分产品：
- `viewBox="0 0 64 64"`、主体圆角矩形 `x="1" y="1" width="62" height="62" rx="14"`；
- 统一明亮渐层底色 `#165965 → #16686B → #1B7D6E`（摆脱近黑色 `#0F1D24`/`#142320`），外沿统一 `1.6px` 渐隐薄荷描边 `#8BE5D4`；
- 中心符号安全区限定 `[15..49] × [15..49]`，保证 `16px` 浏览器页签与 `26px` 侧栏同屏时风格高度统一。

### 3.1 CAPSTONE — Keystone Grid（拱心石矩阵）

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <defs>
    <linearGradient id="cap-bg" x1="4" y1="4" x2="60" y2="60" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#165965"/>
      <stop offset="52%" stop-color="#16686B"/>
      <stop offset="100%" stop-color="#1B7D6E"/>
    </linearGradient>
    <linearGradient id="cap-rim" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#8BE5D4" stop-opacity="0.62"/>
      <stop offset="100%" stop-color="#8BE5D4" stop-opacity="0.22"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="62" height="62" rx="14" fill="url(#cap-bg)"/>
  <rect x="1.25" y="1.25" width="61.5" height="61.5" rx="13.5" stroke="url(#cap-rim)" stroke-width="1.6"/>
  <g transform="rotate(-16 32 32)" stroke="#FFFEF9" stroke-width="2.6" stroke-linejoin="round">
    <rect x="17" y="17" width="12" height="12" rx="2.4" fill="#7CEAD6" stroke="#7CEAD6"/>
    <rect x="35" y="17" width="12" height="12" rx="2.4" fill="none"/>
    <rect x="17" y="35" width="12" height="12" rx="2.4" fill="none"/>
    <rect x="35" y="35" width="12" height="12" rx="2.4" fill="none" stroke-opacity="0.58"/>
  </g>
</svg>
```

### 3.2 AKG（应用知识网关）— Knowledge Triad（三点知识图谱，已写入 `workbench/static/mark.svg`）

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <defs>
    <linearGradient id="sg-bg" x1="4" y1="4" x2="60" y2="60" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#165965" />
      <stop offset="52%" stop-color="#16686B" />
      <stop offset="100%" stop-color="#1B7D6E" />
    </linearGradient>
    <linearGradient id="sg-rim" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#8BE5D4" stop-opacity="0.62" />
      <stop offset="100%" stop-color="#8BE5D4" stop-opacity="0.22" />
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="62" height="62" rx="14" fill="url(#sg-bg)" />
  <rect x="1.25" y="1.25" width="61.5" height="61.5" rx="13.5" stroke="url(#sg-rim)" stroke-width="1.6" />
  <path
    d="M32 20.5L45 43.5H19Z"
    stroke="#FFFEF9"
    stroke-opacity="0.88"
    stroke-width="3.2"
    stroke-linejoin="round"
  />
  <circle cx="32" cy="20.5" r="5.8" fill="#7CEAD6" />
  <circle cx="19" cy="43.5" r="4.6" fill="#FFFEF9" />
  <circle cx="45" cy="43.5" r="4.6" fill="#FFFEF9" />
</svg>
```

### 3.3 Data-Gateway — Conduit Gate（契约闸门）

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <defs>
    <linearGradient id="dg-bg" x1="4" y1="4" x2="60" y2="60" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#165965"/>
      <stop offset="52%" stop-color="#16686B"/>
      <stop offset="100%" stop-color="#1B7D6E"/>
    </linearGradient>
    <linearGradient id="dg-rim" x1="8" y1="6" x2="56" y2="58" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#8BE5D4" stop-opacity="0.62"/>
      <stop offset="100%" stop-color="#8BE5D4" stop-opacity="0.22"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="62" height="62" rx="14" fill="url(#dg-bg)"/>
  <rect x="1.25" y="1.25" width="61.5" height="61.5" rx="13.5" stroke="url(#dg-rim)" stroke-width="1.6"/>
  <path d="M15 23H49M15 41H49" stroke="#FFFEF9" stroke-width="2.7" stroke-linecap="round"/>
  <path d="M24 16V48M40 16V48" stroke="#8BE5D4" stroke-width="2.2" stroke-opacity="0.7" stroke-linecap="round"/>
  <path d="M32 21L41.5 32L32 43L22.5 32Z" fill="#165965" stroke="#7CEAD6" stroke-width="2.8" stroke-linejoin="round"/>
  <circle cx="32" cy="32" r="3" fill="#FFFEF9"/>
</svg>
```

### 3.4 CAPSTONE-SUPERVISION — Shielded Pulse（监管护盾）

保留现行护盾 + 电网脉动折线图形，将底板渐变、外框圆角 `rx="14"` 与薄荷光圈描边与上述三品对齐到同一套 `#165965 → #16686B → #1B7D6E` + `#8BE5D4` 规格。

---

## 4. 五态认知安全与证据边界语义（Epistemic & Trust Grammar）

四产品均需向调度运行人员明确表达「规则是否获准直调 / 证据是否完整 / 输出是否合成演练」。禁止再用单一黄色标签承载所有警告，统一采用以下五态徽章：

| 语义状态 | 类名 | Light (文字 / 底色 / 描边) | 典型适用场景 |
| --- | --- | --- | --- |
| **已核准可执行** | `.badge.is-verified` | `#0f6f52` / `#e7f6f0` / `#a6dec9` | 样本对拍通过、MCP 正常初始化、已签认上线规则 |
| **仅知识 / 本地契约** | `.badge.is-knowledge` | `#254b94` / `#edf2fd` / `#c3d4f5` | `executable=false`、`仅知识模式`、本地契约只读查看 |
| **合成演练 / 草稿** | `.badge.is-synthetic` | `#5d40a4` / `#f3effc` / `#d5c7f4` | 合成规则试运行、人工示例、`DEMO` 演示卡 |
| **证据缺口 / 待核** | `.badge.is-gap` | `#94560a` / `#fef4e2` / `#eccb90` | 覆盖不全、待核问题、待取证项、未保存草稿 |
| **阻断 / 冲突 / 不可用** | `.badge.is-blocked` | `#b0312b` / `#fdeceb` / `#f0bab7` | `409` 修订冲突、存在差异、发布阻断、连接失败 |

---

## 5. 统一应用壳层与交互规范

1. **双态可折叠侧栏**：桌面端固定在左侧，默认 `220px`（展开），可点击顶部折按钮切为 `56px`（仅图标 + 原生/无障碍提示）并持久化至 `localStorage`；`≤ 860px` 视口切为滑出式抽屉配遮罩层。
2. **禁止动态闪现导航项**：主导航结构必须稳定可预期；子页集合（如 AKG 的 S07 五视图）收敛到单一主菜单项 + 页内分段 Tabs。
3. **56px 粘性顶栏与真层级面包屑**：`position: sticky; top: 0`，包含左侧折叠钮、多级可点击面包屑（反映当前焦点实体或草稿）、全局 `⌘K` 触发条、环境状态胶囊、主题切换和帮助入口。
4. **原地全局 `⌘K` 命令面板**：在任意路由按 `⌘K`（或 `Ctrl+K`）原地打开居中命令面板，**绝不强行跳转路由**打断表单或编辑器操作；支持 `↑ / ↓ / Enter / Esc` 全键盘操作。
5. **统一线性 SVG 图标**：全家族禁止将 Emoji 或零散 Unicode 几何符号（`◈ ▤ ⌘ ⚙`）直接作为导航图标，统一使用 `1.75px` 描边、`24×24` viewBox 线性 SVG。
6. **无障碍与触控底线**：可点击控件桌面最小 `36×36px`，触控设备（`@media (pointer: coarse)`）自动升至 `44×44px`；焦点环 `:focus-visible` 必须清晰可见且不得被粘性栏遮挡。

---

## 6. AKG 工作台页面级重构映射（已在本仓落实）

- **业务知识图谱（首页）**：上方收敛为单行范围/搜索/模式控制条；主体升级为「左侧流式拓扑画布 + 右侧 `380px` 停靠式检视器」，焦点卡保留实体色带，连线居中显示语义关系胶囊，URL hash 同步 `focus / mode / scope / column / role`。
- **资产目录**：JAR / MCP 工具 / 业务单元 / 数据模型四类目录共享顶部分段切换器与右停靠检视器，一键「在图谱中定位」。
- **业务单元设计（Studio）**：粘性草稿命令条（支持 `⌘S` 保存与状态胶囊）；`≥ 1200px` 采用「左编排（Logic IR / 业务定义 / 判定规则 / JSON）+ 右联动（知识卡实时预览 / 合成执行测试）」双栏分屏；增量局部刷新保留滚动位置与输入焦点；用自定义 `<dialog>` 替代全部原生 `window.confirm()`。
- **S07 试点与样本对拍**：统一 S07 顶部分段 Tab 壳层；样本对拍增加高辨识度「裁决横幅 + 4 KPI + 增/删/改 Diff 色带表」；证据核验增加 `0/6` 进度条与仅知识边界提示。

---

## 7. 跨仓配套文档

- CAPSTONE：[`capstone/docs/design/sgai-family-ui-design-guide.md`](../../capstone/docs/design/sgai-family-ui-design-guide.md)
- Data-Gateway：[`data-gateway/docs/SGAI家族前端统一设计说明.md`](../../data-gateway/docs/SGAI家族前端统一设计说明.md)
- CAPSTONE-SUPERVISION：[`capstone-supervision/docs/specs/sgai-family-ui-design-guide.md`](../../capstone-supervision/docs/specs/sgai-family-ui-design-guide.md)
