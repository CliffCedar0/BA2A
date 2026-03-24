from pathlib import Path
import tempfile

from scripts.install_skills import install_skills


ROOT = Path(__file__).resolve().parents[1]


def test_runtime_and_developer_skills_exist_with_skill_files():
    required_paths = [
        ROOT / ".claude" / "skills" / "setup" / "SKILL.md",
        ROOT / ".claude" / "skills" / "customize" / "SKILL.md",
        ROOT / ".claude" / "skills" / "debug" / "SKILL.md",
        ROOT / "container" / "skills" / "battery-data-triage" / "SKILL.md",
        ROOT / "container" / "skills" / "perception-agent" / "SKILL.md",
        ROOT / "container" / "skills" / "computation-agent" / "SKILL.md",
        ROOT / "container" / "skills" / "audit-decision-agent" / "SKILL.md",
    ]

    for path in required_paths:
        assert path.exists(), f"Missing skill file: {path}"
        contents = path.read_text(encoding="utf-8")
        assert contents.startswith("---\nname:"), f"Missing frontmatter in {path}"


def test_example_task_document_covers_required_demo_prompts():
    task_doc = (ROOT / "ExampleTask" / "ExampleTask.md").read_text(encoding="utf-8")

    for phrase in [
        "Data Triage",
        "Single-Vehicle SOH Audit",
        "Batch Summary",
        "Disclosure Report",
        "Failure Explanation",
    ]:
        assert phrase in task_doc


def test_install_skills_copies_runtime_and_dev_skill_directories():
    with tempfile.TemporaryDirectory() as temp_dir:
        target = Path(temp_dir)
        install_skills(ROOT, target)

        assert (target / "dev" / "setup" / "SKILL.md").exists()
        assert (target / "runtime" / "battery-data-triage" / "SKILL.md").exists()
        assert (target / "runtime" / "perception-agent" / "SKILL.md").exists()
