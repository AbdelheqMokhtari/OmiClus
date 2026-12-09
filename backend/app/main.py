"""FastAPI application entrypoint for Spatial LMGEC."""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import router

app = FastAPI(
    title="Spatial LMGEC · DASFAA 2027 Research API",
    description="Multi-view and multimodal spatial clustering API wrapping the PyTorch LMGEC algorithm.",
    version="1.0.0",
)

allowed_origins = os.getenv("CORS_ORIGINS", "*").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
