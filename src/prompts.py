"""Generation and judge prompts as constants.

This module holds prompt strings only — no logic. The notebook imports and
displays them so readers see the content in reading flow; `src/scorers.py`
takes them as parameters; `evals/listing_copy.py` wires them into the task.

Constants are added by their owning ADRs (rubric design, faithfulness scorer,
coverage scorer, etc.). Defining placeholder strings here would pre-commit
naming choices that future ADRs should make.
"""
