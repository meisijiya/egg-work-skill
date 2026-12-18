# 简历版本、面试速通与复盘

简历内容和排版复用 ASu 的 `great-resume`、`make-resume`、`job-match`、`interview` 与 `offer`，本 Skill 只负责版本目录、备份、改动判定、归档与复盘闭环。

## 简历版本

脚本入口（在项目根目录执行，`<skill>` 指 `.agents/skills/egg-work-skill`）：

```text
python <skill>/scripts/resume.py new --project <root> --reason <text> [--from <version>] [--date YYYY-MM-DD] [--target-role <role>] [--template <name>]
python <skill>/scripts/resume.py latest --project <root>
python <skill>/scripts/resume.py backup --project <root> --summary <text>
```

- `new`：取 `--from` 或当前最新版本复制可编辑文件和附属资源到下一个 `vNNN-YYYY-MM-DD/`，不复制父版本的 `resume.pdf` 与简历图片导出物；写入 `meta.json`（`version`、`created_at`、`parent`、`reason`、`target_role`、`template`、`generated_at`、`status=active`）和 `变更记录.md`，把上一版本 `status` 改为 `archived`。首次创建允许没有父版本，只生成目录和元数据，内容由 ASu `make-resume` 写入；新版本必须重新导出 `resume.pdf` 与简历图片后才能创建批次。
- `backup`：不新建版本；把当前 active 版本完整复制到 `.egg-work/backups/resume/<version>/<UTC 时间戳>/`，并向当前版本 `变更记录.md` 追加日期与摘要。
- `latest`：返回 `status=active` 且版本号最大的目录；没有 active 时取版本号最大者。

## 改动大小判定

满足任一项属于大改动，调用 `new` 后再用 ASu `great-resume` + `make-resume` 生成新内容：

- 目标岗位方向变化；
- 模板或主要版式变化；
- 项目或工作经历大段重写，超过一半要点；
- 用户明确要求保留旧版。

其余措辞、错别字、联系方式、单个要点补充属于小改动：调用 `backup` 后直接更新当前版本，并在改动后从更新后的 `resume.html` 重新导出 `resume.pdf` 与投递用简历图片（如 `resume.png`）覆盖旧导出文件。导出暂不可用时在版本 `变更记录.md` 标记待重新导出，不得投递旧文件；批次创建、校验与批准会拒绝任一导出文件早于 `resume.html` 的版本。当前版本被已批准且未结束的批次引用时，修改该版本内容会使批次固定版本摘要不一致，`next` 与 `transition` 拒绝执行；此时等待批次结束或先新建简历版本再改新版。

## 简历制作

`great-resume` 组织真实经历与岗位定位，`make-resume` 生成可编辑 HTML 与 PDF，并导出投递用简历图片（如 `resume.png`），输出到目标版本目录。`meta.json` 记录目标岗位、使用的模板和生成日期。没有证据的指标和经历保留 `待确认`，不写入正式投递版。

## 面试速通

先对齐公司、职位、面试轮次、面试官类型、时长、语言和重点范围。读取对应岗位 JD、投递时固定的简历版本、`学习资料/` 与联网资料，用 ASu `interview` 生成预测问题与追问，写入 `面试速通/YYYY-MM-DD_<公司>_<职位>/` 的 `笔记.md`、`面经.md`、`来源.md`。每条外部结论写明来源链接，无法确认的内容标 `待确认`。

## 面试复盘

把用户提供的录音、逐字稿或会议描述存入对应岗位的 `投递/.../面试/`。宿主具备语音转写能力时生成 `逐字稿.md`，否则请用户补充逐字稿或会议描述。结合该岗位 JD、投递简历版本和面试反馈，写入 `复盘.md`：被问问题、回答缺口、事实纠正、面试官反馈、简历修改建议。用户确认修改后按大改动或小改动规则更新简历。批次进行中修改简历不改变已固定的批次版本，新批次才使用最新版。

## 学习资料

保留原文件和文件名，按主题归入 `学习资料/<主题>/`，更新 `学习资料/index.md`，记录原路径、新路径、来源、日期、摘要和标签。删除或覆盖原文件前须用户确认。
