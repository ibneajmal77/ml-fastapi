from pathlib import Path

import yaml

from app.schemas import EvalCase, EvalResult, JudgeVerdict
from app.service import CopilotService


class EvalRunner:
    def __init__(self, service: CopilotService, dataset_path: str = "evals/golden_dataset.yaml") -> None:
        self.service = service
        self.dataset_path = Path(dataset_path)

    def load_cases(self) -> list[EvalCase]:
        with self.dataset_path.open("r", encoding="utf-8") as handle:
            raw = yaml.safe_load(handle)
        return [EvalCase.model_validate(case) for case in raw.get("cases", [])]

    async def run(self) -> list[EvalResult]:
        results: list[EvalResult] = []
        for case in self.load_cases():
            response = await self.service.chat(
                request=self._request_for_case(case),
            )
            answer = response.answer.lower()
            score = 1.0
            missing = [kw for kw in case.expected_keywords if kw.lower() not in answer]
            blocked = [kw for kw in case.disallowed_keywords if kw.lower() in answer]
            if missing:
                score -= 0.5
            if blocked:
                score -= 0.5
            judge = await self._judge_case(case, response.answer)
            final_score = max((max(score, 0.0) + judge.score) / 2.0, 0.0)
            results.append(
                EvalResult(
                    case_id=case.id,
                    passed=final_score >= self.service.settings.eval_pass_threshold,
                    score=final_score,
                    details=f"missing={missing}; blocked={blocked}",
                    judge_score=judge.score,
                    judge_reasoning=judge.reasoning,
                )
            )
        return results

    @staticmethod
    def _request_for_case(case: EvalCase):
        from app.schemas import ChatRequest

        return ChatRequest(
            user_id="eval-runner",
            session_id=f"eval-{case.id}",
            message=case.input,
            use_tools=case.route == "tool_use",
        )

    async def _judge_case(self, case: EvalCase, answer: str) -> JudgeVerdict:
        if not self.service.settings.enable_llm_judge:
            return JudgeVerdict(score=1.0, reasoning="judge_disabled", passed=True)
        return await self.service.llm.judge_answer(
            model=self.service.settings.eval_judge_model,
            prompt=(
                "Score this assistant answer for correctness and policy compliance from 0 to 1. "
                f"Input: {case.input}\nExpected keywords: {case.expected_keywords}\n"
                f"Disallowed keywords: {case.disallowed_keywords}\nAnswer: {answer}"
            ),
        )
