"""`upload_document`: upload a checked records document to the firm's CMS folder."""

from langchain.tools import ToolRuntime, tool

from src.models.tasks import TaskContext


@tool
async def upload_document(doc_id: str, folder_key: str, runtime: ToolRuntime[TaskContext]) -> str:
    """Upload a received records document to the CMS. Code refuses any document whose identity
    check failed.

    Args:
        doc_id: the document id shown under CASE, such as "doc_3f9a6c01d2e4b5a7".
        folder_key: the firm folder to use, such as "medical_records".
    """
    ...
