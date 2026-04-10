# NL2SQL AI Agent

## Project Description

This project is a working Natural Language to SQL (NL2SQL) AI Agent built with Vanna AI 2.0 + FastAPI + SQLite. Users ask questions in plain English, the system generates SQL, validates it (SELECT-only), runs it against a local SQLite database (`clinic.db`), and returns results + a short summary + (when requested) charts.

It is built using **Vanna AI 2.0** (Agent + Tools + DemoAgentMemory) and **FastAPI**.
Goal: run and test the full pipeline end-to-end without writing SQL manually.

### Tech stack

- **Python**: 3.10+ (tested with 3.12.4)
- **Vanna**: 2.0.x
- **FastAPI**: latest
- **SQLite**: built-in
- **LLM used**: **Google Gemini (gemini-2.5-flash)** via Gemini API (`GeminiLlmService`)
- **Plotly**: charts


### Project files

- `setup_database.py`: creates schema + dummy data → `clinic.db`
- `seed_memory.py`: seeds >=15 question→SQL pairs into `clinic.db` (table: `agent_seed_pairs`)
- `vanna_setup.py`: builds the Vanna 2.0 Agent (LLM + tools + DemoAgentMemory + SqliteRunner)
- `main.py`: FastAPI app with `/chat` and `/health`
- `requirements.txt`: dependencies
- `RESULTS.md`: evaluation template + notes

## Setup Instructions (step by step)

### 1) Create a virtual environment (recommended)

```bash
py -m venv .venv
.venv\Scripts\activate
```

### 2) Install dependencies

```bash
py -m pip install -r requirements.txt
```

### 3) Configure Gemini API (LLM provider)

Get a Gemini API Key from Google AI Studio.
Create a `.env` file in the project root and add your API key:
```env
GEMINI_API_KEY=your_api_key_here
```

### 4) Create the database

```bash
py setup_database.py
```

### 5) How to run the memory seeding script

```bash
py seed_memory.py
```

### 6) How to start the API server

```bash
uvicorn main:app --port 8000
```

## Configuration (environment variables)

This project uses **Google Gemini** through Vanna's `GeminiLlmService`. You must set your API key via env vars or a `.env` file:

- `GEMINI_API_KEY` (Your Google Gemini API Key)
- `GOOGLE_API_KEY` (Alternative to GEMINI_API_KEY)

Example (PowerShell):

```powershell
$env:GEMINI_API_KEY="your_actual_key"
```

## API Documentation

### `GET /health`

Response example:

```json
{ "status": "ok", "database": "connected", "agent_memory_items": 15 }
```

### `POST /chat`

Request:

```json
{ "question": "Top 5 patients by spending" }
```

Response (shape):

```json
{
  "message": "Query executed successfully.",
  "sql_query": "SELECT ...",
  "columns": ["first_name", "last_name", "total_spending"],
  "rows": [["Aarav", "Patel", 22111.22]],
  "row_count": 5,
  "chart": null,
  "chart_type": null
}
```

## Key Features

- **Security & Optimizations**: Built with `SafeRunSqlTool` (SELECT-only validation), Input Validation (max 5000 chars), Rate Limiting (per-IP token bucket), Query Caching (TTL-based), and JSON Structured Logging for debugging.

## Architecture (brief)

- **FastAPI** (`main.py`) receives a question.
- **Vanna Agent** (`vanna_setup.py`) uses the LLM to decide tool calls.
- **SafeRunSqlTool** validates the SQL **before** delegating to Vanna’s built-in `SqliteRunner`.
- Results are returned as streamed UI components; the API extracts the first table it sees and returns it as `columns` + `rows`.

The system follows this pipeline:

```text
User Question (English)
        |
        v
   FastAPI Backend
        |
        v
   Vanna 2.0 Agent
   (GeminiLlmService + RunSqlTool + DemoAgentMemory)
        |
        v
   SQL Validation (SELECT only, no dangerous queries)
        |
        v
   Database Execution (SQLite via built-in SqliteRunner)
        |
        v
   Results + Summary + Chart returned to user
```

## Run everything (as requested)

```bash
pip install -r requirements.txt && python setup_database.py && python seed_memory.py && uvicorn main:app --port 8000
```

Windows note: if `python` is not found, use `py` instead:

```bash
py -m pip install -r requirements.txt && py setup_database.py && py seed_memory.py && uvicorn main:app --port 8000
```

## Troubleshooting

- **`OpenBLAS error: Memory allocation still failed...`**
  - This repo sets `OPENBLAS_NUM_THREADS=1` (and similar) at the top of scripts to reduce memory pressure.
- **API Key Missing**
  - Make sure you have set `GEMINI_API_KEY` or `GOOGLE_API_KEY` in your environment variables or a `.env` file.

