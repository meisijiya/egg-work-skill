# ADR-0003：自我迭代三层分离

## 状态

已采纳

## 背景

单人求职偏好、跨场景流程问题和重复操作的沉淀需求混在一起修改，会让通用技能被单次面试反馈或单家公司偏好污染，也会丢失用户对生成技能的本地修改。

## 决策

- 个人层：称呼、城市偏好、薪资底线、常用模板和平台习惯写入 `.egg-work/profile.json` 或 `.egg-work/config.json`，不修改通用 Skill。
- 通用层：只有跨公司、跨岗位成立的流程问题才修改本 Skill；修改前展示证据、拟修改文件与 diff，用户确认后更新 `metadata.version` 并记录到 `.egg-work/iterations/YYYY-MM-DD-<slug>.md`。
- 项目技能层：同一非平凡操作被重复要求至少 2 次或用户明确要求沉淀时，创建 `.agents/skills/egg-<slug>/SKILL.md`，复用上游与既有脚本，登记到 `.egg-work/skills.json`，修改前取得确认并运行验证。
- 更新项目内本 Skill 副本前先备份到 `.egg-work/backups/skill/<UTC 时间戳>/` 并展示本地迭代差异，用户确认后才使用 `--update-skill`。

## 影响

- 单次面试反馈和单家公司偏好只落到项目配置或迭代记录，不进入通用规则。
- 项目技能登记项包含 `name`、`path`、`version`、`owner`、`updated_at`、`verified_at`。
- 上游升级后需要核对生成技能的引用，不覆盖用户本地修改。
