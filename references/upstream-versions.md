# 上游技能版本与依赖维护

项目内安装的两个上游技能（ASu-skills、browser-skill）与 `bsk` CLI、Node、Python 版本统一记录在 `.egg-work/upstream.json`，由 `<skill>/scripts/upstream.py` 检查与登记。以下命令在项目根目录执行，`<skill>` 指 `.agents/skills/egg-work-skill`，`<root>` 指项目根目录。

## 记录内容

- `components.asu_skills`：版本、来源、安装路径、九个技能目录与共享资源 `.agents/assets`、`.agents/references`、`.agents/scripts`、安装清单 `.agents/.asu-skills-install.json` 的内容摘要、登记时间。
- `components.browser_skill`：版本、来源、目录路径、内容摘要、登记时间。
- `components.bsk_cli`：版本、可执行文件路径、`bsk --version` 实测值。
- `environment`：Python、Node、bsk 的当前检测结果。
- `requirements`：当前依赖要求，Python `>=3.10`，Node `^22.19.0 || >=24.0.0`。

## 命令

```text
python <skill>/scripts/upstream.py record --project <root> --component asu_skills|browser_skill|bsk_cli --version <v> [--source <url>] [--path <bsk-path>]
python <skill>/scripts/upstream.py backup --project <root> --component asu_skills|browser_skill|bsk_cli
python <skill>/scripts/upstream.py check --project <root>
```

- `record`：检查组件文件完整性后写入版本与内容摘要；ASu 要求九个技能目录与共享目录齐全；`bsk_cli` 会校验声明版本与 `bsk --version` 一致，并拒绝使用项目内路径或非 `bsk` 名称的记录路径；版本号从官方仓库 `package.json` 或安装使用的 commit/tag 获取，并写入 `--source`。
- `backup`：把当前组件复制到 `.egg-work/backups/upstream/<组件>/<UTC 时间戳>/`；ASu 同时备份共享目录与安装清单；`bsk_cli` 备份 manifest 快照。
- `check`：输出 JSON，包含 `ok`、`problems`、环境检测与组件一致性；存在依赖不兼容、技能或共享资源缺失、未登记版本或内容摘要不一致时以非零退出。

## 安装或初始化时的检测

用户从仓库链接安装本 Skill 或首次初始化时，先检查目标项目与 PATH 中是否已有 ASu-skills 九个技能与共享资源、`browser-skill` 与 `bsk` CLI；存在已安装组件或工作区时运行 `python <skill>/scripts/upstream.py check --project <root>`。空白项目首次初始化前运行 `check` 会报告缺失与未登记，按安装步骤继续，不视为故障。

检测到上游组件时，按 [upstream-sources.md](upstream-sources.md) 查阅两个官方仓库的 README、`AGENT_INSTALL.md`、`package.json`、技能注册表与 Releases/Issue，核对当前版本是否落后于最新版本，以及安装命令与依赖要求是否变化；存在新版本或漂移时按下方升级流程更新到最新版并重新登记。未检测到上游组件时，按 [initialization.md](initialization.md) 安装官方最新版。官方仓库无法访问或版本无法确认时报告阻塞并保留待办。

## 升级流程

1. 运行 `python <skill>/scripts/upstream.py check --project <root>`，确认当前版本、依赖与漂移情况。
2. 读取 [upstream-sources.md](upstream-sources.md) 中的官方仓库、`package.json` 与 Releases，确认上游最新版本和依赖要求。
3. 运行 `python <skill>/scripts/upstream.py backup --project <root> --component <组件>` 备份现有文件。
4. 向用户展示旧版本、新版本、来源链接、备份路径、将执行的官方命令与影响，取得同意后再执行官方更新命令。
5. 按 [initialization.md](initialization.md) 的对应步骤重新安装并验证：九个 ASu 技能目录与共享资源、`browser-skill` 与 `references/`、`bsk doctor` 无 `fail`。
6. 用 `record` 登记新版本与摘要，再运行 `check` 直到退出码为 0。
7. 若 `.egg-work/skills.json` 存在项目技能，复核其中引用的上游脚本、命令与路径仍然有效；不覆盖用户本地修改。

## 依赖维护

- Node 不满足 `^22.19.0 || >=24.0.0` 或 Python 低于 3.10 时，`check` 报告不兼容，停止升级与投递，说明需要用户升级的运行时。
- 不静默安装系统软件；需要执行官方安装脚本时先说明影响并取得同意。
- 上游技能或 `bsk` CLI 在当前项目内更新后，同步更新 `init_project.py record` 对应步骤证据与 `upstream.json`。
