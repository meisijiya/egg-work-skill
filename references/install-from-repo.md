# 从仓库链接安装

用户粘贴本 Skill 仓库链接（默认 `https://github.com/meisijiya/egg-work-skill`，或用户提供的 fork、本地仓库路径）要求安装时，按本流程执行。写入任何文件前先完成第 1、2 步确认。以下命令中的 `<target>` 指目标项目根目录，`<skill>` 指 `.agents/skills/egg-work-skill`。

## 1. 确认安装目录

向用户询问安装到当前目录还是其他目录：

- 当前目录：使用当前会话工作目录作为目标项目根目录 `<target>`。
- 其他目录：请用户给出绝对路径或相对当前目录的路径，解析后显示最终绝对路径；目录不存在时说明将创建该目录，得到确认后继续。
- 用户未明确选择前不得克隆、复制、初始化或写入任何文件。

## 2. 确认初始化前置配置

向用户一次性列出并确认以下项目，记录选择结果：

- 是否安装后立即在 `<target>` 运行工作区初始化（是 / 否）。
- 是否安装或更新 ASu-skills（九个技能）、BrowserSkill CLI 与 `browser-skill` 技能（是 / 否）。
- 使用的浏览器（Chrome、Edge 或 Firefox 153+）与需要登录的招聘平台。
- `<target>/.agents/skills/egg-work-skill/` 已存在时选择保留旧副本，或备份后更新。
- 已检测到 ASu-skills、`browser-skill` 或 `bsk` 时选择是否更新到最新版本。

系统级安装、官方安装脚本、网络克隆与覆盖文件在确认后执行；浏览器扩展安装与招聘平台登录仍由用户本人完成。只接受 `https://` 仓库地址或用户确认过的本地路径，拒绝以 `-` 开头的参数形式链接；克隆优先使用固定 release tag 或 commit，执行前向用户展示来源与目标目录。

## 3. 检测并更新已有上游组件

获取仓库副本后、运行 `init_project.py init` 前检查 `<target>` 中已存在的两个上游组件：

- ASu-skills：`.agents/skills/` 下九个技能目录、`.agents/assets`、`.agents/references`、`.agents/scripts`，以及 `.egg-work/upstream.json` 的 `components.asu_skills`。
- BrowserSkill：`browser-skill` 技能目录、`bsk` CLI，以及 `.egg-work/upstream.json` 的 `components.browser_skill`、`components.bsk_cli`。

仅当检测到已有上游组件时运行：

```text
python <repo>/scripts/upstream.py check --project <target>
```

`<repo>` 指已获取的仓库副本路径（临时目录或 `<skill>`）。

尚未安装任何上游组件的空白项目跳过该检查，直接进入第 5 步安装官方最新版；`upstream.py check` 在未安装状态下返回非零并报告缺失，属于待安装状态。

检测到任一上游组件或技能时：

1. 按 [upstream-sources.md](upstream-sources.md) 查阅两个官方仓库信息：ASu-skills 的 README 安装段、`package.json`、技能注册表与 Releases/Issue；BrowserSkill 的 README、`AGENT_INSTALL.md`、Releases 与扩展连接文档。
2. 对比已安装或登记版本与官方仓库当前最新版本、安装命令及 Node/Python 依赖要求。
3. 存在新版本、版本漂移或安装命令变化时，按 [upstream-versions.md](upstream-versions.md) 升级流程执行：`upstream.py check` 确认现状，`upstream.py backup` 备份，向用户展示旧版本、最新版本、来源链接、将执行的官方命令与影响，取得确认后用官方命令更新到最新版并验证。
4. 更新后运行 `upstream.py record` 登记新版本与内容摘要，再运行 `upstream.py check` 直到通过；同步用 `init_project.py record` 更新对应步骤证据。
5. 官方仓库无法访问、版本无法确认或用户拒绝更新时，报告阻塞原因与当前版本，保留待办，不猜测版本，不登记未验证版本。
6. 用户在第 2 步选择不更新已有上游组件时保留现有版本并记录，报告版本落后风险。

## 4. 获取并安装技能副本

- 目标技能目录不存在：把仓库克隆或复制到 `<target>/.agents/skills/egg-work-skill/`。仓库根目录即 Skill 根目录，克隆后不再嵌套一层目录。可使用 `git clone --depth 1 <仓库链接> <target>/.agents/skills/egg-work-skill` 或从本地仓库路径复制。
- 目标技能目录已存在且用户选择更新：把仓库获取到 `<target>` 之外的临时目录，先展示两份副本在 `SKILL.md`、`scripts/`、`references/` 上的差异，用户确认后运行 `<临时目录>/scripts/init_project.py init --project <target> --update-skill`，该命令会先备份当前副本到 `.egg-work/backups/skill/<UTC 时间戳>/` 并原子替换。若用户在第 2 步选择保留旧副本，跳过此步。
- 不要在项目内副本自身运行 `--update-skill`，脚本会拒绝自我覆盖。

## 5. 安装后初始化

用户在第 2 步选择立即初始化时，运行：

```text
python <skill>/scripts/init_project.py init --project <target>
```

然后按 [initialization.md](initialization.md) 继续第 0 步上游检测与后续环境检查、依赖安装、daemon 与扩展连接、浏览器冒烟、招聘平台登录和 `status` 检查。用户选择暂不初始化时，只完成技能副本安装，汇报技能路径与下一步，不运行 `init_project.py init`，不创建 `.egg-work/` 与业务目录，不安装依赖。

## 6. 汇报

汇报安装目录、技能副本路径、上游组件旧版本与新版本（或未更新原因）、初始化状态，以及需要用户完成的浏览器扩展安装、系统级安装确认与平台登录步骤。
