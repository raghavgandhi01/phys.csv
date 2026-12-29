"""
phys.csv — Entry Point
Run: python main.py
Requires: GROQ_API_KEY in .env
"""

import sys
sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

from dotenv import load_dotenv
load_dotenv()

from state import new_state
from pipeline.conversation import run_conversation
from pipeline.physics import run_physics
from pipeline.retrieve import run_retrieve
from pipeline.lock import run_lock
from pipeline.formula import run_formula
from pipeline.generate import run_generate
from pipeline.validate import run_validate

if __name__ == "__main__":
    state = new_state()

    state = run_conversation(state)

    if state.is_ready_for("physics"):
        state = run_physics(state)

    if state.is_ready_for("retrieve"):
        state = run_retrieve(state)

    if state.is_ready_for("lock"):
        state = run_lock(state)

    if state.is_ready_for("formula"):
        state = run_formula(state)

    if state.is_ready_for("generate"):
        state = run_generate(state)

    if state.is_ready_for("validate"):
        state = run_validate(state)

    print("\n--- Final State ---")
    print(state.summary())
