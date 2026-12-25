# 复习样板（线性代数）

这是一份公开版期末复习样板：以线性代数为例，已去除学校名称和教师姓名等身份信息，保留课程内容、考试年份、图示和交互动画，方便作为新课程复习资料的排版与结构参考。

## 文件

- `线性代数-期末复习样板.md`：Markdown 源文件。
- `线性代数-期末复习样板.html`：单文件 HTML，图示已内嵌，含交互动画；默认深色主题，右下角可切换浅色。
- `assets/`：Markdown 引用的 SVG 图示。
- `animations/`：HTML 使用的交互动画片段。

## 使用方式

1. 复制整个文件夹；
2. 替换课程名、考试范围、资料来源与章节正文；
3. 保留 `assets/`、`animations/` 与 Markdown 的相对路径，或换成自己的图示；
4. 用 `exam-review-builder` 的 `scripts/build_html.py` 重新生成 HTML。

```bash
python <skill_dir>/scripts/build_html.py "线性代数-期末复习样板.md" \
  --theme linear-algebra \
  --kicker "期末复习样板" \
  --source-note "公开版复习样板：以线性代数为例，已做匿名化处理" \
  --footer "本资料为复习样板，可按课程内容替换"
```
