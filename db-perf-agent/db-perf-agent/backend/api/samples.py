import os
import json
from fastapi import APIRouter, Depends, HTTPException
from api.auth import get_current_user

router = APIRouter(prefix="/api/samples", tags=["samples"])

MOCK_DIR = os.path.join(os.path.dirname(__file__), "..", "mock")

SAMPLE_META = {
    "rds_sample.json": {
        "name": "Aurora MySQL — E-Commerce",
        "description": "5 slow queries from a busy Aurora MySQL cluster: missing indexes, lock contention, bad joins",
        "format": "rds_pi",
        "engine": "Aurora MySQL 8.0",
    },
    "awr_sample.txt": {
        "name": "Oracle 19c — Financial App",
        "description": "4 top SQL from Oracle AWR report: full scans, stale stats, temp space pressure",
        "format": "oracle_awr",
        "engine": "Oracle 19c",
    },
}


@router.get("/")
async def list_samples(user=Depends(get_current_user)):
    samples = []
    for fname, meta in SAMPLE_META.items():
        fpath = os.path.join(MOCK_DIR, fname)
        if os.path.exists(fpath):
            samples.append({"filename": fname, **meta})
    return {"samples": samples}


@router.get("/{filename}")
async def get_sample(filename: str, user=Depends(get_current_user)):
    if filename not in SAMPLE_META:
        raise HTTPException(status_code=404, detail="Sample not found")
    fpath = os.path.join(MOCK_DIR, filename)
    if not os.path.exists(fpath):
        raise HTTPException(status_code=404, detail="Sample file missing")
    with open(fpath, "r") as f:
        content = f.read()
    return {"filename": filename, "content": content, **SAMPLE_META[filename]}
