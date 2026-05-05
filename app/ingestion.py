from hashlib import sha1

from app.llm import AzureOpenAIService
from app.retrieval import RetrievalIndex
from app.schemas import DocumentChunk, DocumentIngestRequest


class DocumentIngestionService:
    def __init__(self, llm: AzureOpenAIService, retrieval: RetrievalIndex) -> None:
        self.llm = llm
        self.retrieval = retrieval

    async def ingest(self, tenant_id: str, request: DocumentIngestRequest) -> int:
        chunks = self._chunk_document(request)
        embeddings = [await self.llm.embed_text(chunk.content) for chunk in chunks]
        await self.retrieval.add_chunks(tenant_id, chunks, embeddings)
        return len(chunks)

    def _chunk_document(self, request: DocumentIngestRequest) -> list[DocumentChunk]:
        paragraphs = [part.strip() for part in request.content.split("\n\n") if part.strip()]
        chunks: list[DocumentChunk] = []
        for index, paragraph in enumerate(paragraphs, start=1):
            chunk_id = sha1(f"{request.document_id}:{index}".encode("utf-8")).hexdigest()[:12]
            chunks.append(
                DocumentChunk(
                    document_id=request.document_id,
                    chunk_id=chunk_id,
                    title=request.title,
                    content=paragraph,
                    source=request.source,
                    tags=request.tags,
                    allowed_principals=request.allowed_principals,
                )
            )
        return chunks
