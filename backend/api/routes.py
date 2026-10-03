import asyncio
import os
import sys
import threading
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from openai import OpenAI
from pydantic import BaseModel, Field

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.api.job_store import JobRecord, job_queue
from backend.api.sse_emitter import SSEEmitter

router = APIRouter()


class EnhanceRequest(BaseModel):
    idea: str


class GenerateRequest(BaseModel):
    scenario: str
    known: str = ""
    predict: str = ""
    samples: int = Field(default=1000, ge=10, le=30000)
    noise_level: float = Field(default=0.0, ge=0.0, le=0.2)


def _run_pipeline_worker(record: JobRecord, loop: asyncio.AbstractEventLoop) -> None:
    """Run all pipeline stages in a background thread, emitting SSE events."""
    emitter = record.emitter
    job_id = record.job_id

    try:
        from state import new_state
        from pipeline.conversation import run_conversation_from_inputs
        from pipeline.physics import run_physics
        from pipeline.retrieve import run_retrieve
        from pipeline.lock import run_lock
        from pipeline.formula import run_formula
        from pipeline.generate import run_generate
        from pipeline.validate import run_validate

        state = new_state()

        # ── Conversation (no interactive prompts — direct injection) ──────────
        emitter.emit({"event": "stage_start", "stage": "conversation",
                      "message": "Extracting variables and context..."})
        state = run_conversation_from_inputs(
            state,
            scenario=record.scenario,
            known=record.known,
            predict=record.predict,
            samples=record.samples,
        )
        state.noise_level = getattr(record, "noise_level", 0.0)
        emitter.emit({
            "event": "stage_done", "stage": "conversation",
            "data": {
                "variables": list(state.known_variables.keys()),
                "predict": state.predict_target,
                "phenomena_count": len(state.phenomena),
            }
        })

        # ── Physics ───────────────────────────────────────────────────────────
        emitter.emit({"event": "stage_start", "stage": "physics",
                      "message": "Analysing physics..."})
        state = run_physics(state)
        emitter.emit({
            "event": "stage_done", "stage": "physics",
            "data": {
                "phenomena": state.phenomena,
                "domain_filter": state.domain_filter,
                "invalid_approx": state.invalid_approximations,
            }
        })

        # HALT GUARD — ODE-requiring scenarios are out of scope
        ode_phenomena = [
            ph for ph, hint in zip(state.phenomena or [], state.equation_type_hints or [])
            if hint.lower() == "ode"
        ]
        if ode_phenomena:
            ode_names = "; ".join(ode_phenomena)
            emitter.emit({
                "event": "scope_exceeded",
                "data": {
                    "reason": (
                        f"This scenario requires numerical ODE integration "
                        f"(due to: {ode_names}), which is outside PhysiGen's current scope. "
                        f"Try simplifying — e.g. remove air resistance, use ideal/vacuum conditions, "
                        f"or reduce to a closed-form algebraic problem."
                    )
                }
            })
            raise RuntimeError(
                f"Scope exceeded: ODE-requiring phenomena detected ({ode_names}). "
                f"PhysiGen supports algebraic closed-form solutions only."
            )

        # ── Retrieve ──────────────────────────────────────────────────────────
        emitter.emit({"event": "stage_start", "stage": "retrieve",
                      "message": "Searching formula database..."})
        state = run_retrieve(state)
        top_hits = [
            {"id": f["id"], "score": round(f.get("score", 0), 3),
             "desc": f.get("description", "")[:60]}
            for f in (state.retrieved_formulae or [])[:5]
        ]
        emitter.emit({
            "event": "stage_done", "stage": "retrieve",
            "data": {"count": len(state.retrieved_formulae or []), "top": top_hits}
        })

        # ── Lock ──────────────────────────────────────────────────────────────
        emitter.emit({"event": "stage_start", "stage": "lock",
                      "message": "Selecting equations and writing corrections..."})
        state = run_lock(state)

        # HALT GUARD — Lock must produce a non-empty computation chain
        if not state.locked_equations:
            raise RuntimeError(
                "Lock stage failed to build a valid computation chain. "
                "This is usually a JSON formatting issue in the LLM response. "
                "Try rephrasing your scenario or retry."
            )

        emitter.emit({
            "event": "stage_done", "stage": "lock",
            "data": {
                "selected": state.locked_equations[0]["formula_id"] if state.locked_equations else None,
                "corrections_count": len(state.sympy_model.get("corrections", [])),
            }
        })

        # ── Formula ───────────────────────────────────────────────────────────
        emitter.emit({"event": "stage_start", "stage": "formula",
                      "message": "Composing and lambdifying expression..."})
        state = run_formula(state)

        # HALT GUARD — Formula must produce a lambdified expression
        if not state.sympy_model.get("composed_expr") or not state.sympy_model.get("_compute_fn"):
            formula_error = (state.sympy_model or {}).get("_formula_error", "")
            base_msg = "Formula stage failed to produce a valid closed-form expression."
            detail = (
                f"\n\nReason: {formula_error}"
                if formula_error else
                "\n\nCheck that the computation chain steps are algebraically consistent "
                "and that all required variables are listed in Known Variables."
            )
            raise RuntimeError(base_msg + detail)

        # Build LaTeX from composed expression
        try:
            import sympy
            from sympy import sympify
            latex_str = sympy.latex(sympify(state.sympy_model.get("composed_expr", "")))
        except Exception:
            latex_str = state.sympy_model.get("composed_expr", "")

        corrections_data = []
        for corr in state.sympy_model.get("corrections", []):
            corrections_data.append({
                "name": corr.get("name", ""),
                "form": corr.get("form", ""),
                "removes_approximation": corr.get("removes_approximation", ""),
                "direction": corr.get("direction", ""),
            })

        emitter.emit({
            "event": "formula_ready",
            "data": {
                "expression": state.sympy_model.get("composed_expr", ""),
                "latex": latex_str,
                "target": state.sympy_model.get("target_variable", ""),
                "ideal_expr": state.sympy_model.get("ideal_expr", ""),
                "features": state.sympy_model.get("feature_names", []),
                "feature_ranges": state.sympy_model.get("feature_ranges", {}),
                "corrections": corrections_data,
            }
        })
        emitter.emit({"event": "stage_done", "stage": "formula"})

        # ── Review Gate ────────────────────────────────────────────────────────
        from pipeline.review import run_review
        emitter.emit({"event": "stage_start", "stage": "review",
                      "message": "Verifying formula correctness..."})
        state = run_review(state)

        if not state.review_passed:
            emitter.emit({
                "event": "review_failed",
                "data": {
                    "diagnosis": state.review_diagnosis or "The composed formula appears incorrect for this problem.",
                    "expression": state.sympy_model.get("composed_expr", ""),
                    "target": state.sympy_model.get("target_variable", ""),
                }
            })
            raise RuntimeError(
                f"Formula review failed: {state.review_diagnosis}"
            )

        emitter.emit({"event": "stage_done", "stage": "review"})

        # ── Generate ──────────────────────────────────────────────────────────
        emitter.emit({"event": "stage_start", "stage": "generate",
                      "message": f"Sampling {record.samples} rows..."})
        state = run_generate(state)

        # HALT GUARD — Generate must produce an actual CSV with rows
        ds = state.dataset or {}
        csv_path_check = ds.get("csv_path")
        if not csv_path_check or not os.path.exists(csv_path_check) or ds.get("num_rows", 0) == 0:
            raise RuntimeError(
                "Generate stage produced no valid dataset rows. "
                "All sampled rows may have evaluated to NaN/Inf — check feature ranges."
            )

        ds = state.dataset or {}
        emitter.emit({
            "event": "stage_done", "stage": "generate",
            "data": {
                "rows": ds.get("num_rows", 0),
                "target_min": ds.get("target_min"),
                "target_max": ds.get("target_max"),
                "target_mean": ds.get("target_mean"),
            }
        })

        # ── Validate ──────────────────────────────────────────────────────────
        emitter.emit({"event": "stage_start", "stage": "validate",
                      "message": "Running ML quality checks..."})
        state = run_validate(state)
        vr = state.validation_report or {}

        # Build dataset preview (first 10 rows)
        preview_data = {"columns": [], "rows": []}
        csv_path = (state.dataset or {}).get("csv_path")
        if csv_path and os.path.exists(csv_path):
            try:
                import pandas as pd
                df = pd.read_csv(csv_path, nrows=10)
                preview_data = {
                    "columns": list(df.columns),
                    "rows": df.values.tolist(),
                }
            except Exception:
                pass

        emitter.emit({
            "event": "validate_done",
            "data": {
                "passed": vr.get("passed", False),
                "verification_tier": vr.get("verification_tier", "LEVEL_0_FAILED"),
                "tier_name": vr.get("tier_name", "Validation Failed"),
                "tier_desc": vr.get("tier_desc", ""),
                "level1_passed": vr.get("level1_passed", False),
                "level2_passed": vr.get("level2_passed", False),
                "level3_passed": vr.get("level3_passed", False),
                "rf_r2": vr.get("rf_r2", 0.0),
                "lr_r2": vr.get("lr_r2", 0.0),
                "cv": round(vr.get("target_cv", 0.0) * 100, 1),
                "top_feature": vr.get("top_feature", ""),
                "top_corr": round(vr.get("correlations", {}).get(vr.get("top_feature", ""), 0.0), 4),
                "issues": vr.get("issues", []),
                "target_min": vr.get("target_min"),
                "target_max": vr.get("target_max"),
                "target_mean": vr.get("target_mean"),
                "num_rows": vr.get("num_rows"),   # actual generated row count
            }
        })
        emitter.emit({"event": "stage_done", "stage": "validate"})
        emitter.emit({"event": "dataset_preview", "data": preview_data})

        # ── Store result ──────────────────────────────────────────────────────
        record.status = "complete"
        record.result = {
            "csv_path": csv_path,
            "report_path": vr.get("report_path"),
            "validation_report": vr,
            "formula": {
                "expression": state.sympy_model.get("composed_expr", ""),
                "latex": latex_str,
                "target": state.sympy_model.get("target_variable", ""),
                "features": state.sympy_model.get("feature_names", []),
                "corrections": corrections_data,
            },
            "dataset_preview": preview_data,
        }
        emitter.emit({"event": "complete"})

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(tb.encode("ascii", errors="backslashreplace").decode("ascii"))
        record.status = "error"
        record.result = {"error": str(e)}
        emitter.emit({"event": "error", "message": str(e)})
    finally:
        asyncio.run_coroutine_threadsafe(job_queue.complete(job_id), loop)


def _start_pipeline_thread(record: JobRecord) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.get_event_loop()
    t = threading.Thread(target=_run_pipeline_worker, args=(record, loop), daemon=True)
    t.start()


job_queue.set_runner(_start_pipeline_thread)


@router.post("/api/enhance")
async def enhance_idea(body: EnhanceRequest) -> dict:
    from llm_client import chat, MODEL_HEAVY
    from pipeline.conversation import _make_level_instruction
    import json, re
    level = getattr(body, "level", "foundational") or "foundational"
    level_instruction = _make_level_instruction(level)
    system = f"""\
You are a physics dataset design consultant.
Given a rough idea, expand it into a complete physics scenario.

COMPLEXITY LEVEL: {level.replace('_', ' ').title()}
{level_instruction}

You MUST output EXACTLY two sections separated by "---" on its own line:

SECTION 1 — FORMULA DERIVATION (required, will be stripped):
  1. State the closed-form formula that computes the target from inputs.
  2. List every variable the formula requires.
  3. Flag any variable the user did NOT mention but the formula needs.
  Completeness: COUNT targets need a THRESHOLD variable. Energy loss needs a loss parameter.
  Only include variables that appear in the formula. Aim for 3-7 features.

---

SECTION 2 — JSON ONLY:
Return a valid JSON object with exactly these 4 keys:
{{
  "scenario": "A rich 2-sentence description of the physical event and setup.",
  "known": "Comma-separated list of measurable variables with their symbol and SI unit ONLY — no numerical ranges. MUST include every variable from Section 1.",
  "predict": "Single concise phrase of what the dataset predicts.",
  "summary": "A flowing 3-sentence paragraph combining scenario, key variables, and target for display."
}}
Output only valid JSON in Section 2. No markdown fences."""
    try:
        raw = chat(system=system, user=body.idea, model=MODEL_HEAVY,
                   max_tokens=1500, temperature=0.0)
        # Strip Section 1
        if "---" in raw:
            raw = raw.split("---", 1)[1].strip()
        cleaned = re.sub(r"```(?:json)?\s*", "", raw).replace("```", "").strip()
        parsed = json.loads(cleaned)
        return {
            "text":     parsed.get("summary") or parsed.get("scenario", ""),
            "scenario": parsed.get("scenario", ""),
            "known":    parsed.get("known", ""),
            "predict":  parsed.get("predict", ""),
        }
    except Exception:
        # Fallback — plain text only, populate scenario field
        try:
            plain = chat(
                system=(
                    "In 3 sentences describe: the physical setup, key measurable variables "
                    "with ranges, and the prediction target. Plain English, no LaTeX."
                ),
                user=body.idea,
                model=MODEL_HEAVY,
            )
            return {"text": plain, "scenario": plain, "known": "", "predict": ""}
        except Exception as e:
            return {"text": "", "scenario": "", "known": "", "predict": "", "error": str(e)}



@router.post("/api/generate")
async def generate_dataset(body: GenerateRequest) -> dict:
    job_id = str(uuid.uuid4())
    loop = asyncio.get_running_loop()
    emitter = SSEEmitter(loop=loop)
    record = JobRecord(
        job_id=job_id,
        scenario=body.scenario,
        known=body.known,
        predict=body.predict,
        samples=body.samples,
        noise_level=body.noise_level,
        emitter=emitter,
    )
    record, position = await job_queue.submit(record)
    if position == 0:
        _start_pipeline_thread(record)
    else:
        emitter.emit({"event": "queued", "position": position})
    return {"job_id": record.job_id, "position": position}


@router.get("/api/stream/{job_id}")
async def stream_job(job_id: str) -> StreamingResponse:
    job = await job_queue.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return StreamingResponse(job.emitter.stream(), media_type="text/event-stream")


@router.get("/api/result/{job_id}")
async def get_result(job_id: str) -> dict:
    job = await job_queue.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status not in ("complete", "error"):
        raise HTTPException(status_code=202, detail="Job not complete yet")
    return job.result


@router.get("/api/download/{job_id}/csv")
async def download_csv(job_id: str) -> FileResponse:
    job = await job_queue.get(job_id)
    if not job or not job.result:
        raise HTTPException(status_code=404, detail="Job not found")
    csv_path = job.result.get("csv_path")
    if not csv_path or not os.path.exists(csv_path):
        raise HTTPException(status_code=404, detail="CSV not found")
    return FileResponse(csv_path, media_type="text/csv",
                        filename=os.path.basename(csv_path))


@router.get("/api/download/{job_id}/report")
async def download_report(job_id: str) -> FileResponse:
    job = await job_queue.get(job_id)
    if not job or not job.result:
        raise HTTPException(status_code=404, detail="Job not found")
    report_path = job.result.get("report_path")
    if not report_path or not os.path.exists(report_path):
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(report_path, media_type="text/plain",
                        filename=os.path.basename(report_path))


@router.get("/api/queue")
async def get_queue_status() -> dict:
    return {
        "active_job": job_queue.active.job_id if job_queue.active else None,
        "queue_length": job_queue.queue_length,
    }


@router.get("/health")
async def health_check() -> dict:
    model_loaded = False
    try:
        import pipeline.retrieve as r
        model_loaded = r._model is not None and r._index is not None
    except Exception:
        pass
    return {"ok": True, "model_loaded": model_loaded}
