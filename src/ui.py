"""The Streamlit UI: an HTTP client of the API, never a decider of approvals (decision 37).

Clock controls first, then the board by status with outcome badges, the task page (CMS thread with
a staff reply box, timeline with trace ids, progress, brief, outcome), the triage list and a
new-task form. Staff replies go through the stub CMS routes, exactly as a person in the CMS would.

Run: `uv run streamlit run src/ui.py` (binds 127.0.0.1 through `.streamlit/config.toml`).
"""

from typing import Any


def api_get(path: str, **params: Any) -> Any:
    """GET a JSON resource from `API_BASE_URL`.

    Args:
        path: the route, such as "/tasks".
        **params: query parameters.

    Returns:
        Any: the decoded JSON.
    """
    ...


def api_post(path: str, body: dict[str, Any]) -> Any:
    """POST JSON to `API_BASE_URL`.

    Args:
        path: the route, such as "/clock/advance".
        body: the JSON body.

    Returns:
        Any: the decoded JSON.
    """
    ...


def render_clock() -> None:
    """Show the simulated time and buttons that advance it by an hour, a day or a business week."""
    ...


def render_board() -> None:
    """Show tasks grouped by status, each with its outcome badge and a link to its page."""
    ...


def render_task_page(task_id: str) -> None:
    """Show one task: CMS thread and reply box, timeline with trace ids, progress, brief and outcome.

    Args:
        task_id: the task to show.
    """
    ...


def render_triage() -> None:
    """Show inbound messages no task could be matched to."""
    ...


def render_new_task_form() -> None:
    """Create a CMS task as staff would, through the stub CMS route."""
    ...


def main() -> None:
    """Lay out the page: clock first, then the board or the selected task, triage and the form."""
    ...


if __name__ == "__main__":
    main()
