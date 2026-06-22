"""
src/rag/validator.py
SQL Validator + Hallucination Guard
Checks: syntax, column existence, join conditions, hallucinated names
Works for both User 1 (generated SQL) and User 2 (hand-written SQL)
"""

import re
from src.schemas.registry import SCHEMA_REGISTRY


class SQLValidator:

    def __init__(self):
        # Build flat lookup: "table.column" and bare "column" → True
        self.known_columns = {}
        self.known_tables  = set(SCHEMA_REGISTRY.keys())

        for table, meta in SCHEMA_REGISTRY.items():
            short = table.split(".")[-1]
            for col in meta["columns"]:
                self.known_columns[f"{table}.{col}"] = True
                self.known_columns[f"{short}.{col}"]  = True
                self.known_columns[col]                = True

    def validate(self, sql: str) -> dict:
        issues   = []
        warnings = []
        score    = 1.0
        sql_up   = sql.upper()
        sql_lo   = sql.lower()

        # ── 1. Basic syntax ─────────────────────────────────
        if "SELECT" not in sql_up:
            issues.append("Missing SELECT statement")
            score -= 0.4

        if "FROM" not in sql_up:
            issues.append("Missing FROM clause")
            score -= 0.3

        # ── 2. Hallucinated table names ──────────────────────
        table_refs = re.findall(
            r'(?:from|join)\s+`?([a-zA-Z0-9_.]+)`?',
            sql_lo
        )
        for ref in table_refs:
            parts = ref.strip("`").split(".")
            # project.dataset.table → dataset.table
            short_ref = f"{parts[-2]}.{parts[-1]}" if len(parts) >= 2 else ref
            if short_ref not in self.known_tables and ref not in self.known_tables:
                issues.append(
                    f"Unknown table '{short_ref}' — not in schema registry"
                )
                score -= 0.25

        # ── 3. Common hallucinated column patterns ───────────
        hallucinations = [
            (r'\bcustomer_name\b',
             "'customer_name' does not exist — use company_name (northwind) "
             "or customer_unique_id (olist) or CONCAT(first_name,' ',last_name) (adventureworks)"),

            (r'\bfull_name\b',
             "'full_name' does not exist — use CONCAT(first_name, ' ', last_name) from person table"),

            (r'\btotal_revenue\b',
             "'total_revenue' does not exist — compute as SUM(price) or "
             "SUM(unit_price*quantity*(1-discount)) or SUM(line_total)"),

            (r'\bsale_price\b',
             "'sale_price' does not exist — use price (olist.order_items) "
             "or unit_price (northwind/adventureworks)"),

            (r'\bproduct_category\b(?![\w_.])',
             "Bare 'product_category' is ambiguous — use product_category_name "
             "(olist.products) or category_name (northwind.categories) "
             "or product_category.name (adventureworks)"),

            (r'\bemployee_name\b',
             "'employee_name' does not exist — use CONCAT(first_name, ' ', last_name) "
             "from person table joined on business_entity_id"),

            (r'\border_value\b',
             "'order_value' does not exist — compute as "
             "SUM(price + freight_value) (olist) or SUM(line_total) (adventureworks)"),

            (r'\bprofit\b(?!\s*=)',
             "'profit' does not exist as a column — compute as "
             "list_price - standard_cost (adventureworks.product)"),
        ]

        for pattern, msg in hallucinations:
            if re.search(pattern, sql_lo):
                issues.append(f"Possible hallucination: {msg}")
                score -= 0.2

        # ── 4. Aggregate without GROUP BY ───────────────────
        has_agg   = bool(re.search(r'\b(sum|count|avg|max|min)\s*\(', sql_lo))
        has_group = "group by" in sql_lo
        non_agg_select = bool(re.search(
            r'select\s+(?!.*\bcount\b)(?!.*\bsum\b)(?!.*\bavg\b).*,', sql_lo
        ))
        if has_agg and not has_group and non_agg_select:
            warnings.append(
                "Aggregate used with non-aggregate columns but no GROUP BY — "
                "may cause errors"
            )
            score -= 0.1

        # ── 5. JOIN without ON ───────────────────────────────
        join_count = len(re.findall(r'\bjoin\b', sql_lo))
        on_count   = len(re.findall(r'\bon\b', sql_lo))
        if join_count > on_count:
            issues.append(
                f"{join_count} JOIN(s) but only {on_count} ON condition(s) — "
                "missing join condition"
            )
            score -= 0.2

        # ── 6. SELECT * warning ──────────────────────────────
        if re.search(r'select\s+\*', sql_lo):
            warnings.append(
                "SELECT * detected — specify columns for better performance "
                "and to avoid pulling sensitive fields"
            )

        # ── 7. Missing WHERE on canceled/discontinued ────────
        if "order_status" in sql_lo and "canceled" not in sql_lo:
            warnings.append(
                "order_status filter not found — consider adding "
                "WHERE order_status != 'canceled' to exclude canceled orders"
            )

        if "discontinued" in sql_lo and "= 0" not in sql_lo and "= false" not in sql_lo:
            warnings.append(
                "discontinued column referenced but no filter — "
                "add WHERE discontinued = 0 to exclude discontinued products"
            )

        final_score = round(max(score, 0.0), 2)

        return {
            "valid":          len(issues) == 0,
            "score":          final_score,
            "issues":         issues,
            "warnings":       warnings,
            "recommendation": self._recommend(final_score, issues),
        }

    def _recommend(self, score: float, issues: list) -> str:
        if score >= 0.8 and not issues:
            return "PASS — SQL is clean, safe to execute"
        elif score >= 0.5:
            return "WARN — SQL has warnings, review before executing"
        else:
            return "FAIL — SQL has critical issues, regenerate with more context"

    def validate_for_user(self, sql: str, user_mode: str) -> dict:
        """
        user_mode: 'business' (User 1) or 'analyst' (User 2)
        Business users get softer messages.
        Analysts get full technical detail.
        """
        result = self.validate(sql)

        if user_mode == "business":
            # Simplify messages for non-technical users
            if not result["valid"]:
                result["user_message"] = (
                    "I had trouble understanding your question fully. "
                    "Could you rephrase it or add more detail?"
                )
            elif result["warnings"]:
                result["user_message"] = (
                    "I found an answer but I'm not 100% confident — "
                    "please double-check the results."
                )
            else:
                result["user_message"] = "Answer ready."
        else:
            # Analysts see full technical detail
            result["user_message"] = result["recommendation"]

        return result
