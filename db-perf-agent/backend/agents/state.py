from typing import TypedDict, Optional, List


class ParsedQuery(TypedDict):
    rank: int
    sql_id: str
    sql_text: str
    db_time_pct: float
    avg_elapsed_ms: float
    executions: int
    wait_event: Optional[str]
    io_read_mb: Optional[float]
    rows_examined: Optional[int]
    source: str  # "rds_pi" or "oracle_awr"


class ClassifiedQuery(TypedDict):
    query: ParsedQuery
    root_cause: str
    confidence: float
    severity: str
    summary: str
    immediate_actions: List[str]


class RunbookStep(TypedDict):
    step_num: int
    title: str
    description: str
    diagnostic_sql: Optional[str]
    expected_output: Optional[str]


class CommTemplate(TypedDict):
    template_type: str
    subject: str
    body: str


class TriageState(TypedDict):
    raw_input: str
    source_format: str
    session_id: str
    mock_mode: bool

    parsed_queries: List[ParsedQuery]
    parse_error: Optional[str]
    db_name: Optional[str]
    db_version: Optional[str]
    collection_time: Optional[str]

    classified_queries: List[ClassifiedQuery]
    classification_error: Optional[str]
    overall_severity: Optional[str]
    top_root_causes: List[str]

    runbooks: dict
    comm_templates: List[CommTemplate]
    runbook_error: Optional[str]

    completed: bool
    status: str
