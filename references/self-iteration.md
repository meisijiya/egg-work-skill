# 自我迭代与项目技能管理

改动按影响范围分三层，下层偏好不得上升为上层规则。

## 个人层

称呼、城市偏好、薪资底线、常用模板、平台习惯写入 `.egg-work/profile.json` 或 `.egg-work/config.json`，不修改通用 Skill。

## 通用层

只有跨公司、跨岗位成立的流程问题才修改本 Skill。修改前先说明问题证据、拟修改文件和 diff，得到用户确认后执行；按变更影响更新 `SKILL.md` 的 `metadata.version`（兼容修复升 patch，新增流程升 minor，破坏既有约定升 major），并在 `.egg-work/iterations/YYYY-MM-DD-<slug>.md` 记录原因、改动和验证结果。单次面试反馈或单家公司偏好不得写进通用规则。

## 项目技能层

同一非平凡操作被用户重复要求至少 2 次，或用户明确要求沉淀时，先向用户展示拟创建技能的名称、路径 `.agents/skills/egg-<slug>/SKILL.md` 与内容要点，取得确认后创建。生成技能必须复用 ASu、BrowserSkill 和本 Skill 的脚本，不复制已有能力。每个生成技能包含 `metadata.version`、`metadata.owner: egg-work-skill`、`metadata.source`，并登记到 `.egg-work/skills.json`。登记项包含 `name`、`path`、`version`、`owner`、`updated_at`、`verified_at`。创建与修改生成技能前均须用户确认并运行对应验证。

上游技能或 `bsk` CLI 升级按 [upstream-versions.md](upstream-versions.md) 执行：先运行 `python <skill>/scripts/upstream.py check --project <root>` 与 `backup`，用户确认后运行官方更新命令，再 `record` 新版本并用 `check` 复查。升级后检查 `.egg-work/skills.json` 中生成技能引用的路径和命令是否仍有效；不覆盖用户对生成技能的本地修改。

## 更新项目内 Skill 副本

从上游更新项目内的 `egg-work-skill` 副本前，先把当前副本备份到 `.egg-work/backups/skill/<UTC 时间戳>/` 并展示本地迭代差异。用户确认后才可从上游仓库副本运行 `python <skill>/scripts/init_project.py init --project <root> --update-skill`，不得用上游版本静默覆盖本地有效改进；从项目内副本自身运行时命令直接报错并保持文件不变。

`AGENTS.md` 的标记区块始终把 Agent 引向项目内 `.agents/skills/egg-work-skill/SKILL.md` 和初始化门禁，不把触发规则复制进技能正文。
