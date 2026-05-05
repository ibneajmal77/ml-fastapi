from __future__ import annotations

import re
from dataclasses import dataclass
from statistics import mean

from app.config import Settings
from app.schemas import ChunkingSummary


@dataclass
class ChunkDraft:
    chunk_level: str
    chunk_index: int
    text: str
    start_char: int
    end_char: int
    strategy: str
    metadata: dict[str, str]
    parent_index: int | None = None


@dataclass
class ChunkingResult:
    strategy: str
    parents: list[ChunkDraft]
    children: list[ChunkDraft]

    def summary(self) -> ChunkingSummary:
        child_lengths = [len(item.text) for item in self.children]
        return ChunkingSummary(
            strategy=self.strategy,
            parent_chunk_count=len(self.parents),
            child_chunk_count=len(self.children),
            avg_child_chars=int(mean(child_lengths)) if child_lengths else 0,
        )


class Chunker:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def chunk(self, text: str, strategy: str | None = None) -> ChunkingResult:
        strategy_name = strategy or self._settings.chunking_strategy
        if strategy_name == "semantic":
            parents = self._semantic_chunks(
                text,
                window=self._settings.semantic_sentence_window,
                size_hint=self._settings.parent_chunk_size,
            )
        else:
            parents = self._recursive_chunks(
                text,
                chunk_size=self._settings.parent_chunk_size,
                overlap=self._settings.parent_chunk_overlap,
                strategy=strategy_name,
            )

        child_chunks: list[ChunkDraft] = []
        for parent_idx, parent in enumerate(parents):
            slices = self._recursive_chunks(
                parent.text,
                chunk_size=self._settings.child_chunk_size,
                overlap=self._settings.child_chunk_overlap,
                strategy=f"{strategy_name}_child",
                start_offset=parent.start_char,
            )
            for child_idx, child in enumerate(slices):
                child.chunk_index = child_idx
                child.parent_index = parent_idx
                child.metadata["parent_chunk_index"] = str(parent_idx)
                child_chunks.append(child)

        if len(child_chunks) > self._settings.max_chunks_per_document:
            child_chunks = child_chunks[: self._settings.max_chunks_per_document]

        return ChunkingResult(strategy=strategy_name, parents=parents, children=child_chunks)

    def _semantic_chunks(self, text: str, *, window: int, size_hint: int) -> list[ChunkDraft]:
        sentences = [item.strip() for item in re.split(r"(?<=[.!?])\s+", text) if item.strip()]
        if not sentences:
            return []

        chunks: list[ChunkDraft] = []
        cursor = 0
        buffer: list[str] = []
        start_idx = 0
        chunk_index = 0
        for sentence in sentences:
            candidate = " ".join(buffer + [sentence]).strip()
            if buffer and (len(candidate) > size_hint or len(buffer) >= window):
                chunk_text = " ".join(buffer).strip()
                end_idx = start_idx + len(chunk_text)
                chunks.append(
                    ChunkDraft(
                        chunk_level="parent",
                        chunk_index=chunk_index,
                        text=chunk_text,
                        start_char=start_idx,
                        end_char=end_idx,
                        strategy="semantic",
                        metadata={"sentence_window": str(window)},
                    )
                )
                chunk_index += 1
                cursor = end_idx
                buffer = [sentence]
                start_idx = self._find_from(text, sentence, cursor)
            else:
                if not buffer:
                    start_idx = self._find_from(text, sentence, cursor)
                buffer.append(sentence)
        if buffer:
            chunk_text = " ".join(buffer).strip()
            end_idx = start_idx + len(chunk_text)
            chunks.append(
                ChunkDraft(
                    chunk_level="parent",
                    chunk_index=chunk_index,
                    text=chunk_text,
                    start_char=start_idx,
                    end_char=end_idx,
                    strategy="semantic",
                    metadata={"sentence_window": str(window)},
                )
            )
        return chunks

    def _recursive_chunks(
        self,
        text: str,
        *,
        chunk_size: int,
        overlap: int,
        strategy: str,
        start_offset: int = 0,
    ) -> list[ChunkDraft]:
        normalized = text.strip()
        if not normalized:
            return []

        chunks: list[ChunkDraft] = []
        current_start = 0
        chunk_index = 0
        while current_start < len(normalized):
            current_end = min(current_start + chunk_size, len(normalized))
            if current_end < len(normalized):
                split_at = self._best_split(normalized, current_start, current_end)
                if split_at > current_start:
                    current_end = split_at
            chunk_text = normalized[current_start:current_end].strip()
            if not chunk_text:
                break
            actual_start = self._find_from(normalized, chunk_text, current_start)
            absolute_start = start_offset + actual_start
            absolute_end = absolute_start + len(chunk_text)
            chunks.append(
                ChunkDraft(
                    chunk_level="parent",
                    chunk_index=chunk_index,
                    text=chunk_text,
                    start_char=absolute_start,
                    end_char=absolute_end,
                    strategy=strategy,
                    metadata={},
                )
            )
            if current_end >= len(normalized):
                break
            current_start = max(current_end - overlap, current_start + 1)
            chunk_index += 1
        return chunks

    def _best_split(self, text: str, start: int, end: int) -> int:
        separators = ["\n\n", "\n", ". ", "; ", ", ", " "]
        window = text[start:end]
        for separator in separators:
            idx = window.rfind(separator)
            if idx > int(len(window) * 0.5):
                return start + idx + len(separator)
        return end

    def _find_from(self, text: str, needle: str, start: int) -> int:
        idx = text.find(needle, start)
        return idx if idx >= 0 else start
