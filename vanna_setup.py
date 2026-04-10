import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

from vanna import Agent, AgentConfig
from vanna.core.registry import ToolRegistry
from vanna.core.user import RequestContext, User, UserResolver
from vanna.integrations.local.agent_memory import DemoAgentMemory
from vanna.integrations.google import GeminiLlmService
from vanna.integrations.sqlite import SqliteRunner
from vanna.tools import RunSqlTool, VisualizeDataTool
from vanna.tools.agent_memory import (
    SaveQuestionToolArgsTool,
    SearchSavedCorrectToolUsesTool,
)

PROJECT_DIR = Path(__file__).resolve().parent
DB_PATH = PROJECT_DIR / "clinic.db"

def validate_select_sql(sql: str) -> None:
    # Ensure only safe SELECT queries are executed
    if not sql or not sql.strip():
        raise ValueError("Empty SQL.")

    normalized = " ".join(sql.strip().split()).lower()
    if not (normalized.startswith("select") or normalized.startswith("with")):
        raise ValueError("Only SELECT queries are allowed.")

    blocked = ["insert", "update", "delete", "drop", "alter", "truncate", "create", "replace", "attach", "detach", "pragma", "reindex", "vacuum", "grant", "revoke", "shutdown", "exec", "execute", "xp_", "sp_"]
    if any(f" {kw} " in f" {normalized} " for kw in blocked):
        raise ValueError("Query contains a blocked keyword.")

    system_tables = ["sqlite_master", "sqlite_schema", "sqlite_temp_master", "pragma_table_info", "pragma_database_list"]
    if any(tbl in normalized for tbl in system_tables):
        raise ValueError("Query attempts to access system tables.")

    if ";" in normalized.strip().rstrip(";"):
        raise ValueError("Multiple statements are not allowed.")

class SafeRunSqlTool(RunSqlTool):
    async def execute(self, context, args):  # type: ignore[override]
        try:
            validate_select_sql(args.sql)
        except Exception as e:
            from vanna.core.components import UiComponent
            from vanna.core.rich_component import ComponentType
            from vanna.components.rich.feedback.notification import NotificationComponent
            from vanna.components.simple.text import SimpleTextComponent
            from vanna.core.tool import ToolResult

            msg = f"SQL validation failed: {e}"
            return ToolResult(
                success=False,
                result_for_llm=msg,
                ui_component=UiComponent(
                    rich_component=NotificationComponent(type=ComponentType.NOTIFICATION, level="error", message=msg),
                    simple_component=SimpleTextComponent(text=msg),
                ),
                error=str(e),
                metadata={"error_type": "sql_validation_error"},
            )

        result = await super().execute(context, args)

        # Inject SQL into UI text for frontend access
        try:
            sql_line = f"SQL_QUERY: {args.sql}\n"
            if getattr(result, "result_for_llm", None):
                result.result_for_llm = sql_line + str(result.result_for_llm)

            ui = getattr(result, "ui_component", None)
            simple = getattr(ui, "simple_component", None) if ui is not None else None
            if simple is not None and hasattr(simple, "text") and isinstance(simple.text, str):
                simple.text = sql_line + simple.text
        except Exception:
            pass

        return result

class DefaultUserResolver(UserResolver):
    async def resolve_user(self, request_context: RequestContext) -> User:  # type: ignore[override]
        return User(id="default-user", username="default-user", email=None, group_memberships=["users"], metadata={"source": "default_resolver"})

def build_agent(*, database_path: Optional[str] = None) -> Agent:
    load_dotenv()
    db_path = database_path or str(DB_PATH)

    # Initialize Gemini LLM using environment variables
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("API key missing. Please set GEMINI_API_KEY or GOOGLE_API_KEY in .env")
    
    llm = GeminiLlmService(model="gemini-2.5-flash", api_key=api_key)

    sql_runner = SqliteRunner(database_path=db_path)

    tools = ToolRegistry()
    tools.register_local_tool(SafeRunSqlTool(sql_runner=sql_runner), access_groups=["users"])
    tools.register_local_tool(VisualizeDataTool(), access_groups=["users"])
    tools.register_local_tool(SaveQuestionToolArgsTool(), access_groups=["users"])
    tools.register_local_tool(SearchSavedCorrectToolUsesTool(), access_groups=["users"])

    memory = DemoAgentMemory(max_items=5000)

    # Connect LLM, tools, memory, and user resolver
    agent = Agent(
        llm_service=llm,
        tool_registry=tools,
        user_resolver=DefaultUserResolver(),
        agent_memory=memory,
        config=AgentConfig(),
    )
    return agent

__all__ = ["build_agent", "validate_select_sql", "DB_PATH"]
