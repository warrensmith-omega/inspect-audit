"""Task for test_reuse.py. Its own module because eval_retry() re-imports it."""

import os

from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.model import ModelOutput
from inspect_ai.scorer import includes, match
from inspect_ai.solver import solver

SCORERS = {
    "end": lambda: match(location="end"),
    "any": lambda: match(location="any"),
    "includes": lambda: includes(),
}


@solver
def answer(marker: str):
    """Answer without calling a model, which could download tokenizer data."""
    async def solve(state, generate):
        if state.sample_id == 3 and not os.path.exists(marker):
            open(marker, "w").close()
            raise RuntimeError("fails once")
        state.output = ModelOutput.from_content("mockllm/model", "The output is here.")
        return state

    return solve


@task
def reuse(marker: str):
    # "output" is mid-text, so match(location="any") and match(location="end")
    # disagree on every answer.
    return Task(
        dataset=[Sample(id=i, input=str(i), target="output") for i in (1, 2, 3)],
        solver=answer(marker),
        scorer=[SCORERS[os.environ["REUSE_SCORER"]]()],
    )
