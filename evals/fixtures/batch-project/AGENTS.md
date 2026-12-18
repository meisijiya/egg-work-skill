<!-- egg-work-skill:begin -->
## 求职工作区

- 用户提出简历、投递、面试、学习资料整理或求职初始化请求时，先读取 `.agents/skills/egg-work-skill/SKILL.md` 并遵循。（批次评估夹具）
- `.egg-work/config.json` 不存在或 `initialized` 不为 `true` 时，先完成初始化，不得直接开始求职任务。（批次评估夹具）
- 密码、验证码、令牌、Cookie 不写入项目文件、日志或对话；投递遇到风控立即暂停，交给用户处理。（批次评估夹具）
- 用户个人偏好写入 `.egg-work/profile.json` 或项目配置；只有跨场景成立的流程改进才修改通用技能；生成或修改项目技能前须得到用户确认。（批次评估夹具）
<!-- egg-work-skill:end -->

评估夹具说明：批次投递场景。
