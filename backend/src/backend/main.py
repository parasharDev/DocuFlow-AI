
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import (
    health,
    documents,
    chat,
    feedback,
    approvals,
    admin,
)
from backend.observability.tracing import initialize


# Initialize observability
initialize()


# Create FastAPI application
app = FastAPI(
    title="DocuFlow AI",
    docs_url="/api/docs",
)


# Configure CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register API routers
app.include_router(health.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(feedback.router)
app.include_router(approvals.router)
app.include_router(admin.router)


@app.get("/")
def home():
    return {
        "message": "Welcome to DocuFlow AI API",
        "docs": "/api/docs",
        "status": "running",
    }
