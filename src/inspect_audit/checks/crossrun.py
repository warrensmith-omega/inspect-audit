"""Cross-run consistency checks (require >= 2 logs).

When several logs are audited together (``inspect-audit a.eval b.eval``) these
flag differences that make the runs not directly comparable. With a single log
they report NOT_CHECKED.
"""

from __future__ import annotations

import json

from ..catalog import idtitle, registered
from ..loader import Target
from ..model import CheckResult, Finding, Status
from ._util import gen_config_dict, judge_model_from_score, scorer_specs

COMPARABILITY_KEYS = (
    "temperature", "seed", "top_p", "top_k", "max_tokens",
    "reasoning_effort", "effort", "reasoning_tokens",
)


def _judge_models(t: Target) -> dict[str, str]:
    out: dict[str, str] = {}
    results = getattr(t.log, "results", None)
    for sc in (getattr(results, "scores", None) or []):
        jm = judge_model_from_score(sc)
        if jm:
            out[sc.name] = jm
    return out


@registered("XRN001")
def check_judge_divergence(targets: list[Target]) -> CheckResult:
    cid, title = idtitle("XRN001")
    if len(targets) < 2:
        return CheckResult.not_checked(cid, title, "requires >= 2 logs")
    by_scorer: dict[str, set[str]] = {}
    for t in targets:
        for name, jm in _judge_models(t).items():
            by_scorer.setdefault(name, set()).add(jm)
    findings: list[Finding] = []
    for name, models in sorted(by_scorer.items()):
        if len(models) > 1:
            findings.append(Finding(
                cid, Status.WARN, f"results.scores[name={name}].params.model",
                why_it_matters=f"scorer '{name}' was graded by different judge models across the runs ({sorted(models)}); scores graded by different judges are not directly comparable.",
                remediation="Use the same judge model/version across all runs being compared.",
                aggregate_may_be_invalid=False,
                detail=f"scorer={name} judges={sorted(models)}",
            ))
    return CheckResult.from_findings(cid, title, findings)


@registered("XRN002")
def check_config_divergence(targets: list[Target]) -> CheckResult:
    cid, title = idtitle("XRN002")
    if len(targets) < 2:
        return CheckResult.not_checked(cid, title, "requires >= 2 logs")
    cfgs = [gen_config_dict(t.log) for t in targets]
    findings: list[Finding] = []
    for key in COMPARABILITY_KEYS:
        vals = {c.get(key) for c in cfgs}
        if len(vals) > 1:
            findings.append(Finding(
                cid, Status.WARN, f"eval.model_generate_config.{key}",
                why_it_matters=f"'{key}' differs across the runs ({sorted(map(repr, vals))}); a metric difference may be an artefact of generation settings, not the model.",
                remediation=f"Pin '{key}' to the same value across all compared runs.",
                aggregate_may_be_invalid=False,
                detail=f"{key} values={sorted(map(repr, vals))}",
            ))
    return CheckResult.from_findings(cid, title, findings)


@registered("XRN003")
def check_presence_asymmetry(targets: list[Target]) -> CheckResult:
    cid, title = idtitle("XRN003")
    if len(targets) < 2:
        return CheckResult.not_checked(cid, title, "requires >= 2 logs")
    cfgs = [gen_config_dict(t.log) for t in targets]
    findings: list[Finding] = []
    for key in COMPARABILITY_KEYS:
        present = [key in c for c in cfgs]
        if any(present) and not all(present):
            set_in = [targets[i].name for i, p in enumerate(present) if p]
            unset_in = [targets[i].name for i, p in enumerate(present) if not p]
            findings.append(Finding(
                cid, Status.WARN, f"eval.model_generate_config.{key}",
                why_it_matters=f"'{key}' is set in some runs ({set_in}) but left to the provider default in others ({unset_in}); the unset runs may use a silently different regime.",
                remediation=f"Set '{key}' explicitly in every compared run, or confirm the defaults match.",
                aggregate_may_be_invalid=False,
                detail=f"{key} set_in={set_in} unset_in={unset_in}",
            ))
    return CheckResult.from_findings(cid, title, findings)


def _scorer_specs_by_score_name(t: Target) -> dict[str, tuple[str, str]]:
    """Map each score name to the (scorer, options) this log's header records for it.

    Inspect names a repeated scorer ``match``, ``match1``, ...; a task may also
    choose the name (``score_name``, inspect_ai >= 0.3.299).
    """
    out: dict[str, tuple[str, str]] = {}
    for spec in scorer_specs(t.log):
        base = getattr(spec, "score_name", None) or spec.name
        name, n = base, 0
        while name in out:
            n += 1
            name = f"{base}{n}"
        options = json.dumps(getattr(spec, "options", None) or {}, sort_keys=True, default=str)
        out[name] = (spec.name, options)
    return out


@registered("XRN004")
def check_reused_score_provenance(targets: list[Target]) -> CheckResult:
    cid, title = idtitle("XRN004")
    if len(targets) < 2:
        return CheckResult.not_checked(cid, title, "requires >= 2 logs")
    # A retry copies a completed sample with its ScoreEvent, so a ScoreEvent uuid
    # seen in two logs is one scoring act. Rescoring writes new events, so a log
    # that was properly rescored shares none.
    seen: dict[str, tuple[str, dict[int, str]]] = {}
    for i, t in enumerate(targets):
        if not t.samples_available:
            continue
        for s in t.log.samples:
            current = getattr(s, "scores", None) or {}
            for e in getattr(s, "events", None) or []:
                name = getattr(e, "scorer", None)
                if e.event != "score" or e.intermediate or not e.uuid:
                    continue
                if name is None or name not in current:
                    continue
                seen.setdefault(e.uuid, (name, {}))[1][i] = f"{s.id!r}/{s.epoch}"
    shared = [(name, where) for name, where in seen.values() if len(where) > 1]
    if not shared:
        return CheckResult.not_checked(
            cid, title, "no score is shared between these logs (none continues another, or events were not logged)"
        )
    specs = [_scorer_specs_by_score_name(t) for t in targets]
    conflicts: dict[tuple[str, tuple[tuple[int, tuple[str, str]], ...]], list[str]] = {}
    for name, where in shared:
        declared = tuple((i, specs[i][name]) for i in sorted(where) if name in specs[i])
        if len({d for _, d in declared}) > 1:
            conflicts.setdefault((name, declared), []).append(next(iter(where.values())))
    findings: list[Finding] = []
    for (name, declared), samples in conflicts.items():
        by_log = {targets[i].name: f"{scorer}({options})" for i, (scorer, options) in declared}
        findings.append(Finding(
            cid, Status.WARN, f"samples[].scores['{name}']",
            why_it_matters=(
                f"{len(samples)} '{name}' score(s) were produced once and appear in "
                f"{len(declared)} logs that record different scorers for that name. At "
                "least one log attributes them to a scorer that did not produce them, "
                "and its metrics may mix verdicts from both."
            ),
            remediation="Rescore the retried log with one scorer (inspect score --action overwrite) before using its metrics.",
            aggregate_may_be_invalid=True,
            detail=f"scorer_by_log={by_log} samples(id/epoch)={sorted(samples)[:10]}",
        ))
    return CheckResult.from_findings(cid, title, findings)


CHECKS = [
    check_judge_divergence,
    check_config_divergence,
    check_presence_asymmetry,
    check_reused_score_provenance,
]
