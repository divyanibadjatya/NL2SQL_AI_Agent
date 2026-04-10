import os
import json
import uuid
import time
import logging
from typing import Any, Dict, List, Optional
import sqlite3

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

# Prevent OpenBLAS / numpy from over-allocating threads
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from vanna_setup import DB_PATH, build_agent
from vanna.servers.fastapi import VannaFastAPIServer
from vanna.core.user import RequestContext, User
from vanna.core.tool import ToolContext

SEED_TABLE = "agent_seed_pairs"

# 1. Initialize Vanna
agent = build_agent(database_path=str(DB_PATH))
server = VannaFastAPIServer(agent)
app = server.create_app()

# Override default Vanna /health route
app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != "/health"]

# 2. Setup Structured Logger
logger = logging.getLogger("nl2sql")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())

# ----- Models -----

class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000)

class ChatResponse(BaseModel):
    message: str
    sql_query: Optional[str] = None
    columns: List[str] = []
    rows: List[List[Any]] = []
    row_count: int = 0
    chart: Optional[Dict[str, Any]] = None
    chart_type: Optional[str] = None

# ----- Utilities -----

class TTLCache:
    """Simple in-memory cache to quickly answer repeated queries."""
    def __init__(self, ttl_seconds: int = 120):
        self.ttl = ttl_seconds
        self._store: Dict[str, tuple[float, Dict[str, Any]]] = {}

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        item = self._store.get(key)
        if not item: return None
        ts, value = item
        if (time.time() - ts) > self.ttl:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Dict[str, Any]) -> None:
        self._store[key] = (time.time(), value)

class RateLimiter:
    """Basic IP token-bucket rate limiter to prevent spam."""
    def __init__(self, capacity: int, window_seconds: int):
        self.capacity = capacity
        self.refill_rate = capacity / max(1, window_seconds)
        self._buckets: Dict[str, tuple[float, float]] = {}

    def allow(self, key: str) -> bool:
        now = time.time()
        tokens, last = self._buckets.get(key, (float(self.capacity), now))
        tokens = min(float(self.capacity), tokens + (now - last) * self.refill_rate)
        
        if tokens < 1.0:
            self._buckets[key] = (tokens, now)
            return False
            
        self._buckets[key] = (tokens - 1.0, now)
        return True

limit_requests = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))
limit_window = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
cache_ttl = int(os.getenv("CACHE_TTL_SECONDS", "300"))

CHAT_CACHE = TTLCache(ttl_seconds=cache_ttl)
LIMITER = RateLimiter(capacity=limit_requests, window_seconds=limit_window)

# ----- Output Parsing Helpers -----

def _extract_table_payload(obj: Any) -> Optional[Dict[str, Any]]:
    for candidate in [obj, getattr(obj, "rich_component", None), getattr(obj, "simple_component", None)]:
        if candidate is None: continue
        cols, rows = getattr(candidate, "columns", None), getattr(candidate, "rows", None)
        if isinstance(cols, list) and isinstance(rows, list):
            return {"columns": cols, "rows": rows}
    return None

def _extract_notification_text(obj: Any) -> Optional[str]:
    txt = getattr(getattr(obj, "simple_component", None), "text", None)
    return txt.strip() if isinstance(txt, str) and txt.strip() else None

def _extract_sql_from_text(text: str) -> Optional[str]:
    marker = "SQL_QUERY:"
    if marker not in text: return None
    first_line = text.splitlines()[0].strip()
    return first_line[len(marker):].strip() if first_line.startswith(marker) else None

def _clean_message(text: str) -> str:
    if not text: return text
    lines = text.splitlines()
    if lines and lines[0].startswith("SQL_QUERY:"):
        return "\n".join(lines[1:]).strip()
    return text.strip()

def _normalize_rows(columns: List[str], rows: Any) -> List[List[Any]]:
    if not isinstance(rows, list) or not rows: return []
    if isinstance(rows[0], dict):
        return [[row.get(col) for col in columns] for row in rows]
    return rows

def _normalize_plotly_chart(chart_dict: Dict[str, Any]) -> Dict[str, Any]:
    return {"data": chart_dict.get("data", []), "layout": chart_dict.get("layout", {})}

def _infer_chart_type_from_plotly(chart_dict: Dict[str, Any]) -> Optional[str]:
    traces = chart_dict.get("data")
    if not isinstance(traces, list) or not traces: return None
    t0 = traces[0]
    return t0["type"] if isinstance(t0, dict) and isinstance(t0.get("type"), str) else None


# ----- Application Lifecycle -----

@app.on_event("startup")
async def _startup_seed_memory() -> None:
    """Loads default sample SQL seeds into agent memory on startup."""
    conn = sqlite3.connect(str(DB_PATH))
    try:
        rows = conn.execute(f"SELECT question, sql FROM {SEED_TABLE}").fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        conn.close()

    if not rows: return

    memory = agent.agent_memory
    user = User(id="startup", username="startup", group_memberships=["users"], metadata={})
    ctx = ToolContext(
        user=user, conversation_id="setup", request_id=str(uuid.uuid4()),
        agent_memory=memory, metadata={}, observability_provider=None
    )

    for (q, sql) in rows:
        try:
            if not q or not sql: continue
            await memory.save_tool_usage(
                question=str(q).strip(), tool_name="run_sql", args={"sql": str(sql).strip()},
                context=ctx, success=True, metadata={"source": "seed_memory.py"}
            )
        except Exception:
            continue


# ----- API Routes -----

@app.get("/health")
async def health() -> Dict[str, Any]:
    db_ok, seed_items = False, 0
    try:
        conn = sqlite3.connect(str(DB_PATH))
        db_ok = conn.execute("SELECT 1").fetchone() is not None
        seed_items = conn.execute(f"SELECT COUNT(*) FROM {SEED_TABLE}").fetchone()[0]
        conn.close()
    except Exception:
        pass
    return {"status": "ok", "database": "connected" if db_ok else "error", "agent_memory_items": seed_items}


@app.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    question = payload.question.strip()
    client_ip = request.client.host if request.client else "unknown"

    # Validation & Rate Limiting Guardrails
    if not LIMITER.allow(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again soon.")

    cache_key = f"{client_ip}:{question.lower()}"
    if cached := CHAT_CACHE.get(cache_key):
        logger.info(json.dumps({"event": "cache_hit", "client_ip": client_ip}))
        return ChatResponse(**cached)

    req_ctx = RequestContext(
        cookies=dict(request.cookies), headers={k: v for k, v in request.headers.items()},
        remote_addr=client_ip, query_params=dict(request.query_params), metadata={}
    )

    sql_query, columns, rows, chart, chart_type, final_message = None, [], [], None, None, None

    try:
        logger.info(json.dumps({"event": "chat_start", "client_ip": client_ip, "question": question}))
        
        # Stream response from Vanna and capture structured data
        async for component in agent.send_message(req_ctx, question):
            if note := _extract_notification_text(component):
                final_message = note
                if sql_query is None:
                    sql_query = _extract_sql_from_text(note)

            if tab := _extract_table_payload(component):
                if not columns and not rows:
                    columns = [str(c) for c in tab["columns"]]
                    rows = _normalize_rows(columns, tab["rows"])

            rich = getattr(component, "rich_component", None)
            if rich is not None:
                r_type = getattr(rich, "type", None)
                if chart is None and getattr(rich, "chart_type", None) is not None and isinstance(getattr(rich, "data", None), dict):
                    raw = getattr(rich, "data")
                    chart = _normalize_plotly_chart(raw)
                    chart_type = _infer_chart_type_from_plotly(raw) or str(getattr(rich, "chart_type", None))
                elif r_type is not None and chart_type is None:
                    chart_type = str(r_type)

    except Exception as e:
        logger.error(json.dumps({"event": "chat_error", "client_ip": client_ip, "error": str(e)}))
        return ChatResponse(message="An error occurred while analyzing the data. Please try again.")

    # Format the final response summary
    row_count = len(rows) if isinstance(rows, list) else 0
    base = _clean_message(final_message or "")
    if not base:
        base = "No data found." if row_count == 0 else "Query executed successfully."
        
    summary_parts = [base]
    if row_count > 0: summary_parts.append(f"Returned {row_count} row(s).")
    if columns: summary_parts.append(f"Columns: {', '.join(columns[:8])}{'...' if len(columns) > 8 else ''}")
    if chart is not None: summary_parts.append("Chart generated.")

    resp = ChatResponse(
        message=" ".join(p for p in summary_parts if p),
        sql_query=sql_query,
        columns=columns, rows=rows, row_count=row_count,
        chart=chart, chart_type=chart_type,
    )
    
    CHAT_CACHE.set(cache_key, resp.model_dump())
    logger.info(json.dumps({"event": "chat_end", "client_ip": client_ip, "row_count": row_count, "has_chart": chart is not None}))
    
    return resp
