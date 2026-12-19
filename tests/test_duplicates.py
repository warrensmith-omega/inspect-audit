"""RUN003: samples counted twice, against samples a re-run legitimately replaced."""

import json
import warnings
from zipfile import ZipFile

import pytest
from inspect_ai.log import read_eval_log, write_eval_log

from conftest import fx, status_of
from inspect_audit.audit import audit_paths


def _log(tmp_path, *, total, ids=(1, 2), epochs=1, results=True):
    """The clean log (samples 1 and 2 stored) with sample 1 stored a second time."""
    log = read_eval_log(fx("clean.eval"))
    log.eval.dataset.sample_ids = list(ids) if ids else None
    log.eval.config.epochs = epochs
    if results:
        log.results.total_samples = total
    else:
        log.results = None
    path = str(tmp_path / "log.eval")
    write_eval_log(log, path)
    # Recent inspect_ai writers drop a repeated (id, epoch), so append it directly.
    name = "samples/1_epoch_1.json"
    with ZipFile(path, "a") as z, warnings.catch_warnings():
        warnings.simplefilter("ignore")
        z.writestr(name, z.read(name))
    return path


def _run003(path):
    return status_of(audit_paths([path]), "RUN003")


# --- genuine duplicates ----------------------------------------------------

@pytest.mark.parametrize(
    "case",
    [
        dict(total=3),
        dict(total=3, ids=None),  # the log does not list its dataset ids
        dict(total=3, ids=(1, 1, 2)),  # the dataset itself repeats an id
        dict(total=4, ids=(1, 1, 2, 3)),  # and one planned sample never ran
    ],
)
def test_repeat_counted_in_total_fails(tmp_path, case):
    report = audit_paths([_log(tmp_path, **case)])
    assert status_of(report, "RUN003") == "FAIL"
    assert report.aggregate_may_be_invalid


def test_duplicate_in_a_json_log_fails(tmp_path):
    path = tmp_path / "duplicate.json"
    write_eval_log(read_eval_log(fx("clean.eval")), str(path))
    assert _run003(str(path)) == "PASS"
    data = json.loads(path.read_text())
    data["samples"].append(data["samples"][0])
    path.write_text(json.dumps(data))
    assert _run003(str(path)) == "FAIL"


# --- legitimate retries ----------------------------------------------------

@pytest.mark.parametrize(
    "case",
    [
        dict(total=2),
        dict(total=2, ids=None),
        dict(total=2, ids=(1,)),  # a sample added after the dataset was recorded
        dict(total=3, ids=(1, 2, 3)),  # one other sample never ran
        dict(total=4, ids=(1, 2, 3, 4)),  # two others never ran
        dict(total=4, epochs=2),  # the second epoch never ran
        dict(total=None, results=False),  # interrupted before any results
    ],
)
def test_replaced_sample_passes(tmp_path, case):
    assert _run003(_log(tmp_path, **case)) == "PASS"


def test_missing_samples_are_run004s_finding(tmp_path):
    report = audit_paths([_log(tmp_path, total=4, ids=(1, 2, 3, 4))])
    assert status_of(report, "RUN004") == "FAIL"
