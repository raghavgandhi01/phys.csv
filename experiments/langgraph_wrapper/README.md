# PhysiGen — Standalone LangGraph Wrapper (Zero-Touch)

Minimal, strictly isolated `StateGraph` wrapper around PhysiGen's existing v2
pipeline functions (`pipeline/`, `state.py`). No file in `pipeline/`, `backend/`,
`frontend/`, `db/`, or root `requirements.txt` is modified.

## Graph Topology

```text
                       +-----------+
                       |   START   |
                       +-----+-----+
                             |
                             v
                     +---------------+
                     | conversation  |
                     +-------+-------+
                             |
                             v
                        +---------+
                        | physics |
                        +----+----+
                             |
              [ODE hint detected? (routes.py:86-106)]
                  /                     \
                yes                      no
                /                         \
               v                           v
      +----------------+             +----------+
      | scope_exceeded |             | retrieve |
      +--------+-------+             +----+-----+
               |                          |
               v                          v
             (END)                   +--------+
                                 +-->|  lock  |--+
                                 |   +---+----+  |
                   [locked_equations?    |       | [empty & attempts
                    else retry/fail]     |       |  < max_lock_retries]
                                    yes  |       +-------------------+
                                         v                           |
                                 +---------------+  exhausted        |
                                 |    formula    |  (no lock)  +-----v-------+
                                 +-------+-------+             | lock_failed |
                                         |                     +------+------+
                        [composed_expr & _compute_fn?]                |
                               /                  \                   v
                             yes                   no               (END)
                             /                      \
                            v                        v
                       +--------+            +----------------+
                       | review |            | formula_failed |
                       +---+----+            +--------+-------+
                           |                          |
                    [review_passed?]                  v
                      /          \                  (END)
                    yes           no
                    /              \
                   v                v
            +----------+    +---------------+
            | generate |    | review_failed |
            +----+-----+    +-------+-------+
                 |                  |
                 v                  v
            +----------+          (END)
            | validate |
            +----+-----+
                 |
                 v
               (END)
```

## Notes on Zero-Touch Design

- **Real v2 bindings by default:** `default_pipeline_functions()` imports and
  calls `run_conversation_from_inputs`, `run_physics`, `run_retrieve`, `run_lock`,
  `run_formula`, `run_review`, `run_generate`, and `run_validate` directly.
- **No silent mocking:** `graph.py` contains no mocks or stubs. Offline tests
  inject deterministic stubs explicitly inside `test_graph.py` via
  `PipelineFunctions`.
- **Lock retry loop nuance:** `pipeline/lock.py` already runs an internal
  `MAX_RETRIES = 2` retry loop for Call 1 inside `run_lock`. Without editing
  `pipeline/lock.py`, the LangGraph conditional edge retries *around* `run_lock`
  whenever `state.locked_equations` comes back empty (up to `max_lock_retries`,
  defaulting to `pipeline.lock.MAX_RETRIES`).
- **Linear flow into `validate`:** Once `review` passes, execution flows
  linearly `generate -> validate -> END`.

## Files

- `requirements-langgraph.txt` — pinned `langgraph==1.2.25` (isolated from root `requirements.txt`).
- `graph.py` — `PhysiGenGraphState`, `PipelineFunctions`, routing predicates, and `build_graph()`.
- `test_graph.py` — offline unit tests (0 live API calls).

## How to Run (Isolated Venv)

From the repository root:

```powershell
# Create an isolated venv inheriting existing project packages (one-time)
python -m venv --system-site-packages experiments\langgraph_wrapper\.venv
experiments\langgraph_wrapper\.venv\Scripts\python.exe -m pip install -r experiments\langgraph_wrapper\requirements-langgraph.txt

# Run offline unit tests
experiments\langgraph_wrapper\.venv\Scripts\python.exe experiments\langgraph_wrapper\test_graph.py

# Compile graph against real v2 functions (no LLM calls made)
experiments\langgraph_wrapper\.venv\Scripts\python.exe experiments\langgraph_wrapper\graph.py
```
