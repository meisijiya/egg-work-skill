from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"

FIXED_STEPS = (
    "workspace",
    "agents_md",
    "asu_skills",
    "browser_cli",
    "browser_skill",
    "browser_extension",
    "browser_smoke",
    "platform_login",
)


def run_script(
    script: str,
    *args: str,
    check: bool = True,
    env: dict | None = None,
) -> subprocess.CompletedProcess:
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=full_env,
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"{script} {args} 失败（{proc.returncode}）：\nstdout={proc.stdout}\nstderr={proc.stderr}"
        )
    return proc


def parse_json(proc: subprocess.CompletedProcess) -> object:
    return json.loads(proc.stdout)


class TestInitProject(unittest.TestCase):
    def test_init_creates_workspace_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "empty"
            payload = parse_json(run_script("init_project.py", "init", "--project", str(project)))
            self.assertFalse(payload["initialized"])
            for relative in ("简历", "投递", "面试速通", "学习资料", ".egg-work"):
                self.assertTrue((project / relative).is_dir(), relative)
            self.assertTrue((project / ".egg-work" / "config.json").is_file())
            self.assertTrue((project / ".egg-work" / "profile.json").is_file())
            self.assertTrue((project / ".egg-work" / "skills.json").is_file())
            self.assertTrue((project / ".gitignore").is_file())
            agents = (project / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents.count("<!-- egg-work-skill:begin -->"), 1)
            self.assertEqual(agents.count("<!-- egg-work-skill:end -->"), 1)
            gitignore = (project / ".gitignore").read_text(encoding="utf-8")
            for rule in (
                "简历/",
                "投递/",
                "面试速通/",
                "学习资料/",
                ".egg-work/profile.json",
                ".egg-work/backups/",
                ".egg-work/logs/",
                ".egg-work/iterations/",
            ):
                self.assertIn(rule, gitignore)
            skills = json.loads((project / ".egg-work" / "skills.json").read_text(encoding="utf-8"))
            self.assertEqual(skills, [])
            self.assertTrue((project / ".agents" / "skills" / "egg-work-skill" / "SKILL.md").is_file())
            self.assertTrue((project / ".agents" / "skills" / "egg-work-skill" / "scripts" / "batch.py").is_file())
            self.assertTrue((project / ".agents" / "skills" / "egg-work-skill" / "references" / "workspace.md").is_file())

            run_script("init_project.py", "init", "--project", str(project))
            agents_again = (project / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents, agents_again)
            self.assertEqual(agents_again.count("egg-work-skill:begin"), 1)
            config = json.loads((project / ".egg-work" / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(tuple(config["steps"].keys()), FIXED_STEPS)
            gitignore_again = (project / ".gitignore").read_text(encoding="utf-8")
            self.assertEqual(gitignore_again.count(".egg-work/profile.json"), 1)

    def test_init_preserves_content_outside_block_and_backs_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "existing"
            project.mkdir()
            original = (
                "# Custom\n\n保留内容\n\n"
                "<!-- egg-work-skill:begin -->\n旧区块\n<!-- egg-work-skill:end -->\n\n尾部说明\n"
            )
            (project / "AGENTS.md").write_text(original, encoding="utf-8")
            run_script("init_project.py", "init", "--project", str(project))
            updated = (project / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("# Custom", updated)
            self.assertIn("保留内容", updated)
            self.assertIn("尾部说明", updated)
            self.assertNotIn("旧区块", updated)
            self.assertEqual(updated.count("<!-- egg-work-skill:begin -->"), 1)
            backups = list((project / ".egg-work" / "backups").glob("AGENTS.md.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), original)

    def test_dry_run_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "dry"
            payload = parse_json(
                run_script("init_project.py", "init", "--project", str(project), "--dry-run")
            )
            self.assertTrue(payload["dry_run"])
            self.assertFalse(project.exists())

    def test_existing_project_skill_not_overwritten_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "existing-skill"
            run_script("init_project.py", "init", "--project", str(project))
            local_skill = project / ".agents" / "skills" / "egg-work-skill" / "SKILL.md"
            local_skill.write_text("local iteration\n", encoding="utf-8")
            run_script("init_project.py", "init", "--project", str(project))
            self.assertEqual(local_skill.read_text(encoding="utf-8"), "local iteration\n")
            run_script("init_project.py", "init", "--project", str(project), "--update-skill")
            self.assertEqual(
                local_skill.read_text(encoding="utf-8"),
                (ROOT / "SKILL.md").read_text(encoding="utf-8"),
            )
            skill_backups = list((project / ".egg-work" / "backups" / "skill").glob("*/egg-work-skill/SKILL.md"))
            self.assertEqual(len(skill_backups), 1)
            self.assertEqual(skill_backups[0].read_text(encoding="utf-8"), "local iteration\n")

    def test_update_skill_from_project_copy_fails_without_damage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "self-update"
            run_script("init_project.py", "init", "--project", str(project))
            copy_root = project / ".agents" / "skills" / "egg-work-skill"
            copy_script = copy_root / "scripts" / "init_project.py"
            skill_before = (copy_root / "SKILL.md").read_bytes()
            script_before = copy_script.read_bytes()
            references_before = (copy_root / "references" / "workspace.md").read_bytes()

            update = subprocess.run(
                [sys.executable, str(copy_script), "init", "--project", str(project), "--update-skill"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(update.returncode, 0)
            self.assertIn("项目内副本", update.stderr)
            self.assertEqual((copy_root / "SKILL.md").read_bytes(), skill_before)
            self.assertEqual(copy_script.read_bytes(), script_before)
            self.assertEqual((copy_root / "references" / "workspace.md").read_bytes(), references_before)

            plain = subprocess.run(
                [sys.executable, str(copy_script), "init", "--project", str(project)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(plain.returncode, 0, plain.stderr)
            self.assertEqual((copy_root / "SKILL.md").read_bytes(), skill_before)
            self.assertEqual(copy_script.read_bytes(), script_before)

    def test_record_and_status_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "records"
            run_script("init_project.py", "init", "--project", str(project))
            status = parse_json(run_script("init_project.py", "status", "--project", str(project)))
            self.assertFalse(status["initialized"])
            self.assertEqual(status["steps"]["workspace"]["status"], "passed")
            self.assertEqual(status["steps"]["agents_md"]["status"], "passed")
            self.assertTrue(status["next_steps"])

            bad = run_script(
                "init_project.py",
                "record",
                "--project",
                str(project),
                "--step",
                "platform_login",
                "--status",
                "passed",
                "--evidence",
                "已登录",
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)

            for step in ("asu_skills", "browser_cli", "browser_skill", "browser_extension", "browser_smoke"):
                run_script(
                    "init_project.py",
                    "record",
                    "--project",
                    str(project),
                    "--step",
                    step,
                    "--status",
                    "passed",
                    "--evidence",
                    f"{step} ok",
                )
            mid = parse_json(run_script("init_project.py", "status", "--project", str(project)))
            self.assertFalse(mid["initialized"])

            login = parse_json(
                run_script(
                    "init_project.py",
                    "record",
                    "--project",
                    str(project),
                    "--step",
                    "platform_login",
                    "--status",
                    "passed",
                    "--platform",
                    "boss",
                    "--logged-in",
                    "true",
                    "--evidence",
                    "页面可见已登录",
                )
            )
            self.assertTrue(login["initialized"])
            final = parse_json(run_script("init_project.py", "status", "--project", str(project)))
            self.assertTrue(final["initialized"])
            self.assertEqual(final["next_steps"], [])

            rolled_back = parse_json(
                run_script(
                    "init_project.py",
                    "record",
                    "--project",
                    str(project),
                    "--step",
                    "browser_smoke",
                    "--status",
                    "failed",
                    "--evidence",
                    "页面打不开",
                )
            )
            self.assertFalse(rolled_back["initialized"])
            unknown = run_script(
                "init_project.py",
                "record",
                "--project",
                str(project),
                "--step",
                "unknown_step",
                "--status",
                "passed",
                "--evidence",
                "x",
                check=False,
            )
            self.assertNotEqual(unknown.returncode, 0)


class TestJobAndBatch(unittest.TestCase):
    def make_project(self, tmp: str) -> Path:
        project = Path(tmp) / "project"
        run_script("init_project.py", "init", "--project", str(project))
        created = parse_json(
            run_script("resume.py", "new", "--project", str(project), "--reason", "首版", "--date", "2026-01-02")
        )
        version_dir = Path(created["dir"])
        (version_dir / "resume.html").write_text("<html><body>简历</body></html>", encoding="utf-8")
        (version_dir / "resume.pdf").write_text("%PDF-1.4\n%%EOF\n", encoding="utf-8")
        (version_dir / "resume.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        return project

    def write_json_file(self, path: Path, data: object) -> Path:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def archive_job(
        self,
        project: Path,
        company: str,
        title: str,
        url: str,
        *,
        allow_duplicate: bool = False,
        batch_id: str | None = None,
        date: str = "2026-01-02",
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        jd_file = project / "jd.md"
        jd_file.write_text(f"# {company} {title}\n岗位职责\n", encoding="utf-8")
        args = [
            "create",
            "--project",
            str(project),
            "--company",
            company,
            "--title",
            title,
            "--url",
            url,
            "--platform",
            "boss",
            "--date",
            date,
            "--jd-file",
            str(jd_file),
            "--resume-version",
            "v001",
        ]
        if allow_duplicate:
            args.append("--allow-duplicate")
        if batch_id:
            args.extend(["--batch-id", batch_id])
        return run_script("job.py", *args, check=check)

    def test_job_archive_names_and_duplicate_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            long_title = "职位" * 30
            created = parse_json(self.archive_job(project, "A/B:C*?", long_title, "https://Example.com/jobs/1/"))
            job_id = created["job_id"]
            for char in '\\/:*?"<>|':
                self.assertNotIn(char, job_id)
            self.assertTrue(job_id.startswith("2026-01-02_A-B-C-_"))
            self.assertTrue(job_id.endswith("_" + "职位" * 20))
            self.assertLessEqual(len(job_id.split("_")[-1]), 40)
            job_dir = Path(created["job_dir"])
            self.assertTrue((job_dir / "jd.md").is_file())
            self.assertTrue((job_dir / "attachments").is_dir())
            self.assertTrue((job_dir / "面试").is_dir())
            meta = json.loads((job_dir / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["status"], "pending")
            self.assertEqual(meta["source_url"], "https://Example.com/jobs/1/")
            self.assertEqual(meta["resume_version"], "v001")

            duplicate = self.archive_job(
                project, "A/B:C*?", long_title, "https://example.com/jobs/1", check=False
            )
            self.assertNotEqual(duplicate.returncode, 0)
            duplicate_payload = parse_json(duplicate)
            self.assertTrue(duplicate_payload["duplicate"])
            self.assertEqual(duplicate_payload["job_id"], job_id)

            allowed = parse_json(
                self.archive_job(project, "A/B:C*?", long_title, "https://example.com/jobs/1", allow_duplicate=True)
            )
            self.assertEqual(allowed["job_id"], f"{job_id}_2")

            no_url_first = parse_json(self.archive_job(project, "甲公司", "后端实习", ""))
            no_url_second = self.archive_job(project, "甲公司", "后端实习", "", check=False)
            self.assertNotEqual(no_url_second.returncode, 0)
            self.assertEqual(parse_json(no_url_second)["job_id"], no_url_first["job_id"])

            listing = parse_json(run_script("job.py", "list", "--project", str(project)))
            self.assertEqual(listing["count"], 3)
            self.assertEqual(listing["jobs"][0]["company"], "A/B:C*?")

    def test_empty_company_and_title_fallbacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            created = parse_json(self.archive_job(project, "", "", "https://example.com/fallback"))
            self.assertIn("未命名公司", created["job_id"])
            self.assertIn("未命名职位", created["job_id"])

    def create_batch(self, project: Path, jobs: list[dict], max_jobs: int = 2, name: str = "第一批"):
        criteria_file = self.write_json_file(
            project / "criteria.json",
            {
                "direction": "后端",
                "regions": ["杭州"],
                "employment_type": "实习",
                "salary": "不限",
                "platforms": ["boss"],
                "excludes": [],
                "max_jobs": max_jobs,
            },
        )
        jobs_file = self.write_json_file(project / "jobs.json", jobs)
        return run_script(
            "batch.py",
            "create",
            "--project",
            str(project),
            "--name",
            name,
            "--criteria",
            str(criteria_file),
            "--resume-version",
            "v001",
            "--jobs",
            str(jobs_file),
            check=False,
        )

    def sample_jobs(self) -> list[dict]:
        return [
            {
                "id": "j1",
                "source_url": "https://example.com/a",
                "platform": "local",
                "company": "甲",
                "title": "后端实习",
                "location": "杭州",
                "salary": "5k",
                "employment_type": "实习",
                "jd_summary": "a",
            },
            {
                "id": "j2",
                "source_url": "https://example.com/b",
                "platform": "local",
                "company": "乙",
                "title": "后端实习",
                "location": "上海",
                "salary": "6k",
                "employment_type": "实习",
                "jd_summary": "b",
            },
        ]

    def test_batch_create_rejects_invalid_plans(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            over = self.create_batch(project, self.sample_jobs(), max_jobs=1)
            self.assertNotEqual(over.returncode, 0)

            duplicate_jobs = self.sample_jobs()
            duplicate_jobs[1]["source_url"] = duplicate_jobs[0]["source_url"]
            dup = self.create_batch(project, duplicate_jobs)
            self.assertNotEqual(dup.returncode, 0)

            criteria_file = self.write_json_file(
                project / "criteria.json",
                {
                    "direction": "后端",
                    "regions": [],
                    "employment_type": "实习",
                    "salary": "",
                    "platforms": [],
                    "excludes": [],
                    "max_jobs": 2,
                },
            )
            jobs_file = self.write_json_file(project / "jobs.json", self.sample_jobs())
            missing_version = run_script(
                "batch.py",
                "create",
                "--project",
                str(project),
                "--name",
                "第二批",
                "--criteria",
                str(criteria_file),
                "--resume-version",
                "v099",
                "--jobs",
                str(jobs_file),
                check=False,
            )
            self.assertNotEqual(missing_version.returncode, 0)

            self.archive_job(project, "甲", "后端实习", "https://example.com/a")
            conflict = self.create_batch(project, self.sample_jobs())
            self.assertNotEqual(conflict.returncode, 0)

    def test_batch_flow_serial_interval_and_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            created = parse_json(self.create_batch(project, self.sample_jobs()))
            batch_dir = Path(created["batch_dir"])
            self.assertFalse(created["approved"])

            before = run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir), check=False)
            self.assertNotEqual(before.returncode, 0)

            valid = parse_json(run_script("batch.py", "validate", "--project", str(project), "--batch", str(batch_dir)))
            self.assertTrue(valid["valid"])

            run_script(
                "batch.py",
                "approve",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--statement",
                "确认按清单投递",
            )
            plan_before = (batch_dir / "plan.json").read_bytes()

            first = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(first["action"], "submit_next")
            self.assertEqual(first["job"]["id"], "j1")

            archived = parse_json(
                self.archive_job(project, "甲", "后端实习", "https://example.com/a", batch_id=batch_dir.name)
            )
            jd_dir = Path(archived["job_dir"])

            run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "archived",
                "--note",
                "JD 已归档",
                "--job-dir",
                str(jd_dir),
            )
            meta = json.loads((jd_dir / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["status"], "archived")

            run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "filling",
                "--note",
                "填写中",
            )
            during = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(during["action"], "continue")
            self.assertEqual(during["job"]["id"], "j1")
            self.assertEqual(during["status"], "filling")

            run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "ready",
                "--note",
                "核对完成",
            )
            run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "submitting",
                "--note",
                "准备点击提交",
            )
            recovery = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(recovery["action"], "continue")
            self.assertEqual(recovery["job"]["id"], "j1")
            self.assertTrue(recovery["needs_recovery"])

            state_before = (batch_dir / "state.json").read_bytes()
            meta_before = (jd_dir / "meta.json").read_bytes()
            invalid = run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "filling",
                "--note",
                "非法回退",
                check=False,
            )
            self.assertNotEqual(invalid.returncode, 0)
            self.assertEqual((batch_dir / "state.json").read_bytes(), state_before)
            self.assertEqual((jd_dir / "meta.json").read_bytes(), meta_before)

            run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "submitted",
                "--note",
                "提交成功",
            )
            self.assertEqual((batch_dir / "plan.json").read_bytes(), plan_before)
            meta_after = json.loads((jd_dir / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta_after["status"], "submitted")

            waiting = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(waiting["action"], "wait")
            self.assertGreater(waiting["wait_seconds"], 0)
            self.assertLessEqual(waiting["wait_seconds"], 480)

            state_submitted = (batch_dir / "state.json").read_bytes()
            terminal = run_script(
                "batch.py",
                "transition",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--job",
                "j1",
                "--to",
                "pending",
                "--note",
                "回到待投递",
                check=False,
            )
            self.assertNotEqual(terminal.returncode, 0)
            self.assertEqual((batch_dir / "state.json").read_bytes(), state_submitted)

            state = json.loads((batch_dir / "state.json").read_text(encoding="utf-8"))
            state["next_eligible_at"] = "2000-01-01T00:00:00+00:00"
            (batch_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            second = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(second["action"], "submit_next")
            self.assertEqual(second["job"]["id"], "j2")

    def test_batch_greeting_and_action_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            jobs[0]["action"] = "greeting_and_resume"
            jobs[0]["greeting"] = "您好，我有后端项目经验，期待进一步沟通。"
            jobs[1]["action"] = "resume_only"
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            plan = json.loads((batch_dir / "plan.json").read_text(encoding="utf-8"))
            self.assertEqual(plan["jobs"][0]["action"], "greeting_and_resume")
            self.assertEqual(plan["jobs"][0]["greeting"], jobs[0]["greeting"])
            self.assertEqual(plan["jobs"][1]["action"], "resume_only")
            self.assertEqual(plan["jobs"][1]["greeting"], "")

            run_script(
                "batch.py", "approve", "--project", str(project), "--batch", str(batch_dir),
                "--statement", "确认按清单与招呼语投递",
            )
            nxt = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(nxt["job"]["action"], "greeting_and_resume")
            self.assertEqual(nxt["job"]["greeting"], jobs[0]["greeting"])

            missing_greeting = self.sample_jobs()
            missing_greeting[0]["action"] = "greeting_and_resume"
            missing_greeting[0]["greeting"] = ""
            bad = self.create_batch(project, missing_greeting, name="缺招呼语")
            self.assertNotEqual(bad.returncode, 0)

            invalid_action = self.sample_jobs()
            invalid_action[0]["action"] = "auto_apply"
            bad_action = self.create_batch(project, invalid_action, name="非法动作")
            self.assertNotEqual(bad_action.returncode, 0)

            plan["jobs"][0]["greeting"] = ""
            (batch_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
            validation = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(validation.returncode, 0)
            errors = parse_json(validation)["errors"]
            self.assertTrue(any("greeting" in error for error in errors))

    def test_boss_platform_requires_greeting_and_uploadable_resume(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            for job in jobs:
                job["platform"] = "boss"
            no_action = self.create_batch(project, jobs, name="boss缺动作")
            self.assertNotEqual(no_action.returncode, 0)

            form_action = self.sample_jobs()
            for job in form_action:
                job["platform"] = "boss"
                job["action"] = "form"
            wrong_action = self.create_batch(project, form_action, name="boss表单")
            self.assertNotEqual(wrong_action.returncode, 0)

            valid = self.sample_jobs()
            for job in valid:
                job["platform"] = "boss"
                job["action"] = "greeting_and_resume"
                job["greeting"] = "您好，我有后端项目经验，期待沟通。"
            created = parse_json(self.create_batch(project, valid, name="boss招呼语"))
            batch_dir = Path(created["batch_dir"])
            checked = run_script("batch.py", "validate", "--project", str(project), "--batch", str(batch_dir))
            self.assertTrue(parse_json(checked)["valid"])

            version_dir = next((project / "简历").iterdir())
            html_path = version_dir / "resume.html"
            png_path = version_dir / "resume.png"
            html_time = html_path.stat().st_mtime
            stale_time = html_time - 60
            os.utime(png_path, (stale_time, stale_time))
            stale = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(stale.returncode, 0)
            stale_errors = parse_json(stale)["errors"]
            self.assertTrue(any("早于 resume.html" in error for error in stale_errors))
            rejected = run_script(
                "batch.py",
                "approve",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--statement",
                "确认按清单投递",
                check=False,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("拒绝批准", rejected.stderr)
            plan_after_reject = json.loads((batch_dir / "plan.json").read_text(encoding="utf-8"))
            self.assertFalse(plan_after_reject["authorization"]["approved"])

            fresh_time = html_time + 1
            os.utime(png_path, (fresh_time, fresh_time))
            fresh = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir)
            )
            self.assertTrue(parse_json(fresh)["valid"])

            png_path.unlink()
            validation = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(validation.returncode, 0)
            errors = parse_json(validation)["errors"]
            self.assertTrue(any("简历图片" in error for error in errors))

            (version_dir / "resume.pdf").unlink()
            validation_pdf_only = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(validation_pdf_only.returncode, 0)
            errors_pdf_only = parse_json(validation_pdf_only)["errors"]
            self.assertTrue(any("简历图片" in error for error in errors_pdf_only))

    def test_resume_version_requires_uploadable_file_at_create(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            second = parse_json(
                run_script("resume.py", "new", "--project", str(project), "--reason", "第二版", "--date", "2026-01-03")
            )
            self.assertFalse((Path(second["dir"]) / "resume.pdf").exists())
            self.assertFalse((Path(second["dir"]) / "resume.png").exists())
            criteria_file = self.write_json_file(
                project / "criteria.json",
                {
                    "direction": "后端",
                    "regions": [],
                    "employment_type": "实习",
                    "salary": "",
                    "platforms": [],
                    "excludes": [],
                    "max_jobs": 1,
                },
            )
            jobs_file = self.write_json_file(project / "jobs.json", [self.sample_jobs()[0]])
            failed = run_script(
                "batch.py",
                "create",
                "--project",
                str(project),
                "--name",
                "缺简历文件",
                "--criteria",
                str(criteria_file),
                "--resume-version",
                "v002",
                "--jobs",
                str(jobs_file),
                check=False,
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("可上传的简历文件", failed.stderr)

    def test_approve_revalidates_modified_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            jobs[0]["action"] = "greeting_and_resume"
            jobs[0]["greeting"] = "您好，我有后端项目经验，期待沟通。"
            created = parse_json(self.create_batch(project, jobs, name="待审批"))
            batch_dir = Path(created["batch_dir"])
            plan_path = batch_dir / "plan.json"
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            plan["jobs"][0]["greeting"] = ""
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

            rejected = run_script(
                "batch.py",
                "approve",
                "--project",
                str(project),
                "--batch",
                str(batch_dir),
                "--statement",
                "确认按清单投递",
                check=False,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("拒绝批准", rejected.stderr)
            after_reject = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertFalse(after_reject["authorization"]["approved"])

            after_reject["jobs"][0]["greeting"] = jobs[0]["greeting"]
            plan_path.write_text(json.dumps(after_reject, ensure_ascii=False, indent=2), encoding="utf-8")
            approved = parse_json(
                run_script(
                    "batch.py",
                    "approve",
                    "--project",
                    str(project),
                    "--batch",
                    str(batch_dir),
                    "--statement",
                    "确认按清单投递",
                )
            )
            self.assertTrue(approved["approved"])

    def test_validate_detects_existing_duplicate_after_creation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            created = parse_json(self.create_batch(project, self.sample_jobs()))
            batch_dir = Path(created["batch_dir"])
            self.archive_job(project, "甲", "后端实习", "https://example.com/a")
            result = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(result.returncode, 0)
            payload = parse_json(result)
            self.assertFalse(payload["valid"])
            self.assertTrue(payload["errors"])


class TestResume(unittest.TestCase):
    def make_project(self, tmp: str) -> Path:
        project = Path(tmp) / "resume-project"
        run_script("init_project.py", "init", "--project", str(project))
        return project

    def test_new_backup_latest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            no_version = run_script("resume.py", "latest", "--project", str(project), check=False)
            self.assertNotEqual(no_version.returncode, 0)

            first = parse_json(
                run_script("resume.py", "new", "--project", str(project), "--reason", "首版", "--date", "2026-01-02")
            )
            self.assertEqual(first["version"], "v001")
            v001 = Path(first["dir"])
            self.assertEqual(v001.name, "v001-2026-01-02")
            meta_v001 = json.loads((v001 / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta_v001["status"], "active")
            self.assertIsNone(meta_v001["parent"])
            self.assertTrue((v001 / "变更记录.md").is_file())

            (v001 / "resume.html").write_text("<h1>v1</h1>\n", encoding="utf-8")
            (v001 / "logos").mkdir()
            (v001 / "logos" / "logo.txt").write_text("logo\n", encoding="utf-8")

            backup = parse_json(
                run_script("resume.py", "backup", "--project", str(project), "--summary", "改错别字")
            )
            backup_dir = Path(backup["backup_dir"])
            self.assertTrue((backup_dir / "resume.html").is_file())
            self.assertTrue((backup_dir / "logos" / "logo.txt").is_file())
            self.assertIn("改错别字", (v001 / "变更记录.md").read_text(encoding="utf-8"))
            self.assertEqual(len(list((project / "简历").iterdir())), 1)

            second = parse_json(
                run_script(
                    "resume.py",
                    "new",
                    "--project",
                    str(project),
                    "--reason",
                    "换岗位方向",
                    "--from",
                    "v001",
                    "--date",
                    "2026-01-03",
                )
            )
            self.assertEqual(second["version"], "v002")
            v002 = Path(second["dir"])
            self.assertEqual(v002.name, "v002-2026-01-03")
            self.assertTrue((v002 / "resume.html").is_file())
            self.assertTrue((v002 / "logos" / "logo.txt").is_file())
            meta_v002 = json.loads((v002 / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta_v002["status"], "active")
            meta_v001 = json.loads((v001 / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta_v001["status"], "archived")
            self.assertEqual(meta_v002["parent"], "v001")
            self.assertEqual(meta_v002["status"], "active")

            latest = parse_json(run_script("resume.py", "latest", "--project", str(project)))
            self.assertEqual(latest["version"], "v002")

            meta_v001["status"] = "active"
            (v001 / "meta.json").write_text(json.dumps(meta_v001, ensure_ascii=False), encoding="utf-8")
            latest_active = parse_json(run_script("resume.py", "latest", "--project", str(project)))
            self.assertEqual(latest_active["version"], "v002")

            meta_v002["status"] = "archived"
            (v002 / "meta.json").write_text(json.dumps(meta_v002, ensure_ascii=False), encoding="utf-8")
            latest_after = parse_json(run_script("resume.py", "latest", "--project", str(project)))
            self.assertEqual(latest_after["version"], "v001")

            meta_v001["status"] = "archived"
            (v001 / "meta.json").write_text(json.dumps(meta_v001, ensure_ascii=False), encoding="utf-8")
            latest_fallback = parse_json(run_script("resume.py", "latest", "--project", str(project)))
            self.assertEqual(latest_fallback["version"], "v002")


class TestBrowserDoctor(unittest.TestCase):
    def make_doctor_bin(self, directory: Path, lines: list[str]) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            path = directory / "fake-bsk.cmd"
            body = "@echo off\r\n" + "".join(f"@echo {line}\r\n" for line in lines)
            path.write_text(body, encoding="utf-8")
            return path
        path = directory / "fake-bsk"
        quoted = " ".join(f"'{line}'" for line in lines)
        path.write_text(f"#!/bin/sh\nprintf '%s\\n' {quoted}\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def test_connected_doctor_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bsk = self.make_doctor_bin(
                Path(tmp),
                [
                    "ok    daemon running                   pid 1 at ws://127.0.0.1:52800",
                    "ok    protocol compatible              daemon protocol 2.1",
                    "ok    extension connected              1 browser(s) connected",
                ],
            )
            proc = run_script("browser_doctor.py", "check", "--bsk", str(bsk))
            payload = parse_json(proc)
            self.assertTrue(payload["ok"])
            self.assertTrue(payload["daemon_ok"])
            self.assertTrue(payload["extension_connected"])
            self.assertEqual(payload["fails"], [])
            self.assertEqual(payload["next_steps"], [])

    def test_disconnected_or_failing_doctor_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            disconnected = self.make_doctor_bin(
                Path(tmp) / "a",
                [
                    "ok    daemon running                   pid 1 at ws://127.0.0.1:52800",
                    "FAIL  extension connected              disconnected",
                ],
            )
            proc = run_script(
                "browser_doctor.py", "check", "--bsk", str(disconnected), check=False
            )
            self.assertEqual(proc.returncode, 1)
            payload = parse_json(proc)
            self.assertFalse(payload["ok"])
            self.assertFalse(payload["extension_connected"])
            self.assertTrue(payload["fails"])
            self.assertTrue(any("浏览器" in step for step in payload["next_steps"]))

            daemon_down = self.make_doctor_bin(
                Path(tmp) / "b",
                [
                    "FAIL  daemon running                   not running",
                    "FAIL  extension connected              daemon status unavailable",
                ],
            )
            proc_down = run_script(
                "browser_doctor.py", "check", "--bsk", str(daemon_down), check=False
            )
            self.assertEqual(proc_down.returncode, 1)
            payload_down = parse_json(proc_down)
            self.assertFalse(payload_down["daemon_ok"])
            self.assertTrue(any("bsk daemon" in step for step in payload_down["next_steps"]))

            missing = run_script(
                "browser_doctor.py", "check", "--bsk", str(Path(tmp) / "missing-bsk"), check=False
            )
            self.assertEqual(missing.returncode, 1)
            self.assertFalse(parse_json(missing)["ok"])


class TestUpstream(unittest.TestCase):
    ASU_SKILLS = (
        "contributor",
        "evidence-recap",
        "project-guide",
        "great-resume",
        "make-resume",
        "job-match",
        "job-apply",
        "interview",
        "offer",
    )

    def make_project(self, tmp: str) -> Path:
        project = Path(tmp) / "upstream-project"
        run_script("init_project.py", "init", "--project", str(project))
        return project

    def make_executable(self, directory: Path, name: str, output: str) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            path = directory / f"{name}.cmd"
            path.write_text(f"@echo off\r\n@echo {output}\r\n", encoding="utf-8")
            return path
        path = directory / name
        path.write_text(f"#!/bin/sh\necho {output}\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def install_fake_components(self, project: Path, tmp: str) -> dict:
        skills_root = project / ".agents" / "skills"
        for name in self.ASU_SKILLS:
            directory = skills_root / name
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
        agents_root = project / ".agents"
        for shared in ("assets", "references", "scripts"):
            shared_dir = agents_root / shared
            shared_dir.mkdir(parents=True, exist_ok=True)
            (shared_dir / "shared.txt").write_text(f"{shared}\n", encoding="utf-8")
        (agents_root / ".asu-skills-install.json").write_text(
            json.dumps({"skills": list(self.ASU_SKILLS)}), encoding="utf-8"
        )
        browser = skills_root / "browser-skill"
        (browser / "references").mkdir(parents=True, exist_ok=True)
        (browser / "SKILL.md").write_text("# browser-skill\n", encoding="utf-8")
        (browser / "references" / "cooperation.md").write_text("# coop\n", encoding="utf-8")
        bin_dir = Path(tmp) / "bin"
        fake_node = self.make_executable(bin_dir, "node", "v24.22.3")
        fake_bsk = self.make_executable(bin_dir, "bsk", "bsk 1.2.3")
        env = {"PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
        return {"env": env, "node": fake_node, "bsk": fake_bsk, "bin_dir": bin_dir}

    def record_all(self, project: Path, tools: dict) -> None:
        env = tools["env"]
        run_script(
            "upstream.py", "record", "--project", str(project),
            "--component", "asu_skills", "--version", "0.4.0", env=env,
        )
        run_script(
            "upstream.py", "record", "--project", str(project),
            "--component", "browser_skill", "--version", "0.5.0", env=env,
        )
        run_script(
            "upstream.py", "record", "--project", str(project),
            "--component", "bsk_cli", "--version", "1.2.3",
            "--path", str(tools["bsk"]), env=env,
        )

    def test_record_check_backup_and_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            tools = self.install_fake_components(project, tmp)

            missing = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "asu_skills", "--version", "0.4.0",
                check=False, env=tools["env"],
            )
            self.assertEqual(missing.returncode, 0)

            record_all_again = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "browser_skill", "--version", "0.5.0",
                check=False, env=tools["env"],
            )
            self.assertEqual(record_all_again.returncode, 0)
            bsk_record = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "bsk_cli", "--version", "1.2.3",
                "--path", str(tools["bsk"]), check=False, env=tools["env"],
            )
            self.assertEqual(bsk_record.returncode, 0)

            manifest = json.loads((project / ".egg-work" / "upstream.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["components"]["asu_skills"]["version"], "0.4.0")
            self.assertEqual(manifest["components"]["browser_skill"]["version"], "0.5.0")
            self.assertEqual(manifest["components"]["bsk_cli"]["version"], "1.2.3")
            self.assertEqual(len(manifest["components"]["asu_skills"]["content_sha256"]), 64)

            ok = run_script("upstream.py", "check", "--project", str(project), env=tools["env"])
            self.assertTrue(parse_json(ok)["ok"])

            asu_backup = parse_json(
                run_script("upstream.py", "backup", "--project", str(project), "--component", "asu_skills", env=tools["env"])
            )
            backup_dir = Path(asu_backup["backup_dir"])
            self.assertTrue((backup_dir / "great-resume" / "SKILL.md").is_file())
            browser_backup = parse_json(
                run_script("upstream.py", "backup", "--project", str(project), "--component", "browser_skill", env=tools["env"])
            )
            self.assertTrue((Path(browser_backup["backup_dir"]) / "browser-skill" / "references" / "cooperation.md").is_file())

            target = project / ".agents" / "skills" / "great-resume" / "SKILL.md"
            target.write_text("# great-resume changed\n", encoding="utf-8")
            drifted = run_script("upstream.py", "check", "--project", str(project), check=False, env=tools["env"])
            self.assertEqual(drifted.returncode, 1)
            self.assertTrue(any("asu_skills" in problem for problem in parse_json(drifted)["problems"]))

            run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "asu_skills", "--version", "0.4.1", env=tools["env"],
            )
            rechecked = run_script("upstream.py", "check", "--project", str(project), env=tools["env"])
            self.assertTrue(parse_json(rechecked)["ok"])

    def test_check_reports_missing_records_and_bad_node(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            tools = self.install_fake_components(project, tmp)
            self.make_executable(tools["bin_dir"], "node", "v22.10.0")
            result = run_script(
                "upstream.py", "check", "--project", str(project), check=False, env=tools["env"]
            )
            self.assertEqual(result.returncode, 1)
            problems = parse_json(result)["problems"]
            joined = "\n".join(problems)
            self.assertIn("Node 版本", joined)
            self.assertIn("未登记 asu_skills", joined)
            self.assertIn("未登记 browser_skill", joined)
            self.assertIn("未登记 bsk_cli", joined)

    def test_record_rejects_incomplete_components_and_version_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            tools = self.install_fake_components(project, tmp)
            missing_asu = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "asu_skills", "--version", "0.4.0",
                check=False, env=tools["env"],
            )
            self.assertEqual(missing_asu.returncode, 0)
            (project / ".agents" / "skills" / "great-resume" / "SKILL.md").unlink()
            broken = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "asu_skills", "--version", "0.4.0",
                check=False, env=tools["env"],
            )
            self.assertNotEqual(broken.returncode, 0)
            mismatch = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "bsk_cli", "--version", "9.9.9",
                "--path", str(tools["bsk"]), check=False, env=tools["env"],
            )
            self.assertNotEqual(mismatch.returncode, 0)
            self.assertIn("不一致", mismatch.stderr)
            missing_browser = run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "browser_skill", "--version", "0.5.0",
                check=False, env=tools["env"],
            )
            self.assertEqual(missing_browser.returncode, 0)

    def test_bsk_cli_version_drift_and_manifest_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            tools = self.install_fake_components(project, tmp)
            self.record_all(project, tools)
            snapshot = parse_json(
                run_script("upstream.py", "backup", "--project", str(project), "--component", "bsk_cli", env=tools["env"])
            )
            self.assertTrue((Path(snapshot["backup_dir"]) / "upstream.json").is_file())
            self.make_executable(tools["bin_dir"], "bsk", "bsk 1.3.0")
            drifted = run_script("upstream.py", "check", "--project", str(project), check=False, env=tools["env"])
            self.assertEqual(drifted.returncode, 1)
            payload = parse_json(drifted)
            self.assertTrue(any("bsk CLI 当前版本" in problem for problem in payload["problems"]))


class TestAuditRegressions(unittest.TestCase):
    def make_project(self, tmp: str, name: str = "audit-project") -> Path:
        project = Path(tmp) / name
        run_script("init_project.py", "init", "--project", str(project))
        created = parse_json(
            run_script("resume.py", "new", "--project", str(project), "--reason", "首版", "--date", "2026-01-02")
        )
        version_dir = Path(created["dir"])
        html = version_dir / "resume.html"
        html.write_text("<html><body>简历 v1</body></html>", encoding="utf-8")
        pdf = version_dir / "resume.pdf"
        png = version_dir / "resume.png"
        pdf.write_text("%PDF-1.4\n%%EOF\n", encoding="utf-8")
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        html_time = 1700000000
        os.utime(html, (html_time, html_time))
        os.utime(pdf, (html_time + 5, html_time + 5))
        os.utime(png, (html_time + 5, html_time + 5))
        return project

    def write_json_file(self, path: Path, data: object) -> Path:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def sample_jobs(self) -> list[dict]:
        return [
            {
                "id": "j1",
                "source_url": "https://example.com/a",
                "platform": "local",
                "company": "甲",
                "title": "后端实习",
                "location": "杭州",
                "salary": "5k",
                "employment_type": "实习",
                "jd_summary": "a",
            },
            {
                "id": "j2",
                "source_url": "https://example.com/b",
                "platform": "local",
                "company": "乙",
                "title": "后端实习",
                "location": "上海",
                "salary": "6k",
                "employment_type": "实习",
                "jd_summary": "b",
            },
        ]

    def create_batch(
        self,
        project: Path,
        jobs: list[dict],
        *,
        version: str = "v001",
        max_jobs: int = 2,
        name: str = "批次",
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        criteria_file = self.write_json_file(
            project / "criteria.json",
            {
                "direction": "后端",
                "regions": ["杭州", "上海"],
                "employment_type": "实习",
                "salary": "不限",
                "platforms": [],
                "excludes": [],
                "max_jobs": max_jobs,
            },
        )
        jobs_file = self.write_json_file(project / "jobs.json", jobs)
        return run_script(
            "batch.py",
            "create",
            "--project",
            str(project),
            "--name",
            name,
            "--criteria",
            str(criteria_file),
            "--resume-version",
            version,
            "--jobs",
            str(jobs_file),
            check=check,
        )

    def approve(self, project: Path, batch_dir: Path, check: bool = True) -> subprocess.CompletedProcess:
        return run_script(
            "batch.py",
            "approve",
            "--project",
            str(project),
            "--batch",
            str(batch_dir),
            "--statement",
            "确认按清单投递",
            check=check,
        )

    def archive_job(self, project: Path, batch_id: str, job: dict, check: bool = True) -> subprocess.CompletedProcess:
        jd = project / f"jd-{job['id']}.md"
        jd.write_text(f"# {job['company']} {job['title']}\n", encoding="utf-8")
        return run_script(
            "job.py",
            "create",
            "--project",
            str(project),
            "--company",
            job["company"],
            "--title",
            job["title"],
            "--url",
            job["source_url"],
            "--platform",
            job["platform"],
            "--date",
            "2026-01-02",
            "--jd-file",
            str(jd),
            "--resume-version",
            "v001",
            "--batch-id",
            batch_id,
            check=check,
        )

    def transition(
        self,
        project: Path,
        batch_dir: Path,
        job_id: str,
        target: str,
        *,
        note: str = "测试流转",
        job_dir: Path | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        args = [
            "batch.py",
            "transition",
            "--project",
            str(project),
            "--batch",
            str(batch_dir),
            "--job",
            job_id,
            "--to",
            target,
            "--note",
            note,
        ]
        if job_dir is not None:
            args.extend(["--job-dir", str(job_dir)])
        return run_script(*args, check=check)

    def test_pause_transitions_require_archive_before_filling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)

            self.transition(project, batch_dir, "j1", "risk_paused", note="风控：验证码")
            nxt = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(nxt["job"]["id"], "j1")
            self.assertEqual(nxt["status"], "risk_paused")

            rejected = self.transition(project, batch_dir, "j1", "filling", check=False)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("岗位归档目录", rejected.stderr)

            archived = parse_json(self.archive_job(project, batch_dir.name, jobs[0]))
            job_dir = Path(archived["job_dir"])
            self.transition(project, batch_dir, "j1", "archived", job_dir=job_dir)
            self.transition(project, batch_dir, "j1", "filling")
            self.transition(project, batch_dir, "j1", "needs_confirmation", note="待确认")
            self.transition(project, batch_dir, "j1", "archived", note="确认后重新归档")
            self.transition(project, batch_dir, "j1", "filling")

        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)
            self.transition(project, batch_dir, "j1", "needs_confirmation", note="职位下线")
            nxt = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(nxt["status"], "needs_confirmation")
            skipped = self.transition(project, batch_dir, "j1", "skipped", note="下线")
            self.assertEqual(parse_json(skipped)["status"], "skipped")

    def test_serial_binding_meta_sync_and_submitted_unverified_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)

            no_dir = self.transition(project, batch_dir, "j1", "archived", check=False)
            self.assertNotEqual(no_dir.returncode, 0)
            self.assertIn("--job-dir", no_dir.stderr)

            archived1 = parse_json(self.archive_job(project, batch_dir.name, jobs[0]))
            archived2 = parse_json(self.archive_job(project, batch_dir.name, jobs[1]))
            dir1 = Path(archived1["job_dir"])
            dir2 = Path(archived2["job_dir"])

            wrong_dir = self.transition(project, batch_dir, "j1", "archived", job_dir=dir2, check=False)
            self.assertNotEqual(wrong_dir.returncode, 0)

            self.transition(project, batch_dir, "j1", "archived", job_dir=dir1)
            parallel = self.transition(project, batch_dir, "j2", "archived", job_dir=dir2, check=False)
            self.assertNotEqual(parallel.returncode, 0)
            self.assertIn("其他活动岗位", parallel.stderr)

            self.transition(project, batch_dir, "j1", "filling")
            self.transition(project, batch_dir, "j1", "ready")
            self.transition(project, batch_dir, "j1", "submitting")
            self.transition(project, batch_dir, "j1", "submitted_unverified", note="提交超时")

            recovery = parse_json(run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir)))
            self.assertEqual(recovery["job"]["id"], "j1")
            self.assertEqual(recovery["status"], "submitted_unverified")
            self.assertTrue(recovery["needs_recovery"])

            self.transition(project, batch_dir, "j1", "submitted", note="用户确认已投递")
            self.assertNotEqual(
                self.transition(project, batch_dir, "j1", "submitted", check=False).returncode,
                0,
            )
            meta = json.loads((dir1 / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["status"], "submitted")
            self.assertEqual(meta["result"], "submitted")
            self.assertIsNotNone(meta["applied_at"])

    def test_transition_meta_sync_and_wait_enforced_for_next_job(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)
            archived1 = parse_json(self.archive_job(project, batch_dir.name, jobs[0]))
            archived2 = parse_json(self.archive_job(project, batch_dir.name, jobs[1]))
            dir1 = Path(archived1["job_dir"])
            dir2 = Path(archived2["job_dir"])
            self.transition(project, batch_dir, "j1", "archived", job_dir=dir1)
            self.transition(project, batch_dir, "j1", "filling")
            self.transition(project, batch_dir, "j1", "ready")
            self.transition(project, batch_dir, "j1", "submitting")
            self.transition(project, batch_dir, "j1", "submitted", note="投递成功")
            meta = json.loads((dir1 / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["status"], "submitted")
            self.assertEqual(meta["result"], "submitted")
            self.assertIsNotNone(meta["applied_at"])

            state = json.loads((batch_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["jobs"]["j1"]["attempts"], 1)
            self.assertIsNotNone(state["next_eligible_at"])
            waiting = self.transition(project, batch_dir, "j2", "archived", job_dir=dir2, check=False)
            self.assertNotEqual(waiting.returncode, 0)
            self.assertIn("间隔", waiting.stderr)

            state["next_eligible_at"] = "2000-01-01T00:00:00+00:00"
            (batch_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            self.transition(project, batch_dir, "j2", "archived", job_dir=dir2)
            self.assertEqual(
                json.loads((dir2 / "meta.json").read_text(encoding="utf-8"))["status"], "archived"
            )

    def test_plan_integrity_resume_snapshot_and_malformed_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            plan_path = batch_dir / "plan.json"
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertIn("resume_snapshot", plan)
            self.assertTrue(plan["resume_snapshot"]["files"])

            bad_jobs_plan = json.loads(json.dumps(plan))
            bad_jobs_plan["jobs"] = ["oops"]
            plan_path.write_text(json.dumps(bad_jobs_plan, ensure_ascii=False, indent=2), encoding="utf-8")
            malformed = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(malformed.returncode, 0)
            malformed_payload = parse_json(malformed)
            self.assertFalse(malformed_payload["valid"])
            self.assertTrue(malformed_payload["errors"])

            bad_interval = json.loads(json.dumps(plan))
            bad_interval["interval_seconds"] = {"min": 0, "max": 0}
            plan_path.write_text(json.dumps(bad_interval, ensure_ascii=False, indent=2), encoding="utf-8")
            rejected_interval = self.approve(project, batch_dir, check=False)
            self.assertNotEqual(rejected_interval.returncode, 0)
            self.assertIn("拒绝批准", rejected_interval.stderr)

            plan["jobs"][0]["source_url"] = "file:///etc/passwd"
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
            rejected_url = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(rejected_url.returncode, 0)
            self.assertTrue(any("http(s)" in item for item in parse_json(rejected_url)["errors"]))

            plan["jobs"][0]["source_url"] = jobs[0]["source_url"]
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
            self.approve(project, batch_dir)

            tampered = json.loads(plan_path.read_text(encoding="utf-8"))
            tampered["jobs"][0]["title"] = "被篡改职位"
            plan_path.write_text(json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8")
            integrity_validation = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(integrity_validation.returncode, 0)
            self.assertTrue(any("批准后" in item for item in parse_json(integrity_validation)["errors"]))
            next_tampered = run_script(
                "batch.py", "next", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(next_tampered.returncode, 0)
            self.assertIn("批准后", next_tampered.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)
            version_dir = next((project / "简历").iterdir())
            html_path = version_dir / "resume.html"
            original_html = html_path.read_text(encoding="utf-8")
            html_path.write_text(original_html + "\n修改\n", encoding="utf-8")
            changed = run_script(
                "batch.py", "next", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn("内容与批次创建时不一致", changed.stderr)
            html_path.write_text(original_html, encoding="utf-8")
            restored = run_script("batch.py", "next", "--project", str(project), "--batch", str(batch_dir))
            self.assertEqual(parse_json(restored)["action"], "submit_next")

    def test_resume_export_freshness_latest_version_and_boss_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            version_dir = next((project / "简历").iterdir())
            html = version_dir / "resume.html"
            pdf = version_dir / "resume.pdf"
            png = version_dir / "resume.png"
            html_time = html.stat().st_mtime
            os.utime(pdf, (html_time - 30, html_time - 30))
            stale_pdf = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(stale_pdf.returncode, 0)
            self.assertTrue(any("resume.pdf" in item for item in parse_json(stale_pdf)["errors"]))

            os.utime(pdf, (html_time + 5, html_time + 5))
            old_jpg = version_dir / "resume.jpg"
            old_jpg.write_bytes(b"\xff\xd8\xff\xd9")
            os.utime(old_jpg, (html_time - 10, html_time - 10))
            stale_multi = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(stale_multi.returncode, 0)
            self.assertTrue(any("resume.jpg" in item for item in parse_json(stale_multi)["errors"]))
            old_jpg.unlink()

            second = parse_json(
                run_script("resume.py", "new", "--project", str(project), "--reason", "换方向", "--date", "2026-01-03")
            )
            old_batch_validate = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertTrue(parse_json(old_batch_validate)["valid"])
            archived_rejected = self.create_batch(
                project, jobs, version="v001", name="归档版本", check=False
            )
            self.assertNotEqual(archived_rejected.returncode, 0)
            self.assertIn("最新 active", archived_rejected.stderr)
            self.assertFalse((Path(second["dir"]) / "resume.pdf").exists())

        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            boss_jobs = self.sample_jobs()[:1]
            boss_jobs[0]["platform"] = "招聘网站"
            boss_jobs[0]["source_url"] = "https://www.zhipin.com/job_detail/123"
            rejected = self.create_batch(project, boss_jobs, name="zhipin", check=False)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("greeting_and_resume", rejected.stderr)
            boss_jobs[0]["action"] = "greeting_and_resume"
            boss_jobs[0]["greeting"] = "您好，我有后端项目经验，期待沟通。"
            accepted = parse_json(self.create_batch(project, boss_jobs, name="zhipin-ok"))
            self.assertFalse(accepted["approved"])

    def test_resume_new_backup_path_and_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            version_dir = next((project / "简历").iterdir())
            meta_path = version_dir / "meta.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["version"] = "../../escape"
            meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            backup = parse_json(
                run_script("resume.py", "backup", "--project", str(project), "--summary", "测试备份")
            )
            backup_dir = Path(backup["backup_dir"]).resolve()
            expected_root = (project / ".egg-work" / "backups" / "resume" / "v001").resolve()
            self.assertTrue(backup_dir.is_relative_to(expected_root))
            self.assertFalse((project.parent / "escape").exists())

            second = parse_json(
                run_script(
                    "resume.py",
                    "new",
                    "--project",
                    str(project),
                    "--reason",
                    "换方向",
                    "--date",
                    "2026-01-03",
                    "--target-role",
                    "数据分析",
                    "--template",
                    "简洁",
                )
            )
            v002 = Path(second["dir"])
            self.assertFalse((v002 / "resume.pdf").exists())
            self.assertFalse((v002 / "resume.png").exists())
            meta_v002 = json.loads((v002 / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta_v002["target_role"], "数据分析")
            self.assertEqual(meta_v002["template"], "简洁")

    def test_init_marker_cleanup_and_skill_version_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "markers"
            project.mkdir()
            (project / "AGENTS.md").write_text(
                "# Custom\n\n<!-- egg-work-skill:end -->\n\n保留说明\n", encoding="utf-8"
            )
            run_script("init_project.py", "init", "--project", str(project))
            run_script("init_project.py", "init", "--project", str(project))
            agents = (project / "AGENTS.md").read_text(encoding="utf-8")
            self.assertEqual(agents.count("<!-- egg-work-skill:begin -->"), 1)
            self.assertEqual(agents.count("<!-- egg-work-skill:end -->"), 1)
            self.assertIn("# Custom", agents)
            self.assertIn("保留说明", agents)
            self.assertTrue((project / "学习资料" / "index.md").is_file())

            config_path = project / ".egg-work" / "config.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["skill_version"] = "0.0.0"
            config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
            local_skill = project / ".agents" / "skills" / "egg-work-skill" / "SKILL.md"
            local_skill.write_text("本地旧副本\n", encoding="utf-8")
            run_script("init_project.py", "init", "--project", str(project))
            kept = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(kept["skill_version"], "0.0.0")
            run_script("init_project.py", "init", "--project", str(project), "--update-skill")
            updated = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(updated["skill_version"], "0.1.0")
            self.assertEqual(local_skill.read_text(encoding="utf-8"), (ROOT / "SKILL.md").read_text(encoding="utf-8"))

    def test_browser_doctor_protocol_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            lines = [
                "ok    daemon running                   pid 1 at ws://127.0.0.1:52800",
                "warn  protocol compatible              incompatible",
                "ok    extension connected              1 browser(s) connected",
            ]
            if os.name == "nt":
                path = directory / "fake-bsk.cmd"
                path.write_text("@echo off\r\n" + "".join(f"@echo {line}\r\n" for line in lines), encoding="utf-8")
            else:
                path = directory / "fake-bsk"
                quoted = " ".join(f"'{line}'" for line in lines)
                path.write_text(f"#!/bin/sh\nprintf '%s\\n' {quoted}\n", encoding="utf-8")
                path.chmod(0o755)
            bad_protocol = run_script("browser_doctor.py", "check", "--bsk", str(path), check=False)
            self.assertNotEqual(bad_protocol.returncode, 0)
            payload = parse_json(bad_protocol)
            self.assertFalse(payload["ok"])
            self.assertFalse(payload["protocol_ok"])

            good_lines = [
                "ok    daemon running                   pid 1 at ws://127.0.0.1:52800",
                "ok    protocol compatible              daemon protocol 2.1",
                "ok    extension connected              1 browser(s) connected",
            ]
            if os.name == "nt":
                exit_path = directory / "exit-bsk.cmd"
                exit_path.write_text(
                    "@echo off\r\n" + "".join(f"@echo {line}\r\n" for line in good_lines) + "exit /b 3\r\n",
                    encoding="utf-8",
                )
            else:
                exit_path = directory / "exit-bsk"
                quoted = " ".join(f"'{line}'" for line in good_lines)
                exit_path.write_text(f"#!/bin/sh\nprintf '%s\\n' {quoted}\nexit 3\n", encoding="utf-8")
                exit_path.chmod(0o755)
            nonzero = run_script("browser_doctor.py", "check", "--bsk", str(exit_path), check=False)
            self.assertNotEqual(nonzero.returncode, 0)
            self.assertTrue(any("退出码" in item for item in parse_json(nonzero)["fails"]))

    def test_upstream_shared_resources_and_untrusted_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "upstream"
            run_script("init_project.py", "init", "--project", str(project))
            skills_root = project / ".agents" / "skills"
            for name in TestUpstream.ASU_SKILLS:
                directory = skills_root / name
                directory.mkdir(parents=True, exist_ok=True)
                (directory / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
            agents_root = project / ".agents"
            for shared in ("assets", "references", "scripts"):
                shared_dir = agents_root / shared
                shared_dir.mkdir(parents=True, exist_ok=True)
                (shared_dir / "shared.txt").write_text(f"{shared}\n", encoding="utf-8")
            (agents_root / ".asu-skills-install.json").write_text("{}", encoding="utf-8")
            browser = skills_root / "browser-skill"
            (browser / "references").mkdir(parents=True, exist_ok=True)
            (browser / "SKILL.md").write_text("# browser-skill\n", encoding="utf-8")
            (browser / "references" / "cooperation.md").write_text("# coop\n", encoding="utf-8")

            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            if os.name == "nt":
                node = bin_dir / "node.cmd"
                node.write_text("@echo off\r\n@echo v24.22.3\r\n", encoding="utf-8")
                bsk = bin_dir / "bsk.cmd"
                bsk.write_text("@echo off\r\n@echo bsk 1.2.3\r\n", encoding="utf-8")
            else:
                node = bin_dir / "node"
                node.write_text("#!/bin/sh\necho v24.22.3\n", encoding="utf-8")
                node.chmod(0o755)
                bsk = bin_dir / "bsk"
                bsk.write_text("#!/bin/sh\necho bsk 1.2.3\n", encoding="utf-8")
                bsk.chmod(0o755)
            env = {"PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
            for component, version in (("asu_skills", "0.4.0"), ("browser_skill", "0.5.0")):
                run_script(
                    "upstream.py", "record", "--project", str(project),
                    "--component", component, "--version", version, env=env,
                )
            run_script(
                "upstream.py", "record", "--project", str(project),
                "--component", "bsk_cli", "--version", "1.2.3", "--path", str(bsk), env=env,
            )
            checked = run_script("upstream.py", "check", "--project", str(project), env=env)
            self.assertTrue(parse_json(checked)["ok"])
            backup = parse_json(
                run_script("upstream.py", "backup", "--project", str(project), "--component", "asu_skills", env=env)
            )
            backup_dir = Path(backup["backup_dir"])
            self.assertTrue((backup_dir / "assets" / "shared.txt").is_file())
            self.assertTrue((backup_dir / ".asu-skills-install.json").is_file())

            (agents_root / "assets" / "shared.txt").write_text("changed\n", encoding="utf-8")
            drifted = run_script("upstream.py", "check", "--project", str(project), check=False, env=env)
            self.assertNotEqual(drifted.returncode, 0)
            self.assertTrue(any("asu_skills" in item for item in parse_json(drifted)["problems"]))

            (agents_root / "references" / "shared.txt").unlink()
            (agents_root / "references").rmdir()
            missing = run_script("upstream.py", "check", "--project", str(project), check=False, env=env)
            self.assertNotEqual(missing.returncode, 0)
            self.assertTrue(any(".agents/references" in item for item in parse_json(missing)["problems"]))

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "untrusted"
            run_script("init_project.py", "init", "--project", str(project))
            marker = Path(tmp) / "executed.txt"
            if os.name == "nt":
                fake = project / "bsk.cmd"
                fake.write_text(f"@echo off\r\necho executed>\"{marker}\"\r\n@echo bsk 9.9.9\r\n", encoding="utf-8")
            else:
                fake = project / "bsk"
                fake.write_text(f"#!/bin/sh\necho executed > '{marker}'\necho bsk 9.9.9\n", encoding="utf-8")
                fake.chmod(0o755)
            manifest = {
                "schema_version": 1,
                "components": {"bsk_cli": {"version": "9.9.9", "path": str(fake)}},
            }
            (project / ".egg-work" / "upstream.json").write_text(
                json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
            )
            empty_bin = Path(tmp) / "empty-bin"
            empty_bin.mkdir()
            result = run_script(
                "upstream.py", "check", "--project", str(project), check=False,
                env={"PATH": str(empty_bin)},
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(marker.exists())
            self.assertTrue(any("未找到 bsk" in item for item in parse_json(result)["problems"]))

    def test_directory_boundaries_and_resume_backup_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            external = Path(tmp) / "external"
            external.mkdir()
            (external / "plan.json").write_text("{}", encoding="utf-8")
            (external / "state.json").write_text("{}", encoding="utf-8")
            rejected = run_script(
                "batch.py", "validate", "--project", str(project), "--batch", str(external), check=False
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("投递/批次", rejected.stderr)

            job = self.sample_jobs()[0]
            jd = project / "jd.md"
            jd.write_text("# JD\n", encoding="utf-8")
            bad_url = run_script(
                "job.py",
                "create",
                "--project",
                str(project),
                "--company",
                job["company"],
                "--title",
                job["title"],
                "--url",
                "javascript:alert(1)",
                "--platform",
                "local",
                "--date",
                "2026-01-02",
                "--jd-file",
                str(jd),
                "--resume-version",
                "v001",
                check=False,
            )
            self.assertNotEqual(bad_url.returncode, 0)
            self.assertIn("http(s)", bad_url.stderr)

    def test_two_risk_pauses_stop_batch_and_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)
            archived = parse_json(self.archive_job(project, batch_dir.name, jobs[0]))
            job_dir = Path(archived["job_dir"])

            self.transition(project, batch_dir, "j1", "risk_paused", note="风控：验证码")
            self.transition(project, batch_dir, "j1", "archived", job_dir=job_dir)
            self.transition(project, batch_dir, "j1", "filling")
            self.transition(project, batch_dir, "j1", "risk_paused", note="风控：滑块")

            state = json.loads((batch_dir / "state.json").read_text(encoding="utf-8"))
            self.assertTrue(state["stopped"])
            self.assertEqual(len(state["risk_events"]), 2)
            blocked_next = run_script(
                "batch.py", "next", "--project", str(project), "--batch", str(batch_dir), check=False
            )
            self.assertNotEqual(blocked_next.returncode, 0)
            self.assertIn("两次风控", blocked_next.stderr)
            blocked_transition = self.transition(project, batch_dir, "j1", "filling", check=False)
            self.assertNotEqual(blocked_transition.returncode, 0)
            self.assertIn("两次风控", blocked_transition.stderr)

            reopened = parse_json(
                run_script(
                    "batch.py",
                    "reopen",
                    "--project",
                    str(project),
                    "--batch",
                    str(batch_dir),
                    "--statement",
                    "用户确认继续投递",
                )
            )
            self.assertFalse(reopened["stopped"])
            after = json.loads((batch_dir / "state.json").read_text(encoding="utf-8"))
            self.assertFalse(after["stopped"])
            self.assertEqual(after["risk_events"], [])
            self.transition(project, batch_dir, "j1", "filling")

    def test_evidence_note_and_summary_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            evidence = (
                "cookie=abc123 验证码：456789 手机 13800138000 "
                "邮箱 tester@example.com Bearer secret.token.value " + "x" * 600
            )
            run_script(
                "init_project.py",
                "record",
                "--project",
                str(project),
                "--step",
                "browser_cli",
                "--status",
                "passed",
                "--evidence",
                evidence,
            )
            config = json.loads((project / ".egg-work" / "config.json").read_text(encoding="utf-8"))
            stored = config["steps"]["browser_cli"]["evidence"]
            for leaked in ("abc123", "456789", "13800138000", "tester@example.com", "secret.token.value"):
                self.assertNotIn(leaked, stored)
            self.assertIn("[REDACTED]", stored)
            self.assertIn("[PHONE]", stored)
            self.assertIn("[EMAIL]", stored)
            self.assertLessEqual(len(stored), 500)

            run_script("resume.py", "backup", "--project", str(project), "--summary", "token=mysecret")
            version_dir = next((project / "简历").iterdir())
            change_log = (version_dir / "变更记录.md").read_text(encoding="utf-8")
            self.assertNotIn("mysecret", change_log)
            self.assertIn("[REDACTED]", change_log)

            jobs = self.sample_jobs()
            created = parse_json(self.create_batch(project, jobs))
            batch_dir = Path(created["batch_dir"])
            self.approve(project, batch_dir)
            self.transition(project, batch_dir, "j1", "risk_paused", note="token=note-secret")
            state = json.loads((batch_dir / "state.json").read_text(encoding="utf-8"))
            self.assertNotIn("note-secret", state["jobs"]["j1"]["note"])
            self.assertNotIn("note-secret", state["risk_events"][0]["note"])
            self.assertIn("[REDACTED]", state["jobs"]["j1"]["note"])

    def test_symlink_in_resume_version_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.make_project(tmp)
            version_dir = next((project / "简历").iterdir())
            outside = Path(tmp) / "outside-dir"
            outside.mkdir()
            (outside / "secret.txt").write_text("secret\n", encoding="utf-8")
            link = version_dir / "linked-dir"
            try:
                os.symlink(outside, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                if os.name != "nt":
                    self.skipTest("当前环境无法创建符号链接")
                result = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                    capture_output=True,
                )
                if result.returncode != 0:
                    self.skipTest("当前环境无法创建符号链接或目录联接")
            backup = run_script(
                "resume.py", "backup", "--project", str(project), "--summary", "测试链接", check=False
            )
            self.assertNotEqual(backup.returncode, 0)
            self.assertIn("符号链接", backup.stderr)
            new_version = run_script(
                "resume.py", "new", "--project", str(project), "--reason", "测试链接", "--date", "2026-01-03", check=False
            )
            self.assertNotEqual(new_version.returncode, 0)
            self.assertIn("符号链接", new_version.stderr)


if __name__ == "__main__":
    unittest.main()
