import json
import re
from typing import List, Tuple, Optional
from agents.state import ParsedQuery


def detect_format(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            data = json.loads(stripped)
            if isinstance(data, dict):
                if any(k in data for k in ("featureType", "topLoadItems", "slotMetrics", "top_queries", "queries")):
                    return "rds_pi"
            return "rds_pi"
        except Exception:
            pass
    if any(kw in content for kw in ("SQL ordered by", "SQL Text", "DB Time%", "Elapsed Time", "AWR Report", "SQL_ID")):
        return "oracle_awr"
    return "unknown"


def parse_rds_pi(data: dict, max_queries: int = 10) -> Tuple[List[ParsedQuery], str, str, str]:
    db_name = data.get("dbIdentifier") or data.get("db_identifier") or "aurora-mysql"
    db_version = data.get("dbVersion") or data.get("db_version") or ""
    collection_time = data.get("collectionStart") or data.get("collection_start") or ""

    items = data.get("topLoadItems") or data.get("top_queries") or []
    queries: List[ParsedQuery] = []

    for i, item in enumerate(items[:max_queries]):
        dims = item.get("dimensions", {})
        sql_text = (
            dims.get("db.sql.statement")
            or dims.get("db.sql.tokenized_statement")
            or item.get("sql_text")
            or ""
        )
        sql_id = (
            dims.get("db.sql.db_id")
            or item.get("sql_id")
            or f"q{i+1:03d}"
        )

        metrics = item.get("metrics", {})
        avg_elapsed = float(
            metrics.get("db.sql_tokenized.stats.sum_timer_wait_per_call.avg")
            or item.get("avg_latency_ms")
            or 0
        )
        rows_examined = int(
            metrics.get("db.sql_tokenized.stats.sum_rows_examined_per_call.avg")
            or item.get("rows_examined_avg")
            or 0
        )

        wait_events = item.get("topWaitEvents") or item.get("wait_events") or []
        if isinstance(wait_events, list) and wait_events:
            we = wait_events[0]
            top_wait = we.get("name") if isinstance(we, dict) else str(we)
        elif isinstance(wait_events, dict) and wait_events:
            top_wait = max(wait_events.items(), key=lambda x: x[1])[0]
        else:
            top_wait = None

        queries.append({
            "rank": i + 1,
            "sql_id": str(sql_id)[:16],
            "sql_text": sql_text[:600],
            "db_time_pct": float(item.get("totalPercentage") or item.get("db_time_pct") or 0),
            "avg_elapsed_ms": avg_elapsed,
            "executions": int(item.get("calls") or 0),
            "wait_event": top_wait,
            "io_read_mb": None,
            "rows_examined": rows_examined,
            "source": "rds_pi",
        })

    return queries, db_name, db_version, collection_time


def parse_oracle_awr(content: str, max_queries: int = 10) -> Tuple[List[ParsedQuery], str, str, str]:
    db_name = "ORACLE_DB"
    db_version = ""
    collection_time = ""

    m = re.search(r"DB:\s*(\w+)", content)
    if m:
        db_name = m.group(1)
    m = re.search(r"DB Version:\s*([\d.]+)", content)
    if m:
        db_version = m.group(1)
    m = re.search(r"Snap Range.*?(\d{4}-\d{2}-\d{2})", content)
    if m:
        collection_time = m.group(1)

    # Extract SQL texts keyed by SQL ID
    sql_texts = {}
    for match in re.finditer(r"SQL ID:\s*(\w+)\s*\n(.*?)(?=\nSQL ID:|\Z)", content, re.DOTALL):
        sql_texts[match.group(1).strip()] = match.group(2).strip()[:600]

    queries: List[ParsedQuery] = []

    elapsed_match = re.search(
        r"SQL ordered by Elapsed Time\s*\n[~-]+\s*\n(.*?)(?=SQL ordered by|\nSQL Text|\Z)",
        content,
        re.DOTALL | re.IGNORECASE,
    )
    if not elapsed_match:
        # Try alternative: lines with numbers and SQL IDs
        for i, line in enumerate(content.split("\n")[:50]):
            parts = line.split()
            if len(parts) >= 5:
                try:
                    elapsed = float(parts[0])
                    execs = int(parts[1])
                    elapsed_per = float(parts[2])
                    pct = float(parts[3])
                    sql_id = parts[4]
                    queries.append({
                        "rank": i + 1,
                        "sql_id": sql_id,
                        "sql_text": sql_texts.get(sql_id, f"-- SQL ID: {sql_id}"),
                        "db_time_pct": pct,
                        "avg_elapsed_ms": elapsed_per * 1000,
                        "executions": execs,
                        "wait_event": None,
                        "io_read_mb": None,
                        "rows_examined": None,
                        "source": "oracle_awr",
                    })
                    if len(queries) >= max_queries:
                        break
                except (ValueError, IndexError):
                    continue
        return queries, db_name, db_version, collection_time

    lines = [l for l in elapsed_match.group(1).strip().split("\n") if l.strip()]
    for i, line in enumerate(lines[:max_queries]):
        parts = line.split()
        if len(parts) >= 5:
            try:
                elapsed = float(parts[0])
                execs = int(parts[1]) if parts[1].isdigit() else 0
                elapsed_per = float(parts[2])
                pct = float(parts[3])
                sql_id = parts[4]
                queries.append({
                    "rank": i + 1,
                    "sql_id": sql_id,
                    "sql_text": sql_texts.get(sql_id, f"-- SQL ID: {sql_id}"),
                    "db_time_pct": pct,
                    "avg_elapsed_ms": elapsed_per * 1000,
                    "executions": execs,
                    "wait_event": None,
                    "io_read_mb": None,
                    "rows_examined": None,
                    "source": "oracle_awr",
                })
            except (ValueError, IndexError):
                continue

    return queries, db_name, db_version, collection_time


async def parser_node(state: dict) -> dict:
    raw = state.get("raw_input", "")
    source_format = detect_format(raw)

    try:
        if source_format == "rds_pi":
            data = json.loads(raw)
            queries, db_name, db_version, coll = parse_rds_pi(data)
        elif source_format == "oracle_awr":
            queries, db_name, db_version, coll = parse_oracle_awr(raw)
        else:
            return {
                "source_format": "unknown",
                "parsed_queries": [],
                "parse_error": "Unrecognized format. Provide RDS Performance Insights JSON or Oracle AWR text.",
                "db_name": None,
                "db_version": None,
                "collection_time": None,
            }

        if not queries:
            return {
                "source_format": source_format,
                "parsed_queries": [],
                "parse_error": "No queries found. Verify the file contains query performance data.",
                "db_name": db_name,
                "db_version": db_version,
                "collection_time": coll,
            }

        return {
            "source_format": source_format,
            "parsed_queries": queries,
            "parse_error": None,
            "db_name": db_name,
            "db_version": db_version,
            "collection_time": coll,
        }
    except Exception as e:
        return {
            "source_format": source_format,
            "parsed_queries": [],
            "parse_error": f"Parse error: {e}",
            "db_name": None,
            "db_version": None,
            "collection_time": None,
        }
