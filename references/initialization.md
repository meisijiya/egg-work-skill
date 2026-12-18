# 初始化与依赖连接

以下命令在项目根目录执行，`<skill>` 指 `.agents/skills/egg-work-skill`，`<root>` 指项目根目录。按以下顺序执行，每完成一步用 `<skill>/scripts/init_project.py record` 登记证据。安装、连接、参数或页面出现错误时，先读 [upstream-sources.md](upstream-sources.md) 列出的官方源和 Issue，再按官方说明处理；不得猜测参数、路径或绕过限制。

## 0. 检测已有上游组件

检查目标项目中是否已经存在 ASu-skills 九个技能、`.agents/assets`、`.agents/references`、`.agents/scripts`、`browser-skill`、`bsk` CLI 或 `.egg-work/upstream.json`。存在已安装组件或工作区时运行：

```text
python <skill>/scripts/upstream.py check --project <root>
```

空白项目首次初始化时该命令会报告技能缺失与未登记，这是待安装状态，继续下方安装步骤。检测到任一已有组件时，按 [upstream-versions.md](upstream-versions.md) 查阅两个官方仓库的 README、`AGENT_INSTALL.md`、`package.json`、注册表与 Releases/Issue，比较已安装版本与最新版本；存在新版本或漂移时先备份、向用户展示旧版本与最新版本及将执行的官方命令，取得确认后更新到最新版并重新登记。

## 1. 确认项目并创建骨架

用户提供本 Skill 仓库链接要求安装时，先按 [install-from-repo.md](install-from-repo.md) 确认目标目录与初始化前置配置，并检测更新已有上游组件。确认项目根目录后运行：

```text
python <skill>/scripts/init_project.py init --project <root>
```

如果当前 Skill 位于项目外，先把本仓库复制到 `<root>/.agents/skills/egg-work-skill/`，再运行项目内副本的 `init`。`init` 只创建目录、配置、`.gitignore`、`学习资料/index.md` 与 `AGENTS.md` 区块，不执行网络安装、浏览器扩展安装或登录。`--dry-run` 只输出计划，不写盘；`--update-skill` 先备份并原子替换已有技能副本，替换失败时保留旧副本。

## 2. 检查运行环境

检查 Python ≥ 3.10、Node ≥ 22.19（ASu-skills 的 `package.json` 要求 `^22.19.0 || >=24.0.0`）和 `bsk` 是否可用，并记录检测结果。缺少系统软件时，先查官方源确认安装方式，向用户说明影响并取得同意后再安装；不静默安装系统软件。

## 3. 安装 ASu-skills

先查阅 ASu-skills 官方仓库确认当前最新版本、`package.json` 的 Node 要求与安装命令，在项目目录运行：

```text
npx --yes github:Hisn00w/ASu-skills install --project --agents
```

遇到同名冲突时停止，展示冲突路径并询问用户，不擅自使用 `--force`。确认九个技能目录存在于 `.agents/skills/`：`contributor`、`evidence-recap`、`project-guide`、`great-resume`、`make-resume`、`job-match`、`job-apply`、`interview`、`offer`，并确认共享目录 `.agents/assets/`、`.agents/references/`、`.agents/scripts/` 存在。确认后登记证据，其中版本号取官方仓库 `package.json` 或安装使用的 commit/tag：

```text
python <skill>/scripts/init_project.py record --project <root> --step asu_skills --status passed --evidence "<九个技能与共享资源路径>"
python <skill>/scripts/upstream.py record --project <root> --component asu_skills --version "<官方 package.json 版本>" --source "https://github.com/Hisn00w/ASu-skills"
```

## 4. 安装 BrowserSkill CLI

按 BrowserSkill 官方 `AGENT_INSTALL.md` 安装 CLI。需要执行官方安装脚本时先向用户说明影响并取得同意，不使用 `sudo`。安装后解析实际路径（安装器可能修改不了当前 Shell 的 PATH）。宿主会回收后台子进程时，在宿主后台任务中运行 `bsk daemon start --foreground` 保持 daemon 存活，并对客户端命令设置 `BSK_AUTO_START=0`；普通本地环境可直接依赖自动启动。本步骤只要求确认 `bsk --version` 与可执行性；`bsk doctor` 中扩展连接项在未安装扩展前失败属于预期，完整连接检查在步骤 6 执行。确认版本后登记：

```text
python <skill>/scripts/init_project.py record --project <root> --step browser_cli --status passed --evidence "<bsk --version 与绝对路径>"
python <skill>/scripts/upstream.py record --project <root> --component bsk_cli --version "<bsk --version 输出的版本>" --path "<bsk 绝对路径>"
```

## 5. 安装 browser-skill 技能

运行：

```text
bsk install-skill --list --json
```

优先选择项目级或 `agents` 目标，使 `browser-skill` 位于 `<root>/.agents/skills/browser-skill/`。没有项目目标时安装到当前宿主支持的 harness，再按官方手动安装说明把完整 `browser-skill` 目录（包含 `references/`）复制到项目 `.agents/skills/browser-skill/`。确认技能文件与 `references/` 都存在后登记：

```text
python <skill>/scripts/init_project.py record --project <root> --step browser_skill --status passed --evidence "<browser-skill 与 references 路径>"
python <skill>/scripts/upstream.py record --project <root> --component browser_skill --version "<browser-skill 来源版本或 bsk 版本>"
```

## 6. 连接浏览器扩展与 daemon

浏览器扩展必须由用户安装。按用户使用的浏览器给出官方扩展入口：

- Chrome 及其他 Chromium 浏览器：<https://chromewebstore.google.com/detail/hhcmgoofomhgciiibhipgmgkgnoenaoi>
- Microsoft Edge：<https://microsoftedge.microsoft.com/addons/detail/browserskill/emacgiaaaiojkkpkddmmdfhmokgmnik>
- Firefox 153+：<https://github.com/Tencent/BrowserSkill/releases> 与官方 `docs/firefox.md`

用户完成扩展安装后，引导其打开扩展面板并确认连接开关开启；本地连接默认地址为 `ws://127.0.0.1:52800`，端口与 daemon 一致（默认 `52800`），远程连接按官方说明保存配对链接。本地配对按官方说明可选，不强制。运行连接检查；`bsk` 不在当前 Shell 的 PATH 中时传入步骤 4 解析出的绝对路径：

```text
python <skill>/scripts/browser_doctor.py check --bsk "<bsk 绝对路径>"
```

`check` 返回 `ok: true`、`daemon_ok: true`、`extension_connected: true`、`protocol_ok: true` 且 `fails` 为空时，才表示 bsk CLI 与浏览器插件连接已建立。扩展面板显示 Disconnected、`extension_connected` 为 `false`、协议不兼容或出现 `FAIL` 行时，不登记 `browser_extension`：按 `next_steps` 确认 daemon 正在运行、扩展连接开关开启、端口或配对链接一致、CLI 与扩展协议版本兼容，请用户处理后再运行一次 `check`，仍失败则查官方文档与 Issue。成功后登记：

```text
python <skill>/scripts/init_project.py record --project <root> --step browser_extension --status passed --evidence "<bsk doctor 扩展连接与协议结果>"
```

## 7. 浏览器冒烟

执行首次冒烟：`bsk session start --no-focus --json`，用返回的会话 ID 执行 `bsk navigate https://example.com --session <id>`、`bsk observe --session <id>`，最后 `bsk session stop <id>`。页面读取成功且会话已停止后登记：

```text
python <skill>/scripts/init_project.py record --project <root> --step browser_smoke --status passed --evidence "<页面摘要与会话停止结果>"
```

## 8. 登录招聘平台

用 BrowserSkill 打开 Boss 直聘或用户指定的平台。登录、二维码、短信验证码、MFA 一律用 `bsk request-help --session <id> --prompt "<具体需要用户完成的动作>"` 交给用户完成；宿主或 BrowserSkill 禁用该能力时，直接在对话中请用户接管。只根据页面可见状态确认登录，不读取 Cookie 或密码。按实际状态登记：

```text
python <skill>/scripts/init_project.py record --project <root> --step platform_login --status passed --platform <平台名> --logged-in true --evidence "<页面可见的登录状态>"
```

至少一个平台登录成功才算初始化完成。用户尚未登录时用 `--status failed --logged-in false` 登记，`initialized` 保持 `false`。

## 9. 失败处理

任意一步出现安装、连接、参数或页面错误时，先查阅官方源和 Issue。无法解决时停止并报告：停在哪一步、已观察到的错误、已验证的替代路径、剩余必做步骤。不得跳过阻塞步骤继续投递。

## 10. 完成检查

运行：

```text
python <skill>/scripts/init_project.py status --project <root>
```

`initialized=false` 时不得开始投递或简历任务，只汇报待完成项。再运行 `python <skill>/scripts/upstream.py check --project <root>` 与 `python <skill>/scripts/browser_doctor.py check --bsk "<bsk 绝对路径>"`，确认依赖兼容、ASu 技能与共享资源完整、上游版本已登记且浏览器连接已建立；两项通过且 `initialized=true` 后进入 [workspace.md](workspace.md) 描述的日常流程。
