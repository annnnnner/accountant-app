import json
import os
from pathlib import Path
from typing import Any, Dict

import dashscope
from openai import OpenAI
import requests
from dashscope.files import Files


def _load_dotenv_file() -> None:
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv_file()


# ===== 可直接修改的模型配置 =====
API_KEY = os.getenv("LLM_API_KEY", "")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
MODEL_NAME = os.getenv("LLM_MODEL_NAME", "gpt-4o-mini")
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_ASR_MODEL = os.getenv("DASHSCOPE_ASR_MODEL", "paraformer-v1")

dashscope.api_key = DASHSCOPE_API_KEY


SYSTEM_PROMPT = """你是一个“中文语音记账指令解析器”。
你的任务：把用户的口语句子解析成严格 JSON，不允许输出任何额外文本。

只允许输出以下三种 action：
1) ADD_RECORD
2) SETTLE_DOWNSTREAM
3) SETTLE_UPSTREAM

语义规则：
- ADD_RECORD：用户在说“某个品类 + 某个工人 + 数量”。
  例：白色绳子 11号楼 交了500
  输出：
  {"action":"ADD_RECORD","worker_name":"11号楼","task_name":"白色绳子","quantity":500}

- SETTLE_DOWNSTREAM：用户在说“跟某个下家/工人结账了”。
  例：跟11号楼结账了
  输出：
  {"action":"SETTLE_DOWNSTREAM","worker_name":"11号楼"}

- SETTLE_UPSTREAM：用户在说“上家/商家和我结账了”。
  例：上家给我结账了 / 商家已与我结账
  输出：
  {"action":"SETTLE_UPSTREAM"}

输出约束：
- 必须是单个 JSON 对象。
- 不要使用 Markdown 代码块。
- 不要输出解释、推理过程或多余字段。
- quantity 必须是整数。
- 如果能识别到 worker_name/task_name 就提取原文短语，不要改写。
- 如果句子主要意图不清晰，仍返回 JSON：
  {"action":"UNKNOWN","raw_text":"用户原句"}
"""

STRICT_RECORD_PROMPT = """你是一个中文记账语音解析器。
你的唯一任务是把用户一句话解析为严格 JSON，且必须只返回以下格式：
{"worker":"姓名","task_name":"活计名","quantity":数字}

约束：
1) 只能输出 JSON，不要输出解释和代码块。
2) quantity 必须是正整数。
3) worker 与 task_name 必须尽量保留原词，不要改写。
4) 无法识别时也必须返回 JSON：
{"worker":"","task_name":"","quantity":0}
"""


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        parts = text.split("```")
        if len(parts) >= 2:
            text = parts[1].replace("json", "", 1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"模型未返回有效 JSON：{raw_text}")
    return json.loads(text[start : end + 1])


def parse_voice_record(voice_text: str) -> Dict[str, Any]:
    if not voice_text or not voice_text.strip():
        raise ValueError("voice_text 不能为空")
    if not API_KEY:
        raise ValueError("未配置 LLM_API_KEY，无法调用大模型解析服务")

    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": voice_text.strip()},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    content = (response.choices[0].message.content or "").strip()
    parsed = _extract_json_object(content)
    if "action" not in parsed:
        raise ValueError(f"模型返回缺少 action 字段：{parsed}")
    return parsed


def parse_voice_record_strict(voice_text: str) -> Dict[str, Any]:
    if not voice_text or not voice_text.strip():
        raise ValueError("voice_text 不能为空")
    if not API_KEY:
        raise ValueError("未配置 LLM_API_KEY，无法调用大模型解析服务")

    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": STRICT_RECORD_PROMPT},
            {"role": "user", "content": voice_text.strip()},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    content = (response.choices[0].message.content or "").strip()
    parsed = _extract_json_object(content)

    worker = str(parsed.get("worker", "")).strip()
    task_name = str(parsed.get("task_name", "")).strip()
    quantity = parsed.get("quantity", 0)
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        quantity = 0

    return {"worker": worker, "task_name": task_name, "quantity": quantity}


def transcribe_audio(file_path: str) -> str:
    if not DASHSCOPE_API_KEY:
        raise ValueError("未配置 DASHSCOPE_API_KEY，无法调用语音识别服务")

    uploaded_file_id = None
    try:
        # 1) 先把本地文件上传到 DashScope 文件服务，拿到可访问 URL
        upload_resp = Files.upload(
            file_path=file_path,
            purpose="assistants",
            api_key=DASHSCOPE_API_KEY,
        )
        if upload_resp.status_code != 200:
            raise ValueError(f"DashScope 文件上传失败: {upload_resp.message}")

        uploaded_files = upload_resp.output.get("uploaded_files", [])
        if not uploaded_files:
            raise ValueError("DashScope 文件上传失败: 未返回 uploaded_files")

        uploaded_file_id = uploaded_files[0].get("file_id")
        if not uploaded_file_id:
            raise ValueError("DashScope 文件上传失败: 未返回 file_id")

        file_info_resp = Files.get(file_id=uploaded_file_id, api_key=DASHSCOPE_API_KEY)
        if file_info_resp.status_code != 200:
            raise ValueError(f"DashScope 文件查询失败: {file_info_resp.message}")

        file_url = file_info_resp.output.get("url")
        if not file_url:
            raise ValueError("DashScope 文件查询失败: 未拿到文件 URL")

        # 2) 录音文件识别任务：async_call + wait
        task_resp = dashscope.audio.asr.Transcription.async_call(
            model=DASHSCOPE_ASR_MODEL,
            file_urls=[file_url],
            api_key=DASHSCOPE_API_KEY,
        )
        if task_resp.status_code != 200:
            raise ValueError(
                f"DashScope ASR 任务提交失败: code={task_resp.code}, message={task_resp.message}"
            )

        wait_resp = dashscope.audio.asr.Transcription.wait(
            task=task_resp.output.task_id,
            api_key=DASHSCOPE_API_KEY,
        )
        if wait_resp.status_code != 200:
            raise ValueError(
                f"DashScope ASR 任务查询失败: code={wait_resp.code}, message={wait_resp.message}"
            )

        output = wait_resp.output or {}
        if output.get("task_status") != "SUCCEEDED":
            raise ValueError(
                "DashScope ASR 任务失败: "
                f"code={output.get('code')}, message={output.get('message')}"
            )

        results = output.get("results") or []
        if not results:
            raise ValueError("DashScope ASR 任务成功但无结果")

        transcription_url = results[0].get("transcription_url")
        if not transcription_url:
            raise ValueError("DashScope ASR 结果缺少 transcription_url")

        transcript_resp = requests.get(transcription_url, timeout=30)
        transcript_resp.raise_for_status()
        transcript_json = transcript_resp.json()

        transcripts = transcript_json.get("transcripts") or []
        texts = []
        for item in transcripts:
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
                if text:
                    texts.append(text)

        merged_text = " ".join(texts).strip()
        if not merged_text:
            raise ValueError("DashScope 语音识别结果为空")
        return merged_text
    except requests.RequestException as exc:
        raise ValueError(f"下载 DashScope 转写结果失败: {exc}") from exc
    finally:
        if uploaded_file_id:
            try:
                Files.delete(file_id=uploaded_file_id, api_key=DASHSCOPE_API_KEY)
            except Exception:
                pass
