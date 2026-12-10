---
name: otto-prompt-ui
description: >-
  将模糊口语化的界面需求升维为精准结构化前端提示词，双向翻译 UI/交互/动效术语，并诊断廉价模板感以生成定向修正指令。优化前端提示词、询问某种界面效果怎么描述、拆解前端术语或不知道如何发指令去除界面塑料感时使用；不用于直接编写或翻新 Web UI 源码与实机验收（交给 otto-ui-craft），不用于文章博客等文稿去 AI 味润色（交给 otto-humanize），也不用于架构流程图绘制（交给 otto-diagram-studio）。
license: MIT
compatibility: >-
  宿主中立，兼容任意支持 SKILL.md 的智能体；内置离线词表检索与提示词体检脚本仅使用 Python 3.10+ 标准库，零第三方依赖，纯本地运行无需联网或外部密钥。已在 Windows 实测单元测试，macOS 与 Linux 遵循标准库路径语义。
metadata:
  version: "0.1.0"
---

# otto-prompt-ui

`<SKILL_DIR>` 指当前 Skill 所在目录；`<python>` 指 Python 3.10+ 解释器（Windows 常用 `python` 或 `py -3`，macOS 与 Linux 常用 `python3`）。

专注于**前端研发上游的需求表达与词汇校准**：把“说不清的界面直觉”变成编码智能体一次就能听懂、不跑偏的结构化提示词，默认只输出提示词、术语拆解或修正指令，不直接修改用户项目源码。

## 一、边界闸门与三类工作模式

动笔前先核对任务边界并选定单一主模式：

1. **只产提示词，不越权写业务代码**：默认在对话中交付可直接复制的提示词代码块与术语说明；若用户明确要求“直接把页面写出来/直接改组件源码”，提示可无缝移交 `otto-ui-craft` 执行落地，未经用户确认不在本模式内直接改源码。
2. **克制注入，尊重真实技术栈**：只把模糊口语替换为准确界面与交互概念，每次最多点出 **1–3 个**最关键术语；若用户与当前仓库均未指定前端框架或第三方 UI 库，保持框架中立描述，不擅自塞入未请求的技术栈。
3. **输入隐私脱敏**：向检索脚本传入用户原始片段时，脚本会自动剥离围栏代码块、本机路径与疑似密钥，不在交付提示词中复述无关敏感路径或凭据。

| 工作模式 | 触发信号 | 必走步骤与按需参考 | 默认交付与停止点 |
| --- | --- | --- | --- |
| **A. 口语升维改写** | 用户给出一句模糊界面想法，希望生成发给编码智能体的高质量前端提示词 | 判粒度（整页 / 单组件 / 局部微调）→ `scripts/lookup_terms.py` 查词 → 套用 [提示词模板库](references/prompt-patterns.md) → `scripts/lint_ui_prompt.py` 自检 | 输出 **1 段可直接复制的提示词代码块** + **1–3 条核心术语速查**后停止 |
| **B. 术语白话拆解** | 用户问“某种交互效果专业上叫什么”或看不懂智能体回复的前端术语 | `scripts/lookup_terms.py --mode terms` → 对照 [双语术语手册](references/ui-lexicon.md) 核实适用与误用边界 | 输出 **一句话人话 + 界面表现 + 适用/误用边界 + 最小提示词示例**后停止 |
| **C. 去模板感指令生成** | 用户吐槽页面“一股 AI 味/太塑料/框套框/太花哨”，想知道怎么发指令返修 | `scripts/lookup_terms.py --mode anti-slop` → 对照 [去模板感指令手册](references/anti-slop-directives.md) 匹配方向动词 → 套用 `patch` 级模板锁住不改范围 | 输出 **病灶归因（1–3 项）+ 带只读保护边界的返修提示词**后停止 |

## 二、标准四步执行流

### Step 1：锁定改动粒度与产品场景

1. 判断需求属于三档粒度中的哪一档，避免小改动写成冗长教条：
   - **`page`（新建整页/工作台）**：需完整覆盖布局断点、视觉主次、控件与数据四态、键盘无障碍与微交互。
   - **`component`（独立组件/浮层）**：聚焦承载容器（如 `<dialog>` / `Drawer` / `Popover`）、状态流转、极值容错与焦点闭环。
   - **`patch`（存量局部微调/返修）**：首段先锁住“保持既有接口、路由与未点名模块原样不变”，再列定向修正项。
2. 明确产品场景气质（高密度 B 端后台重对齐扫描、说服型官网重主视觉节奏、移动端工具重单手热区），不把所有产品都磨成同一种灰白冷淡风。

### Step 2：运行离线词表检索（确定性锚定概念）

用用户口语关键词或症状词查询内置离线索引 [references/lexicon.json](references/lexicon.json)，优先选用词表内已核验边界的术语与反模式条款：

```text
<python> "<SKILL_DIR>/scripts/lookup_terms.py" "<用户口语或症状描述>" --mode all --top 3
```

若离线词表未直接命中，按 [双语术语手册](references/ui-lexicon.md) 的“克制注入原则”选用通用 Web 标准术语（WAI-ARIA / CSS Baseline），不生造概念。

### Step 3：按粒度组装提示词并执行完整性自检

1. 按 [提示词模板库](references/prompt-patterns.md) 组装候选提示词，将“高端大气、科技感、呼吸感、炫酷动效”等诱导模板化的空泛词替换为可检验的对比度、分组手段、对齐轴线与状态规则（参见 [去模板感指令手册](references/anti-slop-directives.md)）。
2. 在模式 A 与模式 C 交付前，运行静态体检脚本核对必填维度与越权技术栈：

```text
<python> "<SKILL_DIR>/scripts/lint_ui_prompt.py" --text "<候选提示词>" --scope <page|component|patch> --original "<用户原始表述>"
```

若检出 `missing.*`、`slop.vague-buzzword` 或 `boundary.unrequested-stack` 告警，先修正候选提示词再交付给用户。

### Step 4：精炼交付与候选下一步

1. **交付结构**：
   - **可直接复制的提示词**（独立 Markdown 代码块，方便一键复制发给任意编码智能体）；
   - **关键术语 / 修正理由速查**（严格控制在 1–3 条，每条写清白话含义与误用边界）；
   - 若原始需求存在关键场景未定（如未说明桌面后台还是移动端为主），在末尾用 1–2 行注明当前默认假设及替换方式。
2. **阶段完成后的候选下一步**（小问答、本轮停在确认点或用户已指明下一步时不列）：

| 当前交付物 | 候选下一步（最多选 2–3 条，第一条标推荐） |
| --- | --- |
| 新建整页或组件提示词（模式 A） | 直接按该提示词实现界面并做实机核验（移交 `otto-ui-craft`，耗时较长）；切换另一套布局骨架生成对比版提示词（几秒完成）；拆分为分步实施的小粒度提示词 |
| 术语拆解（模式 B） | 将该术语融入你当前需求生成完整提示词（推荐，几秒完成）；对比易混淆相邻组件（如 Modal vs Drawer / Tooltip vs Popover） |
| 去模板感返修指令（模式 C） | 在本地项目中执行该返修指令并用浏览器核验（移交 `otto-ui-craft`，会改动 UI 源码）；收敛为仅改配色与间距的最小安全补丁提示词 |

## 三、按需资源与脚本导航

| 资源路径 | 职责与读取时机 |
| --- | --- |
| [references/lexicon.json](references/lexicon.json) | 结构化双语术语与去模板感反模式单源数据，主要由 `scripts/lookup_terms.py` 读取 |
| [references/ui-lexicon.md](references/ui-lexicon.md) | 1–3 词克制注入原则及五大类前端术语（布局、浮层、状态、动效、无障碍）误用边界速查 |
| [references/anti-slop-directives.md](references/anti-slop-directives.md) | 7 个方向动词与 8 大高频 AI 模板病灶的定向修正条款，模式 C 必读 |
| [references/prompt-patterns.md](references/prompt-patterns.md) | `page` / `component` / `patch` 三档粒度的结构化提示词骨架模板，模式 A 与模式 C 组装时读取 |
| `scripts/lookup_terms.py` | 自动脱敏输入并检索匹配的离线双语术语与 Anti-Slop 条款（支持 `--mode`、`--category`、`--top`、`--json`） |
| `scripts/lint_ui_prompt.py` | 校验候选提示词是否漏掉状态/视口/焦点/只读边界、是否残留空泛词、是否越权塞入未指定技术栈 |
