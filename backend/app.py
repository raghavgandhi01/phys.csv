import os
import sys
import threading

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(ROOT_DIR, ".env"))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router

app = FastAPI(title="phys.csv", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.on_event("startup")
def preload_index() -> None:
    """Pre-load FAISS index + BGE model on startup (avoids 30s delay on first request)."""
    def _load():
        try:
            import pipeline.retrieve as r
            r._load_resources()
            print("  [Startup] FAISS index + BGE model preloaded.")
        except Exception as e:
            print(f"  [Startup] Preload warning: {e}")
    threading.Thread(target=_load, daemon=True).start()


# Mount React static files AFTER all API routes
frontend_dist = os.path.join(ROOT_DIR, "frontend", "dist")
try:
    if os.path.exists(frontend_dist):
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="static")
except Exception as e:
    print(f"[App] Could not mount static files: {e}")
