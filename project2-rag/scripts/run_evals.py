from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.retrieval_eval import RagEvaluator


async def main() -> int:
    settings = Settings()
    evaluator = RagEvaluator(settings)
    summary = await evaluator.evaluate_rag()
    print(json.dumps(summary.model_dump(mode="json"), indent=2))
    return 0 if summary.passed else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
