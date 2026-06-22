"""
src/api/routes.py
Unified RAG Pipeline for both users:

User 1 (English)  →  intent extracted directly
User 2 (SQL)      →  intent extracted from SQL → same RAG flow

Both go through:
  intent → RAG → context pack → LLM → clean SQL → validate → execute → results
"""

import os
import re
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from src.rag.engine     import SchemaRAGEngine
from src.rag.validator  import SQLValidator
from src.utils.bigquery import BigQueryExecutor
from src.schemas.registry import SCHEMA_REGISTRY, BUSINESS_GLOSSARY

router = APIRouter()

# ── Singletons ───────────────────────────────────
_engine    = None
_validator = None
_bq        = None


def get_engine() -> SchemaRAGEngine:
    global _engine
    if _engine is None:
        _engine = SchemaRAGEngine(
            tavily_api_key=os.getenv("TAVILY_API_KEY", "")
        )
    return _engine


def get_validator() -> SQLValidator:
    global _validator
    if _validator is None:
        _validator = SQLValidator()
    return _validator


def get_bq() -> BigQueryExecutor:
    global _bq
    if _bq is None:
        _bq = BigQueryExecutor(
            project_id=os.getenv("BIGQUERY_PROJECT", ""),
            credentials_path=os.getenv("BIGQUERY_CREDENTIALS_PATH", ""),
        )
    return _bq


# ══════════════════════════════════════════════════
# SQL INTENT EXTRACTOR
# Parses User 2's SQL into a natural language intent
# that feeds into the same RAG pipeline as User 1
# ══════════════════════════════════════════════════

class SQLIntentExtractor:

    def extract(self, sql: str) -> dict:
        sql_lo = sql.lower()

        # Extract table names from FROM / JOIN
        tables_mentioned = re.findall(
            r'(?:from|join)\s+`?([a-zA-Z0-9_.]+)`?',
            sql_lo
        )
        tables_mentioned = [t.split(".")[-1] for t in tables_mentioned]

        # Extract column names from SELECT
        select_part = re.search(r'select\s+(.*?)\s+from', sql_lo, re.DOTALL)
        columns_mentioned = []
        if select_part:
            raw  = select_part.group(1)
            cols = re.findall(r'[\w_]+', raw)
            skip = {"sum","avg","count","max","min","distinct","as",
                    "case","when","then","else","end","null","not","and","or"}
            columns_mentioned = [c for c in cols if c not in skip]

        # Detect operations
        operations = []
        if re.search(r'\bsum\b|\bcount\b|\bavg\b|\bmax\b|\bmin\b', sql_lo):
            operations.append("aggregate")
        if "group by"  in sql_lo: operations.append("group by")
        if "join"      in sql_lo: operations.append("join")
        if "where"     in sql_lo: operations.append("filter")
        if "order by"  in sql_lo: operations.append("order by")
        if "limit"     in sql_lo: operations.append("limit")
        if "having"    in sql_lo: operations.append("having")

        dataset_hint = self._detect_dataset(tables_mentioned)
        intent       = self._build_intent(sql, tables_mentioned, columns_mentioned, operations)

        return {
            "intent":            intent,
            "tables_mentioned":  tables_mentioned,
            "columns_mentioned": columns_mentioned,
            "operations":        operations,
            "dataset_hint":      dataset_hint,
            "original_sql":      sql,
        }

    def _detect_dataset(self, tables: list) -> str:
        aw_unique = {
            "sales_order_header","sales_order_detail",
            "product_subcategory","sales_person",
            "sales_territory","purchase_order_header","vendor"
        }
        olist_unique = {
            "order_items","order_reviews","order_payments",
            "sellers","geolocation","product_category_name_translation"
        }
        table_set = set(tables)
        if table_set & aw_unique:    return "adventureworks"
        if table_set & olist_unique: return "olist"
        return "northwind" if tables else ""

    def _build_intent(self, sql, tables, columns, ops) -> str:
        parts = []
        sql_lo = sql.lower()

        if "aggregate" in ops:
            metrics = []
            if "sum"   in sql_lo: metrics.append("total")
            if "count" in sql_lo: metrics.append("count")
            if "avg"   in sql_lo: metrics.append("average")
            if "max"   in sql_lo: metrics.append("maximum")
            if "min"   in sql_lo: metrics.append("minimum")
            parts.append(f"Calculate {' and '.join(metrics)}")
        else:
            parts.append("Get")

        readable_cols = [c.replace("_"," ") for c in columns[:4] if len(c) > 1]
        if readable_cols:
            parts.append(f"of {', '.join(readable_cols)}")

        if tables:
            parts.append(f"from {', '.join(t.replace('_',' ') for t in tables[:3])}")

        if "group by" in ops:
            m = re.search(r'group\s+by\s+([\w\s,_.]+?)(?:order|having|limit|$)', sql_lo)
            if m:
                parts.append(f"grouped by {m.group(1).strip().replace('_',' ')}")

        where_m = re.search(r'where\s+(.+?)(?:group|order|having|limit|$)', sql_lo, re.DOTALL)
        if where_m:
            parts.append(f"where {where_m.group(1).strip()[:60]}")

        if "order by" in ops:
            m = re.search(r'order\s+by\s+([\w\s,_.]+?)(?:limit|$)', sql_lo)
            if m:
                parts.append(f"ordered by {m.group(1).strip()}")

        limit_m = re.search(r'limit\s+(\d+)', sql_lo)
        if limit_m:
            parts.append(f"top {limit_m.group(1)} results")

        intent = " ".join(parts)

        for term in BUSINESS_GLOSSARY:
            if term in sql_lo or term.replace(" ","_") in sql_lo:
                intent += f" ({term})"

        return intent


# ══════════════════════════════════════════════════
# REQUEST / RESPONSE MODELS
# ══════════════════════════════════════════════════

class UnifiedRequest(BaseModel):
    input:      str
    input_type: str            = "english"   # "english" | "sql"
    dataset:    Optional[str]  = ""
    top_k:      Optional[int]  = 6
    user_mode:  Optional[str]  = "business"  # "business" | "analyst"


class UnifiedResponse(BaseModel):
    original_input:   str
    input_type:       str
    extracted_intent: Optional[str]
    tables_used:      Optional[list]
    join_paths:       Optional[list]
    dependencies:     Optional[dict]
    confidence:       Optional[float]
    generated_sql:    Optional[str]
    summary:          str
    rows:             list
    columns:          list
    row_count:        int
    chart_data:       dict
    validation:       dict
    user_mode:        str
    mock:             bool
    needs_clarify:    bool


# ══════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════

def build_chart(rows: list, columns: list) -> dict:
    if not rows or not columns:
        return {"type":"none","labels":[],"values":[],"x_label":"","y_label":""}
    first     = rows[0]
    num_cols  = [c for c in columns if isinstance(first.get(c),(int,float))]
    lbl_cols  = [c for c in columns if not isinstance(first.get(c),(int,float))]
    if not num_cols:
        return {"type":"none","labels":[],"values":[],"x_label":"","y_label":""}
    return {
        "type":        "bar" if len(rows) <= 20 else "table",
        "labels":      [str(r.get(lbl_cols[0],i)) for i,r in enumerate(rows)] if lbl_cols else [str(i) for i in range(len(rows))],
        "values":      [r.get(num_cols[0],0) for r in rows],
        "x_label":     lbl_cols[0] if lbl_cols else "index",
        "y_label":     num_cols[0],
        "all_columns": columns,
        "all_rows":    rows,
    }


async def call_llm(prompt: str) -> str:
    import httpx
    api_key  = os.getenv("FEATHERLESS_API_KEY","")
    base_url = os.getenv("FEATHERLESS_BASE_URL","https://api.featherless.ai/v1")
    model    = os.getenv("FEATHERLESS_MODEL","meta-llama/Meta-Llama-3.1-8B-Instruct")

    if not api_key:
        return (
            "-- Set FEATHERLESS_API_KEY in .env to generate real SQL\n"
            "SELECT 'Configure FEATHERLESS_API_KEY to enable SQL generation' AS message"
        )
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization":f"Bearer {api_key}","Content-Type":"application/json"},
                json={
                    "model": model,
                    "messages":[
                        {"role":"system","content":"You are an expert BigQuery SQL generator. Output ONLY the SQL query. No explanation. No markdown fences. No comments."},
                        {"role":"user","content":prompt},
                    ],
                    "max_tokens":800,
                    "temperature":0.1,
                },
            )
            data = resp.json()
            sql  = data["choices"][0]["message"]["content"].strip()
            sql  = sql.replace("```sql","").replace("```","").strip()
            return sql
    except Exception as e:
        return f"-- LLM error: {e}\nSELECT 'LLM call failed' AS error"


# ══════════════════════════════════════════════════
# UNIFIED PIPELINE
# Same flow for both User 1 and User 2
# ══════════════════════════════════════════════════

async def run_pipeline(req: UnifiedRequest) -> UnifiedResponse:
    engine    = get_engine()
    validator = get_validator()
    bq        = get_bq()
    extractor = SQLIntentExtractor()

    # Step 1 — Extract intent
    if req.input_type == "sql":
        parsed  = extractor.extract(req.input)
        intent  = parsed["intent"]
        dataset = parsed["dataset_hint"] or req.dataset or ""
    else:
        parsed  = None
        intent  = req.input
        dataset = req.dataset or ""

    # Step 2 — RAG pipeline (identical for both users)
    pack = await engine.run(query=intent, top_k=req.top_k, dataset_filter=dataset)

    # Step 3 — Low confidence → ask for clarification
    if pack["needs_clarify"]:
        if req.input_type == "sql":
            msg = "I understood your SQL but couldn't match it to the right tables. Check table names against the schema."
        else:
            msg = "I couldn't identify the right tables. Try mentioning 'orders', 'products', or which dataset (Olist, Northwind, AdventureWorks) you mean."

        return UnifiedResponse(
            original_input=req.input, input_type=req.input_type,
            extracted_intent=intent if req.input_type=="sql" else None,
            tables_used=None, join_paths=None, dependencies=None,
            confidence=pack["confidence"], generated_sql=None,
            summary=msg, rows=[], columns=[], row_count=0,
            chart_data={"type":"none","labels":[],"values":[],"x_label":"","y_label":""},
            validation={"valid":False,"score":0.0,"issues":["Low confidence"],
                        "warnings":[],"recommendation":"Clarify input","user_message":msg},
            user_mode=req.user_mode, mock=False, needs_clarify=True,
        )

    # Step 4 — Generate SQL via LLM
    generated_sql = await call_llm(pack["llm_prompt"])

    # Step 5 — Validate SQL
    validation = validator.validate_for_user(generated_sql, req.user_mode)

    # Step 6 — Execute SQL
    bq_result = bq.run(generated_sql, nl_query=intent, dataset=dataset)

    # Step 7 — Build output
    summary    = bq.generate_summary(bq_result["rows"], bq_result["columns"], intent)
    chart_data = build_chart(bq_result["rows"], bq_result["columns"])
    is_analyst = req.user_mode == "analyst"

    return UnifiedResponse(
        original_input   = req.input,
        input_type       = req.input_type,
        extracted_intent = intent if req.input_type == "sql" else None,

        # Analyst only
        tables_used  = [t["table"] for t in pack["tables"]] if is_analyst else None,
        join_paths   = [{"path":jp["path"],"joins":jp["joins"]} for jp in pack["join_paths"]] if is_analyst else None,
        dependencies = {k:v for k,v in pack["dependencies"].items() if v} if is_analyst else None,
        confidence   = pack["confidence"] if is_analyst else None,
        generated_sql= generated_sql if is_analyst else None,

        # Both users
        summary    = summary,
        rows       = bq_result["rows"],
        columns    = bq_result["columns"],
        row_count  = bq_result["row_count"],
        chart_data = chart_data,
        validation = validation,
        user_mode  = req.user_mode,
        mock       = bq_result.get("mock", False),
        needs_clarify = False,
    )


# ══════════════════════════════════════════════════
# ROUTES
# ══════════════════════════════════════════════════

@router.post("/query", response_model=UnifiedResponse)
async def unified_query(req: UnifiedRequest):
    """
    Unified endpoint for both users.

    User 1 example:
    {
      "input": "Which product category had highest revenue?",
      "input_type": "english",
      "dataset": "northwind",
      "user_mode": "business"
    }

    User 2 example:
    {
      "input": "SELECT category_name, SUM(unit_price * quantity) FROM products JOIN categories ON products.category_id = categories.category_id GROUP BY category_name ORDER BY 2 DESC",
      "input_type": "sql",
      "user_mode": "analyst"
    }

    Both go through the same RAG pipeline.
    Output differs based on user_mode.
    """
    return await run_pipeline(req)


@router.get("/schema")
async def get_schema(dataset: str = ""):
    datasets = {}
    for table, meta in SCHEMA_REGISTRY.items():
        ds = table.split(".")[0]
        if dataset and ds != dataset:
            continue
        if ds not in datasets:
            datasets[ds] = []
        datasets[ds].append({
            "table":       table,
            "short":       table.split(".")[-1],
            "description": meta.get("description",""),
            "columns":     list(meta.get("columns",{}).keys()),
            "fk_count":    len(meta.get("foreign_keys",[])),
            "tags":        meta.get("tags",[]),
        })
    return {"datasets": datasets, "total_tables": len(SCHEMA_REGISTRY)}


@router.get("/health")
async def health():
    return {
        "status":       "ok",
        "total_tables": len(SCHEMA_REGISTRY),
        "datasets":     ["olist","northwind","adventureworks"],
        "tavily":       bool(os.getenv("TAVILY_API_KEY")),
        "bigquery":     bool(os.getenv("BIGQUERY_PROJECT")),
        "llm":          bool(os.getenv("FEATHERLESS_API_KEY")),
        "pipeline":     "unified — both users go through RAG",
    }