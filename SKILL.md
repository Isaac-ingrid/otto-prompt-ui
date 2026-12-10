---
name: otto-prompt-ui
description: >-
  将模糊口语界面需求升维为精准结构化前端提示词（frontend UI prompt），双向翻译 UI/交互/动效术语，并诊断廉价模板感生成去塑料感返修指令（UI anti-slop）。优化 UI 提示词、询问界面效果怎么描述、拆解前端术语或去除界面模板感时使用；不用于直接编写翻新 Web UI 源码与实机验收（otto-ui-craft）、文稿正文去 AI 味（otto-humanize）、架构图绘制（otto-diagram-studio）或非界面通用提示词。
license: MIT
compatibility: >-
  宿主中立，兼容任意支持 SKILL.md 的智能体；内置离线词表检索与提示词体检脚本仅使用 Python 3.10+ 标准库，零第三方依赖，纯本地运行无需联网或外部密钥，无脚本执行环境时可退回直读 references/*.md。已在 Windows 实测单元测试，macOS 与 Linux 遵循标准库路径语义（待实机验证）。
metadata:
  version: "0.1.0"
---

# otto-prompt-ui

`<SKILL_DIR>` 指当前 Skill 所在目录；`<python>` 指 Python 3.10+ 解释器（Windows 常用 `python` 或 `py -3`，macOS 与 Linux 常用 `python3`）。

专注于**前端研发上游的需求表达与词汇校准**：把“说不清的界面直觉”变成编码智能体一次就能听懂、不跑偏的结构化提示词，默认只输出提示词、术语拆解或修正指令，不直接修改用户项目源码。

## 一、边界闸门与三类工作模式

动笔前先核对任务边界并选定单一主模式：

1. **只产提示词，不越权写源码或改文稿**：默认在对话中交付可直接复制的提示词、术语拆解或返修指令，不修改用户仓库文件。若请求超出范围，明确指明移交对象并停止：
   - 直接编写/翻新 Web UI 源码或做浏览器实机验收 → 移交 `otto-ui-craft`（未经用户确认不在本模式内改源码）；
   - 博客、周报、公告等面向读者的正文去 AI 味润色 → 移交 `otto-humanize`；
   - 独立架构、流程、时序或数据 SVG 图谱绘制 → 移交 `otto-diagram-studio`；
   - 后端 SQL、生图或文案等非界面类通用提示词 → 提示超出前端 UI 提示词领域，不硬套 UI 模板。
2. **克制注入、语言匹配与真实技术栈**：只把模糊口语替换为准确界面与交互概念，每次最多点出 **1–3 个**最关键术语；**输出语言默认跟随用户提问语言**（中文提问交付中文提示词，英文提问交付英文提示词，专业术语保留标准英文原名）。若用户与当前仓库均未指定前端框架或 UI 库，保持框架中立；若经当前仓库确认真实技术栈并需对齐，自检时显式传入 `--allowed-stack <Stack>` 放行，不擅自虚构未请求的技术栈。
3. **调用脚本前先脱敏（严禁敏感信息进命令行）**：调用任何 CLI 前，先由 Agent 手动剥离用户原始文本中的密钥、令牌、凭据、本机绝对路径与无关代码块，**仅提取纯 UI 现象与交互关键词传参**；脚本内置脱敏仅作纵深兜底防线，不得把未脱敏敏感片段直接写入命令行参数（argv）或最终交付提示词。

| 工作模式 | 触发信号 | 执行路径与按需参考 | 默认交付与停止点 |
| --- | --- | --- | --- |
| **A. 口语升维改写** | 用户给出一句模糊界面想法，希望生成发给编码智能体的高质量前端提示词 | Step 1 判粒度 → Step 2 `lookup_terms.py --mode all` → Step 3 套用 [提示词模板库](references/prompt-patterns.md) + `lint_ui_prompt.py --strict` → Step 4 | 输出 **1 段可复制提示词代码块 + 1–3 条核心术语速查 + 默认假设**后停止 |
| **B. 术语白话拆解（快速路径）** | 用户问“某种交互效果专业上叫什么”或看不懂智能体回复的前端术语 | **跳过 Step 1 与 Step 3** → Step 2 `lookup_terms.py --mode terms` + 对照 [双语术语手册](references/ui-lexicon.md) → Step 4 | 输出 **结构化双语术语拆解表（人话/界面表现/适用与误用边界）+ 最小可复用提示词片段**后停止 |
| **C. 去模板感指令生成** | 用户吐槽页面“一股 AI 味/太塑料/框套框/太花哨”，想知道怎么发指令返修 | Step 1 默认 `patch` 级（抛弃型新原型整页重做可选 `page`/`component`）→ Step 2 `lookup_terms.py --mode anti-slop` + 对照 [去模板感指令手册](references/anti-slop-directives.md) → Step 3 组装并 `lint_ui_prompt.py --strict` → Step 4 | 输出 **病灶归因（1–3 项）与方向动词 + 带保护边界的返修提示词代码块**后停止 |

## 二、标准执行流

### Step 1（仅模式 A / C）：锁定改动粒度与产品场景

*模式 B 跳过本步，直接进入 Step 2。*

1. 判断需求属于三档粒度中的哪一档，避免小改动写成冗长教条：
   - **`page`（新建整页/工作台）**：完整覆盖布局断点、视觉主次、控件与数据四态、键盘无障碍与微交互。
   - **`component`（独立组件/浮层）**：聚焦承载容器（如 `<dialog>` / `Drawer` / `Popover`）、状态流转、极值容错与焦点闭环。
   - **`patch`（存量局部微调/返修）**：首段先锁住“保持既有接口、路由与未点名模块原样不变”，再列定向修正项；模式 C 默认使用 `patch`，仅当用户明确要求彻底重做新建抛弃型原型时可选 `page` 或 `component`。
2. 明确产品场景气质（高密度 B 端后台重对齐扫描、说服型官网重主视觉节奏、移动端工具重单手热区），不把所有产品都磨成同一种灰白冷淡风。

### Step 2（全模式）：脱敏提词并运行离线词表检索

先剔除输入中的密钥、路径与代码块，仅用纯 UI 现象或术语关键词查询内置离线索引 [references/lexicon.json](references/lexicon.json)，并严格按模式映射 `--mode`（模式 A 用 `all`，模式 B 用 `terms`，模式 C 用 `anti-slop`）：

```text
<python> "<SKILL_DIR>/scripts/lookup_terms.py" "<脱敏后的纯UI关键词>" --mode <all|terms|anti-slop> --top 3
```

- **未命中回退**：按 [双语术语手册](references/ui-lexicon.md) 的克制注入原则选用通用 Web 标准术语（WAI-ARIA / CSS Baseline），不生造概念。
- **无 Shell / 无 Python 降级**：若当前宿主禁止执行本地命令或缺少 Python 3.10+，直接按模式读取 [双语术语手册](references/ui-lexicon.md)、[去模板感指令手册](references/anti-slop-directives.md) 与 [提示词模板库](references/prompt-patterns.md) 人工对照核验，并在交付末尾注明“本次未运行脚本体检”。

### Step 3（仅模式 A / C）：按粒度模板组装并执行严格自检

*模式 B 跳过本步，直接进入 Step 4。*

1. 按 [提示词模板库](references/prompt-patterns.md) 对应粒度的 `page 级模板` / `component 级模板` / `patch 级模板` 组装候选提示词，将“高端大气、科技感、呼吸感、炫酷动效”等诱导模板化的空泛词替换为可检验的对比度、分组手段、对齐轴线与状态规则（参见 [去模板感指令手册](references/anti-slop-directives.md)）。
2. 交付前运行静态体检脚本核对必填维度、空泛词与越权技术栈。**多行 Markdown 候选提示词（含引号、反引号或 `$`）优先写入系统临时目录文件再传 `--file`**，避免 Shell 转义损坏；仅短句使用 `--text`。若采用的是当前仓库已确认的真实技术栈，显式传入 `--allowed-stack <Stack>`（可重复或逗号分隔）：

```text
<python> "<SKILL_DIR>/scripts/lint_ui_prompt.py" --file "<OS_TEMP>/candidate-prompt.md" --scope <page|component|patch> --original "<脱敏后的用户原始意图>" [--allowed-stack <Stack>] --strict
```

3. **单次复检停止规则**：若 `--strict` 返回非 0（检出 `missing.*`、`slop.vague-buzzword` 或 `boundary.unrequested-stack`），针对告警修正候选提示词后**复检 1 次**；通过即交付，若复检仍存在合理场景例外则在交付说明中明文标注，不陷入死循环。

### Step 4：按模式精炼交付与候选下一步

1. **按模式匹配交付结构**（输出语言跟随用户提问语言）：
   - **模式 A**：1 段可直接复制的提示词代码块 + 1–3 条核心术语速查（含白话含义与误用边界）+ 若关键场景未定，末尾用 1–2 行注明默认假设及替换方式。
   - **模式 B**：结构化双语术语拆解表（术语 / 一句话人话 / 界面表现 / 适用与误用边界）+ 1 段最小可复用提示词片段。
   - **模式 C**：1–3 项病灶归因与对应方向动词 + 1 段带只读保护边界（或明确重做范围）的返修提示词代码块。
2. **阶段完成后的候选下一步**（小问答、本轮停在确认点或用户已指明下一步时不列）：

| 当前交付物 | 候选下一步（最多选 2–3 条，第一条标推荐，均注明代价） |
| --- | --- |
| 新建整页或组件提示词（模式 A） | 直接按该提示词实现界面并做实机核验（推荐，移交 `otto-ui-craft`，会改动源码且耗时较长）；切换另一套布局骨架生成对比版提示词（几秒完成，只读）；拆分为分步实施的小粒度提示词（几秒完成，只读） |
| 术语拆解（模式 B） | 将该术语融入当前需求生成完整提示词（推荐，几秒完成，只读）；对比易混淆相邻组件如 Modal vs Drawer / Tooltip vs Popover（几秒完成，只读） |
| 去模板感返修指令（模式 C） | 在本地项目中执行该返修指令并用浏览器核验（推荐，移交 `otto-ui-craft`，会改动 UI 源码且耗时较长）；收敛为仅改配色与间距的最小安全补丁提示词（几秒完成，只读） |

## 三、按需资源与脚本导航

| 资源路径 | 职责与读取时机 |
| --- | --- |
| [references/lexicon.json](references/lexicon.json) | 结构化双语术语（5 类 23 项）与去模板感反模式（8 项）单源数据，由 `scripts/lookup_terms.py` 读取 |
| [references/ui-lexicon.md](references/ui-lexicon.md) | 1–3 词克制注入原则及五大类前端术语（布局、浮层、状态、动效、排版与无障碍）误用边界速查 |
| [references/anti-slop-directives.md](references/anti-slop-directives.md) | 7 个方向动词与 8 大高频 AI 模板病灶的定向修正条款，模式 C 必读 |
| [references/prompt-patterns.md](references/prompt-patterns.md) | `page 级模板` / `component 级模板` / `patch 级模板` 骨架与必填维度，模式 A 与模式 C 组装时读取 |
| `scripts/lookup_terms.py` | 离线检索双语术语与 Anti-Slop 条款并做兜底脱敏（支持位置参数/`--query`、`--mode`、`--category`、`--top`、`--json`） |
| `scripts/lint_ui_prompt.py` | 校验候选提示词缺失维度、空泛模板词与越权技术栈（支持 `--text`/`--file`、`--scope`、`--original`、`--allowed-stack`、`--strict`、`--json`） |
