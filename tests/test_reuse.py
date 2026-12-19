"""XRN004 on logs written by real eval -> eval_retry runs (inspect_ai#7462)."""

import pytest
from inspect_ai import eval as inspect_eval
from inspect_ai import eval_retry, score
from inspect_ai.log import write_eval_log
from inspect_ai.scorer import match

from conftest import status_of
from inspect_audit.audit import audit_paths
from reuse_task import reuse


@pytest.fixture
def retried(tmp_path, monkeypatch):
    def run(first: str, second: str, **first_args):
        opts = dict(log_dir=str(tmp_path), display="none", max_samples=1)
        monkeypatch.setenv("REUSE_SCORER", first)
        a = inspect_eval(reuse(str(tmp_path / "marker")), model="mockllm/model", **opts, **first_args)[0]
        monkeypatch.setenv("REUSE_SCORER", second)
        b = eval_retry(a, **opts)[0]
        assert (a.status, b.status) == ("error", "success")
        return a, b

    return run


def test_changed_scorer_options_flagged(retried):
    a, b = retried("end", "any")
    # The defect itself: one metric over two scorers' verdicts. Either scorer
    # alone gives 0 or 1 on three identical samples.
    assert b.results.scores[0].metrics["accuracy"].value == pytest.approx(1 / 3)
    for paths in ([a.location, b.location], [b.location, a.location]):
        report = audit_paths(paths)
        assert status_of(report, "XRN004") == "WARN"
        assert report.aggregate_may_be_invalid


def test_unchanged_scorer_passes(retried):
    a, b = retried("any", "any")
    assert status_of(audit_paths([a.location, b.location]), "XRN004") == "PASS"


def test_overwrite_rescore_clears_the_finding(retried, tmp_path):
    a, b = retried("end", "any")
    fixed = str(tmp_path / "rescored.eval")
    write_eval_log(score(b, match(location="any"), action="overwrite", display="none"), fixed)
    assert status_of(audit_paths([a.location, fixed]), "XRN004") == "NOT_CHECKED"


def test_append_rescore_still_flags_the_mixed_column(retried, tmp_path):
    a, b = retried("end", "any")
    appended = str(tmp_path / "appended.eval")
    write_eval_log(score(b, match(location="any"), action="append", display="none"), appended)
    assert status_of(audit_paths([a.location, appended]), "XRN004") == "WARN"


def test_unrelated_runs_not_checked(retried, tmp_path):
    a, _ = retried("end", "end")
    other = inspect_eval(reuse(str(tmp_path / "marker")), model="mockllm/model",
                         log_dir=str(tmp_path), display="none")[0]
    assert status_of(audit_paths([a.location, other.location]), "XRN004") == "NOT_CHECKED"


def test_swapped_scorer_is_caught_as_missing_scores(retried):
    _, b = retried("end", "includes")
    assert status_of(audit_paths([b.location]), "SCO001") == "WARN"


def test_no_score_retry_is_caught_as_missing_scores(retried):
    """inspect_ai#7375: the metric covers 1 of 3 samples and upstream reports 0 unscored."""
    _, b = retried("any", "any", score=False)
    assert (b.results.scores[0].scored_samples, b.results.scores[0].unscored_samples) == (1, 0)
    assert status_of(audit_paths([b.location]), "SCO001") == "WARN"


def test_real_retries_have_no_duplicates(retried, tmp_path):
    a, b = retried("any", "any")
    within = inspect_eval(reuse(str(tmp_path / "other")), model="mockllm/model", retry_on_error=1,
                          log_dir=str(tmp_path), display="none", max_samples=1)[0]
    assert within.status == "success"
    for log in (a, b, within):
        assert status_of(audit_paths([log.location]), "RUN003") == "PASS"
