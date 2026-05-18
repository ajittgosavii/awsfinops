from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import init_db
from api.auth import router as auth_router
from api.triage import router as triage_router
from api.samples import router as samples_router
from config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="DB Perf AI Agent",
    description="LangGraph + OpenAI database performance triage agent",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        f"https://{settings.platform_domain}",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(triage_router)
app.include_router(samples_router)


@app.get("/health")
async def health():
    return {"status": "ok", "mock_mode": settings.mock_mode, "model": settings.openai_model}
