import json
import uuid
import asyncio
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from api.auth import get_current_user
from database import save_session, get_sessions, get_session, delete_session
from agents.parser_node import parser_node
from agents.classifier_node import classifier_node
from agents.runbook_node import runbook_node
from config import settings

router = APIRouter(prefix="/api/triage", tags=["triage"])


class AnalyzeRequest(BaseModel):
    content: str
    filename: str = ""
    mock: Optional[bool] = None


def sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


async def run_triage_stream(content: str, filename: str, session_id: str, username: str, use_mock: bool):
    state = {
        "raw_input": content,
        "source_format": "unknown",
        "session_id": session_id,
        "mock_mode": use_mock,
        "parsed_queries": [],
        "parse_error": None,
        "db_name": None,
        "db_version": None,
        "collection_time": None,
        "classified_queries": [],
        "classification_error": None,
        "overall_severity": None,
        "top_root_causes": [],
        "runbooks": {},
        "comm_templates": [],
        "runbook_error": None,
        "completed": False,
        "status": "running",
    }

    yield sse({"type": "session_start", "session_id": session_id, "timestamp": datetime.utcnow().isoformat()})

    # Node 1: Parser
    yield sse({"type": "node_start", "node": "parser", "message": "Detecting format and extracting queries..."})
    parser_result = await parser_node(state)
    state.update(parser_result)

    if state.get("parse_error"):
        yield sse({"type": "error", "node": "parser", "message": state["parse_error"]})
        yield sse({"type": "completed", "session_id": session_id, "status": "error"})
        asyncio.create_task(save_session(session_id, username, state | {"status": "error"}))
        return

    yield sse({
        "type": "node_done", "node": "parser",
        "query_count": len(state["parsed_queries"]),
        "db_name": state.get("db_name"),
        "source_format": state.get("source_format"),
    })

    # Node 2: Classifier
    yield sse({"type": "node_start", "node": "classifier",
               "message": f"Classifying {len(state['parsed_queries'])} queries with {'heuristics' if use_mock else 'GPT-4o'}..."})

    classifier_result = await classifier_node(state)
    state.update(classifier_result)

    for cq in state.get("classified_queries", []):
        yield sse({
            "type": "query_classified",
            "rank": cq["query"]["rank"],
            "sql_id": cq["query"]["sql_id"],
            "root_cause": cq["root_cause"],
            "severity": cq["severity"],
            "confidence": cq["confidence"],
            "summary": cq["summary"][:100],
        })
        await asyncio.sleep(0.05)

    yield sse({
        "type": "node_done", "node": "classifier",
        "overall_severity": state.get("overall_severity"),
        "top_root_causes": state.get("top_root_causes", []),
    })

    # Node 3: Runbook
    yield sse({"type": "node_start", "node": "runbook",
               "message": "Generating runbooks and communication templates..."})

    runbook_result = await runbook_node(state)
    state.update(runbook_result)

    for rc, steps in state.get("runbooks", {}).items():
        yield sse({"type": "runbook_ready", "root_cause": rc, "step_count": len(steps)})

    yield sse({"type": "templates_ready", "template_count": len(state.get("comm_templates", []))})
    yield sse({"type": "completed", "session_id": session_id, "status": "completed"})
    yield sse({"type": "result", "data": state})

    asyncio.create_task(save_session(session_id, username, state))


@router.post("/analyze")
async def analyze(req: AnalyzeRequest, user=Depends(get_current_user)):
    if len(req.content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Content too large (max 5MB)")

    session_id = str(uuid.uuid4())[:8]
    use_mock = req.mock if req.mock is not None else settings.mock_mode

    return StreamingResponse(
        run_triage_stream(req.content, req.filename, session_id, user.username, use_mock),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sessions")
async def list_sessions(user=Depends(get_current_user)):
    sessions = await get_sessions(user.username)
    return {"sessions": sessions}


@router.get("/sessions/{session_id}")
async def get_session_detail(session_id: str, user=Depends(get_current_user)):
    session = await get_session(session_id, user.username)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.delete("/sessions/{session_id}")
async def remove_session(session_id: str, user=Depends(get_current_user)):
    await delete_session(session_id, user.username)
    return {"ok": True}
