# 项目工作区布局与命名

## 目录结构

目标项目写入以下结构：

```text
<project>/
├── AGENTS.md                         # 只管理 egg-work-skill 标记区块，其余内容保留
├── .gitignore                        # 默认忽略全部个人求职数据
├── .agents/
│   ├── assets/ references/ scripts/  # ASu-skills 共享资源
│   ├── .asu-skills-install.json      # ASu 安装清单（如存在）
│   └── skills/
│       ├── egg-work-skill/           # 本 Skill 的项目级副本
│       ├── browser-skill/            # BrowserSkill 官方技能
│       └── <ASu 九个技能>/
├── .egg-work/
│   ├── config.json                   # 初始化状态、版本、平台登录状态
│   ├── profile.json                  # 用户资料与求职偏好
│   ├── skills.json                   # 项目技能登记表，初始为空数组
│   ├── upstream.json                 # 上游技能版本、依赖要求与内容摘要
│   ├── backups/                      # 简历小改动备份、AGENTS 覆盖前备份、技能与上游组件备份
│   ├── iterations/                   # 自我迭代记录
│   └── logs/                         # 初始化与投递异常记录
├── 学习资料/
│   ├── index.md
│   └── <主题>/
├── 简历/
│   └── v001-YYYY-MM-DD/
│       ├── resume.html
│       ├── resume.pdf
│       ├── resume.png                 # Boss 直聘投递用简历图片（小改动后重新导出）
│       ├── meta.json
│       ├── 变更记录.md
│       └── logos/                    # make-resume 生成的附属资源（如存在）
├── 投递/
│   ├── 批次/
│   │   └── YYYY-MM-DD_<批次名>/
│   │       ├── plan.json
│   │       ├── state.json
│   │       └── 核对记录.md
│   └── YYYY-MM-DD_<公司>_<职位>/
│       ├── jd.md
│       ├── meta.json
│       ├── attachments/
│       └── 面试/                     # 面试记录、逐字稿、复盘.md
└── 面试速通/
    └── YYYY-MM-DD_<公司>_<职位>/
        ├── 笔记.md
        ├── 面经.md
        └── 来源.md
```

个人资料禁止存密码、验证码、令牌和 Cookie。日志同样不得记录这些值。

## 命名规则

目录名中的公司名、职位名、批次名和主题统一清理：

1. 去除首尾空白。
2. 把 `\ / : * ? " < > |` 以及连续空白替换为 `-`。
3. 去掉结尾的点和空格。
4. 公司名、职位名各截断到 40 个 Unicode 字符。
5. 清理后为空时分别使用 `未命名公司`、`未命名职位`、`未命名批次`。
6. 同名目录已存在时在末尾追加 `_2`、`_3`。

日期统一使用本地日期 `YYYY-MM-DD`。简历版本号从 `v001` 递增，目录名为 `v%03d-YYYY-MM-DD`。`简历/` 的默认版本是 `meta.json` 中 `status=active` 且版本号最大的目录；没有 `active` 时取版本号最大者。

## .gitignore 默认规则

```text
简历/
投递/
面试速通/
学习资料/
.egg-work/profile.json
.egg-work/backups/
.egg-work/logs/
.egg-work/iterations/
```

用户需要把个人资料纳入私有版本控制时，自行删除对应规则。

## AGENTS.md 标记区块

重复初始化只替换区块内部，改动前把原文件备份到 `.egg-work/backups/`。区块外的已有内容保持不变。

```markdown
<!-- egg-work-skill:begin -->
## 求职工作区

- 用户提出简历、投递、面试、学习资料整理或求职初始化请求时，先读取 `.agents/skills/egg-work-skill/SKILL.md` 并遵循。
- `.egg-work/config.json` 不存在或 `initialized` 不为 `true` 时，先完成初始化，不得直接开始求职任务。
- 密码、验证码、令牌、Cookie 不写入项目文件、日志或对话；投递遇到风控立即暂停，交给用户处理。
- 用户个人偏好写入 `.egg-work/profile.json` 或项目配置；只有跨场景成立的流程改进才修改通用技能；生成或修改项目技能前须得到用户确认。
<!-- egg-work-skill:end -->
```

## 配置字段

`.egg-work/config.json` 至少包含：

- `schema_version`：配置格式版本。
- `skill_version`：项目内本 Skill 的版本。
- `initialized`：初始化是否完成。
- `steps`：固定步骤 `workspace`、`agents_md`、`asu_skills`、`browser_cli`、`browser_skill`、`browser_extension`、`browser_smoke`、`platform_login`，每项记录 `status`、`evidence`、`at`。
- `platforms`：平台登录状态，记录 `logged_in`、`evidence`、`at`。
- `defaults`：投递归档和批次间隔默认值。

`.egg-work/skills.json` 初始为空数组。创建项目技能时由 Agent 登记，每项包含 `name`、`path`、`version`、`owner`、`updated_at`、`verified_at`。上游组件版本记录在 `.egg-work/upstream.json`，字段与检查方式见 [upstream-versions.md](upstream-versions.md)。
