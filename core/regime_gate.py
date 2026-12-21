"""Regime Gate — a predictability classifier that governs trust in a prediction.

The meta-layer above the skills. Before any downstream engine's prediction is
trusted, the gate classifies the *question* on one axis — how observable is the
outcome of acting on it? — and emits a contract the prediction must obey.

The axis is time-to-observable-signal (TTS): how long until reality (or a cheap
proxy) tells you whether the action worked, and whether you can see the
counterfactual at all.

  Regime 1 DENSE   minutes-days, repeatable, counterfactual visible
                   -> point prediction allowed, must be backtestable
  Regime 2 SPARSE  weeks-months, few shots, partial counterfactual
                   -> no point prediction; scenarios + leading indicator +
                      invalidation trigger + checkpoint
  Regime 3 OPAQUE  years, one-shot, counterfactual never observable
                   -> no prediction; structural framing only, flagged
                      unfalsifiable, plus the smallest reversible step that
                      converts the question into a DENSE one

Deliberate asymmetry (see the audit's red-team note R1): TTS is itself a guess,
made by the same fallible reasoner, and the costly error is calling an OPAQUE
question DENSE (it green-lights false confidence). So the classifier rounds
*up* — toward less predictable — whenever the signal is weak. DENSE is never the
default; it must be earned by an explicit fast-feedback signal.

This is a HEURISTIC prototype: keyword signals, stdlib only, no model. It exists
to make the architecture runnable and falsifiable, not to be the final
estimator. Replace `classify` with a learned TTS estimator later; the contract
and `govern` stay.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

DENSE = "DENSE"
SPARSE = "SPARSE"
OPAQUE = "OPAQUE"

# Fast-feedback markers: a measurable, repeatable, short-loop metric exists.
_FAST = (
    "price", "ราคา", "intraday", "today", "วันนี้", "cpc", "bid", "ครั้งละ",
    "conversion", "convert", "ctr", "click", "คลิก", "a/b", "ab test",
    "ad spend", "โฆษณา", "ยอดขายวันนี้", "daily", "รายวัน", "ทดสอบ", "a/b test",
)

# Long-horizon / one-shot / structural markers: outcome is years away, confounded,
# counterfactual never observable.
_SLOW = (
    "expand", "ขยาย", "global", "โกลบอล", "ต่างประเทศ", "merger", "acquire",
    "acquisition", "ควบรวม", "rebrand", "รีแบรนด์", "vision", "วิสัยทัศน์",
    "civilization", "culture", "วัฒนธรรมองค์กร", "legacy", "career", "เปลี่ยนสายงาน",
    "found a company", "ตั้งบริษัท", "decade", "ทศวรรษ", "long-term", "ระยะยาว",
    "5 years", "10 years", "ปีข้างหน้า", "หลายปี",
)


@dataclass(frozen=True)
class Contract:
    """What a prediction for this regime is allowed to claim."""
    allow_point_prediction: bool
    confidence_cap: float          # a prediction may never exceed this
    require_invalidation: bool     # must state what would prove it wrong + a checkpoint
    decompose_hint: str            # how to move the question toward observable feedback


@dataclass
class RegimeAssessment:
    regime: str
    tts_band: str
    verifiable: bool
    rationale: str
    contract: Contract
    signals: List[str] = field(default_factory=list)


_CONTRACTS = {
    DENSE: Contract(True, 0.95, False, "outcome is observable soon — backtest it and track the result"),
    SPARSE: Contract(False, 0.75, True,
                     "define one leading indicator and a checkpoint date; state what invalidates the call"),
    OPAQUE: Contract(False, 0.60, True,
                     "do not forecast; run the smallest reversible probe that produces a signal in days-weeks, "
                     "turning this into a DENSE question"),
}

_TTS_BAND = {DENSE: "minutes-days", SPARSE: "weeks-months", OPAQUE: "years / never observable"}


def classify(question: str) -> RegimeAssessment:
    q = (question or "").lower()
    fast = [w for w in _FAST if w in q]
    slow = [w for w in _SLOW if w in q]

    # Asymmetric rule: a long-horizon signal dominates; DENSE needs an explicit
    # fast signal AND no long-horizon signal; everything else is SPARSE (the
    # cautious default — never DENSE by default).
    if slow:
        regime = OPAQUE
        rationale = f"long-horizon / one-shot signal ({', '.join(slow)}): outcome not observable in time to learn from it"
    elif fast:
        regime = DENSE
        rationale = f"explicit fast-feedback signal ({', '.join(fast)}): outcome is measurable and repeatable"
    else:
        regime = SPARSE
        rationale = "no explicit fast-feedback signal; defaulting up to SPARSE (DENSE must be earned)"

    return RegimeAssessment(
        regime=regime,
        tts_band=_TTS_BAND[regime],
        verifiable=(regime == DENSE),
        rationale=rationale,
        contract=_CONTRACTS[regime],
        signals=(slow or fast),
    )


def enforce(confidence, act, *, confidence_cap, allow_point_prediction):
    """The single monotone gate operation, shared by every layer.

    Caps confidence at the regime ceiling and gates the act flag. It can only
    LOWER confidence and REVOKE act — never raise either. Any runtime or skill
    that produces a (confidence, act) pair runs it through this so no downstream
    bias (e.g. an identity multiplier in the orchestrator) can exceed the regime
    ceiling the gate already set.
    """
    capped = round(min(float(confidence), float(confidence_cap)), 3)
    gated = bool(act) and bool(allow_point_prediction)
    return capped, gated


def govern(decision, assessment: RegimeAssessment):
    """Enforce the regime contract on a decision from the option-scoring engine.

    Returns (confidence, act, notes). It can only *lower* confidence and *revoke*
    the act recommendation — never raise either. In SPARSE/OPAQUE the engine's
    point confidence is not trustworthy, so acting-on-forecast is switched off and
    the contract's requirements are attached.
    """
    c = assessment.contract
    confidence, act = enforce(
        decision.confidence, decision.act,
        confidence_cap=c.confidence_cap,
        allow_point_prediction=c.allow_point_prediction,
    )

    notes = [f"Regime: {assessment.regime} (TTS {assessment.tts_band}). {assessment.rationale}."]
    if not c.allow_point_prediction:
        notes.append(f"Point prediction not trusted here; confidence capped at {c.confidence_cap:.2f} and 'act on forecast' revoked.")
    if c.require_invalidation:
        notes.append(f"Required: {c.decompose_hint}.")

    return confidence, act, " ".join(notes)
