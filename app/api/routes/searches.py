from datetime import date
import csv
import io

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.coverage_service import build_coverage_summary, resolve_requested_sources
from app.services.search_coordinator import search_coordinator
from app.services.search_service import SearchService

router = APIRouter(prefix="/searches", tags=["searches"])

class PersonInput(BaseModel):
    name: str


class SearchCreateRequest(BaseModel):
    persons: list[PersonInput] | None = None
    names: list[str] | None = None
    start_date: date
    end_date: date
    sources: list[str] | None = None
    unknown_convenio: bool = False
    event_categories: list[str] | None = None

    @property
    def resolved_names(self) -> list[str]:
        if self.persons:
            return [person.name for person in self.persons if person.name]
        if self.names:
            return [name for name in self.names if name]
        return []


class SearchDeleteRequest(BaseModel):
    search_ids: list[str] | None = None
    delete_all: bool = False


def _serialize_search(search: object) -> dict[str, object]:
    status = str(getattr(search, "status", "") or "")
    tasks = list(getattr(search, "tasks", None) or [])
    task_statuses = [str(getattr(task, "status", "") or "") for task in tasks]
    finished_tasks = sum(
        task_status in {"COMPLETED", "FAILED"}
        for task_status in task_statuses
    )
    running_task = next(
        (task for task in tasks if str(getattr(task, "status", "")) == "RUNNING"),
        None,
    )
    total_tasks = len(tasks)
    total_sources = int(getattr(search, "total_sources", 0) or 0)

    if status == "CANCEL_REQUESTED":
        progress_detail = "Encerrando a etapa atual com segurança..."
    elif status == "PENDING":
        progress_detail = "Aguardando o início da pesquisa..."
    elif (
        status == "RUNNING"
        and total_tasks
        and finished_tasks >= total_tasks - 1
        and int(getattr(search, "progress_percentage", 0) or 0) >= 95
    ):
        total_candidates = int(getattr(running_task, "total_candidates", 0) or 0)
        processed_candidates = int(getattr(running_task, "processed_candidates", 0) or 0)
        if total_candidates:
            progress_detail = (
                "Conferindo casos sem conclusão em todas as edições oficiais · "
                f"edição {min(total_candidates, processed_candidates + 1)} de {total_candidates}"
            )
        else:
            progress_detail = "Preparando a conferência previdenciária completa..."
    elif status == "RUNNING" and total_tasks:
        current_task = min(total_tasks, finished_tasks + 1)
        unit = "nome" if total_sources <= 1 else "etapa de nome e convênio"
        total_candidates = int(getattr(running_task, "total_candidates", 0) or 0)
        processed_candidates = int(getattr(running_task, "processed_candidates", 0) or 0)
        if total_candidates > 0:
            current_candidate = min(total_candidates, processed_candidates + 1)
            progress_detail = (
                f"Analisando {unit} {current_task} de {total_tasks} · "
                f"edição {current_candidate} de {total_candidates}"
            )
        else:
            progress_detail = (
                f"Consultando o portal oficial · {unit} {current_task} de {total_tasks}"
            )
    elif status == "RUNNING":
        progress_detail = "Preparando a consulta às fontes oficiais..."
    else:
        progress_detail = None

    return {
        "search_id": getattr(search, "id", None),
        "status": getattr(search, "status", None),
        "start_date": getattr(search, "start_date", None),
        "end_date": getattr(search, "end_date", None),
        "created_at": getattr(search, "created_at", None),
        "updated_at": getattr(search, "updated_at", None),
        "total_sources": total_sources,
        "total_editions": getattr(search, "total_editions", 0),
        "total_results": getattr(search, "total_results", 0),
        "progress_percentage": getattr(search, "progress_percentage", 0),
        "progress_detail": progress_detail,
        "completed_tasks": finished_tasks,
        "total_tasks": total_tasks,
        "current_processed_editions": int(
            getattr(running_task, "processed_candidates", 0) or 0
        ),
        "current_total_editions": int(
            getattr(running_task, "total_candidates", 0) or 0
        ),
        "can_resume": status in {"CANCELLED", "PARTIAL", "FAILED"}
        and any(str(getattr(task, "status", "")) != "COMPLETED" for task in tasks),
    }


def _serialize_source(source: object) -> dict[str, object]:
    return {
        "source_id": getattr(source, "source_id", None),
        "selected": getattr(source, "selected", False),
        "status": getattr(source, "status", None),
        "error_type": getattr(source, "error_type", None),
        "error_message": getattr(source, "error_message", None),
        "verification_status": getattr(source, "verification_status", None),
        "verification_processed": getattr(source, "verification_processed", 0),
        "verification_total": getattr(source, "verification_total", 0),
        "verification_message": getattr(source, "verification_message", None),
        "processed_at": getattr(source, "processed_at", None),
    }


def _serialize_result(result: object) -> dict[str, object]:
    return {
        "result_id": getattr(result, "id", None),
        "person_id": getattr(result, "person_id", None),
        "source_id": getattr(result, "source_id", None),
        "edition_id": getattr(result, "edition_id", None),
        "publication_id": getattr(result, "publication_id", None),
        "original_name": getattr(result, "original_name", None),
        "found_name": getattr(result, "found_name", None),
        "match_type": getattr(result, "match_type", None),
        "similarity": getattr(result, "similarity", None),
        "category": getattr(result, "category", None),
        "act_effect": getattr(result, "act_effect", None),
        "publication_date": getattr(result, "publication_date", None),
        "page": getattr(result, "page", None),
        "excerpt": getattr(result, "excerpt", None),
        "original_url": getattr(result, "original_url", None),
        "reviewed": getattr(result, "reviewed", False),
        "review_status": getattr(result, "review_status", None),
    }


_MOJIBAKE_MARKERS = ("Ã", "Â", "â€", "â€™", "â€œ", "â€")


def _repair_mojibake(value: str) -> str:
    if not any(marker in value for marker in _MOJIBAKE_MARKERS):
        return value

    candidates: list[str] = []
    for encoding in ("latin-1", "cp1252"):
        try:
            candidates.append(value.encode(encoding).decode("utf-8"))
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue

    if not candidates:
        return value

    def score(text: str) -> int:
        return sum(text.count(marker) for marker in _MOJIBAKE_MARKERS)

    repaired = min(candidates, key=score)
    return repaired if score(repaired) < score(value) else value


def _flatten_csv_text(value: object) -> object:
    if not isinstance(value, str):
        return value
    return " ".join(_repair_mojibake(value).split())


def _clean_csv_value(value: object) -> object:
    if isinstance(value, str):
        return _repair_mojibake(value)
    return value


def _build_csv_content(rows: list[dict[str, object]]) -> str:
    fieldnames = [
        "nome",
        "status",
        "categoria",
        "efeito",
        "data_publicacao",
        "fonte",
        "pagina",
        "trecho",
        "link",
        "publication_id",
    ]

    buffer = io.StringIO()
    buffer.write("\ufeff")
    buffer.write("sep=;\r\n")
    writer = csv.DictWriter(
        buffer,
        fieldnames=fieldnames,
        extrasaction="ignore",
        delimiter=";",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\r\n",
    )
    writer.writeheader()
    for row in rows:
        excel_row = {key: _clean_csv_value(value) for key, value in row.items()}
        excel_row["trecho"] = _flatten_csv_text(excel_row.get("trecho", ""))
        writer.writerow(excel_row)
    return buffer.getvalue()


@router.post("", status_code=202)
def create_search(payload: SearchCreateRequest) -> dict[str, object]:
    if not payload.resolved_names:
        raise HTTPException(status_code=400, detail="At least one name is required")

    try:
        resolved_sources, coverage_mode = resolve_requested_sources(
            unknown_convenio=payload.unknown_convenio,
            sources=payload.sources,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    effective_payload = payload.model_copy(update={"sources": resolved_sources})
    service = SearchService()
    try:
        try:
            search = service.create_search(effective_payload, run_processing=False)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        search_id = str(search.id)
        data = _serialize_search(search)
        data["sources"] = [
            _serialize_source(item) for item in service.get_search_sources(search_id)
        ]
    finally:
        service.close()

    if not search_coordinator.submit(search_id):
        failure_service = SearchService()
        try:
            failure_service.fail_search(
                search_id,
                RuntimeError("A pesquisa não pôde entrar na fila protegida"),
            )
        finally:
            failure_service.close()
        raise HTTPException(status_code=409, detail="Esta pesquisa já está em execução")

    data["coverage"] = build_coverage_summary(
        start_date=payload.start_date,
        end_date=payload.end_date,
        searched_sources=resolved_sources,
        mode=coverage_mode,
    )
    data["message"] = (
        "Pesquisa iniciada em todos os convênios implementados e habilitados. Você pode iniciar outra pesquisa enquanto esta continua."
        if payload.unknown_convenio
        else "Pesquisa iniciada nas fontes selecionadas. Você pode iniciar outra pesquisa enquanto esta continua."
    )
    return data


@router.get("")
def list_searches() -> list[dict[str, object]]:
    service = SearchService()
    try:
        return [_serialize_search(search) for search in service.list_searches()]
    finally:
        service.close()


@router.post("/delete-batch")
def delete_searches(payload: SearchDeleteRequest) -> dict[str, object]:
    requested_ids = list(dict.fromkeys(payload.search_ids or []))
    if payload.delete_all and requested_ids:
        raise HTTPException(
            status_code=400,
            detail="Escolha entre excluir as selecionadas ou excluir todo o histórico.",
        )
    if not payload.delete_all and not requested_ids:
        raise HTTPException(status_code=400, detail="Selecione pelo menos uma pesquisa.")
    if len(requested_ids) > 5000:
        raise HTTPException(status_code=400, detail="Seleção de pesquisas muito grande.")

    service = SearchService()
    try:
        try:
            deleted_ids = service.delete_searches(None if payload.delete_all else requested_ids)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "deleted": True,
            "deleted_count": len(deleted_ids),
            "deleted_search_ids": deleted_ids,
        }
    finally:
        service.close()


@router.get("/{search_id}")
def get_search(search_id: str) -> dict[str, object]:
    service = SearchService()
    try:
        search = service.get_search(search_id)
        if search is None:
            raise HTTPException(status_code=404, detail="Search not found")
        data = _serialize_search(search)
        data["sources"] = [_serialize_source(item) for item in service.get_search_sources(search_id)]
        return data
    finally:
        service.close()


@router.post("/{search_id}/cancel")
def cancel_search(search_id: str) -> dict[str, object]:
    try:
        search_coordinator.request_cancel(search_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Pesquisa não encontrada") from exc

    service = SearchService()
    try:
        search = service.get_search(search_id)
        if search is None:
            raise HTTPException(status_code=404, detail="Pesquisa não encontrada")
        data = _serialize_search(search)
        data["sources"] = [_serialize_source(item) for item in service.get_search_sources(search_id)]
        data["message"] = (
            "Interrupção solicitada. A etapa atual será encerrada com segurança sem bloquear outras pesquisas."
            if str(getattr(search, "status", "")) == "CANCEL_REQUESTED"
            else "A pesquisa foi interrompida e os resultados encontrados foram preservados."
        )
        return data
    finally:
        service.close()


@router.post("/{search_id}/resume", status_code=202)
def resume_search(search_id: str) -> dict[str, object]:
    if search_coordinator.is_running(search_id):
        raise HTTPException(
            status_code=409,
            detail="A etapa anterior ainda está sendo encerrada. Aguarde alguns segundos e tente retomar novamente.",
        )

    service = SearchService()
    try:
        if service.get_search(search_id) is None:
            raise HTTPException(status_code=404, detail="Pesquisa não encontrada")
        try:
            search = service.prepare_resume(search_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        data = _serialize_search(search)
        data["sources"] = [_serialize_source(item) for item in service.get_search_sources(search_id)]
    finally:
        service.close()

    if not search_coordinator.submit(search_id):
        raise HTTPException(status_code=409, detail="Esta pesquisa já está em execução")
    data["message"] = (
        "Pesquisa retomada com segurança. Etapas concluídas e resultados salvos serão preservados."
    )
    return data


@router.delete("/{search_id}")
def delete_search(search_id: str) -> dict[str, object]:
    service = SearchService()
    try:
        try:
            deleted = service.delete_search(search_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=409,
                detail="Interrompa a pesquisa e aguarde o encerramento antes de excluí-la.",
            ) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Pesquisa não encontrada")
        return {"deleted": True, "search_id": search_id}
    finally:
        service.close()


@router.get("/{search_id}/results")
def get_search_results(search_id: str) -> dict[str, object]:
    service = SearchService()
    try:
        search = service.get_search(search_id)
        if search is None:
            raise HTTPException(status_code=404, detail="Search not found")
        results = service.list_results(search_id)
        search_data = _serialize_search(search)
        search_data["sources"] = [_serialize_source(item) for item in service.get_search_sources(search_id)]
        return {
            "search": search_data,
            "results": [_serialize_result(result) for result in results],
        }
    finally:
        service.close()


@router.get("/{search_id}/report.csv")
def download_search_report(search_id: str) -> StreamingResponse:
    service = SearchService()
    try:
        try:
            rows = service.build_report_rows(search_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        service.close()

    content = _build_csv_content(rows)

    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="relatorio-{search_id}.csv"'},
    )
