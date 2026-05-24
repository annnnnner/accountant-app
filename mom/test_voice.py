from datetime import date
import sys

import httpx


BASE_URL = "http://127.0.0.1:8000"
VOICE_TEXT = "白色绳子那活 同单元11号楼的 交了500"


def main() -> int:
    print("1) 调用 /api/voice-input ...")
    voice_resp = httpx.post(
        f"{BASE_URL}/api/voice-input",
        json={"voice_text": VOICE_TEXT},
        timeout=30,
    )
    print(f"   状态码: {voice_resp.status_code}")
    print(f"   返回: {voice_resp.text}")
    if voice_resp.status_code != 200:
        print("\n语音解析或落库失败，请检查 .env 是否填写真实 API Key，并重启后端服务。")
        return 1

    today = date.today().isoformat()
    print(f"\n2) 查询 /records/summary?target_date={today} ...")
    summary_resp = httpx.get(
        f"{BASE_URL}/records/summary",
        params={"target_date": today},
        timeout=30,
    )
    print(f"   状态码: {summary_resp.status_code}")
    if summary_resp.status_code != 200:
        print(f"   返回: {summary_resp.text}")
        return 1

    summary = summary_resp.json()
    print(f"   records_count: {summary.get('records_count')}")
    print(f"   total_profit: {summary.get('total_profit')}")
    if summary.get("records"):
        print("   最近一条记录:", summary["records"][-1])

    print("\n测试完成：接口可用，已返回汇总数据。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
