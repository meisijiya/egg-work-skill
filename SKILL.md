---
name: egg-work-skill
description: 面向零基础用户的求职全流程技能：在项目中初始化求职工作区与依赖技能，串联简历制作与版本管理、岗位筛选与浏览器投递、JD 归档、面试准备和面试后复盘。用户提出简历、投递、面试、求职资料整理或初始化求职项目时使用；不用于纯代码开发、单独修改某个技能或与求职无关的学习任务。
license: MIT
compatibility: 核心脚本只使用 Python 3.10+ 标准库，支持 Windows 与 Unix。完整流程依赖 ASu-skills 与 BrowserSkill：前者提供简历、岗位匹配、投递填写与面试能力，后者提供浏览器操作。浏览器扩展安装与招聘平台登录由用户完成。
metadata:
  version: "0.1.0"
---

# egg-work-skill

项目级求职工作流总控技能：把岗位方向、简历版本、投递批次和面试复盘统一管理在用户项目中。目录布局、命名清理与配置文件字段见 [references/workspace.md](references/workspace.md)。以下命令在项目根目录执行，`<skill>` 指 `.agents/skills/egg-work-skill`，`<root>` 指项目根目录。

## 启动门禁

1. 处理任何求职请求前读取项目 `.egg-work/config.json`。文件不存在或 `initialized` 不为 `true` 时，先按 [references/initialization.md](references/initialization.md) 完成初始化，再进入对应任务。
2. 状态不确定时运行 `python <skill>/scripts/init_project.py status --project <root>`，只汇报待完成项。
3. 密码、验证码、令牌、Cookie 不写入项目文件、日志或对话；遇到风控立即暂停并交给用户。

## 路由

| 用户请求 | 先读 | 主入口 |
| --- | --- | --- |
| 仓库链接安装与前置确认 | [references/install-from-repo.md](references/install-from-repo.md) | 仓库副本、`<skill>/scripts/init_project.py`、`<skill>/scripts/upstream.py` |
| 初始化项目、安装依赖、连接浏览器或登录平台 | [references/initialization.md](references/initialization.md) | `<skill>/scripts/init_project.py` |
| 学习资料、简历、面试速通与复盘 | [references/resume-interview.md](references/resume-interview.md) | `<skill>/scripts/resume.py` |
| 筛选岗位、创建投递批次、填写或提交申请 | [references/browser-application.md](references/browser-application.md) | `<skill>/scripts/job.py`、`<skill>/scripts/batch.py` |
| 修改个人偏好、沉淀流程改进或项目技能 | [references/self-iteration.md](references/self-iteration.md) | `.egg-work/` 配置与迭代记录 |
| 检查或升级上游技能版本与依赖 | [references/upstream-versions.md](references/upstream-versions.md) | `<skill>/scripts/upstream.py` |
| 安装、参数、连接或页面报错 | [references/upstream-sources.md](references/upstream-sources.md) | 上游官方文档与 Issue |

## 初始化

0. 用户粘贴本 Skill 仓库链接或要求从仓库安装时，先读 [references/install-from-repo.md](references/install-from-repo.md)：写入前确认安装目录（当前目录或其他目录）与初始化前置配置；检测到已有上游依赖或技能时查阅两个官方仓库并更新到最新版；再安装技能副本。
1. 检查已有 ASu-skills、`browser-skill`、`bsk` 与 `.egg-work/upstream.json`：存在时运行 `python <skill>/scripts/upstream.py check --project <root>` 并查阅官方仓库更新；空白项目按安装步骤继续。
2. 运行 `python <skill>/scripts/init_project.py init --project <root>` 创建工作区、配置、`.gitignore`、`学习资料/index.md` 与 `AGENTS.md` 标记区块；`--dry-run` 只输出计划。
3. 按 initialization.md 的顺序检查运行环境，安装 ASu-skills 与 BrowserSkill CLI，安装 `browser-skill` 到项目，请用户安装浏览器扩展并登录招聘平台。
4. 浏览器扩展由用户安装；用 `python <skill>/scripts/browser_doctor.py check --bsk "<bsk 路径>"` 确认 daemon、扩展连接与协议均为 `ok` 后才登记 `browser_extension` 并继续冒烟，连接未建立时不标记完成。
5. 每完成一步用 `python <skill>/scripts/init_project.py record` 登记证据，并用 `python <skill>/scripts/upstream.py record` 登记上游组件版本与内容摘要；浏览器扩展安装、系统级 CLI 安装确认和平台登录必须由用户完成。
6. 除平台登录外的步骤全部通过且至少一个平台登录成功前，`initialized` 保持 `false`，不得开始简历投递任务。
7. 从上游更新项目内技能副本前，先展示本地差异并取得确认，再使用 `--update-skill`。

## 投递批次

1. 首次投递前一次性向用户确认岗位方向、区域、类型、薪资、平台、排除项、数量上限、简历版本和各平台投递动作；Boss 直聘逐岗按 JD 具体职位需求结合固定简历版本小幅适配招呼语（突出优势并含简短个人介绍，不修改简历），投递动作为发送招呼语与简历图片，固定版本须为最新 active 版本且含 `resume.png` 等简历图片；智联招聘等其他平台明确告知将执行的投递动作。已有 `.egg-work/profile.json` 偏好时先展示默认值。未确认不得搜索或投递。
2. 用 ASu `job-match` 初筛，用 `python <skill>/scripts/batch.py create` 生成未批准计划，每岗固定 `action` 与 `greeting`；Boss 平台强制 `greeting_and_resume`、非空招呼语与简历图片，导出文件早于 `resume.html` 或版本非最新 active 时拒绝。展示清单、固定版本、投递动作与逐岗招呼语，用户明确确认后才运行 `python <skill>/scripts/batch.py approve`，批准前重新校验并写入计划完整性摘要。
3. 串行执行：`python <skill>/scripts/batch.py next` → 等待随机间隔或继续当前岗位 → 核对岗位页 → 用 `python <skill>/scripts/job.py create --batch-id <plan.batch_id>` 归档 JD → `python <skill>/scripts/batch.py transition --job-dir <岗位目录> --to archived --note "<说明>"` → `--to filling` → 按 `action` 填写或发送已确认招呼语与固定版本简历图片 → `--to ready` → 提交前写 `submitting` → 点击发送或提交 → 读取页面结果 → `bsk session stop <id>` 关闭会话。每次流转必须带 `--note`。
4. 风控、岗位不匹配、提交结果不明或同一批次两次风控时，按 browser-application.md 转为暂停或停止状态，不绕过、不重复点击。`submitted_unverified` 会阻止 `next` 进入下一岗；同一批次两次风控后 `state.json` 标记 `stopped=true`，需用户明确决定后运行 `batch.py reopen`；恢复时先看 `needs_recovery`，暂停后继续需先归档绑定岗位目录再转 `filling`。
5. 每岗结束汇报公司、职位、简历版本、JD 目录、提交结果或暂停原因、页面可见证据；需要跟踪进度时再调用 ASu `offer`。

## 简历与面试

1. 大改动（目标方向变化、模板或主要版式变化、经历大段重写、用户要求保留旧版）用 `python <skill>/scripts/resume.py new` 新建版本，新版本不复制旧导出物，需重新生成 PDF 与图片；小改动先用 `python <skill>/scripts/resume.py backup` 备份再更新当前版，并重新导出 PDF 与图片。批次固定版本写入内容摘要，修改被活动批次引用的版本会使 `next` 与 `transition` 拒绝执行。
2. 简历内容和排版复用 ASu `great-resume` 与 `make-resume`，输出到目标版本目录；没有证据的指标与经历标 `待确认`，不写入正式投递版。
3. 面试速通写入 `面试速通/YYYY-MM-DD_<公司>_<职位>/`，外部结论带来源链接；面试复盘写入对应岗位 `面试/复盘.md`，用户确认后再改简历。
4. 批次进行中改简历需等待批次结束或先新建版本；新批次使用最新版。学习资料保留原文件并按主题归档，更新 `学习资料/index.md`。

## 自我迭代

个人偏好写入 `.egg-work/profile.json` 或配置；跨场景流程改进修改本 Skill 前必须展示证据与 diff 并得到确认，同时更新 `metadata.version` 并记录到 `.egg-work/iterations/`；同一非平凡操作重复 2 次以上并取得用户确认后沉淀项目技能，登记到 `.egg-work/skills.json`。上游技能升级前先运行 `python <skill>/scripts/upstream.py check` 并备份，流程见 [references/upstream-versions.md](references/upstream-versions.md)。细节见 [references/self-iteration.md](references/self-iteration.md)。

## 交付与下一步

交付时报告产物路径、已完成步骤、验证结果和未验证项，不复述执行过程。阶段完成后在回复末尾列出最多 3 条可执行的下一步，第一条标“推荐”，写清做完能得到什么与代价，用户回复编号再执行，不默认执行高成本步骤。

| 阶段 | 候选下一步 | 代价 |
| --- | --- | --- |
| 初始化完成 | 创建第一版简历（推荐） | 需要用户补充真实经历，几分钟 |
| 简历就绪 | 开始筛选岗位（推荐） | 需要确认筛选条件与简历版本 |
| 岗位归档后 | 导入学习资料到对应主题 | 逐份整理并更新索引 |
