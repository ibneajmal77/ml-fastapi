import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import joblib
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.schemas import ChatRequest, RouterPromotionRecord, RouterTrainingRecord


def extract_features(message: str, use_tools: bool) -> dict[str, float]:
    lowered = message.lower()
    tokens = lowered.split()
    return {
        "length": float(len(message)),
        "token_count": float(len(tokens)),
        "newline_count": float(message.count("\n")),
        "contains_json": float("json" in lowered),
        "contains_extract": float("extract" in lowered),
        "contains_schema": float("schema" in lowered),
        "contains_calendar": float("calendar" in lowered),
        "contains_crm": float("crm" in lowered or "salesforce" in lowered),
        "contains_search": float("search" in lowered or "find" in lowered),
        "contains_email": float("email" in lowered or "draft" in lowered),
        "contains_ticket": float("ticket" in lowered or "incident" in lowered),
        "use_tools": float(use_tools),
        "question_mark": float("?" in message),
    }


class LearnedRouterModel:
    def __init__(self, pipeline: Pipeline) -> None:
        self.pipeline = pipeline

    def predict(self, request: ChatRequest) -> tuple[str, float]:
        features = extract_features(request.message, request.use_tools)
        probabilities = self.pipeline.predict_proba([features])[0]
        classes = self.pipeline.named_steps["classifier"].classes_
        best_idx = max(range(len(probabilities)), key=probabilities.__getitem__)
        return str(classes[best_idx]), float(probabilities[best_idx])

    @classmethod
    def load(cls, path: str) -> "LearnedRouterModel":
        return cls(joblib.load(path))


@dataclass(slots=True)
class RouterTrainingSummary:
    records: int
    output_path: str
    eval_accuracy: float


class RouterTrainer:
    def __init__(self, dataset_path: str, output_path: str, eval_dataset_path: str | None = None) -> None:
        self.dataset_path = Path(dataset_path)
        self.output_path = Path(output_path)
        self.eval_dataset_path = Path(eval_dataset_path) if eval_dataset_path else None

    def load_records(self) -> list[RouterTrainingRecord]:
        records: list[RouterTrainingRecord] = []
        with self.dataset_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    records.append(RouterTrainingRecord.model_validate(json.loads(line)))
        return records

    def train(self) -> RouterTrainingSummary:
        records = self.load_records()
        if not records:
            raise ValueError("Router training dataset is empty")
        x = [extract_features(record.message, record.use_tools) for record in records]
        y = [record.route for record in records]
        pipeline = Pipeline(
            [
                ("vectorizer", DictVectorizer(sparse=False)),
                ("classifier", LogisticRegression(max_iter=1000, multi_class="auto")),
            ]
        )
        pipeline.fit(x, y)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipeline, self.output_path)
        eval_accuracy = self.evaluate(pipeline)
        return RouterTrainingSummary(
            records=len(records),
            output_path=str(self.output_path),
            eval_accuracy=eval_accuracy,
        )

    def evaluate(self, pipeline: Pipeline | None = None) -> float:
        if self.eval_dataset_path is None or not self.eval_dataset_path.exists():
            return 0.0
        pipeline = pipeline or joblib.load(self.output_path)
        records: list[RouterTrainingRecord] = []
        with self.eval_dataset_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    records.append(RouterTrainingRecord.model_validate(json.loads(line)))
        if not records:
            return 0.0
        correct = 0
        for record in records:
            features = extract_features(record.message, record.use_tools)
            prediction = str(pipeline.predict([features])[0])
            correct += int(prediction == record.route)
        return correct / len(records)


class RouterRegistry:
    def __init__(self, registry_path: str) -> None:
        self.registry_path = Path(registry_path)

    def load(self) -> list[RouterPromotionRecord]:
        if not self.registry_path.exists():
            return []
        raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        return [RouterPromotionRecord.model_validate(item) for item in raw]

    def save(self, records: list[RouterPromotionRecord]) -> None:
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(
            json.dumps([record.model_dump() for record in records], indent=2),
            encoding="utf-8",
        )

    def promote(self, model_path: str, eval_accuracy: float, version: str) -> RouterPromotionRecord:
        records = self.load()
        for record in records:
            if record.status == "active":
                record.status = "rolled_back"
        promoted = RouterPromotionRecord(
            version=version,
            model_path=model_path,
            eval_accuracy=eval_accuracy,
            promoted_at=datetime.now(UTC).isoformat(),
            status="active",
        )
        records.append(promoted)
        self.save(records)
        return promoted

    def rollback(self) -> RouterPromotionRecord | None:
        records = self.load()
        active = next((record for record in reversed(records) if record.status == "active"), None)
        previous = next((record for record in reversed(records) if record.status == "rolled_back"), None)
        if active is not None:
            active.status = "rolled_back"
        if previous is not None:
            previous.status = "active"
        self.save(records)
        return previous
