import asyncio
import json
import sys
from datetime import date
from pathlib import Path

import edge_tts
import httpx


BASE_URL = "http://127.0.0.1:8000"
TODAY = date.today().isoformat()
TEMP_AUDIO = Path(__file__).resolve().parent / "temp_settle_test.mp3"
WORKER_NAME = "张三"
WORKER_ALIASES = {"张三", "张3"}
TASK_NAME = "白色绳子"


def enable_utf8_console() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


async def generate_audio(text: str) -> None:
    communicator = edge_tts.Communicate(text=text, voice="zh-CN-XiaoxiaoNeural")
    await communicator.save(str(TEMP_AUDIO))


def ensure_worker_exists() -> None:
    workers_resp = httpx.get(f"{BASE_URL}/workers", timeout=20)
    workers_resp.raise_for_status()
    workers = workers_resp.json()
    existing_names = {w.get("name") for w in workers}
    for name in WORKER_ALIASES:
        if name in existing_names:
            continue
        create_resp = httpx.post(f"{BASE_URL}/workers", json={"name": name}, timeout=20)
        if create_resp.status_code not in (200, 409):
            raise RuntimeError(f"创建工人失败({name}): {create_resp.status_code} {create_resp.text}")


def ensure_task_exists() -> None:
    task_resp = httpx.get(f"{BASE_URL}/task-types", timeout=20)
    task_resp.raise_for_status()
    tasks = task_resp.json()
    if any(t.get("name") == TASK_NAME for t in tasks):
        return
    create_resp = httpx.post(
        f"{BASE_URL}/task-types",
        json={"name": TASK_NAME, "upstream_price": 0.1, "downstream_price": 0.08},
        timeout=20,
    )
    if create_resp.status_code not in (200, 409):
        raise RuntimeError(f"创建品类失败: {create_resp.status_code} {create_resp.text}")


def add_pending_record() -> None:
    for name in WORKER_ALIASES:
        record_resp = httpx.post(
            f"{BASE_URL}/records",
            json={
                "worker_name": name,
                "task_name": TASK_NAME,
                "quantity": 10,
                "record_date": TODAY,
            },
            timeout=20,
        )
        if record_resp.status_code != 200:
            raise RuntimeError(f"创建测试流水失败({name}): {record_resp.status_code} {record_resp.text}")


def fetch_summary() -> dict:
    resp = httpx.get(f"{BASE_URL}/records/summary", params={"target_date": TODAY}, timeout=20)
    resp.raise_for_status()
    return resp.json()


def upload_voice(text: str) -> dict:
    asyncio.run(generate_audio(text))
    with TEMP_AUDIO.open("rb") as f:
        response = httpx.post(
            f"{BASE_URL}/api/upload-voice",
            files={"file": (TEMP_AUDIO.name, f, "audio/mpeg")},
            data={"record_date": TODAY},
            timeout=120,
        )
    try:
        body = response.json()
    except Exception:
        body = {"raw": response.text}
    print(f"   status={response.status_code}, body={json.dumps(body, ensure_ascii=False)}")
    assert_true(response.status_code == 200, f"上传失败: {response.status_code}, {body}")
    return body


def main() -> int:
    enable_utf8_console()
    print("1) 准备基础数据...")
    ensure_worker_exists()
    ensure_task_exists()
    add_pending_record()

    before = fetch_summary()
    print(
        f"   before: records_count={before.get('records_count')}, "
        f"downstream_settled={sum(1 for r in before.get('records', []) if r.get('is_downstream_settled'))}, "
        f"upstream_settled={sum(1 for r in before.get('records', []) if r.get('is_upstream_settled'))}"
    )

    print("2) 测试下家结账语音...")
    downstream_body = upload_voice("跟张三结账了")
    assert_true(downstream_body.get("action") == "SETTLE_DOWNSTREAM", "未命中 SETTLE_DOWNSTREAM 分支")
    settled_worker_name = (
        downstream_body.get("parsed", {}).get("worker_name")
        or downstream_body.get("result", {}).get("worker_name")
        or WORKER_NAME
    )
    assert_true(
        isinstance(downstream_body.get("result"), dict)
        and int(downstream_body["result"].get("updated_count", 0)) >= 1,
        "下家结账 updated_count 未增加",
    )

    mid = fetch_summary()
    target_records = [r for r in mid.get("records", []) if r.get("worker_name") == settled_worker_name]
    assert_true(len(target_records) > 0, "未找到测试工人的流水")
    assert_true(all(r.get("is_downstream_settled") in (1, True) for r in target_records), "下家结账状态未全部置为已结清")

    print("3) 测试上家结账语音...")
    upstream_body = upload_voice("上家给我结账了")
    assert_true(upstream_body.get("action") == "SETTLE_UPSTREAM", "未命中 SETTLE_UPSTREAM 分支")
    assert_true(
        isinstance(upstream_body.get("result"), dict)
        and int(upstream_body["result"].get("updated_count", 0)) >= 1,
        "上家结账 updated_count 未增加",
    )

    after = fetch_summary()
    assert_true(
        all(r.get("is_upstream_settled") in (1, True) for r in after.get("records", [])),
        "上家结账状态未全部置为已结清",
    )

    print("回归通过：SETTLE_DOWNSTREAM + SETTLE_UPSTREAM 语音分支均成功。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        if TEMP_AUDIO.exists():
            TEMP_AUDIO.unlink(missing_ok=True)
