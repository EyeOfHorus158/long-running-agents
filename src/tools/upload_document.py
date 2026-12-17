"""`upload_document`: upload a checked records document to the firm's CMS folder."""

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from src.models.tasks import TaskContext
from src.services import documents

UPLOAD_DOCUMENT_DESCRIPTION = (
    "Upload a received records document into the firm's CMS folder for this matter. Code re-checks the patient's "
    "identity against the CMS and refuses a document that does not match. Upload each matching records document "
    "once; a document already uploaded is not uploaded twice."
)


class UploadDocumentInput(BaseModel):
    """Arguments of `upload_document`."""

    doc_id: str = Field(description='The document id shown under CASE, such as "doc_3f9a6c01d2e4b5a7".')
    folder_key: str = Field(description="One of the firm's folder keys listed under ALLOWED NOW.")


@tool(description=UPLOAD_DOCUMENT_DESCRIPTION, args_schema=UploadDocumentInput)
async def upload_document(doc_id: str, folder_key: str, runtime: ToolRuntime[TaskContext]) -> str:
    """Upload through `documents.upload`; guards raise `GuardError`."""
    cms_document_id = await documents.upload(runtime.context, doc_id, folder_key)
    return f"Done: uploaded {doc_id} to the CMS (document {cms_document_id})."
