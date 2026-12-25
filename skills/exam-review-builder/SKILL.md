---
name: exam-review-builder
description: 把一门课的课件、讲义、往年卷和练习整理成 Markdown + 可打印 HTML 的期末复习资料，包括资料清点、文本提取、真题考点矩阵、知识框架、题型/易错点、图示动画和质量审计。
whenToUse: 用户要求“整理某门课的期末复习资料”“把课件/往年题/练习做成复习文档”“按学科输出 md 和 html”，或需要从课程资料生成可交付的复习资料时调用。
metadata:
  version: 1.0.0
  language: zh-CN
---

# exam-review-builder

把“资料包”变成“可复习、可打印、可追溯”的期末资料。适用于任意课程：有课件时以课件为主、往年卷校准；只有往年题/练习时，按题目反推知识体系并明确标注覆盖范围。

## 输入与输出

**输入**（向用户确认或从上下文推断）：

- `source_dirs`：一个或多个课程资料目录（PDF/PPTX/DOCX/TXT/MD/图片等）；
- `subject`：学科名，用于标题和文件名；
- `output_dir`：输出目录（默认当前 workspace 下的 `期末复习资料/`）；
- 可选：`exam_scope`（老师划的范围）、`formats`（默认 md + html）、`theme`（默认按学科自动匹配或 generic）、`include_past_exams`。

**输出**：

```text
output_dir/
  <Subject>-期末复习资料.md
  <Subject>-期末复习资料.html
  assets/            # 可选：Markdown 引用的 SVG/PNG
  animations/        # 可选：HTML 交互动画片段
  index.html         # 可选：多科总览
```

## 硬性规则

1. **先清点再写作**。不要把课件的章节顺序当成考试范围；没有老师范围时，明确写“按资料覆盖范围整理，以教师通知为准”。
2. **来源可追溯**。知识点、真题和例题要能对应到源文件/年份/题号；没有课件的学科，标注“由往年题反推”。
3. **不要相信所有 PDF 文本层**。中文字体编码损坏、扫描件、空文本页很常见。提取报告里标为 `LOW_TEXT` / `LOW_TEXT_OR_SCANNED` / `SUSPECT_ENCODING` / `POSSIBLE_MOJIBAKE` 的文件，必须用 `document_render` 渲染页面后视觉读取，再写入资料。
4. **不要写死卷面结构**。不同年份题型可能变化（例如新增填空、题量变化），在“考试概览”中列出实际年份的结构，不要拿一年代表全部。
5. **内容分类看内容，不看文件夹名**。资料错放很常见（例如第 5 章力学课件放在微积分目录）；按文件内容归类并在文档中说明。
6. **公式和代码必须准确**。LaTeX 定界符配对；Python 代码块要能通过语法检查；不要编造题目答案或代码输出。
7. **Markdown 是源，HTML 是构建产物**。用本 Skill 的 `scripts/build_html.py` 生成 HTML，不要另写一份 HTML 造成两份内容漂移。
8. **必须有质检**。至少运行 `scripts/audit_review.py`；修复 error 后再交付；警告要让用户知道。
9. **对外分享先脱敏**。发给别人或当样板时，去掉学校名称、教师姓名、学号、邮箱等身份信息；保留课程内容、考试年份和图示。

## 工作流

### 1. 清点资料

列出所有文件、类型、大小；先判断哪些是课件、哪些是往年卷/练习、哪些是无关文件（论文参考、个人脚本、别的课程错放文件）。给出覆盖说明和缺口。

### 2. 提取文本

```bash
python <skill_dir>/scripts/extract_sources.py "<source_dir>" -o "<extract_dir>"
```

脚本输出：

- 每个源文件一个 `.txt`（保留页码标记）；
- `manifest.json`：页数、字符数、每页字符数、警告标记；
- 终端摘要。

对 PDF 乱码/低文本页：不要直接让这些噪声进入正文；先用 `document_render` 渲染对应页范围并阅读图像（若模型是纯文本，使用可用的 OCR/视觉工具），再手工/辅助转录关键内容。

### 3. 建立资料地图与考点矩阵

先写“资料地图”：每个文件/年份对应哪些章节/题型。再写“考点矩阵”（考点 × 年份/题号），找重复出现的题型和证明模板。参考 `references/authoring-guide.md` 中的四科案例。

### 4. 写 Markdown

推荐骨架：

```text
# <课程名> 期末复习资料
> 适用课程 / 资料范围 / 整理日期 / 范围声明
## 0. 考试概览与复习路线
  - 卷面结构表（按年份）
  - 资料地图
  - 高频考点
## 1..N 分章/分专题精讲
  - 核心定义/公式/代码模板
  - 典型题与解析（标注来源）
  - 易错点
## N+1 真题分类速查 / 逐题索引
## N+2 易错代码/公式诊断
## N+3 考前自测与参考答案
## N+4 考前清单
```

写作要求：

- 用表格压缩重复信息；用代码块/公式块展示关键内容；
- 每个专题至少一个“可操作模板”（解题步骤/代码骨架/证明套路）；
- 真题部分尽量给“考点—答案/思路”，不是只贴题；
- 写作时可按章节分多次追加，不要一次生成全部然后不检查。

### 5. 加入图示和动画（推荐，非强制）

- 静态图：SVG/PNG 放 `assets/`，Markdown 用 `![图 x-y 说明](assets/xxx.svg)`；
- HTML 交互动画：把 HTML 片段放 `animations/<key>.html`，Markdown 中放 `<!-- ANIM:key -->`；
- 图必须解释一个具体概念/题型，不要只做装饰；
- 动画插入后至少做 JS 语法检查，能运行的话用浏览器打开验证。

### 6. 生成 HTML

```bash
python <skill_dir>/scripts/build_html.py "<output_dir>" --theme auto
# 或单个文件/自定义主题：
python <skill_dir>/scripts/build_html.py "<file.md>" --theme python --title "Python 程序设计期末复习资料"
```

生成器会：

- 解析标题、段落、列表、表格、引用、代码块、LaTeX 公式；
- 把 `assets/` 图片以 data URI 内嵌（HTML 单文件可移走）；
- 把 `<!-- ANIM:key -->` 替换为 `animations/key.html` 的内容；
- 生成带目录、章节高亮、打印样式、MathJax 的 HTML；默认深色主题，右下角按钮可切换浅色，打印时自动切回浅色。

### 7. 质量审计

```bash
python <skill_dir>/scripts/audit_review.py "<output_dir>"
```

审计会检查 Markdown 的代码围栏、表格列数、图片引用、动画片段、`$$` 配对和占位符，以及 HTML 的图表列数、重复 id、缺失图片等。修复后再交付。

### 8. 生成总览（多科时）

在输出目录下创建 `index.html`，列出每科 HTML/MD 入口和覆盖范围。总览页不必用同一模板，但链接必须都存在。最后向用户汇报：文件位置、覆盖范围、重要限制（无课件/无考纲/乱码页等）和审计结果。

## 本 Skill 资源

- `scripts/extract_sources.py`：PDF/DOCX/PPTX/TXT/MD 文本提取与质量标记；
- `scripts/build_html.py`：Markdown → 带目录/图示/动画的 HTML；
- `scripts/audit_review.py`：Markdown/HTML 交付前检查；
- `references/authoring-guide.md`：四科实践总结的写作方法、图示/动画经验和学科模板；
- `references/qa-checklist.md`：交付前人工检查清单。
- `examples/linear-algebra/`：已脱敏的线性代数复习样板（md + html + assets + animations），可复制后替换课程内容。

## 快速命令示例

```bash
# 1. 提取
python <skill_dir>/scripts/extract_sources.py "<course_dir>" -o "_extract_math"

# 2. 写好后构建（目录里所有 .md）
python <skill_dir>/scripts/build_html.py "期末复习资料" --theme auto

# 3. 审计
python <skill_dir>/scripts/audit_review.py "期末复习资料"
```

> 记住：这份 Skill 的价值是固定流程和质检，不是替代理科/工科的内容判断。证明题、算法答案、真题归类和考试范围最终要人工/模型复核。
