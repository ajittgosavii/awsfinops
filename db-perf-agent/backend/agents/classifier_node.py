import json
import asyncio
from typing import List
from config import settings

CLASSIFIER_SYSTEM = """You are a senior database performance engineer.
Classify each SQL query by its most likely performance root cause.
Return ONLY a JSON object: {"classifications": [...]} where each item has:
  sql_id, root_cause, confidence (0.0-1.0), severity (CRITICAL|HIGH|MEDIUM|LOW),
  summary (one sentence), immediate_actions (array of 3-5 actionable strings)

Root causes: missing_index | bad_join_order | stale_statistics | lock_contention |
             parameter_sniffing | missing_bind_variables | temp_space_pressure | io_bound

Guidelines:
- missing_index: full scans, rows_examined >> rows_returned, io/table wait events
- bad_join_order: nested loop on large tables, cartesian products, suboptimal join methods
- stale_statistics: optimizer cardinality wildly off, wrong plan choice despite indexes
- lock_contention: mutex/lock/latch wait events, high latency with low row counts
- parameter_sniffing: wildly variable execution times, similar queries different plans
- missing_bind_variables: identical query text with literal values, high parse count
- temp_space_pressure: sort/hash spill waits, temp tablespace waits
- io_bound: high physical reads, buffer pool pressure, io_read_mb high"""


def mock_classify(state: dict) -> dict:
    from agents.state import ClassifiedQuery
    queries = state.get("parsed_queries", [])
    classified = []

    for q in queries:
        wait = (q.get("wait_event") or "").lower()
        rows = q.get("rows_examined") or 0
        elapsed = q.get("avg_elapsed_ms") or 0
        sql = (q.get("sql_text") or "").upper()

        if "lock" in wait or "mutex" in wait or "latch" in wait:
            root_cause, conf = "lock_contention", 0.91
            severity = "CRITICAL" if elapsed > 5000 else "HIGH"
            summary = "High lock/mutex wait time indicates row-level lock contention."
            actions = [
                "Run: SELECT * FROM sys.innodb_lock_waits (MySQL) or v$lock (Oracle)",
                "Identify the blocking session and its SQL text",
                "Shorten transactions holding locks — avoid SELECT inside long transactions",
                "Add NOWAIT or lock timeout to reduce cascading waits",
                "Review application retry logic for deadlock scenarios",
            ]
        elif rows > 100000 or "io/table" in wait:
            root_cause, conf = "missing_index", 0.93
            severity = "CRITICAL" if rows > 500000 else "HIGH"
            summary = f"Full or near-full table scan reading {rows:,} rows — missing index on filter column."
            actions = [
                "Run EXPLAIN / EXPLAIN PLAN to confirm full table scan (type=ALL or FULL SCAN)",
                "Identify the WHERE clause columns not covered by any index",
                "Create a composite index: CREATE INDEX idx_name ON table(col1, col2)",
                "Update table statistics after index creation",
                "Monitor index usage with sys.schema_unused_indexes (MySQL) or v$object_usage (Oracle)",
            ]
        elif "distinct" in sql or "not exists" in sql or "not in" in sql:
            root_cause, conf = "bad_join_order", 0.87
            severity = "HIGH" if elapsed > 2000 else "MEDIUM"
            summary = "Anti-join or DISTINCT pattern suggests sub-optimal join order or missing rewrite."
            actions = [
                "Run EXPLAIN to inspect actual join order and row estimates",
                "Rewrite NOT IN as NOT EXISTS or LEFT JOIN ... IS NULL",
                "Add STRAIGHT_JOIN hint (MySQL) or LEADING hint (Oracle) to force better order",
                "Check for missing indexes on join key columns",
                "Consider using EXISTS instead of IN for correlated sub-queries",
            ]
        elif elapsed > 10000:
            root_cause, conf = "stale_statistics", 0.78
            severity = "HIGH"
            summary = "Very high elapsed time despite reasonable row counts suggests bad optimizer plan from stale stats."
            actions = [
                "Run ANALYZE TABLE table_name (MySQL) or DBMS_STATS.GATHER_TABLE_STATS (Oracle)",
                "Check last statistics update: SELECT last_analyzed FROM dba_tables (Oracle)",
                "Force hard parse to pick up new stats: ALTER SYSTEM FLUSH SHARED_POOL (Oracle)",
                "Review AUTO_ANALYZE settings — enable if disabled",
                "Verify histogram coverage on skewed columns",
            ]
        else:
            root_cause, conf = "io_bound", 0.74
            severity = "MEDIUM"
            summary = "Elevated I/O load indicates insufficient buffer pool coverage or wide SELECT *."
            actions = [
                "Check buffer pool hit ratio: SHOW GLOBAL STATUS LIKE 'innodb_buffer_pool_read%'",
                "Replace SELECT * with specific column list to reduce row width",
                "Consider covering indexes to eliminate table heap lookups",
                "Review innodb_buffer_pool_size — may need increase",
                "Check CloudWatch DBLoadNonCPU metric for I/O saturation",
            ]

        classified.append({
            "query": q,
            "root_cause": root_cause,
            "confidence": conf,
            "severity": severity,
            "summary": summary,
            "immediate_actions": actions,
        })

    severities = [c["severity"] for c in classified]
    overall = "CRITICAL" if "CRITICAL" in severities else "HIGH" if "HIGH" in severities else "MEDIUM"
    causes = list(dict.fromkeys(c["root_cause"] for c in classified))

    return {
        "classified_queries": classified,
        "overall_severity": overall,
        "top_root_causes": causes[:4],
        "classification_error": None,
    }


async def classifier_node(state: dict) -> dict:
    if state.get("parse_error") or not state.get("parsed_queries"):
        return {"classified_queries": [], "classification_error": "No queries to classify", "overall_severity": None, "top_root_causes": []}

    if state.get("mock_mode") or settings.mock_mode:
        return mock_classify(state)

    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.openai_api_key)

        queries = state["parsed_queries"]
        source = state.get("source_format", "rds_pi")
        db_name = state.get("db_name", "unknown")

        query_list = [
            {
                "sql_id": q["sql_id"],
                "sql_text": q["sql_text"][:300],
                "avg_elapsed_ms": q["avg_elapsed_ms"],
                "db_time_pct": q["db_time_pct"],
                "executions": q["executions"],
                "rows_examined": q.get("rows_examined"),
                "wait_event": q.get("wait_event"),
            }
            for q in queries
        ]

        user_msg = f"Database: {db_name} | Source: {source}\nAnalyze these {len(queries)} queries:\n{json.dumps(query_list, indent=2)}"

        for attempt in range(3):
            try:
                resp = await client.chat.completions.create(
                    model=settings.openai_model,
                    messages=[
                        {"role": "system", "content": CLASSIFIER_SYSTEM},
                        {"role": "user", "content": user_msg},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1,
                    timeout=60,
                )
                break
            except Exception as e:
                if attempt == 2:
                    raise
                await asyncio.sleep(2 ** attempt)

        result = json.loads(resp.choices[0].message.content)
        raw_classifications = result.get("classifications", [])

        classified = []
        for item in raw_classifications:
            sql_id = item.get("sql_id", "")
            query = next((q for q in queries if q["sql_id"] == sql_id), queries[len(classified)] if len(classified) < len(queries) else queries[0])
            classified.append({
                "query": query,
                "root_cause": item.get("root_cause", "io_bound"),
                "confidence": float(item.get("confidence", 0.7)),
                "severity": item.get("severity", "MEDIUM"),
                "summary": item.get("summary", ""),
                "immediate_actions": item.get("immediate_actions", []),
            })

        severities = [c["severity"] for c in classified]
        overall = "CRITICAL" if "CRITICAL" in severities else "HIGH" if "HIGH" in severities else "MEDIUM"
        causes = list(dict.fromkeys(c["root_cause"] for c in classified))

        return {
            "classified_queries": classified,
            "overall_severity": overall,
            "top_root_causes": causes[:4],
            "classification_error": None,
        }

    except Exception as e:
        return mock_classify(state) | {"classification_error": f"AI classification failed ({e}), using heuristics"}
