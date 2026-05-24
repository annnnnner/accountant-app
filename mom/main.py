from datetime import date
import os
from pathlib import Path
import sqlite3
from typing import Optional
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator

from database import get_connection, init_db
from nlp_service import parse_voice_record, parse_voice_record_strict, transcribe_audio


app = FastAPI(title="Mom Bookkeeping API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AddRecordRequest(BaseModel):
    quantity: int = Field(..., gt=0, description="收货数量")
    record_date: date = Field(default_factory=date.today, description="流水日期")
    worker_id: Optional[int] = Field(default=None, gt=0)
    worker_name: Optional[str] = None
    task_type_id: Optional[int] = Field(default=None, gt=0)
    task_name: Optional[str] = None

    @model_validator(mode="after")
    def validate_references(self):
        if self.worker_id is None and not self.worker_name:
            raise ValueError("worker_id 和 worker_name 至少提供一个")
        if self.task_type_id is None and not self.task_name:
            raise ValueError("task_type_id 和 task_name 至少提供一个")
        return self


class VoiceInputRequest(BaseModel):
    voice_text: str
    record_date: date = Field(default_factory=date.today, description="语音对应日期")


class CreateTaskTypeRequest(BaseModel):
    name: str = Field(..., min_length=1, description="活计名称")
    upstream_price: float = Field(..., ge=0, description="上家单价")
    downstream_price: float = Field(..., ge=0, description="下家单价")


class CreateWorkerRequest(BaseModel):
    name: str = Field(..., min_length=1, description="工人称呼")


class UpdateRecordQuantityRequest(BaseModel):
    quantity: int = Field(..., gt=0, description="更新后的数量")


def _normalize_name(name: Optional[str]) -> Optional[str]:
    if name is None:
        return None
    normalized = name.strip()
    for suffix in ("的", "那活", "这活"):
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)].strip()
    return normalized


def _resolve_worker_id(worker_id: Optional[int], worker_name: Optional[str]) -> int:
    worker_name = _normalize_name(worker_name)
    with get_connection() as conn:
        if worker_id is not None:
            row = conn.execute("SELECT id FROM workers WHERE id = ?", (worker_id,)).fetchone()
            if row:
                return int(row["id"])
            raise HTTPException(status_code=404, detail=f"未找到 worker_id={worker_id}")

        row = conn.execute("SELECT id FROM workers WHERE name = ?", (worker_name,)).fetchone()
        if row:
            return int(row["id"])

        fallback_names = []
        if worker_name:
            if worker_name.startswith("同单元"):
                fallback_names.append(worker_name.replace("同单元", "", 1).strip())
            fallback_names.append(worker_name.replace(" ", ""))

        for candidate in fallback_names:
            row = conn.execute("SELECT id FROM workers WHERE name = ?", (candidate,)).fetchone()
            if row:
                return int(row["id"])

        raise HTTPException(status_code=404, detail=f"未找到工人: {worker_name}")


def _resolve_task_type_id(task_type_id: Optional[int], task_name: Optional[str]) -> int:
    task_name = _normalize_name(task_name)
    with get_connection() as conn:
        if task_type_id is not None:
            row = conn.execute("SELECT id FROM task_types WHERE id = ?", (task_type_id,)).fetchone()
            if row:
                return int(row["id"])
            raise HTTPException(status_code=404, detail=f"未找到 task_type_id={task_type_id}")

        row = conn.execute("SELECT id FROM task_types WHERE name = ?", (task_name,)).fetchone()
        if row:
            return int(row["id"])
        raise HTTPException(status_code=404, detail=f"未找到品类: {task_name}")


def _get_worker_by_name(worker_name: str):
    worker_name = _normalize_name(worker_name)
    with get_connection() as conn:
        row = conn.execute("SELECT id, name FROM workers WHERE name = ?", (worker_name,)).fetchone()
    return row


def _get_task_type_by_name(task_name: str):
    task_name = _normalize_name(task_name)
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, name, upstream_price, downstream_price
            FROM task_types
            WHERE name = ?
            """,
            (task_name,),
        ).fetchone()
    return row


def _fetch_record_by_id(record_id: int):
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                r.id,
                r.quantity,
                r.record_date,
                r.created_at,
                r.is_downstream_settled,
                r.is_upstream_settled,
                w.id AS worker_id,
                w.name AS worker_name,
                t.id AS task_type_id,
                t.name AS task_name,
                t.upstream_price,
                t.downstream_price
            FROM records r
            JOIN workers w ON w.id = r.worker_id
            JOIN task_types t ON t.id = r.task_type_id
            WHERE r.id = ?
            """,
            (record_id,),
        ).fetchone()
    return row


def _build_record_amounts(record_row):
    record = dict(record_row)
    quantity = record["quantity"]
    upstream_amount = quantity * record["upstream_price"]
    downstream_amount = quantity * record["downstream_price"]
    profit = upstream_amount - downstream_amount
    return {
        **record,
        "upstream_amount": round(upstream_amount, 2),
        "downstream_amount": round(downstream_amount, 2),
        "profit": round(profit, 2),
    }


def _create_record_by_names(worker_name: str, task_name: str, quantity: int, record_date: date):
    worker_id = _resolve_worker_id(worker_id=None, worker_name=worker_name)
    task_type_id = _resolve_task_type_id(task_type_id=None, task_name=task_name)

    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO records (worker_id, task_type_id, quantity, record_date)
            VALUES (?, ?, ?, ?)
            """,
            (worker_id, task_type_id, quantity, record_date.isoformat()),
        )
        record_id = cursor.lastrowid

    row = _fetch_record_by_id(record_id)
    if not row:
        raise HTTPException(status_code=500, detail="记录创建成功但读取失败")
    return _build_record_amounts(row)


def _settle_downstream(worker_name: str, target_date: date):
    worker_id = _resolve_worker_id(worker_id=None, worker_name=worker_name)
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE records
            SET is_downstream_settled = 1
            WHERE worker_id = ? AND record_date = ? AND is_downstream_settled = 0
            """,
            (worker_id, target_date.isoformat()),
        )
        return {"updated_count": cursor.rowcount, "worker_name": worker_name}


def _settle_upstream(target_date: date):
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE records
            SET is_upstream_settled = 1
            WHERE record_date = ? AND is_upstream_settled = 0
            """,
            (target_date.isoformat(),),
        )
        return {"updated_count": cursor.rowcount}


def _parse_record_date_or_default(record_date_text: Optional[str]) -> date:
    if not record_date_text:
        return date.today()
    try:
        return date.fromisoformat(record_date_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="record_date 格式必须为 YYYY-MM-DD") from exc


def _execute_action(parsed: dict, record_date: date):
    action = parsed.get("action")
    if action == "ADD_RECORD":
        worker_name = parsed.get("worker_name")
        task_name = parsed.get("task_name")
        quantity = parsed.get("quantity")
        if not worker_name or not task_name or not isinstance(quantity, int) or quantity <= 0:
            raise HTTPException(status_code=400, detail=f"ADD_RECORD 参数不完整: {parsed}")

        result = _create_record_by_names(
            worker_name=worker_name,
            task_name=task_name,
            quantity=quantity,
            record_date=record_date,
        )
        return {"action": action, "parsed": parsed, "result": result}

    if action == "SETTLE_DOWNSTREAM":
        worker_name = parsed.get("worker_name")
        if not worker_name:
            raise HTTPException(status_code=400, detail=f"SETTLE_DOWNSTREAM 缺少 worker_name: {parsed}")

        result = _settle_downstream(worker_name=worker_name, target_date=record_date)
        return {"action": action, "parsed": parsed, "result": result}

    if action == "SETTLE_UPSTREAM":
        result = _settle_upstream(target_date=record_date)
        return {"action": action, "parsed": parsed, "result": result}

    raise HTTPException(status_code=400, detail=f"不支持的 action: {action}, parsed={parsed}")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/task-types")
def get_task_types():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, name, upstream_price, downstream_price FROM task_types ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]


@app.get("/workers")
def get_workers():
    with get_connection() as conn:
        rows = conn.execute("SELECT id, name FROM workers ORDER BY id").fetchall()
        return [dict(row) for row in rows]


@app.post("/task-types")
def create_task_type(payload: CreateTaskTypeRequest):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="品类名称不能为空")

    try:
        with get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO task_types (name, upstream_price, downstream_price)
                VALUES (?, ?, ?)
                """,
                (name, payload.upstream_price, payload.downstream_price),
            )
            task_type_id = cursor.lastrowid
            row = conn.execute(
                """
                SELECT id, name, upstream_price, downstream_price
                FROM task_types
                WHERE id = ?
                """,
                (task_type_id,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"品类已存在: {name}") from exc

    if not row:
        raise HTTPException(status_code=500, detail="品类创建成功但读取失败")
    return dict(row)


@app.post("/workers")
def create_worker(payload: CreateWorkerRequest):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="工人称呼不能为空")

    try:
        with get_connection() as conn:
            cursor = conn.execute("INSERT INTO workers (name) VALUES (?)", (name,))
            worker_id = cursor.lastrowid
            row = conn.execute("SELECT id, name FROM workers WHERE id = ?", (worker_id,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"工人已存在: {name}") from exc

    if not row:
        raise HTTPException(status_code=500, detail="工人创建成功但读取失败")
    return dict(row)


@app.delete("/task-types/{task_type_id}")
def delete_task_type(task_type_id: int):
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, name FROM task_types WHERE id = ?", (task_type_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"未找到品类 id={task_type_id}")

        try:
            cursor = conn.execute("DELETE FROM task_types WHERE id = ?", (task_type_id,))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=409,
                detail=f"品类“{existing['name']}”已有流水记录，不能删除",
            ) from exc

        if cursor.rowcount <= 0:
            raise HTTPException(status_code=500, detail="删除失败")

        return {"deleted": True, "id": task_type_id, "name": existing["name"]}


@app.delete("/workers/{worker_id}")
def delete_worker(worker_id: int):
    with get_connection() as conn:
        existing = conn.execute("SELECT id, name FROM workers WHERE id = ?", (worker_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"未找到工人 id={worker_id}")

        try:
            cursor = conn.execute("DELETE FROM workers WHERE id = ?", (worker_id,))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=409,
                detail=f"工人“{existing['name']}”已有流水记录，不能删除",
            ) from exc

        if cursor.rowcount <= 0:
            raise HTTPException(status_code=500, detail="删除失败")

        return {"deleted": True, "id": worker_id, "name": existing["name"]}


@app.post("/records")
def add_record(payload: AddRecordRequest):
    if payload.worker_name and payload.task_name:
        return _create_record_by_names(
            worker_name=payload.worker_name,
            task_name=payload.task_name,
            quantity=payload.quantity,
            record_date=payload.record_date,
        )

    worker_id = _resolve_worker_id(payload.worker_id, payload.worker_name)
    task_type_id = _resolve_task_type_id(payload.task_type_id, payload.task_name)
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO records (worker_id, task_type_id, quantity, record_date)
            VALUES (?, ?, ?, ?)
            """,
            (worker_id, task_type_id, payload.quantity, payload.record_date.isoformat()),
        )
        record_id = cursor.lastrowid

    row = _fetch_record_by_id(record_id)
    if not row:
        raise HTTPException(status_code=500, detail="记录创建成功但读取失败")
    return _build_record_amounts(row)


@app.put("/records/{record_id}")
def update_record_quantity(record_id: int, payload: UpdateRecordQuantityRequest):
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM records WHERE id = ?", (record_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"未找到记录 id={record_id}")

        conn.execute("UPDATE records SET quantity = ? WHERE id = ?", (payload.quantity, record_id))

    updated_row = _fetch_record_by_id(record_id)
    if not updated_row:
        raise HTTPException(status_code=500, detail="更新成功但读取失败")
    return _build_record_amounts(updated_row)


@app.delete("/records/{record_id}")
def delete_record(record_id: int):
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM records WHERE id = ?", (record_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"未找到记录 id={record_id}")
        cursor = conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
        if cursor.rowcount <= 0:
            raise HTTPException(status_code=500, detail="删除失败")
    return {"deleted": True, "id": record_id}


@app.put("/records/{record_id}/settle")
def settle_record(record_id: int):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, is_downstream_settled FROM records WHERE id = ?", (record_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"未找到记录 id={record_id}")

        if row["is_downstream_settled"] == 1:
            return {"updated": False, "id": record_id, "is_downstream_settled": 1}

        conn.execute("UPDATE records SET is_downstream_settled = 1 WHERE id = ?", (record_id,))

    return {"updated": True, "id": record_id, "is_downstream_settled": 1}


@app.get("/records/summary")
def get_daily_summary(
    target_date: Optional[date] = None,
    query_date: Optional[date] = Query(default=None, alias="date"),
):
    day_obj = target_date or query_date or date.today()
    day = day_obj.isoformat()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                r.id,
                r.quantity,
                r.record_date,
                r.created_at,
                r.is_downstream_settled,
                r.is_upstream_settled,
                w.name AS worker_name,
                t.name AS task_name,
                t.upstream_price,
                t.downstream_price
            FROM records r
            JOIN workers w ON w.id = r.worker_id
            JOIN task_types t ON t.id = r.task_type_id
            WHERE r.record_date = ?
            ORDER BY r.created_at ASC
            """,
            (day,),
        ).fetchall()

    records = []
    total_upstream = 0.0
    total_downstream = 0.0
    for row in rows:
        item = dict(row)
        quantity = item["quantity"]
        upstream_amount = quantity * item["upstream_price"]
        downstream_amount = quantity * item["downstream_price"]
        profit = upstream_amount - downstream_amount
        total_upstream += upstream_amount
        total_downstream += downstream_amount
        records.append(
            {
                **item,
                "upstream_amount": round(upstream_amount, 2),
                "downstream_amount": round(downstream_amount, 2),
                "profit": round(profit, 2),
            }
        )

    total_profit = total_upstream - total_downstream
    return {
        "record_date": day,
        "records_count": len(records),
        "total_upstream_amount": round(total_upstream, 2),
        "total_downstream_amount": round(total_downstream, 2),
        "total_profit": round(total_profit, 2),
        "records": records,
    }


@app.post("/api/voice-input")
def voice_input(payload: VoiceInputRequest):
    try:
        parsed = parse_voice_record(payload.voice_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"语音解析失败: {exc}") from exc

    return _execute_action(parsed, payload.record_date)


@app.post("/api/voice-record")
async def voice_record(file: UploadFile = File(...), record_date: Optional[str] = Form(default=None)):
    target_date = _parse_record_date_or_default(record_date)
    suffix = (Path(file.filename or "").suffix or ".wav").lower()
    temp_dir = Path(__file__).resolve().parent / "temp_audio"
    temp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传音频为空")

        tmp_path = temp_dir / f"{uuid.uuid4().hex}{suffix}"
        tmp_path.write_bytes(content)

        transcript_text = transcribe_audio(str(tmp_path))
        parsed = parse_voice_record_strict(transcript_text)
        worker_name = parsed.get("worker", "")
        task_name = parsed.get("task_name", "")
        quantity = int(parsed.get("quantity", 0))

        if not worker_name or not task_name or quantity <= 0:
            raise HTTPException(status_code=400, detail=f"语音解析结果不完整: {parsed}")

        worker_row = _get_worker_by_name(worker_name)
        if not worker_row:
            raise HTTPException(status_code=404, detail="未找到该工人，请先在管理页添加")

        task_row = _get_task_type_by_name(task_name)
        if not task_row:
            raise HTTPException(status_code=404, detail="未找到该活计的单价信息，请先在管理页添加")

        result = _create_record_by_names(
            worker_name=worker_row["name"],
            task_name=task_row["name"],
            quantity=quantity,
            record_date=target_date,
        )
        return {
            "transcript_text": transcript_text,
            "parsed": parsed,
            "result": result,
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"语音记账处理失败: {exc}") from exc
    finally:
        await file.close()
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


@app.post("/api/upload-voice")
async def upload_voice(file: UploadFile = File(...), record_date: Optional[str] = Form(default=None)):
    target_date = _parse_record_date_or_default(record_date)
    suffix = (Path(file.filename or "").suffix or ".wav").lower()
    temp_dir = Path(__file__).resolve().parent / "temp_audio"
    temp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传音频为空")

        tmp_path = temp_dir / f"{uuid.uuid4().hex}{suffix}"
        tmp_path.write_bytes(content)

        transcript_text = transcribe_audio(str(tmp_path))
        parsed = parse_voice_record(transcript_text)
        handled = _execute_action(parsed, target_date)
        return {
            "transcript_text": transcript_text,
            **handled,
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"语音上传处理失败: {exc}") from exc
    finally:
        await file.close()
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
