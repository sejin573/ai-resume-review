from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_MODEL = "gpt-4.1-nano-2025-04-14"


def env_file_value(path: Path, key: str) -> str:
    if not path.exists():
        return ""
    prefix = f"{key}="
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or not line.startswith(prefix):
            continue
        return line.removeprefix(prefix).strip().strip('"').strip("'")
    return ""


def latest_file(exports_dir: Path, pattern: str) -> Path:
    candidates = sorted(exports_dir.glob(pattern), key=lambda path: path.stat().st_mtime)
    if not candidates:
        raise SystemExit(f"No file found for pattern {pattern} in {exports_dir}")
    return candidates[-1]


def request_json(url: str, *, api_key: str, method: str = "GET", body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"OpenAI API request failed ({exc.code}): {detail}") from exc


def upload_file(path: Path, *, api_key: str) -> str:
    boundary = "----coverfit-openai-finetune-boundary"
    file_bytes = path.read_bytes()
    parts = [
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="purpose"\r\n\r\n'
        "fine-tune\r\n",
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        "Content-Type: application/jsonl\r\n\r\n",
    ]
    body = b"".join(part.encode("utf-8") for part in parts) + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    request = urllib.request.Request(
        "https://api.openai.com/v1/files",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return payload["id"]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"OpenAI file upload failed ({exc.code}): {detail}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload prepared JSONL and create an OpenAI fine-tuning job.")
    parser.add_argument("--train-file", type=Path, help="OpenAI train JSONL. Defaults to latest generated train file.")
    parser.add_argument("--validation-file", type=Path, help="OpenAI validation JSONL. Defaults to latest validation file.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Base model for supervised fine-tuning.")
    parser.add_argument("--suffix", default="coverfit-ko-review", help="Fine-tuned model suffix.")
    args = parser.parse_args()

    backend_dir = Path(__file__).resolve().parents[1]
    project_root = Path(__file__).resolve().parents[2]
    api_key = (
        os.environ.get("OPENAI_API_KEY", "").strip()
        or env_file_value(backend_dir / ".env", "OPENAI_API_KEY")
        or env_file_value(project_root / ".env", "OPENAI_API_KEY")
    )
    if not api_key:
        raise SystemExit("OPENAI_API_KEY is empty. Set it before starting the fine-tuning job.")

    exports_dir = project_root / "exports"
    train_file = (args.train_file or latest_file(exports_dir, "openai_finetune_train_*.jsonl")).resolve()
    validation_file = (args.validation_file or latest_file(exports_dir, "openai_finetune_validation_*.jsonl")).resolve()

    print(f"Uploading train file: {train_file}")
    training_file_id = upload_file(train_file, api_key=api_key)
    print(f"training_file={training_file_id}")

    validation_file_id = None
    if validation_file.exists():
        print(f"Uploading validation file: {validation_file}")
        validation_file_id = upload_file(validation_file, api_key=api_key)
        print(f"validation_file={validation_file_id}")

    payload = {
        "training_file": training_file_id,
        "model": args.model,
        "suffix": args.suffix,
        "method": {"type": "supervised"},
    }
    if validation_file_id:
        payload["validation_file"] = validation_file_id

    try:
        job = request_json("https://api.openai.com/v1/fine_tuning/jobs", api_key=api_key, method="POST", body=payload)
    except SystemExit:
        print("fine_tune_job_failed_after_upload=true")
        print(f"training_file={training_file_id}")
        if validation_file_id:
            print(f"validation_file={validation_file_id}")
        raise
    print(json.dumps(job, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
