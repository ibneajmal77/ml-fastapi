import json
from datetime import UTC, datetime

from app.config import get_settings
from app.router_learning import RouterRegistry, RouterTrainer


def main() -> None:
    settings = get_settings()
    trainer = RouterTrainer(
        dataset_path=settings.router_training_dataset,
        output_path=settings.router_model_path,
        eval_dataset_path=settings.router_eval_dataset,
    )
    summary = trainer.train()
    if summary.eval_accuracy < 0.8:
        raise SystemExit(f"Router candidate rejected: eval_accuracy={summary.eval_accuracy:.3f}")
    registry = RouterRegistry(settings.router_registry_path)
    version = datetime.now(UTC).strftime("router-%Y%m%d%H%M%S")
    promoted = registry.promote(summary.output_path, summary.eval_accuracy, version)
    print(json.dumps(promoted.model_dump(), indent=2))


if __name__ == "__main__":
    main()
