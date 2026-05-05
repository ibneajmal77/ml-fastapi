import asyncio
import json

from redis.asyncio import Redis

from app.config import get_settings
from app.evals import EvalRunner
from app.service import CopilotService


async def main() -> None:
    settings = get_settings()
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    service = CopilotService(settings, redis_client)
    try:
        results = await EvalRunner(service).run()
        passed = sum(1 for result in results if result.passed)
        pass_rate = (passed / len(results)) if results else 0.0
        print(
            json.dumps(
                {
                    "passed": passed,
                    "total": len(results),
                    "pass_rate": pass_rate,
                    "threshold": settings.eval_pass_threshold,
                    "results": [result.model_dump() for result in results],
                },
                indent=2,
            )
        )
        if pass_rate < settings.eval_pass_threshold:
            raise SystemExit(
                f"Eval gate failed: pass_rate={pass_rate:.3f} threshold={settings.eval_pass_threshold:.3f}"
            )
    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
