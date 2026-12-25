# dsh-skills

DeepSeek Harness (DSH) 的自用小技能收藏。每个 skill 是一个目录，`SKILL.md` 写清流程，`references/` 放细则，`scripts/` 放可复用的模板脚本。

## 目录结构

```text
dsh-skills/
├── README.md
├── LICENSE
└── skills/
    └── <skill-name>/
        ├── SKILL.md          # 必需：名称 / 描述 / 触发条件 + 工作流
        ├── references/       # 可选：细则、清单、字段说明
        └── scripts/          # 可选：可运行或可复制的模板
```

## 技能列表

| Skill | 用途 |
|---|---|
| [bill-organizer](skills/bill-organizer/SKILL.md) | 把银行/支付 App 的账单截图整理成可核对的 Excel：多账户转录、余额链验算、按用途重分类、按月×用途汇总、对账补缺、消费强度评估 |
| [exam-review-builder](skills/exam-review-builder/SKILL.md) | 把课件、讲义、往年卷和练习整理成 Markdown + 可打印 HTML 的期末复习资料：资料提取、考点矩阵、图示动画、质量审计，附脱敏复习样板 |
| [transcribe-to-text](skills/transcribe-to-text/SKILL.md) | 把 B站视频/音频或本地音视频转成文本稿：本地 SenseVoice 识别、按句切分、生成 md/txt、更新索引；只返回简短摘要以省 token |

## 安装到 DSH

把 skill 目录复制到用户技能目录，新开一个会话就能在技能列表里看到：

```powershell
# Windows
Copy-Item -Recurse .\skills\bill-organizer "$env:USERPROFILE\.dsh\skills\"
```

```bash
# macOS / Linux
mkdir -p ~/.dsh/skills && cp -r ./skills/bill-organizer ~/.dsh/skills/
```

装好后在会话里说「按 bill-organizer 整理……」即可触发；也可以直接 `skill` 工具加载它。

## 新增一个 skill

1. 新建 `skills/<skill-name>/SKILL.md`，开头用 frontmatter（照抄现有文件的写法）：

   ```yaml
   ---
   name: <skill-name>
   description: 一句话说明它做什么（会出现在技能目录里）
   whenToUse: 什么情况下该用（写给调用方看）
   metadata:
     version: 1.0.0
     language: zh-CN
   ---
   ```

2. 正文写成：**硬性规则 → 工作流（分步、可执行命令）→ 交付自检**。
   细则放 `references/`，可复用脚本放 `scripts/`；模板脚本注明哪些地方需要按新场景改写。
3. 在本 README 的「技能列表」加一行，提交。

## 约定

- 只放**通用方法、模板和脱敏示例**；真实的账单、姓名、卡号、学校/住址一律不入库。
- 脚本优先用标准库 + 常见依赖（openpyxl 等）；文档里给出可以直接跑的示例。
- 一个 skill 尽量自包含：不依赖库里其它 skill 的文件。

## License

MIT
