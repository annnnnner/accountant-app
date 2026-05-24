import argparse
import json
import sys
import tempfile
from pathlib import Path

import requests


def synthesize_to_wav(text: str, output_path: Path) -> bool:
    try:
        import pyttsx3  # type: ignore
    except ImportError:
        print("未安装 pyttsx3，无法自动文字转语音。")
        print("可执行: pip install pyttsx3")
        print("或改用现成音频上传脚本:")
        print("python send_audio_demo.py --file \"你的音频文件.wav\"")
        return False

    engine = pyttsx3.init()
    engine.save_to_file(text, str(output_path))
    engine.runAndWait()

    if not output_path.exists() or output_path.stat().st_size <= 0:
        print("语音合成失败：未生成有效 wav 文件")
        return False
    return True


def upload_audio(file_path: Path, url: str, record_date: str | None) -> requests.Response:
    with file_path.open("rb") as f:
        files = {"file": (file_path.name, f, "audio/wav")}
        data = {}
        if record_date:
            data["record_date"] = record_date
        return requests.post(url, files=files, data=data, timeout=120)


def main() -> None:
    parser = argparse.ArgumentParser(description="自动生成测试录音并上传到语音记账接口")
    parser.add_argument(
        "--text",
        default="白色绳子 11号楼 交了500",
        help="用于语音合成的中文文本",
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000/api/voice-record",
        help="后端语音接口地址",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="可选：流水日期 YYYY-MM-DD，不传则后端默认当天",
    )
    parser.add_argument(
        "--keep-audio",
        action="store_true",
        help="保留生成的 wav 文件，默认临时文件自动删除",
    )
    args = parser.parse_args()

    if args.keep_audio:
        out_path = Path.cwd() / "demo_tts.wav"
        if not synthesize_to_wav(args.text, out_path):
            sys.exit(0)
        print(f"已生成语音文件: {out_path}")
        resp = upload_audio(out_path, args.url, args.date)
    else:
        with tempfile.TemporaryDirectory(prefix="mom_tts_") as td:
            out_path = Path(td) / "demo_tts.wav"
            if not synthesize_to_wav(args.text, out_path):
                sys.exit(0)
            resp = upload_audio(out_path, args.url, args.date)

    print(f"HTTP {resp.status_code}")
    try:
        payload = resp.json()
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    except ValueError:
        print(resp.text)


if __name__ == "__main__":
    main()
