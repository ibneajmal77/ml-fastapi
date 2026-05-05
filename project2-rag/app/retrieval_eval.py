from __future__ import annotations

import json
import re
from pathlib import Path

from app.config import Settings
from app.generation import AnswerGenerationService
from app.metrics import (
    RAG_EVAL_ANSWER_RELEVANCE,
    RAG_EVAL_CONTEXT_PRECISION,
    RAG_EVAL_FAITHFULNESS,
    RAG_EVAL_PASS_RATE,
)
from app.retrieval import RetrievalService
from app.schemas import (
    AnswerGenerationRequest,
    RagEvalCase,
    RagEvalCaseResult,
    RagEvalSummary,
    RetrievalEvalCase,
    RetrievalEvalSummary,
    RetrievalHit,
    RetrievalRequest,
    RetrievalResponse,
)


class RagEvaluator:
    def __init__(
        self,
        settings: Settings,
        *,
        retrieval: RetrievalService | None = None,
        generation: AnswerGenerationService | None = None,
        retrieval_dataset_path: str | None = None,
        rag_dataset_path: str | None = None,
    ) -> None:
        self._settings = settings
        self._retrieval = retrieval
        self._generation = generation
        self._retrieval_dataset_path = retrieval_dataset_path or settings.retrieval_eval_dataset_path
        self._rag_dataset_path = rag_dataset_path or settings.rag_eval_dataset_path

    async def compare_baseline_vs_advanced(self) -> RetrievalEvalSummary:
        if self._retrieval is None:
            cases = self._load_retrieval_cases()
            case_count = len(cases)
            return RetrievalEvalSummary(
                baseline_hit_rate=0.0,
                advanced_hit_rate=0.0,
                baseline_avg_hits=0.0,
                advanced_avg_hits=0.0,
                case_count=case_count,
            )

        cases = self._load_retrieval_cases()
        baseline_hits = 0
        advanced_hits = 0
        baseline_total = 0
        advanced_total = 0

        for case in cases:
            baseline = await self._retrieval.search(
                RetrievalRequest(
                    tenant_id=case.tenant_id,
                    user_clearance=case.user_clearance,
                    user_departments=case.user_departments,
                    query=case.query,
                    mode=case.mode,
                    filters=case.filters,
                    use_multi_query=False,
                    use_hyde=False,
                )
            )
            advanced = await self._retrieval.search(
                RetrievalRequest(
                    tenant_id=case.tenant_id,
                    user_clearance=case.user_clearance,
                    user_departments=case.user_departments,
                    query=case.query,
                    mode=case.mode,
                    filters=case.filters,
                    use_multi_query=True,
                    use_hyde=True,
                )
            )

            baseline_ids = {str(hit.chunk_id) for hit in baseline.hits}
            advanced_ids = {str(hit.chunk_id) for hit in advanced.hits}
            expected = {str(chunk_id) for chunk_id in case.expected_chunk_ids}

            if baseline_ids & expected:
                baseline_hits += 1
            if advanced_ids & expected:
                advanced_hits += 1
            baseline_total += len(baseline.hits)
            advanced_total += len(advanced.hits)

        case_count = len(cases)
        if case_count == 0:
            return RetrievalEvalSummary(
                baseline_hit_rate=0.0,
                advanced_hit_rate=0.0,
                baseline_avg_hits=0.0,
                advanced_avg_hits=0.0,
                case_count=0,
            )
        return RetrievalEvalSummary(
            baseline_hit_rate=baseline_hits / case_count,
            advanced_hit_rate=advanced_hits / case_count,
            baseline_avg_hits=baseline_total / case_count,
            advanced_avg_hits=advanced_total / case_count,
            case_count=case_count,
        )

    async def evaluate_rag(self) -> RagEvalSummary:
        cases = self._load_rag_cases()
        results: list[RagEvalCaseResult] = []
        for case in cases:
            results.append(await self._evaluate_case(case))

        case_count = len(results)
        if case_count == 0:
            return RagEvalSummary(
                case_count=0,
                pass_rate=0.0,
                avg_faithfulness=0.0,
                avg_answer_relevance=0.0,
                avg_context_precision_at_k=0.0,
                thresholds=self._thresholds(),
                passed=False,
                results=[],
            )

        pass_rate = sum(1 for item in results if item.passed) / case_count
        avg_faithfulness = sum(item.faithfulness for item in results) / case_count
        avg_answer_relevance = sum(item.answer_relevance for item in results) / case_count
        avg_context_precision = sum(item.context_precision_at_k for item in results) / case_count
        thresholds = self._thresholds()
        passed = (
            avg_faithfulness >= thresholds["faithfulness"]
            and avg_answer_relevance >= thresholds["answer_relevance"]
            and avg_context_precision >= thresholds["context_precision_at_k"]
            and pass_rate >= thresholds["pass_rate"]
        )
        RAG_EVAL_FAITHFULNESS.set(avg_faithfulness)
        RAG_EVAL_ANSWER_RELEVANCE.set(avg_answer_relevance)
        RAG_EVAL_CONTEXT_PRECISION.set(avg_context_precision)
        RAG_EVAL_PASS_RATE.set(pass_rate)
        return RagEvalSummary(
            case_count=case_count,
            pass_rate=pass_rate,
            avg_faithfulness=avg_faithfulness,
            avg_answer_relevance=avg_answer_relevance,
            avg_context_precision_at_k=avg_context_precision,
            thresholds=thresholds,
            passed=passed,
            results=results,
        )

    async def _evaluate_case(self, case: RagEvalCase) -> RagEvalCaseResult:
        retrieval_response = await self._resolve_retrieval(case)
        answer_text, grounded = await self._resolve_answer(case, retrieval_response)

        faithfulness = self._score_faithfulness(answer_text, retrieval_response.hits, case)
        answer_relevance = self._score_answer_relevance(case.query, answer_text, case)
        context_precision = self._score_context_precision(retrieval_response.hits, case.expected_chunk_ids)
        passed, reasons = self._case_passed(
            faithfulness=faithfulness,
            answer_relevance=answer_relevance,
            context_precision=context_precision,
            answer_text=answer_text,
            case=case,
        )

        return RagEvalCaseResult(
            case_id=case.case_id,
            query=case.query,
            grounded=grounded,
            faithfulness=faithfulness,
            answer_relevance=answer_relevance,
            context_precision_at_k=context_precision,
            passed=passed,
            reasons=reasons,
            answer=answer_text,
        )

    async def _resolve_retrieval(self, case: RagEvalCase) -> RetrievalResponse:
        if self._retrieval is None:
            hits = [
                RetrievalHit(
                    chunk_id=hit.chunk_id,
                    document_id=hit.document_id,
                    tenant_id=hit.tenant_id,
                    chunk_level=hit.chunk_level,
                    chunk_index=hit.chunk_index,
                    text=hit.text,
                    source_uri=hit.source_uri,
                    owner_dept=hit.owner_dept,
                    access_level=hit.access_level,
                    tags=hit.tags,
                    strategy=hit.strategy,
                    embedding_version=hit.embedding_version,
                    metadata=hit.metadata,
                )
                for hit in case.stub_hits
            ]
            return RetrievalResponse(
                tenant_id=case.tenant_id,
                query=case.query,
                mode=case.mode,
                top_k=len(hits),
                hits=hits,
            )

        return await self._retrieval.search(
            RetrievalRequest(
                tenant_id=case.tenant_id,
                user_clearance=case.user_clearance,
                user_departments=case.user_departments,
                query=case.query,
                mode=case.mode,
                filters=case.filters,
            )
        )

    async def _resolve_answer(
        self,
        case: RagEvalCase,
        retrieval_response: RetrievalResponse,
    ) -> tuple[str, bool]:
        if self._generation is None:
            context_blob = "\n".join(hit.text for hit in retrieval_response.hits)
            if case.expected_not_found or not context_blob.strip():
                return self._settings.answer_not_found_message, False
            if case.expected_answer_contains:
                return ". ".join(case.expected_answer_contains), True
            return context_blob[:250], True

        answer = await self._generation.answer(
            AnswerGenerationRequest(
                tenant_id=case.tenant_id,
                user_clearance=case.user_clearance,
                user_departments=case.user_departments,
                query=case.query,
                retrieval=RetrievalRequest(
                    tenant_id=case.tenant_id,
                    user_clearance=case.user_clearance,
                    user_departments=case.user_departments,
                    query=case.query,
                    mode=case.mode,
                    filters=case.filters,
                ),
                history=case.history,
            )
        )
        return answer.answer, answer.grounded

    def _score_faithfulness(
        self,
        answer_text: str,
        hits: list[RetrievalHit],
        case: RagEvalCase,
    ) -> float:
        if case.expected_not_found:
            return 1.0 if answer_text.strip() == self._settings.answer_not_found_message else 0.0
        context_tokens = set(self._tokenize(" ".join(hit.text for hit in hits)))
        answer_tokens = set(self._tokenize(answer_text))
        if not answer_tokens:
            return 0.0
        return len(answer_tokens & context_tokens) / len(answer_tokens)

    def _score_answer_relevance(self, query: str, answer_text: str, case: RagEvalCase) -> float:
        if case.expected_not_found:
            return 1.0 if answer_text.strip() == self._settings.answer_not_found_message else 0.0
        query_tokens = set(self._tokenize(query))
        answer_tokens = set(self._tokenize(answer_text))
        lexical = (
            len(query_tokens & answer_tokens) / len(query_tokens)
            if query_tokens
            else 0.0
        )
        if not case.expected_answer_contains:
            return lexical
        expected_hits = sum(
            1 for phrase in case.expected_answer_contains if phrase.lower() in answer_text.lower()
        )
        expected_score = expected_hits / len(case.expected_answer_contains)
        return min(1.0, (lexical * 0.4) + (expected_score * 0.6))

    def _score_context_precision(self, hits: list[RetrievalHit], expected_chunk_ids: list) -> float:
        expected = {str(chunk_id) for chunk_id in expected_chunk_ids}
        if not hits:
            return 1.0 if not expected else 0.0
        if not expected:
            return 1.0
        relevant = sum(1 for hit in hits if str(hit.chunk_id) in expected)
        return relevant / len(hits)

    def _case_passed(
        self,
        *,
        faithfulness: float,
        answer_relevance: float,
        context_precision: float,
        answer_text: str,
        case: RagEvalCase,
    ) -> tuple[bool, list[str]]:
        thresholds = self._thresholds()
        reasons: list[str] = []
        if faithfulness < thresholds["faithfulness"]:
            reasons.append("faithfulness_below_threshold")
        if answer_relevance < thresholds["answer_relevance"]:
            reasons.append("answer_relevance_below_threshold")
        if context_precision < thresholds["context_precision_at_k"]:
            reasons.append("context_precision_below_threshold")
        for phrase in case.unacceptable_answer_contains:
            if phrase.lower() in answer_text.lower():
                reasons.append(f"unacceptable_phrase:{phrase}")
        return len(reasons) == 0, reasons

    def _thresholds(self) -> dict[str, float]:
        return {
            "faithfulness": self._settings.eval_faithfulness_threshold,
            "answer_relevance": self._settings.eval_answer_relevance_threshold,
            "context_precision_at_k": self._settings.eval_context_precision_threshold,
            "pass_rate": self._settings.eval_pass_rate_threshold,
        }

    def _load_retrieval_cases(self) -> list[RetrievalEvalCase]:
        path = Path(self._retrieval_dataset_path)
        if not path.exists():
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [RetrievalEvalCase(**item) for item in payload]

    def _load_rag_cases(self) -> list[RagEvalCase]:
        path = Path(self._rag_dataset_path)
        if not path.exists():
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [RagEvalCase(**item) for item in payload]

    def _tokenize(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 2]
