from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, validator


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "queue.db"
TEMPLATES_DIR = BASE_DIR / "templates"

STATUS_WAITING = "Waiting"
STATUS_PROCESSING = "Processing"
STATUS_WAITING_RESULTS = "WaitingResults"
STATUS_DONE = "Done"

STATUS_LABELS = {
    STATUS_WAITING: "Đang chờ",
    STATUS_PROCESSING: "Đang kiểm tra",
    STATUS_WAITING_RESULTS: "Chờ kết quả",
    STATUS_DONE: "Xong",
}

DB_LOCK = threading.RLock()

app = FastAPI(title="He thong goi so noi bo")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


class CreateTicketsRequest(BaseModel):
    numbers: str
    customer_name: str = ""

    @validator("numbers")
    @classmethod
    def validate_numbers(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Vui long nhap it nhat 1 so.")
        return cleaned


class CallNewTicketRequest(BaseModel):
    customer_name: str = ""


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.isolation_level = None
    return connection


def initialize_database() -> None:
    with DB_LOCK:
        with get_connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_number TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('Waiting', 'Processing', 'WaitingResults', 'Done')),
                    created_date TEXT NOT NULL,
                    customer_name TEXT,
                    last_called_time TEXT
                )
                """
            )


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "ticket_number": row["ticket_number"],
        "status": row["status"],
        "status_label": STATUS_LABELS[row["status"]],
        "customer_name": row["customer_name"],
        "created_date": row["created_date"],
        "last_called_time": row["last_called_time"],
    }


def fetch_queue_snapshot() -> dict[str, Any]:
    today = str(date.today())
    with DB_LOCK:
        with get_connection() as connection:
            processing_row = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE status = ? AND created_date = ? ORDER BY last_called_time DESC, id DESC LIMIT 1",
                (STATUS_PROCESSING, today),
            ).fetchone()
            processing_rows = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE status = ? AND created_date = ? ORDER BY id ASC",
                (STATUS_PROCESSING, today),
            ).fetchall()
            waiting_rows = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE status = ? AND created_date = ? ORDER BY id ASC",
                (STATUS_WAITING, today),
            ).fetchall()
            waiting_results_rows = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE status = ? AND created_date = ? ORDER BY id ASC",
                (STATUS_WAITING_RESULTS, today),
            ).fetchall()
            done_rows = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE status = ? AND created_date = ? ORDER BY id DESC",
                (STATUS_DONE, today),
            ).fetchall()
            counts = connection.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'Waiting' THEN 1 ELSE 0 END) AS waiting_count,
                    SUM(CASE WHEN status = 'Processing' THEN 1 ELSE 0 END) AS processing_count,
                    SUM(CASE WHEN status = 'WaitingResults' THEN 1 ELSE 0 END) AS waiting_results_count,
                    SUM(CASE WHEN status = 'Done' THEN 1 ELSE 0 END) AS done_count
                FROM tickets
                WHERE created_date = ?
                """,
                (today,),
            ).fetchone()

    return {
        "processing": row_to_dict(processing_row),
        "processing_list": [row_to_dict(row) for row in processing_rows],
        "waiting": [row_to_dict(row) for row in waiting_rows],
        "waiting_results": [row_to_dict(row) for row in waiting_results_rows],
        "done_list": [row_to_dict(row) for row in done_rows],
        "counts": {
            "waiting": int(counts["waiting_count"] or 0),
            "processing": int(counts["processing_count"] or 0),
            "waiting_results": int(counts["waiting_results_count"] or 0),
            "done": int(counts["done_count"] or 0),
        },
    }


def fetch_all_tickets() -> list[dict[str, Any]]:
    today = str(date.today())
    with DB_LOCK:
        with get_connection() as connection:
            rows = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE created_date = ? ORDER BY id ASC",
                (today,),
            ).fetchall()
    return [row_to_dict(row) for row in rows]


def normalize_number_list(raw_numbers: str) -> list[str]:
    parts = [part.strip() for part in raw_numbers.replace("\n", ",").split(",")]
    numbers = [part for part in parts if part]
    if not numbers:
        raise HTTPException(
            status_code=400, detail="Vui long nhap it nhat 1 so hop le."
        )
    return numbers


@app.on_event("startup")
def on_startup() -> None:
    initialize_database()


@app.get("/", include_in_schema=False)
def root() -> JSONResponse:
    return JSONResponse({"message": "He thong goi so noi bo da san sang."})


@app.get("/dang-ky", response_class=HTMLResponse, include_in_schema=False)
def page_dang_ky(request: Request):
    return templates.TemplateResponse("dang_ky.html", {"request": request})


@app.get("/goi-so", response_class=HTMLResponse, include_in_schema=False)
def page_goi_so(request: Request):
    return templates.TemplateResponse("goi_so.html", {"request": request})


@app.get("/xem-so", response_class=HTMLResponse, include_in_schema=False)
def page_xem_so(request: Request):
    return templates.TemplateResponse("xem_so.html", {"request": request})


@app.get("/api/queue")
def get_queue() -> dict[str, Any]:
    return fetch_queue_snapshot()


@app.get("/api/tickets")
def get_tickets() -> dict[str, Any]:
    return {"tickets": fetch_all_tickets()}


@app.post("/api/tickets")
def create_tickets(payload: CreateTicketsRequest) -> dict[str, Any]:
    numbers = normalize_number_list(payload.numbers)
    today = str(date.today())

    created: list[dict[str, Any]] = []
    with DB_LOCK:
        with get_connection() as connection:
            today_count = connection.execute(
                "SELECT COUNT(*) as cnt FROM tickets WHERE created_date = ?", (today,)
            ).fetchone()["cnt"]

            for idx, number in enumerate(numbers):
                ticket_number = str(today_count + idx + 1)
                cursor = connection.execute(
                    "INSERT INTO tickets (ticket_number, status, created_date, customer_name, last_called_time) VALUES (?, ?, ?, ?, NULL)",
                    (ticket_number, STATUS_WAITING, today, payload.customer_name),
                )
                created.append(
                    {
                        "id": cursor.lastrowid,
                        "ticket_number": ticket_number,
                        "status": STATUS_WAITING,
                        "status_label": STATUS_LABELS[STATUS_WAITING],
                    }
                )

    return {
        "message": f"Da cap {len(created)} so moi.",
        "created": created,
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/{ticket_id}/process")
def mark_processing(ticket_id: int) -> dict[str, Any]:
    with DB_LOCK:
        with get_connection() as connection:
            target = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(
                    status_code=404, detail="Khong tim thay so can xu ly."
                )
            if target["status"] == STATUS_PROCESSING:
                # Update last called time to support sorting on recall
                now_str = datetime.now().isoformat()
                connection.execute(
                    "UPDATE tickets SET last_called_time = ? WHERE id = ?",
                    (now_str, ticket_id),
                )
                return {
                    "message": "Da cap nhat gio goi lai.",
                    "ticket": row_to_dict(target),
                    "queue": fetch_queue_snapshot(),
                }
            if target["status"] != STATUS_WAITING:
                raise HTTPException(
                    status_code=409, detail="Chi co the xu ly so Dang cho."
                )

            now_str = datetime.now().isoformat()
            connection.execute(
                "UPDATE tickets SET status = ?, last_called_time = ? WHERE id = ?",
                (STATUS_PROCESSING, now_str, ticket_id),
            )

    return {
        "message": "Da chuyen so sang Dang xu ly.",
        "ticket_id": ticket_id,
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/call")
def call_new_ticket(payload: CallNewTicketRequest) -> dict[str, Any]:
    today = str(date.today())
    now_str = datetime.now().isoformat()
    with DB_LOCK:
        with get_connection() as connection:
            today_count = connection.execute(
                "SELECT COUNT(*) as cnt FROM tickets WHERE created_date = ?", (today,)
            ).fetchone()["cnt"]

            ticket_number = str(today_count + 1)
            cursor = connection.execute(
                "INSERT INTO tickets (ticket_number, status, created_date, customer_name, last_called_time) VALUES (?, ?, ?, ?, ?)",
                (ticket_number, STATUS_PROCESSING, today, payload.customer_name, now_str),
            )
            ticket_id = cursor.lastrowid
            new_ticket = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()

    return {
        "message": f"Da goi so moi: {ticket_number}.",
        "ticket": row_to_dict(new_ticket),
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/{ticket_id}/wait-results")
def mark_waiting_results(ticket_id: int) -> dict[str, Any]:
    with DB_LOCK:
        with get_connection() as connection:
            target = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(
                    status_code=404, detail="Khong tim thay so."
                )
            if target["status"] != STATUS_PROCESSING:
                raise HTTPException(
                    status_code=409, detail="Chi co the chuyen sang Cho ket qua tu trang thai Dang kiem tra."
                )

            connection.execute(
                "UPDATE tickets SET status = ? WHERE id = ?",
                (STATUS_WAITING_RESULTS, ticket_id),
            )

    return {
        "message": "Da chuyen so sang Cho ket qua.",
        "ticket_id": ticket_id,
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/{ticket_id}/recall")
def recall_ticket(ticket_id: int) -> dict[str, Any]:
    with DB_LOCK:
        with get_connection() as connection:
            target = connection.execute(
                "SELECT id, ticket_number, status FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(
                    status_code=404, detail="Khong tim thay so."
                )
            if target["status"] != STATUS_PROCESSING:
                raise HTTPException(
                    status_code=409, detail="Chi co the goi lai so dang cho nhan thiet bi."
                )

            now_str = datetime.now().isoformat()
            connection.execute(
                "UPDATE tickets SET last_called_time = ? WHERE id = ?",
                (now_str, ticket_id),
            )

    return {
        "message": "Da goi lai so.",
        "ticket_id": ticket_id,
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/{ticket_id}/skip")
def skip_ticket(ticket_id: int) -> dict[str, Any]:
    with DB_LOCK:
        with get_connection() as connection:
            target = connection.execute(
                "SELECT id, ticket_number, status, customer_name FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(
                    status_code=404, detail="Khong tim thay so."
                )
            if target["status"] != STATUS_PROCESSING:
                raise HTTPException(
                    status_code=409, detail="Chi co the bo qua so dang cho nhan thiet bi."
                )

            new_name = target["customer_name"] or ""
            if "(Qua lượt)" not in new_name:
                new_name = f"{new_name} (Qua lượt)".strip()

            connection.execute(
                "UPDATE tickets SET status = ?, customer_name = ? WHERE id = ?",
                (STATUS_DONE, new_name, ticket_id),
            )

    return {
        "message": "Da bo qua so.",
        "ticket_id": ticket_id,
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/{ticket_id}/send-back")
def send_back_ticket(ticket_id: int) -> dict[str, Any]:
    with DB_LOCK:
        with get_connection() as connection:
            target = connection.execute(
                "SELECT id, ticket_number, status FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(
                    status_code=404, detail="Khong tim thay so."
                )
            if target["status"] != STATUS_PROCESSING:
                raise HTTPException(
                    status_code=409, detail="Chi co the cho lai so dang cho nhan thiet bi."
                )

            connection.execute(
                "UPDATE tickets SET status = ?, last_called_time = NULL WHERE id = ?",
                (STATUS_WAITING, ticket_id),
            )

    return {
        "message": "Da cho lai so vao hang cho.",
        "ticket_id": ticket_id,
        "queue": fetch_queue_snapshot(),
    }


@app.post("/api/tickets/{ticket_id}/done")
def mark_done(ticket_id: int) -> dict[str, Any]:
    with DB_LOCK:
        with get_connection() as connection:
            target = connection.execute(
                "SELECT id, ticket_number, status, customer_name, created_date, last_called_time FROM tickets WHERE id = ?",
                (ticket_id,),
            ).fetchone()
            if target is None:
                raise HTTPException(
                    status_code=404, detail="Khong tim thay so can hoan thanh."
                )
            if target["status"] not in (STATUS_PROCESSING, STATUS_WAITING_RESULTS):
                raise HTTPException(
                    status_code=409, detail="Chi co the hoan thanh so dang kiem tra hoac cho ket qua."
                )

            connection.execute(
                "UPDATE tickets SET status = ? WHERE id = ?",
                (STATUS_DONE, ticket_id),
            )

    return {
        "message": "Da chuyen so sang Xong.",
        "ticket_id": ticket_id,
        "queue": fetch_queue_snapshot(),
    }


@app.exception_handler(HTTPException)
def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
