"""
src/rag/engine.py
Layer 3 — Schema RAG Engine
Covers all 6 dependency types:
  1. Foreign Key     — explicit FK references
  2. Derived         — computed columns (revenue, margin)
  3. Temporal        — date ordering rules
  4. Business Rule   — domain logic not in schema
  5. Aggregation     — GROUP BY / aggregate hints
  6. Transitive      — multi-hop FK chains
"""

import re
import math
import json
import httpx
import os
from typing import Optional
from src.schemas.registry import (
    SCHEMA_REGISTRY,
    TRANSITIVE_JOIN_PATHS,
    BUSINESS_GLOSSARY,
)


# ══════════════════════════════════════════════════
# COMPONENT 1 — SCHEMA INDEXER
# Builds a rich searchable text blob per table
# ══════════════════════════════════════════════════

class SchemaIndexer:
    def __init__(self):
        self.index      = {}   # table → text blob
        self.meta_index = {}   # table → raw meta

    def build(self):
        for table, meta in SCHEMA_REGISTRY.items():
            col_texts = []
            for col, info in meta["columns"].items():
                parts = [col, info.get("type", ""), info.get("description", "")]
                if info.get("pk"):  parts.append("primary key")
                if info.get("fk"):  parts.append(f"foreign key {info['fk']}")
                col_texts.append(" ".join(parts))

            blob = " ".join([
                table,
                table.split(".")[-1],
                meta.get("description", ""),
                " ".join(meta.get("tags", [])),
                " ".join(col_texts),
                " ".join(f.get("references", "") for f in meta.get("foreign_keys", [])),
                " ".join(meta.get("derived_columns", [])),
                " ".join(meta.get("business_rules", [])),
                " ".join(meta.get("temporal_dependencies", [])),
            ])
            self.index[table]      = blob.lower()
            self.meta_index[table] = meta
        return self

    def summary(self, table: str) -> str:
        meta = SCHEMA_REGISTRY.get(table, {})
        cols = ", ".join(meta.get("columns", {}).keys())
        return f"{table}: {meta.get('description', '')} | columns: {cols}"


# ══════════════════════════════════════════════════
# COMPONENT 2 — TF-IDF SCORER
# Fast local relevance scoring
# ══════════════════════════════════════════════════

class TFIDFScorer:
    def __init__(self, index: dict):
        self.index = index
        self.idf   = self._build_idf()

    def _tok(self, text: str) -> list:
        return re.findall(r'\b[a-z_]{2,}\b', text.lower())

    def _build_idf(self) -> dict:
        N  = len(self.index)
        df = {}
        for doc in self.index.values():
            for t in set(self._tok(doc)):
                df[t] = df.get(t, 0) + 1
        return {t: math.log((N + 1) / (f + 1)) for t, f in df.items()}

    def score(self, query: str, top_k: int = 8) -> list:
        q_toks = self._tok(query)
        scores = {}

        for table, doc in self.index.items():
            doc_toks = self._tok(doc)
            tf_map   = {}
            for t in doc_toks:
                tf_map[t] = tf_map.get(t, 0) + 1

            s = 0.0
            for qt in q_toks:
                tf  = tf_map.get(qt, 0) / (len(doc_toks) + 1)
                idf = self.idf.get(qt, 0.0)
                s  += tf * idf

            # Exact table/column name bonus
            short = table.split(".")[-1]
            meta  = SCHEMA_REGISTRY.get(table, {})
            for qt in q_toks:
                if qt == short or qt in short:
                    s += 0.6
                if qt in meta.get("columns", {}):
                    s += 0.4

            scores[table] = round(s, 4)

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [
            {"table": t, "score": s, "method": "tfidf"}
            for t, s in ranked[:top_k] if s > 0
        ]


# ══════════════════════════════════════════════════
# COMPONENT 3 — TAVILY ENRICHER
# Boosts table relevance with domain knowledge
# ══════════════════════════════════════════════════

class TavilyEnricher:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.url     = "https://api.tavily.com/search"

    async def search(self, query: str, schema_ctx: str) -> dict:
        enriched = (
            f"SQL database query: {query}. "
            f"Available tables: {schema_ctx}. "
            f"Which tables and columns are needed to answer this?"
        )
        payload = {
            "api_key":      self.api_key,
            "query":        enriched,
            "search_depth": "basic",
            "max_results":  5,
            "include_answer": True,
        }
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                resp = await client.post(self.url, json=payload)
                data = resp.json()
                return {
                    "answer":  data.get("answer", ""),
                    "results": data.get("results", []),
                    "ok":      True,
                }
        except Exception as e:
            return {"answer": "", "results": [], "ok": False, "error": str(e)}

    def extract_hints(self, result: dict) -> list:
        text = (
            result.get("answer", "") + " " +
            " ".join(r.get("content", "") for r in result.get("results", []))
        ).lower()
        return [t for t in SCHEMA_REGISTRY if t.split(".")[-1] in text]

    def boost(self, scored: list, hints: list) -> list:
        hint_set = set(hints)
        for item in scored:
            if item["table"] in hint_set:
                item["score"]  = round(item["score"] + 0.5, 4)
                item["method"] = "tfidf+tavily"
        return sorted(scored, key=lambda x: x["score"], reverse=True)


# ══════════════════════════════════════════════════
# COMPONENT 4 — DEPENDENCY RESOLVER
# Detects all 6 dependency types
# ══════════════════════════════════════════════════

class DependencyResolver:

    DERIVED_KW    = ["margin", "profit", "revenue", "discount", "rate", "percent",
                     "ratio", "net", "total", "cost", "earnings", "spend", "value"]
    TEMPORAL_KW   = ["before", "after", "between", "since", "last", "recent",
                     "date", "when", "delay", "late", "on-time", "timeline",
                     "quarter", "month", "year", "week", "today", "yesterday"]
    AGG_KW        = ["total", "sum", "average", "avg", "count", "most", "least",
                     "top", "bottom", "rank", "highest", "lowest", "per", "by",
                     "group", "breakdown", "how many", "how much", "distribution"]

    def resolve(self, query: str, tables: list) -> dict:
        q    = query.lower()
        deps = {
            "foreign_key":   [],
            "derived":       [],
            "temporal":      [],
            "aggregation":   [],
            "business_rule": [],
            "transitive":    [],
        }

        # 1. Foreign key dependencies
        for table in tables:
            meta = SCHEMA_REGISTRY.get(table, {})
            for fk in meta.get("foreign_keys", []):
                ref  = fk["references"]
                flag = " [self-ref]" if fk.get("self_referencing") else ""
                deps["foreign_key"].append(
                    f"{table}.{fk['column']} → {ref}{flag}"
                )
                # Auto-pull referenced table if missing
                ref_table = ".".join(ref.split(".")[:2])
                if ref_table not in tables and ref_table in SCHEMA_REGISTRY:
                    deps["foreign_key"].append(
                        f"  ↳ auto-include: {ref_table}"
                    )

        # 2. Derived column dependencies
        for kw in self.DERIVED_KW:
            if kw in q:
                for table in tables:
                    meta = SCHEMA_REGISTRY.get(table, {})
                    for formula in meta.get("derived_columns", []):
                        if kw in formula.lower() and formula not in deps["derived"]:
                            deps["derived"].append(formula)

        # 3. Temporal dependencies
        for kw in self.TEMPORAL_KW:
            if kw in q:
                for table in tables:
                    meta = SCHEMA_REGISTRY.get(table, {})
                    for rule in meta.get("temporal_dependencies", []):
                        if rule not in deps["temporal"]:
                            deps["temporal"].append(rule)
                break

        # 4. Aggregation dependencies
        for kw in self.AGG_KW:
            if kw in q:
                deps["aggregation"].append(
                    f"GROUP BY / aggregate required — keyword: '{kw}'"
                )
                break

        # 5. Business rule dependencies
        for term, defn in BUSINESS_GLOSSARY.items():
            if term in q:
                deps["business_rule"].append(f"'{term}' → {defn}")

        # 6. Transitive (multi-hop) dependencies
        selected = set(tables)
        for path_def in TRANSITIVE_JOIN_PATHS:
            path_set = set(path_def["path"])
            if len(path_set & selected) >= 2:
                chain = " → ".join(path_def["path"])
                if len(path_def["path"]) >= 3 and chain not in deps["transitive"]:
                    deps["transitive"].append(chain)
                for bridge in path_def["path"]:
                    if bridge not in selected and bridge in SCHEMA_REGISTRY:
                        note = f"  ↳ bridge table needed: {bridge}"
                        if note not in deps["transitive"]:
                            deps["transitive"].append(note)

        # Deduplicate
        for k in deps:
            deps[k] = list(dict.fromkeys(deps[k]))

        return deps


# ══════════════════════════════════════════════════
# COMPONENT 5 — JOIN PATH RESOLVER
# Finds and builds exact SQL JOIN chains
# ══════════════════════════════════════════════════

class JoinPathResolver:

    def resolve(self, tables: list) -> list:
        selected = set(tables)
        matched  = []
        for path_def in TRANSITIVE_JOIN_PATHS:
            overlap = set(path_def["path"]) & selected
            if len(overlap) >= 2:
                matched.append({
                    "path":    path_def["path"],
                    "joins":   path_def["joins"],
                    "overlap": len(overlap),
                    "answers": path_def.get("answers", []),
                })
        matched.sort(key=lambda x: x["overlap"], reverse=True)
        return matched

    def build_sql(self, paths: list) -> str:
        if not paths:
            return ""
        best   = paths[0]
        tables = best["path"]
        joins  = best["joins"]
        parts  = [f"FROM `{tables[0]}`"]
        for i, cond in enumerate(joins):
            if i + 1 < len(tables):
                parts.append(f"JOIN `{tables[i+1]}` ON {cond}")
        return "\n".join(parts)


# ══════════════════════════════════════════════════
# COMPONENT 6 — CONTEXT PACK BUILDER
# Assembles the final LLM-ready prompt
# ══════════════════════════════════════════════════

class ContextPackBuilder:

    def build(
        self,
        query:        str,
        scored:       list,
        join_paths:   list,
        deps:         dict,
        tavily_answer: str = "",
    ) -> dict:

        table_schemas = []
        for item in scored:
            name = item["table"]
            meta = SCHEMA_REGISTRY.get(name, {})
            col_defs = []
            for col, info in meta.get("columns", {}).items():
                line = f"  {col} {info['type']}"
                if info.get("pk"):  line += " PRIMARY KEY"
                if info.get("fk"):  line += f" REFERENCES {info['fk']}"
                line += f"  -- {info.get('description', '')}"
                col_defs.append(line)

            table_schemas.append({
                "table":          name,
                "dataset":        meta.get("dataset", ""),
                "description":    meta.get("description", ""),
                "columns":        col_defs,
                "business_rules": meta.get("business_rules", []),
                "derived":        meta.get("derived_columns", []),
                "temporal":       meta.get("temporal_dependencies", []),
                "sample_rows":    meta.get("sample_rows", []),
                "score":          item["score"],
                "method":         item.get("method", "tfidf"),
            })

        glossary_hits = {
            term: defn
            for term, defn in BUSINESS_GLOSSARY.items()
            if term in query.lower()
        }

        join_sql   = JoinPathResolver().build_sql(join_paths)
        confidence = self._confidence(scored, join_paths, deps)

        return {
            "query":          query,
            "tables":         table_schemas,
            "join_paths":     join_paths,
            "join_sql":       join_sql,
            "dependencies":   deps,
            "glossary":       glossary_hits,
            "tavily_context": tavily_answer,
            "confidence":     confidence,
            "needs_clarify":  confidence < 0.5,
        }

    def _confidence(self, scored, join_paths, deps) -> float:
        s = 0.0
        if scored:           s += min(scored[0]["score"] * 8, 0.35)
        if join_paths:       s += 0.25
        if deps.get("foreign_key"):   s += 0.20
        if deps.get("business_rule"): s += 0.10
        if deps.get("transitive"):    s += 0.10
        return round(min(s, 1.0), 2)

    def to_llm_prompt(self, pack: dict) -> str:
        lines = [
            "You are an expert BigQuery SQL generator.",
            "STRICT RULES:",
            "  1. Use ONLY the tables and columns listed below — never invent names.",
            "  2. Use the exact JOIN ON conditions provided — never guess joins.",
            "  3. Apply all business rules and formulas exactly as stated.",
            "  4. Output ONLY the SQL query — no explanation, no markdown fences.",
            "",
            f"QUESTION: {pack['query']}",
        ]

        if pack.get("tavily_context"):
            lines += ["", f"DOMAIN CONTEXT: {pack['tavily_context']}"]

        lines += ["", "══ SCHEMA ══"]
        for t in pack["tables"]:
            lines += [
                f"\nTABLE `{t['table']}`",
                f"  -- {t['description']}",
                "  COLUMNS:",
            ]
            lines.extend(t["columns"])
            if t["business_rules"]:
                lines.append("  BUSINESS RULES:")
                lines.extend(f"    • {r}" for r in t["business_rules"])
            if t["derived"]:
                lines.append("  DERIVED FORMULAS:")
                lines.extend(f"    • {d}" for d in t["derived"])

        if pack["join_sql"]:
            lines += ["", "══ JOIN PATH — use exactly as written ══",
                      pack["join_sql"]]

        deps = pack["dependencies"]
        if deps.get("temporal"):
            lines += ["", "══ TEMPORAL CONSTRAINTS ══"]
            lines.extend(f"  • {x}" for x in deps["temporal"])

        if deps.get("derived"):
            lines += ["", "══ DERIVED COLUMN FORMULAS ══"]
            lines.extend(f"  • {x}" for x in deps["derived"])

        if deps.get("business_rule"):
            lines += ["", "══ BUSINESS RULES ══"]
            lines.extend(f"  • {x}" for x in deps["business_rule"])

        if deps.get("transitive"):
            lines += ["", "══ MULTI-HOP JOIN CHAIN ══"]
            lines.extend(f"  • {x}" for x in deps["transitive"])

        if pack["glossary"]:
            lines += ["", "══ GLOSSARY ══"]
            lines.extend(f"  {k}: {v}" for k, v in pack["glossary"].items())

        lines += [
            "",
            f"Confidence score: {pack['confidence']}",
            "",
            "Generate BigQuery SQL now:",
        ]
        return "\n".join(lines)


# ══════════════════════════════════════════════════
# MASTER PIPELINE — Layer 3 entry point
# ══════════════════════════════════════════════════

class SchemaRAGEngine:
    """
    Full Layer 3 pipeline.
    Steps:
      1. Index all 35 table schemas
      2. TF-IDF score tables against NL query
      3. Tavily semantic enrichment (if API key set)
      4. Detect all 6 dependency types
      5. Resolve FK + transitive join paths
      6. Auto-add missing bridge tables
      7. Build context pack + LLM prompt
    """

    def __init__(self, tavily_api_key: str = ""):
        indexer          = SchemaIndexer().build()
        self.indexer     = indexer
        self.scorer      = TFIDFScorer(indexer.index)
        self.tavily      = TavilyEnricher(tavily_api_key) if tavily_api_key else None
        self.dep_resolver = DependencyResolver()
        self.join_resolver = JoinPathResolver()
        self.ctx_builder  = ContextPackBuilder()

    async def run(
        self,
        query:         str,
        top_k:         int = 6,
        dataset_filter: str = "",
    ) -> dict:

        # Step 1 — TF-IDF scoring
        scored = self.scorer.score(query, top_k=top_k * 2)

        # Step 2 — Dataset filter (optional)
        if dataset_filter:
            scored = [s for s in scored
                      if s["table"].startswith(dataset_filter)]
        scored = scored[:top_k]

        # Step 3 — Tavily enrichment
        tavily_answer = ""
        if self.tavily:
            schema_ctx = ", ".join(
                self.indexer.summary(s["table"]) for s in scored[:4]
            )
            t_result = await self.tavily.search(query, schema_ctx)
            if t_result["ok"]:
                hints  = self.tavily.extract_hints(t_result)
                scored = self.tavily.boost(scored, hints)
                tavily_answer = t_result.get("answer", "")
            scored = scored[:top_k]

        # Step 4 — Dependency resolution
        table_names = [s["table"] for s in scored]
        deps = self.dep_resolver.resolve(query, table_names)

        # Step 5 — Auto-add bridge tables from transitive deps
        for line in deps.get("transitive", []):
            if "bridge table needed:" in line:
                bridge = line.replace("↳ bridge table needed:", "").strip()
                if bridge not in table_names and bridge in SCHEMA_REGISTRY:
                    scored.append({
                        "table":  bridge,
                        "score":  0.1,
                        "method": "transitive",
                    })
                    table_names.append(bridge)

        # Step 6 — Join path resolution
        join_paths = self.join_resolver.resolve(table_names)

        # Step 7 — Build context pack + prompt
        pack = self.ctx_builder.build(
            query, scored, join_paths, deps, tavily_answer
        )
        pack["llm_prompt"]      = self.ctx_builder.to_llm_prompt(pack)
        pack["selected_tables"] = table_names

        return pack
