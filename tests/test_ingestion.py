from app.ingestion import DocumentIngestionService
from app.schemas import DocumentIngestRequest


class FakeLlm:
    async def embed_text(self, text):
        return [0.1, 0.2, 0.3]


class FakeRetrieval:
    def __init__(self):
        self.calls = []

    async def add_chunks(self, tenant_id, chunks, embeddings):
        self.calls.append((tenant_id, chunks, embeddings))


def test_ingestion_chunks_paragraphs():
    service = DocumentIngestionService(FakeLlm(), FakeRetrieval())
    chunks = service._chunk_document(
        DocumentIngestRequest(
            document_id="doc1",
            title="Policy",
            content="First paragraph.\n\nSecond paragraph.",
        )
    )
    assert len(chunks) == 2
    assert chunks[0].document_id == "doc1"
