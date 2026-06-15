from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


REQUIRED_ROLES = {"system", "user", "assistant"}


def latest_curated_export(exports_dir: Path) -> Path:
    candidates = sorted(exports_dir.glob("curated_training_samples_*.jsonl"), key=lambda path: path.stat().st_mtime)
    if not candidates:
        raise SystemExit(f"No curated training export found in {exports_dir}")
    return candidates[-1]


def validate_message_record(record: dict, line_number: int) -> dict:
    messages = record.get("messages")
    if not isinstance(messages, list) or len(messages) < 2:
        raise ValueError(f"line {line_number}: messages must be a list with at least 2 items")

    normalized_messages = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise ValueError(f"line {line_number}: message {index} must be an object")
        role = message.get("role")
        content = message.get("content")
        if role not in REQUIRED_ROLES:
            raise ValueError(f"line {line_number}: invalid role {role!r}")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"line {line_number}: message {index} content must be non-empty text")
        normalized_messages.append({"role": role, "content": content})

    if normalized_messages[-1]["role"] != "assistant":
        raise ValueError(f"line {line_number}: final message must be assistant")

    try:
        json.loads(normalized_messages[-1]["content"])
    except json.JSONDecodeError as exc:
        raise ValueError(f"line {line_number}: assistant content must be valid JSON text") from exc

    return {"messages": normalized_messages}


def load_records(source_path: Path) -> list[dict]:
    records = []
    for line_number, raw_line in enumerate(source_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw_line.strip():
            continue
        payload = json.loads(raw_line)
        records.append(validate_message_record(payload, line_number))
    if not records:
        raise SystemExit(f"No valid records found in {source_path}")
    return records


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(record, ensure_ascii=False) for record in records), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare OpenAI supervised fine-tuning JSONL files.")
    parser.add_argument("--source", type=Path, help="Curated training JSONL path. Defaults to latest export.")
    parser.add_argument("--validation-count", type=int, default=500, help="Number of records to reserve for validation.")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[2]
    exports_dir = project_root / "exports"
    source_path = args.source or latest_curated_export(exports_dir)
    source_path = source_path.resolve()

    records = load_records(source_path)
    validation_count = max(0, min(args.validation_count, len(records) // 2))
    train_records = records[:-validation_count] if validation_count else records
    validation_records = records[-validation_count:] if validation_count else []

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    train_path = exports_dir / f"openai_finetune_train_{timestamp}.jsonl"
    validation_path = exports_dir / f"openai_finetune_validation_{timestamp}.jsonl"

    write_jsonl(train_path, train_records)
    if validation_records:
        write_jsonl(validation_path, validation_records)

    print(f"source={source_path}")
    print(f"train_path={train_path}")
    print(f"train_count={len(train_records)}")
    if validation_records:
        print(f"validation_path={validation_path}")
        print(f"validation_count={len(validation_records)}")


if __name__ == "__main__":
    main()
