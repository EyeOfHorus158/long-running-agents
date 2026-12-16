"""The playbook registry: one entry per use case, looked up by playbook id.

`src/playbooks` imports only `models`, `helpers` and `config`. The base class lives in `base.py`
so that playbook modules and this registry do not import each other.
"""

from src.playbooks.base import Playbook, load_config
from src.playbooks.medical_records import MedicalRecords

__all__ = ["PLAYBOOKS", "Playbook", "get_playbook", "load_config"]

PLAYBOOKS: dict[str, Playbook] = {"medical_records": MedicalRecords(load_config("medical-records"))}


def get_playbook(playbook_id: str) -> Playbook:
    """Return the registered playbook.

    Args:
        playbook_id: the id stored on the task and named in the firm config.

    Returns:
        Playbook: the registered instance.

    Raises:
        KeyError: when no playbook has this id; firm configs are checked against the registry at seed time.
    """
    try:
        return PLAYBOOKS[playbook_id]
    except KeyError:
        raise KeyError(f"no playbook {playbook_id!r}; registered: {sorted(PLAYBOOKS)}") from None
