<p align="right">
  <a href="./SKILL.md">SKILL.md</a> | <a href="./LICENSE">MIT License</a>
</p>

# otto-prompt-ui

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/readme/zh-CN/hero-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/readme/zh-CN/hero-light.svg">
    <img src="./assets/readme/zh-CN/hero-light.svg" width="100%" alt="otto-prompt-ui 主视觉：左侧展示口语升维改写、双语术语映射与去模板感指令定位，右侧对照单展示模糊口语转化为结构化前端规格及 23 项词条、静态拦截与 22 项标准库单测读数">
  </picture>
</p>

**给编码 Agent 用的前端提示词改写、UI/交互双语术语映射与去模板感（Anti-Slop）指令生成 Skill。** 自带离线词库与 2 个 **Python 3.10+ 纯标准库脚本**，在动工写代码前补齐视口断点、交互四态和键盘焦点边界；默认只输出提示词与诊断，不直接改项目源码。

<p align="center">
  <a href="#快速开始与安装">快速开始与安装</a> |
  <a href="#有什么用">有什么用</a> |
  <a href="#工作流与三种模式">工作流与模式</a> |
  <a href="#离线词库与确定性脚本">离线词库与脚本</a> |
  <a href="#兼容性隐私与分工边界">兼容性与边界</a> |
  <a href="#测试与校验">测试与校验</a>
</p>

## 快速开始与安装

### 1. 先跑一条只读命令验证环境

本仓库仅依赖 **Python 3.10+ 标准库**（Windows 常用 `python` 或 `py -3`，macOS / Linux 常用 `python3`），无需安装任何第三方包。在仓库根目录执行：

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

**Done when:** 终端输出 `Ran 22 tests ... OK` 且退出码为 `0`。

### 2. 配置要求

**无需额外配置**，不用填 API Key，也不连外部在线词库。离线双语词表（`references/lexicon.json`）和静态体检脚本都自带在仓库里。

### 3. 安装到你的编程智能体

1. **本地挂载或让 Agent 安装（推荐）**：使用本地 `otto-skills` 聚合目录时，直接在宿主的技能配置里挂载 `otto-skills/otto-prompt-ui` 即可；也可以直接把 GitHub 仓库标识 `Isaac-ingrid/otto-prompt-ui` 发给 Agent 安装。
2. **使用命令行安装**：也可以通过 `skills` CLI 从 GitHub 仓库安装：

```bash
npx skills add Isaac-ingrid/otto-prompt-ui
```

> [!NOTE]
> `npx` 只是可选的安装方式（运行该命令需要本机装有 Node.js）；`otto-prompt-ui` 本身运行不依赖 Node.js，也不需要任何 `pip` 或 `npm` 第三方包。

### 4. 自然语言使用示例

安装后直接用日常口语描述界面想法、术语疑问或视觉槽点：

```text
帮我把“做个左边选订单、右边直接核销不用跳页的工作台，手机上也能用，金额上下对齐”优化成发给 AI 的前端提示词，我还没定具体前端框架。
```

```text
前端常说的乐观更新（Optimistic UI）、骨架屏和 Focus Trap 在界面上分别是什么效果？哪些场景不能用？
```

```text
现在这个设置页全是紫粉渐变字、卡片套卡片和并排大按钮。怎么写一段返修提示词去掉塑料模板感，同时锁死别动我调通的保存接口和路由？
```

## 有什么用

让 AI 写前端界面时，常会遇到“紫粉霓虹模板腔”、漏写空态和报错恢复、手机底部按钮被浏览器工具栏挡住，或者纯键盘没法操作。根源往往是**开头只给了一句模糊口语**。`otto-prompt-ui` 在写代码前先把四项约束定清楚：

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <strong>1. 按改动粒度分级生成</strong><br>
      区分新建整页（<code>page</code>）、独立组件（<code>component</code>）与局部返修（<code>patch</code>），微调先锁只读范围，不把小改动扩成冗长教条。
    </td>
    <td width="50%" valign="top">
      <strong>2. 1–3 词克制注入</strong><br>
      每次从 23 项双语术语里只挑最关键的 1–3 个概念，配一句话白话说明与误用边界，不堆砌术语。
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>3. 7 个方向动词去模板感</strong><br>
      用 <code>quieter</code>、<code>distill</code>、<code>clarify</code>、<code>harden</code> 等具体修改方向，换掉“高级感、呼吸感”这类容易让模型继续套模板的空话。
    </td>
    <td width="50%" valign="top">
      <strong>4. 越权技术栈静态拦截</strong><br>
      <code>lint_ui_prompt.py</code> 对照你的原话检查候选提示词，发现多塞了没提过的 React、Tailwind、shadcn/ui 就直接告警。
    </td>
  </tr>
</table>

### 上游提示词对照

| 直接发一句模糊口语给编码 Agent | 先用 `otto-prompt-ui` 改写并体检 |
| --- | --- |
| “做个好看点的设置弹窗，手机也能用” → 默认堆砌套娃边框，漏掉 `Escape` 退出、焦点回弹与提交防重锁。 | 明确指定原生 `<dialog>` / 窄屏 `Bottom Sheet`，补全控件交互四态、提交 `Pending` 防重锁和 `Focus Trap` 焦点闭环。 |
| 用户没提技术栈，AI 提示词擅自写死特定框架和 UI 组件库，与现有仓库依赖冲突。 | `--original` 对照原话保持框架中立；仓库已有主题配置时，明确要求沿用既有设计变量。 |
| 抱怨“太像 AI 模板”，改写时只加“更有科技感和呼吸感”，结果换来更重的毛玻璃和霓虹渐变。 | 定位紫粉渐变、三等分圆圈卡、无脑居中与虚构增长指标等 8 类病灶，给出带对比度与单一分组规则的返修条款。 |
| 局部样式返修没锁范围，编码 Agent 顺手改坏了已调通的接口字段与路由跳转。 | `patch` 级模板在开头先锁住接口、路由与未点名模块不动，只下达局部的视觉与交互修改项。 |

### 内置脚本实测输出

运行 `scripts/lint_ui_prompt.py` 对照检查“含空泛词与越权框架的弱提示词”与“补齐状态和无障碍闭环的组件提示词”：

```text
$ python scripts/lint_ui_prompt.py --text "使用 React 和 shadcn/ui 做一个高端大气的设置弹窗" --scope component --original "做个设置弹窗"
UI 提示词体检结果 [component]：WARN（存在待补全或待收敛项）
已覆盖维度：无
1. [missing.interaction_states] 当前 component 级提示词未检出「交互与数据生命周期状态」约束：补齐控件交互态（Hover/Active/Disabled）及视图数据态（Loading/Empty/Error/超长截断）。
2. [missing.keyboard_a11y] 当前 component 级提示词未检出「键盘无障碍与焦点闭环」约束：补充 :focus-visible 焦点环、浮层 Escape/Focus Trap 闭环或对比度（>=4.5:1 / >=3:1）基线。
3. [slop.vague-buzzword] 包含易诱导模板感的空泛词「高端大气」：改用具体表面色阶、字号对比层级与组间留白数值描述。
4. [boundary.unrequested-stack] 检测到用户原需求未提及的技术栈名称（React, shadcn/ui）；若未确认目标仓库真实依赖，请改为框架中立的语义化结构与样式约束。

$ python scripts/lint_ui_prompt.py --text "实现设置模态弹窗：采用原生 <dialog> 容器，覆盖 Hover / Active / Disabled 四态与提交 Pending 防重锁，失败保留输入并支持重试；打开时启用 Focus Trap 焦点闭环，提供 :focus-visible 焦点环并支持 Escape 关闭回焦。" --scope component --original "做个设置弹窗"
UI 提示词体检结果 [component]：PASS（结构完整，无空泛词或越权栈告警）
已覆盖维度：interaction_states, keyboard_a11y
```

## 工作流与三种模式

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/readme/zh-CN/workflow-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/readme/zh-CN/workflow-light.svg">
    <img src="./assets/readme/zh-CN/workflow-light.svg" width="100%" alt="otto-prompt-ui 三步工作流：第一步输入脱敏并检索离线双语词表；第二步按改动粒度组装提示词并执行静态体检拦截；第三步只读交付提示词代码块或移交 otto-ui-craft 落地">
  </picture>
</p>

| 模式 | 适用场景 | 默认交付物与停止边界 |
| --- | --- | --- |
| **A. 口语升维改写** | 有一句模糊界面想法，需要生成发给编码 Agent 的前端提示词 | 按 `page / component / patch` 粒度输出 **1 段可直接复制的提示词代码块** + **1–3 条核心术语速查**后停止 |
| **B. 术语白话拆解** | 想知道某种交互效果专业上叫什么，或看不懂前端概念缩写 | 输出 **一句话白话解释 + 界面表现 + 适用/误用边界 + 最小提示词写法**后停止 |
| **C. 去模板感指令生成** | 页面塑料感重、框套框或按钮抢戏，需要定向返修提示词 | 输出 **1–3 项病灶归因** + **首段锁定不改范围的 `patch` 返修提示词**后停止 |

## 离线词库与确定性脚本

| 文件 | 作用 |
| --- | --- |
| [`scripts/lookup_terms.py`](./scripts/lookup_terms.py) | 自动剥离输入中的围栏代码块、本机路径与疑似密钥，离线检索双语 UI 术语与 Anti-Slop 修正条款（支持位置参数或 `--query`，以及 `--mode`、`--category`、`--top`、`--json`） |
| [`scripts/lint_ui_prompt.py`](./scripts/lint_ui_prompt.py) | 按 `page` / `component` / `patch` 校验候选提示词的必填维度、空泛模板词与未经请求的框架注入（支持 `--text`、`--file`、`--scope`、`--original`、`--allowed-stack`、`--strict`、`--json`） |
| [`references/lexicon.json`](./references/lexicon.json) | 单源离线索引：23 项前端术语（布局、浮层、状态、动效、排版与无障碍）+ 8 类高频 AI 模板病灶 |
| [`references/ui-lexicon.md`](./references/ui-lexicon.md) | 1–3 词克制注入原则与五大类术语（布局、浮层、状态、动效、排版与无障碍）适用/误用边界速查手册 |
| [`references/anti-slop-directives.md`](./references/anti-slop-directives.md) | 7 个方向动词（`quieter` / `distill` / `clarify` / `ground` / `contrast` / `align` / `harden`）与场景差异化约束 |
| [`references/prompt-patterns.md`](./references/prompt-patterns.md) | `page`、`component`、`patch` 三档结构化前端提示词骨架模板 |

<details>
<summary>展开查看：离线词表检索与提示词体检 CLI 常用命令</summary>

```bash
# 按口语描述同时检索匹配的 UI 术语与去模板感条款（默认每类最多返回 3 条）
python scripts/lookup_terms.py "左边点列表右边直接看详情，去掉框套框" --mode all --top 3

# 仅在浮层分类下检索并输出 JSON
python scripts/lookup_terms.py "手机底部推上来的半屏面板" --mode terms --category overlay_component --json

# 严格门禁模式体检整页级提示词文件（存在缺失维度、越权栈或空话告警，即 passed 为 false 时返回退出码 1）
python scripts/lint_ui_prompt.py --file candidate_prompt.md --scope page --original "做个订单对账台" --strict
```

</details>

## 兼容性、隐私与分工边界

### 运行环境与平台状态

| 维度 | 当前状态 |
| --- | --- |
| **宿主兼容** | 宿主中立，兼容任意支持 `SKILL.md` 规范的编码与对话智能体 |
| **Python 运行时** | Python 3.10+，仅使用标准库（`argparse`、`json`、`pathlib`、`re`、`unittest` 等），零第三方 `pip` 依赖 |
| **Windows** | 已在 Windows（Python 3.14）实机通过全部 22 项单元测试、严格静态校验与双主题浏览器渲染 QA |
| **macOS / Linux** | 全程基于 `pathlib` 与 UTF-8 标准库实现，无平台专属 Shell 依赖（待实机验证） |
| **网络与密钥** | 纯本地离线运行，零网络请求，无需任何外部 API Key |

### 数据隐私与默认只读边界

- **检索前自动脱敏**：`scripts/lookup_terms.py` 在分词和回显前，会先把围栏代码块、本机绝对路径（Windows 盘符路径与 Unix 用户目录）和常见 API Token 替换成脱敏占位符，防止敏感内容混进提示词草稿。
- **默认不改业务源码**：本 Skill 只在对话里输出前端提示词代码块、术语说明或返修指令；除非你显式切换到下游工具写代码，否则不会改动目标项目源码。

### 相邻 Skill 分工（何时不该用它）

- **直接编写、翻新可渲染 Web UI 源码并用 Chrome DevTools 实机截图验收** → 交给 **`otto-ui-craft`**。
- **对技术博客、周报、专利交底书或发布文稿做正文“去 AI 味”润色** → 交给 **`otto-humanize`**。
- **绘制 SVG 架构图、时序图、数据图表或配色板校验** → 交给 **`otto-diagram-studio`**。
- **从源码核对并编写 API 参考文档或技术指南** → 交给 **`otto-docs`**。

## 测试与校验

在仓库根目录运行全量单元测试：

```bash
# 运行 22 项标准库单元测试（覆盖词库 schema、输入脱敏、口语检索、越权栈检测与 CLI 子进程）
python -m unittest discover -s tests -p "test_*.py" -v
```

若本机同级目录挂载了 `otto-skill-creator`，可运行严格协议与邻近触发冲突校验：

```bash
python ../otto-skill-creator/scripts/validate_skill.py . --public --strict --weak-model --universal --sibling-root ..
```

仓库同时在 [`evals/evals.json`](./evals/evals.json) 与 [`evals/triggers.json`](./evals/triggers.json) 中维护任务端到端评测用例与触发边界集（含相邻 Skill 的正负触发对照）。

## License

[MIT](./LICENSE)
