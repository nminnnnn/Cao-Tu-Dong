"""Group-2 metrics: is the green/yellow/red review flag trustworthy?

A box is "wrong" when it fails the scoring threshold (configs/evaluation.json) against GT.
GT is used only here, after the levels are fixed. The flag is judged as a review queue:
reviewers check every yellow/red box and trust every green one.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Mapping, Sequence


def _pct(num: int, den: int) -> float | None:
    return round(100 * num / den, 1) if den else None


def summarize(rows: Sequence[Mapping], threshold: str) -> dict:
    """Rows need `level`, `reasons` (tuple), `ok` and `fix_ok` (both dicts keyed by threshold;
    fix_ok value is None when no edit was suggested)."""
    n = len(rows)
    wrong = [not r["ok"][threshold] for r in rows]
    flagged = [r["level"] != "green" for r in rows]
    n_wrong = sum(wrong)
    n_flag = sum(flagged)
    n_flag_wrong = sum(w and f for w, f in zip(wrong, flagged))
    n_green_wrong = n_wrong - n_flag_wrong
    misfit = [r for r in rows if "point_misfit" in r["reasons"] and r["fix_ok"][threshold] is not None]
    misfit_wrong = [r for r in misfit if not r["ok"][threshold]]
    misfit_right = [r for r in misfit if r["ok"][threshold]]
    review = _pct(n_flag, n)
    catch = _pct(n_flag_wrong, n_wrong)
    return dict(
        n_boxes=n, n_wrong=n_wrong, n_review=n_flag, n_green=n - n_flag, n_green_wrong=n_green_wrong,
        error_rate_pct=_pct(n_wrong, n),             # box sai neu khong review gi
        review_pct=review,                           # phai review
        false_green_pct=_pct(n_green_wrong, n - n_flag),  # pass nham: xanh ma sai
        catch_pct=catch,                             # bat loi: box sai duoc bao vang/do
        flag_precision_pct=_pct(n_flag_wrong, n_flag),    # vang/do that su sai
        residual_error_pct=_pct(n_green_wrong, n),   # loi con sot neu review het vang/do
        lift=round(catch / review, 2) if catch is not None and review else None,  # > 1: tot hon review ngau nhien
        n_fix_suggested_wrong=len(misfit_wrong),
        fix_success_pct=_pct(sum(bool(r["fix_ok"][threshold]) for r in misfit_wrong), len(misfit_wrong)),
        fix_breaks_pct=_pct(sum(not r["fix_ok"][threshold] for r in misfit_right), len(misfit_right)),
    )


def review_table(rows: Iterable[Mapping], threshold: str, keys: Sequence[str]) -> list[dict]:
    """One summary per combination of `keys` (e.g. category, method, gap_s)."""
    cells: dict[tuple, list[Mapping]] = defaultdict(list)
    for r in rows:
        cells[tuple(r[k] for k in keys)].append(r)
    return [dict(zip(keys, key), threshold=threshold, **summarize(cell, threshold))
            for key, cell in sorted(cells.items(), key=lambda kv: tuple(str(v) for v in kv[0]))]


def reason_table(rows: Iterable[Mapping], threshold: str, keys: Sequence[str]) -> list[dict]:
    """Which rule earns its place: precision of each reason and the wrong boxes only it catches."""
    cells: dict[tuple, list[Mapping]] = defaultdict(list)
    for r in rows:
        cells[tuple(r[k] for k in keys)].append(r)
    out = []
    for key, cell in sorted(cells.items(), key=lambda kv: tuple(str(v) for v in kv[0])):
        n_wrong = sum(not r["ok"][threshold] for r in cell)
        for reason in sorted({x for r in cell for x in r["reasons"]}):
            hit = [r for r in cell if reason in r["reasons"]]
            hit_wrong = [r for r in hit if not r["ok"][threshold]]
            out.append(dict(zip(keys, key), threshold=threshold, reason=reason, n_flagged=len(hit),
                            precision_pct=_pct(len(hit_wrong), len(hit)),
                            share_of_wrong_pct=_pct(len(hit_wrong), n_wrong),
                            only_this_reason_wrong=sum(r["reasons"] == (reason,) for r in hit_wrong)))
    return out
