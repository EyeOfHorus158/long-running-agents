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
    ...


def brief_mtime(data_dir: Path, client_id: str, task_id: str) -> float | None:
    """Return the task brief's modification time, which the brief check compares at wake end.

    Args:
        data_dir: the data directory (`var`).
        client_id: the client.
        task_id: the task.

    Returns:
        float | None: the mtime, or None when the file does not exist.
    """
    ...


def read_briefs(data_dir: Path, client_id: str, task_id: str) -> tuple[str, str]:
    """Read both brief files for the wake message's BRIEFS block (Spike 0 d).

    Args:
        data_dir: the data directory (`var`).
        client_id: the client.
        task_id: the task.

    Returns:
        tuple[str, str]: (client brief text, task brief text); a missing file reads as "".
    """
    ...


def initial_briefs(client_name: str, task_title: str, reference_code: str) -> tuple[str, str]:
    """Return the starting text of the client brief and the task brief, written by `tasks.create`.

    Args:
        client_name: the client's name, for the client brief heading.
        task_title: the CMS task title, for the task brief heading.
        reference_code: the task's reference code.

    Returns:
        tuple[str, str]: (client brief text, task brief text).
    """
    ...
