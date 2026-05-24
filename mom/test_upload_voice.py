import asyncio
import json
import sys
from datetime import date
from pathlib import Path

import edge_tts
import httpx


BASE_URL = "http://127.0.0.1:8000"
TODAY = date.today().isoformat()
TEST_AUDIO = Path(__file__).resolve().parent / "temp_audio_test.mp3"
VOICE_TEXT = "白色绳子 张三 交了五百"


def enable_utf8_console() -> None:
    """避免 Windows 终端中文乱码。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        # 某些环境不支持 reconfigure，忽略即可
        pass


async def generate_audio() -> None:
    communicator = edge_tts.Communicate(text=VOICE_TEXT, voice="zh-CN-XiaoxiaoNeural")
    await communicator.save(str(TEST_AUDIO))


def ensure_worker_exists() -> None:
    resp = httpx.get(f"{BASE_URL}/workers", timeout=20)
    resp.raise_for_status()
    workers = resp.json()
    if any(w.get("name") == "张三" for w in workers):
        return
    create_resp = httpx.post(f"{BASE_URL}/workers", json={"name": "张三"}, timeout=20)
    # 200=创建成功，409=已存在
    if create_resp.status_code not in (200, 409):
        raise RuntimeError(f"创建测试工人失败: {create_resp.status_code} {create_resp.text}")


def fetch_summary():
    resp = httpx.get(f"{BASE_URL}/records/summary", params={"target_date": TODAY}, timeout=20)
    resp.raise_for_status()
    return resp.json()


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def validate_success_payload(body: dict, before: dict, after: dict) -> None:
    assert_true(isinstance(body, dict), "响应体不是 JSON 对象")
    assert_true(body.get("action") == "ADD_RECORD", f"action 异常: {body.get('action')}")
    assert_true(isinstance(body.get("transcript_text"), str) and body.get("transcript_text").strip(), "缺少 transcript_text")

    parsed = body.get("parsed")
    assert_true(isinstance(parsed, dict), "缺少 parsed 字段")
    assert_true(parsed.get("action") == "ADD_RECORD", f"parsed.action 异常: {parsed.get('action')}")
    assert_true(isinstance(parsed.get("quantity"), int) and parsed.get("quantity") > 0, "parsed.quantity 非法")

    result = body.get("result")
    assert_true(isinstance(result, dict), "缺少 result 字段")
    assert_true(isinstance(result.get("id"), int), "result.id 非法")
    assert_true(result.get("record_date") == TODAY, f"result.record_date 不是今天: {result.get('record_date')}")

    before_count = int(before.get("records_count", 0))
    after_count = int(after.get("records_count", 0))
    assert_true(after_count >= before_count + 1, f"落库数量未增加，before={before_count}, after={after_count}")


def main() -> int:
    enable_utf8_console()
    print("1) 准备测试工人...")
    ensure_worker_exists()

    print("2) 生成中文测试音频...")
    asyncio.run(generate_audio())
    print(f"   音频文件: {TEST_AUDIO}")

    print("3) 请求前汇总...")
    before = fetch_summary()
    print(f"   records_count(before)={before.get('records_count')}, profit(before)={before.get('total_profit')}")

    print("4) 调用 /api/upload-voice ...")
    with TEST_AUDIO.open("rb") as f:
        response = httpx.post(
            f"{BASE_URL}/api/upload-voice",
            files={"file": (TEST_AUDIO.name, f, "audio/mpeg")},
            data={"record_date": TODAY},
            timeout=120,
        )
    print(f"   status={response.status_code}")
    try:
        body = response.json()
    except Exception:
        body = {"raw": response.text}
    print("   body=", json.dumps(body, ensure_ascii=False))

    print("5) 请求后汇总...")
    after = fetch_summary()
    print(f"   records_count(after)={after.get('records_count')}, profit(after)={after.get('total_profit')}")

    try:
        assert_true(response.status_code == 200, f"接口返回非200: {response.status_code}, detail={body}")
        validate_success_payload(body, before, after)
        print("上传 ASR -> LLM -> 落库链路成功，关键字段断言通过")
        return 0
    except AssertionError as exc:
        print(f"上传链路断言失败: {exc}")
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        if TEST_AUDIO.exists():
            TEST_AUDIO.unlink(missing_ok=True)
