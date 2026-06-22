"""
src/utils/bigquery.py
Execution layer — routes to vector store (local) or BigQuery (cloud).
Vector store runs 100% locally — no credentials needed.
BigQuery used only when project + credentials are configured.
"""

import os
from src.utils.vector_store import get_vector_store


class BigQueryExecutor:

    def __init__(self, project_id: str, credentials_path: str = ""):
        self.project_id       = project_id
        self.credentials_path = credentials_path
        self.client           = None
        self.use_bigquery     = bool(project_id)
        self.vector_store     = get_vector_store()

        if self.use_bigquery:
            self._init_bigquery()

    def _init_bigquery(self):
        try:
            from google.cloud import bigquery
            from google.oauth2 import service_account
            if self.credentials_path and os.path.exists(self.credentials_path):
                creds = service_account.Credentials.from_service_account_file(
                    self.credentials_path,
                    scopes=["https://www.googleapis.com/auth/bigquery"],
                )
                self.client = bigquery.Client(
                    project=self.project_id, credentials=creds
                )
            else:
                self.client = bigquery.Client(project=self.project_id)
        except Exception as e:
            print(f"BigQuery init failed: {e} — using vector store")
            self.use_bigquery = False

    def run(self, sql: str, nl_query: str = "", dataset: str = "") -> dict:
        """
        Run query.
        If BigQuery configured → run real SQL.
        Otherwise → vector store search (no SQL execution needed).
        """
        if self.use_bigquery and self.client:
            return self._run_bigquery(sql)
        else:
            return self._run_vector_store(nl_query or sql, dataset)

    def _run_vector_store(self, query: str, dataset: str = "") -> dict:

        print(f"\nDEBUG: vector_store received query='{query}' dataset='{dataset}'\n")
        result = self.vector_store.query(query, dataset)
        return result

    def _run_bigquery(self, sql: str) -> dict:
        try:
            job    = self.client.query(sql)
            result = job.result()
            rows   = []
            cols   = [field.name for field in result.schema]
            for row in result:
                rows.append({col: self._serialize(row[col]) for col in cols})
                if len(rows) >= 500:
                    break
            return {
                "rows":      rows,
                "columns":   cols,
                "row_count": len(rows),
                "error":     None,
                "mock":      False,
                "truncated": False,
                "source":    "bigquery",
            }
        except Exception as e:
            # Fallback to vector store on BigQuery error
            return self._run_vector_store(sql)

    def _serialize(self, value):
        if hasattr(value, "isoformat"): return value.isoformat()
        if hasattr(value, "__float__"): return float(value)
        return value

    def generate_summary(self, rows: list, columns: list, query: str) -> str:
        if not rows:
            return "No results found for your question."
        row_count  = len(rows)
        first_row  = rows[0]
        num_cols   = [c for c in columns if isinstance(first_row.get(c), (int, float))]
        label_cols = [c for c in columns if not isinstance(first_row.get(c), (int, float))]

        if num_cols and label_cols:
            top_label  = first_row.get(label_cols[0], "")
            top_metric = first_row.get(num_cols[0], "")
            metric_col = num_cols[0].replace("_", " ")
            if isinstance(top_metric, float):
                top_str = f"{top_metric:,.2f}"
            else:
                top_str = f"{top_metric:,}" if isinstance(top_metric, int) else str(top_metric)
            return (
                f"Found {row_count} result(s). "
                f"The top result is '{top_label}' "
                f"with {metric_col} of {top_str}."
            )
        return f"Found {row_count} result(s) for your question."