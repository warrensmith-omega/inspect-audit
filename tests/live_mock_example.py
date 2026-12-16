"""Optional mock integration example. Inspect may download tokenizer data."""

def _limited_log(tmp_path):
    from inspect_ai import Task
    from inspect_ai import eval as inspect_eval
    from inspect_ai.dataset import Sample
    from inspect_ai.model import GenerateConfig, ModelOutput, get_model
    from inspect_ai.scorer import match

    m = get_model(
        "mockllm/model",
        custom_outputs=[ModelOutput.from_content("mockllm/model", "4")] * 5,
        config=GenerateConfig(temperature=0.0, seed=1),
    )
    task = Task(dataset=[Sample(input=str(i), target="4") for i in range(5)], scorer=match())
    logs = inspect_eval(task, model=m, display="none", log_dir=str(tmp_path), limit=2)
    return logs[0].location
