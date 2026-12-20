"""One command for every checkpoint check (decision 74).

Runs the import check, `ruff check`, `ruff format --check`, `mypy` (strict), `radon cc -n D` (which must
print nothing), the 200-line cap on every Python file under `src`, `integrations` and `scripts`, and a parse of
every SKILL.md frontmatter (decision 85: DeepAgents drops a skill with invalid frontmatter without an error),
and a scan of `src/agents` for sub-agent specs without a `tools` key (decision 95: such a spec inherits every
case-agent tool). Prints PASS or FAIL per check, with the output of each failure, and exits non-zero on any failure.

Run from the repository root: `uv run python scripts/check.py`.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
LINE_CAP = 200
LINE_CAP_DIRS = ("src", "integrations", "scripts")
SKILLS_DIR = REPO_ROOT / "skills"
SKILL_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
AGENTS_DIR = REPO_ROOT / "src" / "agents"

COMMANDS: dict[str, list[str]] = {
    "import": ["uv", "run", "python", "-c", "import src.main, integrations.base"],
    "ruff check": ["uv", "run", "ruff", "check"],
    "ruff format": ["uv", "run", "ruff", "format", "--check"],
    "mypy": ["uv", "run", "mypy"],
    "radon": ["uvx", "radon", "cc", "-s", "-n", "D", "src", "integrations"],
}
"""Each check's command. `radon` also fails when it prints anything: any output is a grade D or worse."""


def run_command(name: str, command: list[str]) -> tuple[bool, str]:
    """Run one check command from the repository root.

    Args:
        name: the check's name; `radon` passes only when it prints nothing.
        command: the command and its arguments.

    Returns:
        tuple[bool, str]: whether the check passed, and its combined output.
    """
    result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    output = (result.stdout + result.stderr).strip()
    passed = result.returncode == 0 and not (name == "radon" and result.stdout.strip())
    return passed, output


def over_line_cap() -> list[str]:
    """List the Python files longer than `LINE_CAP` lines.

    Returns:
        list[str]: "path: N lines" for each file over the cap, empty when all fit.
    """
    found = []
    for folder in LINE_CAP_DIRS:
        for path in sorted((REPO_ROOT / folder).rglob("*.py")):
            count = len(path.read_text(encoding="utf-8").splitlines())
            if count > LINE_CAP:
                found.append(f"{path.relative_to(REPO_ROOT).as_posix()}: {count} lines")
    return found


def skill_frontmatter_errors() -> list[str]:
    """List every SKILL.md whose frontmatter would not load.

    Each needs YAML frontmatter with `name` and `description`. A playbook skill (loaded by DeepAgents) also
    needs a name equal to its folder in lowercase letters, digits and single hyphens (decision 62); sub-agent
    files are read as system prompts, so their folders keep underscores.

    Returns:
        list[str]: "path: problem" for each bad file, empty when all load.
    """
    errors = []
    for path in sorted(SKILLS_DIR.rglob("SKILL.md")):
        where = path.relative_to(REPO_ROOT).as_posix()
        parts = path.read_text(encoding="utf-8").split("---", 2)
        if len(parts) < 3 or parts[0].strip():
            errors.append(f"{where}: no frontmatter between --- lines")
            continue
        try:
            meta = yaml.safe_load(parts[1])
        except yaml.YAMLError as exc:
            errors.append(f"{where}: frontmatter is not valid YAML ({str(exc).splitlines()[0]})")
            continue
        if not isinstance(meta, dict) or not meta.get("name") or not meta.get("description"):
            errors.append(f"{where}: frontmatter needs a name and a description")
            continue
        playbook = path.parent.parent.name == "playbooks"
        if playbook and (meta["name"] != path.parent.name or not SKILL_NAME.match(str(meta["name"]))):
            errors.append(f"{where}: name must equal its folder, in lowercase letters, digits and single hyphens")
    return errors


def subagent_tools_errors() -> list[str]:
    """List every sub-agent spec in `src/agents` that has no `tools` key.

    A spec is a dict literal with a `system_prompt` key. DeepAgents gives a spec without `tools` every tool of
    the main agent, so a browser sub-agent could call `submit_task` (decision 94); `tools: []` is how a spec
    whose tools come from middleware says so.
    """
    errors = []
    for path in sorted(AGENTS_DIR.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Dict):
                continue
            keys = {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
            if "system_prompt" in keys and "tools" not in keys:
                errors.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno}: sub-agent spec has no 'tools' key")
    return errors


def main() -> int:
    """Run every check and print a line per check.

    Returns:
        int: 0 when every check passed, else 1.
    """
    failures = 0
    for name, command in COMMANDS.items():
        passed, output = run_command(name, command)
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            failures += 1
            print(output or "(no output)")
    long_files = over_line_cap()
    print(f"{'PASS' if not long_files else 'FAIL'}  line cap ({LINE_CAP})")
    for line in long_files:
        print(f"  {line}")
    failures += bool(long_files)
    bad_skills = skill_frontmatter_errors()
    print(f"{'PASS' if not bad_skills else 'FAIL'}  skill frontmatter")
    for line in bad_skills:
        print(f"  {line}")
    failures += bool(bad_skills)
    open_specs = subagent_tools_errors()
    print(f"{'PASS' if not open_specs else 'FAIL'}  sub-agent tools")
    for line in open_specs:
        print(f"  {line}")
    failures += bool(open_specs)
    print(f"\n{'all checks passed' if not failures else f'{failures} check(s) failed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
