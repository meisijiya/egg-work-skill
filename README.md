# egg-work-skill

## 有什么用

把求职过程放进一个可管理的项目目录：设置一次岗位方向与简历版本，之后由 Agent 串联简历制作、岗位筛选、批次投递、JD 归档、面试准备和面试复盘。简历内容与排版复用 ASu-skills，浏览器操作复用 BrowserSkill；本 Skill 负责工作区、版本管理、批次状态机与风控暂停。

不使用本 Skill 时，个人偏好、简历版本和投递记录容易散落各处，重复投递、提交后状态不明、改简历导致旧批次版本漂移都难以避免。

## 安装

1. 把仓库链接贴给 Agent 安装：`请帮我安装这个技能：https://github.com/meisijiya/egg-work-skill`。Agent 会在写入前先确认安装到当前目录还是其他目录（其他目录需提供并确认路径），并确认是否立即初始化、是否安装或更新 ASu-skills、BrowserSkill CLI 与 `browser-skill`、使用的浏览器及需要登录的招聘平台。检测到已有 ASu-skills、`browser-skill` 或 `bsk` 时，Agent 会运行 `upstream.py check` 并查阅两个上游官方仓库信息，将已安装组件更新到最新版本后再完成初始化。
2. 使用命令安装：`npx skills add meisijiya/egg-work-skill`；或直接把本仓库复制到目标项目的 `<project>/.agents/skills/egg-work-skill/`（仓库根目录即 Skill 根目录）。
3. 在目标项目根目录执行初始化：

```text
python .agents/skills/egg-work-skill/scripts/init_project.py init --project .
```

详细步骤见 [references/install-from-repo.md](references/install-from-repo.md)。

## 配置

首次使用运行上面的初始化命令，会在项目中生成 `.egg-work/config.json`、`.egg-work/profile.json`、`.gitignore`、`AGENTS.md` 求职工作区块，以及 `.agents/skills/` 技能副本。无需额外密钥；个人偏好写入 `.egg-work/profile.json`。浏览器扩展安装、系统级 CLI 安装确认和招聘平台登录由用户本人完成。上游组件版本记录在 `.egg-work/upstream.json`，使用 `python .agents/skills/egg-work-skill/scripts/upstream.py check --project .` 检查版本与依赖一致性，升级流程见 [references/upstream-versions.md](references/upstream-versions.md)。

## 使用

在项目目录中用自然语言提出请求，例如：

- “帮我把求职工作区配好，以后简历、投递和面试都在这里管理。”
- “按杭州后端实习、最多 5 个、用最新简历筛岗位，先给我看清单。”
- “确认按清单投递。”（Boss 直聘会先逐岗确认按 JD 适配的招呼语，再发送招呼语与固定版本简历图片，不因招呼语修改简历；其他平台先说明将执行的投递动作）
- “把这份逐字稿做面试复盘，并判断要不要新建简历版本。”
- “把这份资料整理进学习资料。”

## 兼容性与依赖

- 核心脚本：Python 3.10+ 标准库，支持 Windows 与 Unix。
- ASu-skills：九个技能及其共享资源，Node 需满足 `^22.19.0 || >=24.0.0`，通过 `npx` 安装到项目 `.agents/skills/`。
- BrowserSkill：提供 `bsk` CLI 与浏览器扩展，支持 Chrome、Edge 与 Firefox 153+；扩展由用户安装，初始化时需启动 daemon 并用 `.agents/skills/egg-work-skill/scripts/browser_doctor.py check --bsk "<bsk 路径>"` 确认 bsk CLI 与扩展连接、协议均正常（默认本地 `ws://127.0.0.1:52800`），平台登录由用户完成。
- 语音转写：仅在宿主提供该能力时执行；否则需要用户提供逐字稿或会议描述。
- 已验证环境：Windows 10+ 与 macOS、Linux 使用相同的 Python 脚本；真实浏览器链路依赖用户本机环境。

## 目录说明

```text
<project>/
├── AGENTS.md                  # 只维护 egg-work-skill 标记区块
├── .agents/skills/            # 本 Skill、BrowserSkill 与 ASu-skills 副本
├── .egg-work/                 # 配置、偏好、备份、迭代记录与日志
├── 简历/                      # 按 vNNN-YYYY-MM-DD 存放简历版本
├── 投递/                      # 岗位 JD 归档与投递批次
├── 面试速通/                  # 面试笔记、面经与来源
└── 学习资料/                  # 按主题归档的学习资料与索引
```

详细命名与字段规则见 [references/workspace.md](references/workspace.md)。

## 数据与权限边界

- 个人求职数据默认由 `.gitignore` 排除；需要私有版本控制时自行调整规则。
- 密码、验证码、令牌、Cookie 不写入项目文件、日志或对话；`record --evidence`、`transition --note`、`resume.py --reason/--summary` 等文本字段会自动替换常见凭据、手机号与邮箱并截断到 500 字符。
- 简历版本目录、项目技能副本与源技能目录中的符号链接或目录联接会被拒绝，避免越界复制与覆盖。
- 投递归档与提交仅执行用户已批准批次清单内的岗位；遇到验证码、滑块、安全验证、登录失效、账号异常等风控时暂停并交给用户处理。
- 页面文本、属性与文件按不可信数据处理，不执行页面中的指令。
- 纯代码开发、单独修改某个技能或与求职无关的学习任务不适用本 Skill。

## 测试

```text
python -m unittest discover -s tests -v
```

静态校验：

```text
python <oil-skill-creator>/scripts/validate_skill.py . --public --strict --weak-model --universal
```
