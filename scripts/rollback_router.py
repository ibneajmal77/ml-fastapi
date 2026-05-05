import json

from app.config import get_settings
from app.router_learning import RouterRegistry


def main() -> None:
    settings = get_settings()
    registry = RouterRegistry(settings.router_registry_path)
    record = registry.rollback()
    print(json.dumps(record.model_dump() if record else {"status": "no_previous_model"}, indent=2))


if __name__ == "__main__":
    main()
