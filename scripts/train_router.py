import json

from app.config import get_settings
from app.router_learning import RouterTrainer


def main() -> None:
    settings = get_settings()
    summary = RouterTrainer(
        dataset_path=settings.router_training_dataset,
        output_path=settings.router_model_path,
        eval_dataset_path=settings.router_eval_dataset,
    ).train()
    print(
        json.dumps(
            {
                "records": summary.records,
                "output_path": summary.output_path,
                "eval_accuracy": summary.eval_accuracy,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
