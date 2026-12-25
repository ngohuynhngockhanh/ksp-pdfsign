"""Job runner cho câu hỏi công khai, tách owner theo session token."""
from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from . import facebook_catalog, public_training, sales_assistant, telegram, training
from .config import Settings
from .db import TrainingPublicQuery, TrainingPublicSession, get_session

logger = logging.getLogger(__name__)
_WEB_HISTORY_MAX_BYTES = 3_500


@dataclass
class _Job:
    owner_hash: str
    started_at: float
    status: str = "running"
    result: dict[str, Any] | None = None
    error: str = ""


_jobs: dict[str, _Job] = {}
_lock = threading.Lock()
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="inut-public-training")
_ttl_seconds = 30 * 60


def start(
    *,
    job_id: str,
    owner_token: str,
    settings: Settings,
    question: str,
    hermes_session_id: str = "",
    website_path: str = "",
    locale: str = "vi",
) -> str:
    question = question.strip()
    if not question or len(question.encode("utf-8")) > 2000:
        raise training.TrainingError("Câu hỏi phải từ 1 đến 2000 ký tự")
    owner_hash = public_training.public_training_token_hash(owner_token)
    with _lock:
        _cleanup_locked(time.monotonic())
        _jobs[job_id] = _Job(owner_hash=owner_hash, started_at=time.monotonic())
    _executor.submit(
        _run, job_id, owner_hash, owner_token, settings, question, hermes_session_id, website_path, locale,
    )
    return job_id


def get(owner_token: str, job_id: str) -> dict[str, Any] | None:
    now = time.monotonic()
    owner_hash = public_training.public_training_token_hash(owner_token)
    with _lock:
        _cleanup_locked(now)
        job = _jobs.get(job_id)
        if job is None or job.owner_hash != owner_hash:
            return None
        payload: dict[str, Any] = {"status": job.status, "stage": _stage(job, now)}
        if job.result is not None:
            payload["result"] = job.result
        if job.error:
            payload["error"] = job.error
        return payload


def public_training_token_hash(token: str) -> str:
    return public_training.public_training_token_hash(token)


def _extract_answer_text(raw_json: str) -> str:
    try:
        parsed = json.loads(raw_json or "{}")
    except ValueError:
        return ""
    current: Any = parsed
    for _ in range(3):
        if not isinstance(current, dict):
            return ""
        if isinstance(current.get("answer"), str):
            return current["answer"].strip()
        current = current.get("answer")
    return ""


def _build_session_history_context(job_id: str) -> str:
    gen = get_session()
    db = next(gen)
    try:
        current_row = db.query(TrainingPublicQuery).filter(TrainingPublicQuery.job_id == job_id).first()
        if current_row is None:
            return ""
        past_rows = (
            db.query(TrainingPublicQuery)
            .filter(
                TrainingPublicQuery.session_id == current_row.session_id,
                TrainingPublicQuery.id != current_row.id,
                TrainingPublicQuery.status == "done",
            )
            .order_by(TrainingPublicQuery.created_at.desc(), TrainingPublicQuery.id.desc())
            .limit(8)
            .all()
        )
        if not past_rows:
            return ""
        header = (
            "LỊCH SỬ HỘI THOẠI TRƯỚC ĐÓ CỦA KHÁCH (các lượt gần nhất; tiếp nối mạch tư vấn, "
            "nhớ kỹ thiết bị/bài toán khách đã nói, không hỏi lặp lại):"
        )
        used = len((header + "\n").encode("utf-8"))
        kept_reversed: list[str] = []
        # past_rows is ordered newest-first; keep newest turns first within the byte budget.
        for item in past_rows:
            q_text = " ".join(str(item.question or "").split())[:240]
            a_text = " ".join(_extract_answer_text(item.answer_json).split())[:320]
            turn_lines = []
            if q_text:
                turn_lines.append(f"Khách: {q_text}")
            if a_text:
                turn_lines.append(f"Tư vấn viên iNut: {a_text}")
            if not turn_lines:
                continue
            block = "\n".join(turn_lines)
            block_bytes = len((block + "\n").encode("utf-8"))
            if used + block_bytes > _WEB_HISTORY_MAX_BYTES:
                break
            kept_reversed.append(block)
            used += block_bytes
        if not kept_reversed:
            return ""
        kept_reversed.reverse()
        return "\n".join([header, *kept_reversed])
    except Exception:  # noqa: BLE001
        return ""
    finally:
        gen.close()


def _session_turn_meta(job_id: str) -> tuple[int, str, bool, str]:
    """Return (session_id, phone_last4, is_first_turn, inferred_product_path) for a public job."""
    gen = get_session()
    db = next(gen)
    try:
        current_row = db.query(TrainingPublicQuery).filter(TrainingPublicQuery.job_id == job_id).first()
        if current_row is None:
            return (0, "", False, "")
        session_row = db.query(TrainingPublicSession).filter(TrainingPublicSession.id == current_row.session_id).first()
        phone_last4 = str(session_row.phone_last4 or "") if session_row is not None else ""
        past_rows = (
            db.query(TrainingPublicQuery)
            .filter(
                TrainingPublicQuery.session_id == current_row.session_id,
                TrainingPublicQuery.id != current_row.id,
            )
            .order_by(TrainingPublicQuery.created_at.desc(), TrainingPublicQuery.id.desc())
            .limit(8)
            .all()
        )
        is_first_turn = len(past_rows) == 0
        inferred_path = ""
        for item in past_rows:
            if item.status != "done":
                continue
            candidates = (str(item.question or ""), _extract_answer_text(item.answer_json))
            for text in candidates:
                matches = facebook_catalog.matching_products(text)
                if matches:
                    inferred_path = str(matches[0].get("url") or "")
                    break
            if inferred_path:
                break
        return (int(current_row.session_id), phone_last4, is_first_turn, inferred_path)
    except Exception:  # noqa: BLE001
        return (0, "", False, "")
    finally:
        gen.close()


def _run(
    job_id: str,
    owner_hash: str,
    owner_token: str,
    settings: Settings,
    question: str,
    hermes_session_id: str,
    website_path: str = "",
    locale: str = "vi",
) -> None:
    started = time.monotonic()
    session_key = hermes_session_id or f"public-{owner_hash[:32]}"
    try:
        sess_id, phone_last4, is_first_turn, inferred_path = _session_turn_meta(job_id)
        is_handoff = sales_assistant.is_human_handoff_request(question)
        if sess_id > 0 and (is_first_turn or is_handoff):
            try:
                telegram.enqueue_public_lead_alert(
                    sess_id, phone_last4, question, website_path, settings, is_handoff=is_handoff,
                )
            except Exception:  # noqa: BLE001 - lead alerting must never break chat reply
                pass
        effective_path_for_local = website_path
        if inferred_path and facebook_catalog.entry_for_website_path(website_path) is None:
            effective_path_for_local = inferred_path
        fast_reply = sales_assistant.local_reply(
            question, has_session_phone=True, website_path=effective_path_for_local,
        )
        if fast_reply:
            result = sales_assistant.sanitize_result(
                {
                    "sessionId": session_key,
                    "answer": {
                        "answer": fast_reply,
                        "sourceBasis": "documentation-only",
                        "documentationEvidence": [],
                        "videoEvidence": [],
                        "generalGuidance": "",
                        "warnings": [],
                        "followUps": [],
                    },
                },
                mode=sales_assistant.SALES_MODE,
            )
            result = public_training.sanitize_public_result(result, settings)
            _finish_db(job_id, "done", result, started)
            with _lock:
                job = _jobs.get(job_id)
                if job is not None:
                    job.status = "done"
                    job.result = result
            return
        history_context = _build_session_history_context(job_id)
        web_context = sales_assistant.context(
            question,
            channel="Website inut.vn",
            website_path=website_path,
            locale=locale,
            has_session_phone=True,
            history_block=history_context,
        )
        result = training.ask(
            settings,
            question,
            session_key,
            personal_context=web_context,
            assistant_mode=sales_assistant.SALES_MODE,
        )
        result = public_training.sanitize_public_result(result, settings)
    except Exception as exc:  # noqa: BLE001
        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        safe_error = " ".join(str(exc or type(exc).__name__).split())[:240]
        logger.warning(
            "public_training_job_failed job_id=%s duration_ms=%s error=%s",
            job_id, duration_ms, safe_error,
        )
        try:
            telegram.enqueue_assistant_error_alert("web", safe_error, question, settings, ref=job_id)
        except Exception:  # noqa: BLE001 - ops alerting must never break reply path
            pass
        fallback = sales_assistant.sales_fallback(
            question, has_session_phone=True, website_path=website_path,
        )
        result = public_training.sanitize_public_result(
            {"sessionId": session_key, "answer": fallback},
            settings,
        )
        _finish_db(job_id, "done", result, started, stage="Tư vấn nhanh (tạm thời chưa kết nối AI)")
        with _lock:
            job = _jobs.get(job_id)
            if job is not None:
                job.status = "done"
                job.result = result
        return
    _finish_db(job_id, "done", result, started)
    with _lock:
        job = _jobs.get(job_id)
        if job is not None:
            job.status = "done"
            job.result = result


def _finish_db(
    job_id: str,
    status: str,
    result: dict[str, Any],
    started: float,
    *,
    stage: str = "",
) -> None:
    gen = get_session()
    db = next(gen)
    try:
        row = db.query(TrainingPublicQuery).filter(TrainingPublicQuery.job_id == job_id).first()
        if row is not None:
            row.status = status
            row.stage = stage or ("Hoàn tất câu trả lời có nguồn" if status == "done" else "Không thể hoàn tất")
            row.answer_json = json.dumps(result, ensure_ascii=False)
            row.completed_at = datetime.now(timezone.utc)
            row.duration_ms = max(0, int((time.monotonic() - started) * 1000))
            db.commit()
    finally:
        gen.close()


def _stage(job: _Job, now: float) -> str:
    if job.status == "done":
        return "Hoàn tất câu trả lời có nguồn"
    if job.status == "failed":
        return "Không thể hoàn tất"
    elapsed = now - job.started_at
    if elapsed < 8:
        return "Đang tìm trong kho iNut"
    if elapsed < 25:
        return "Đang đọc tài liệu và video liên quan"
    return "Đang tổng hợp câu trả lời và trích nguồn"


def _cleanup_locked(now: float) -> None:
    expired = [job_id for job_id, job in _jobs.items() if now - job.started_at > _ttl_seconds]
    for job_id in expired:
        del _jobs[job_id]
