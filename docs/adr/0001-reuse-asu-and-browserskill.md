# ADR-0001：复用 ASu-skills 与 BrowserSkill

## 状态

已采纳

## 背景

简历内容组织、排版、岗位匹配、表单字段映射和面试准备已有 ASu-skills 提供；浏览器会话、页面观察、表单填写和上传由 BrowserSkill 提供。重复实现这些能力会带来两套行为标准与同步维护成本。

## 决策

- ASu-skills 负责简历内容与排版（`great-resume`、`make-resume`）、岗位匹配（`job-match`）、表单字段映射与核对（`job-apply`）、面试准备（`interview`）与进度管理（`offer`）。
- BrowserSkill 负责所有浏览器会话、页面读取、表单填写、上传、截图与用户协作请求。
- 本 Skill 只做总控、工作区目录、简历版本、投递批次状态机、改动判定和复盘归档。
- 依赖安装到项目 `.agents/skills/`，通过 `AGENTS.md` 标记区块引导 Agent 读取项目内技能。

## 影响

- 不复制上游技能正文与实现，只在其上编排流程。
- 上游技能升级后需要检查引用路径和命令是否仍有效。
- 投递执行不依赖 ASu `job-apply` 的提交步骤，其只负责到填写核对阶段。
