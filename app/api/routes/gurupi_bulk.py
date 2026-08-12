from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.gurupi_bulk_search_service import GurupiPrefBulkSearchService


router = APIRouter(prefix="/gurupi-pref/bulk", tags=["Gurupi PREF - pesquisa em massa"])

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_JOB_DIR = _PROJECT_ROOT / "data" / "gurupi_bulk_jobs"
_JOB_ID_RE = re.compile(r"^gurupi-bulk-[a-f0-9]{32}$")


class GurupiBulkSearchRequest(BaseModel):
    convenio: Literal["GURUPI_PREF"] = "GURUPI_PREF"
    names: list[str] = Field(min_length=1, max_length=500)
    start_date: date
    end_date: date


def _job_path(job_id: str) -> Path:
    if not _JOB_ID_RE.fullmatch(job_id):
        raise ValueError("Invalid Gurupi bulk job id")
    _JOB_DIR.mkdir(parents=True, exist_ok=True)
    return _JOB_DIR / f"{job_id}.json"


def _read_job(job_id: str) -> dict[str, object] | None:
    try:
        path = _job_path(job_id)
    except ValueError:
        return None
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_job(job_id: str, data: dict[str, object]) -> None:
    path = _job_path(job_id)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    temp_path.replace(path)


def _update_job(job_id: str, **updates: object) -> dict[str, object]:
    current = _read_job(job_id) or {"job_id": job_id}
    current.update(updates)
    current["updated_at"] = datetime.now().isoformat()
    _write_job(job_id, current)
    return current


def _run_bulk_job(job_id: str, names: list[str], start_date: str, end_date: str) -> None:
    _update_job(job_id, status="RUNNING", progress_percentage=0)

    def progress(payload: dict[str, object]) -> None:
        edition_index = int(payload.get("edition_index") or 0)
        total_editions = int(payload.get("total_editions") or 0)
        percentage = int((edition_index / total_editions) * 100) if total_editions else 0
        _update_job(
            job_id,
            status="RUNNING",
            progress_percentage=percentage,
            current_edition=payload.get("edition_number"),
            current_publication_id=payload.get("publication_id"),
            current_publication_date=payload.get("publication_date"),
            current_status=payload.get("status"),
            events_found=payload.get("events", 0),
            errors_found=payload.get("errors", 0),
            processed_editions=edition_index,
            total_editions=total_editions,
        )

    try:
        result = GurupiPrefBulkSearchService().run(
            names=names,
            start_date=start_date,
            end_date=end_date,
            progress_callback=progress,
        )
        _update_job(
            job_id,
            status=result.get("status", "COMPLETED"),
            progress_percentage=100,
            total_names=result.get("total_names", 0),
            total_editions=result.get("total_editions", 0),
            processed_editions=result.get("processed_editions", 0),
            total_events=result.get("total_events", 0),
            names_with_events=result.get("names_with_events", 0),
            names_without_events=result.get("names_without_events", 0),
            result=result,
            finished_at=datetime.now().isoformat(),
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="FAILED",
            error_type=type(exc).__name__,
            error_message=str(exc),
            finished_at=datetime.now().isoformat(),
        )


@router.post("")
def create_gurupi_bulk_search(
    payload: GurupiBulkSearchRequest,
    background_tasks: BackgroundTasks,
) -> dict[str, object]:
    if payload.start_date > payload.end_date:
        raise HTTPException(status_code=400, detail="start_date must not be after end_date")

    clean_names = [" ".join(name.split()).strip() for name in payload.names if name and name.strip()]
    if not clean_names:
        raise HTTPException(status_code=400, detail="At least one name is required")

    job_id = f"gurupi-bulk-{uuid4().hex}"
    state = {
        "job_id": job_id,
        "convenio": payload.convenio,
        "scope": "GURUPI_PREF",
        "status": "PENDING",
        "progress_percentage": 0,
        "submitted_names": len(clean_names),
        "start_date": payload.start_date.isoformat(),
        "end_date": payload.end_date.isoformat(),
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "status_endpoint": f"/api/gurupi-pref/bulk/{job_id}",
        "report_endpoint": f"/api/gurupi-pref/bulk/{job_id}/report.csv",
    }
    _write_job(job_id, state)
    background_tasks.add_task(
        _run_bulk_job,
        job_id,
        clean_names,
        payload.start_date.isoformat(),
        payload.end_date.isoformat(),
    )
    return state


@router.get("/{job_id}")
def get_gurupi_bulk_search(job_id: str) -> dict[str, object]:
    state = _read_job(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Gurupi bulk search not found")
    return state


def _build_report_rows(result: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for event in result.get("events", []):
        if not isinstance(event, dict):
            continue
        rows.append(
            {
                "nome": event.get("name", ""),
                "status": "EVENTO_RELEVANTE",
                "categoria": event.get("category", ""),
                "efeito": event.get("act_effect", ""),
                "data_publicacao": event.get("publication_date", ""),
                "edicao": event.get("edition_number", ""),
                "pagina": event.get("page", ""),
                "trecho": " ".join(str(event.get("excerpt", "")).split()),
                "link": event.get("original_url", ""),
            }
        )

    for name in result.get("no_event_names", []):
        rows.append(
            {
                "nome": name,
                "status": "SEM_EVENTO_RELEVANTE",
                "categoria": "",
                "efeito": "",
                "data_publicacao": "",
                "edicao": "",
                "pagina": "",
                "trecho": "",
                "link": "",
            }
        )
    return rows


@router.get("/{job_id}/report.csv")
def download_gurupi_bulk_report(job_id: str) -> StreamingResponse:
    state = _read_job(job_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Gurupi bulk search not found")

    result = state.get("result")
    if not isinstance(result, dict):
        raise HTTPException(status_code=409, detail="Pesquisa ainda não possui relatório final")

    fieldnames = [
        "nome",
        "status",
        "categoria",
        "efeito",
        "data_publicacao",
        "edicao",
        "pagina",
        "trecho",
        "link",
    ]
    buffer = io.StringIO()
    buffer.write("\ufeff")
    buffer.write("sep=;\r\n")
    writer = csv.DictWriter(
        buffer,
        fieldnames=fieldnames,
        delimiter=";",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\r\n",
    )
    writer.writeheader()
    writer.writerows(_build_report_rows(result))

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{job_id}.csv"'},
    )
