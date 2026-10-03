from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Any, Dict
import os, json
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="PhysiGen API", version="3.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ── Chat (Groq-based, stateless for simplicity) ───────────────────────────────
CHAT_SYSTEM = """You are PhysiGen, an AI that generates physics-based synthetic ML datasets.

When the user describes a scenario:
1. Confirm what you understood in 1-2 sentences
2. Tell them to click Generate — the system handles everything automatically

NEVER ask about ranges, units, constants, or formulas. The system infers all of that.
Keep responses to 2-3 sentences max."""

chat_histories: Dict[str, list] = {}

class ChatReq(BaseModel):
    session_id: str
    message: str

class GenerateReq(BaseModel):
    session_id: str
    user_description: str

@app.get("/health")
def health():
    return {"status": "ok", "version": "3.0.0"}

@app.post("/chat")
async def chat(req: ChatReq):
    from llm_client import call
    history = chat_histories.setdefault(req.session_id, [])
    history.append({"role": "user", "content": req.message})

    try:
        from groq import Groq
        import os
        client = Groq(api_key=os.getenv("GROQ_API_KEY",""))
        messages = [{"role": "system", "content": CHAT_SYSTEM}] + history[-6:]
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=messages,
            temperature=0.4,
            max_tokens=300,
        )
        reply = resp.choices[0].message.content or ""
        history.append({"role": "assistant", "content": reply})
        return {"reply": reply}
    except Exception as e:
        return {"reply": f"Error: {e}"}

@app.post("/generate")
async def generate(req: GenerateReq):
    from orchestrator import run_pipeline

    async def stream():
        async for event in run_pipeline(req.user_description):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                              headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
