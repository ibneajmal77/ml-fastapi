import asyncio

from app.admin import AdminService
from app.schemas import ExperimentUpdateRequest


class FakeExperiments:
    def __init__(self, path):
        self.registry_path = path
        self._registry = {"experiments": {}}

    def list_experiments(self):
        return self._registry


class FakeRegistry:
    def rollback(self):
        return None


class FakeTrainer:
    def train(self):
        class Summary:
            records = 1
            output_path = "models/router.joblib"
            eval_accuracy = 1.0

        return Summary()


def test_admin_updates_experiment_weights(tmp_path):
    registry_file = tmp_path / "registry.yaml"
    registry_file.write_text("experiments: {}\n", encoding="utf-8")
    experiments = FakeExperiments(registry_file)
    admin = AdminService(experiments, None, FakeRegistry(), FakeTrainer(), None)
    result = asyncio.run(
        admin.update_experiment(
            ExperimentUpdateRequest(route="simple_chat", variant_weights={"control": 0.6, "alt": 0.4})
        )
    )
    assert len(result["variants"]) == 2
