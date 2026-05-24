import argparse
import json
from pathlib import Path

import requests


def main() -> None:
    parser = argparse.ArgumentParser(description="模拟上传一段录音到记账后端")
    parser.add_argument("--file", required=True, help="本地音频文件路径，例如 ./demo.mp3")
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000/api/voice-record",
        help="后端语音接口地址，默认 /api/voice-record",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="可选：流水日期 YYYY-MM-DD，不传则后端默认当天",
    )
    args = parser.parse_args()

    audio_path = Path(args.file).expanduser().resolve()
    if not audio_path.exists() or not audio_path.is_file():
        raise SystemExit(f"音频文件不存在: {audio_path}")

    with audio_path.open("rb") as f:
        files = {"file": (audio_path.name, f, "application/octet-stream")}
        data = {}
        if args.date:
            data["record_date"] = args.date

        resp = requests.post(args.url, files=files, data=data, timeout=120)

    print(f"HTTP {resp.status_code}")
    try:
        payload = resp.json()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    except ValueError:
        print(resp.text)


if __name__ == "__main__":
    main()
