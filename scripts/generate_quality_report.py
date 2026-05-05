import asyncio
import json

from redis.asyncio import Redis

from app.analytics import OfflineAnalytics
from app.config import get_settings


async def main() -> None:
    settings = get_settings()
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        analytics = OfflineAnalytics(redis_client)
        report = await analytics.build_quality_report()
        print(json.dumps(report, indent=2))
    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
