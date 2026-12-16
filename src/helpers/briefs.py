"""Brief file paths and starting templates (decision 19: a folder per client, a file per task).

The agent sees the briefs under the `/memory/` route; on disk they live under `var/memory/`.
"""

from pathlib import Path


def brief_paths(client_id: str, task_id: str) -> tuple[str, str]:
    """Return the agent-facing paths of the client brief and the task brief.

    Args:
        client_id: the client.
        task_id: the task.

    Returns:
        tuple[str, str]: ("/memory/clients/<cid>/client.md", "/memory/clients/<cid>/tasks/<tid>.md").
    """
    return f"/memory/clients/{client_id}/client.md", f"/memory/clients/{client_id}/tasks/{task_id}.md"


def brief_files(data_dir: Path, client_id: str, task_id: str) -> tuple[Path, Path]:
    """Return the on-disk paths of the two briefs under `data_dir/memory/`.

    Args:
        data_dir: the data directory (`var`).
        client_id: the client.
        task_id: the task.

    Returns:
        tuple[Path, Path]: (client brief file, task brief file).
    """
    client_dir = data_dir / "memory" / "clients" / client_id
    return client_dir / "client.md", client_dir / "tasks" / f"{task_id}.md"


def brief_mtime(data_dir: Path, client_id: str, task_id: str) -> float | None:
    """Return the task brief's modification time, which the brief check compares at wake end.

    Args:
        data_dir: the data directory (`var`).
        client_id: the client.
        task_id: the task.

    Returns:
        float | None: the mtime, or None when the file does not exist.
    """
    task_file = brief_files(data_dir, client_id, task_id)[1]
    return task_file.stat().st_mtime if task_file.exists() else None


def read_briefs(data_dir: Path, client_id: str, task_id: str) -> tuple[str, str]:
    """Read both brief files for the wake message's BRIEFS block (Spike 0 d).

    Args:
        data_dir: the data directory (`var`).
        client_id: the client.
        task_id: the task.

    Returns:
        tuple[str, str]: (client brief text, task brief text); a missing file reads as "".
    """
    client_file, task_file = brief_files(data_dir, client_id, task_id)
    return _read_or_empty(client_file), _read_or_empty(task_file)


def _read_or_empty(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def initial_briefs(client_name: str, task_label: str, reference_code: str) -> tuple[str, str]:
    """Return the starting text of the client brief and the task brief, written by `tasks.create`.

    Args:
        client_name: the client's name, for the client brief heading.
        task_label: what the task is, such as "medical_records with City General Hospital".
        reference_code: the task's reference code.

    Returns:
        tuple[str, str]: (client brief text, task brief text).
    """
    client = f"# Client brief: {client_name}\n\nFacts that matter across this client's tasks.\n"
    task = f"# Task brief: {task_label} ({reference_code})\n\nWhat was done, what was learned, what comes next.\n"
    return client, task


def write_initial_briefs(data_dir: Path, client_id: str, client_name: str, task_id: str, label: str, code: str) -> None:
    """Create the task brief, and the client brief when the client has none yet (sync file IO).

    Args:
        data_dir: the data directory (`var`).
        client_id: the client.
        client_name: the client's name.
        task_id: the new task.
        label: what the task is, for the brief heading.
        code: the task's reference code.
    """
    client_file, task_file = brief_files(data_dir, client_id, task_id)
    client_text, task_text = initial_briefs(client_name, label, code)
    task_file.parent.mkdir(parents=True, exist_ok=True)
    if not client_file.exists():
        client_file.write_text(client_text, encoding="utf-8")
    task_file.write_text(task_text, encoding="utf-8")
