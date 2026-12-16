"""Regime Gate — the predictability meta-layer.

The gate classifies a question by how observable the outcome is (time-to-signal)
and governs the option-scoring decision: it may only LOWER confidence and REVOKE
'act', never raise either. These tests lock the asymmetry (DENSE is earned, never
default), the contracts per regime, the monotonic cap, and the end-to-end wiring
into genesis_core.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.regime_gate import classify, govern, DENSE, SPARSE, OPAQUE


@dataclass
class _FakeDecision:
    confidence: float
    act: bool


# ----------------------------------------------------------------- classify

def test_fast_signal_is_dense():
    a = classify("Should I raise the CPC bid on this ad today?")
    assert a.regime == DENSE
    assert a.verifiable is True
    assert a.contract.allow_point_prediction is True


def test_long_horizon_signal_is_opaque():
    a = classify("Should we expand globally over the next 10 years?")
    assert a.regime == OPAQUE
    assert a.verifiable is False
    assert a.contract.allow_point_prediction is False
    assert a.contract.require_invalidation is True


def test_dense_is_never_the_default():
    # No explicit fast-feedback signal -> must round UP to SPARSE, not DENSE.
    a = classify("Should we hire another barista?")
    assert a.regime == SPARSE
    assert a.contract.allow_point_prediction is False


def test_long_horizon_dominates_a_mixed_signal():
    # A question carrying both a fast word and a long-horizon word is the
    # dangerous case; the gate must round toward less predictable (OPAQUE).
    a = classify("Will this ad price strategy help us expand globally?")
    assert a.regime == OPAQUE


# ----------------------------------------------------------------- govern

def test_govern_never_raises_confidence_or_act():
    dense = classify("ad CPC today")           # cap 0.95, allow=True
    opaque = classify("expand globally")        # cap 0.60, allow=False
    d = _FakeDecision(confidence=0.9, act=True)

    c_dense, act_dense, _ = govern(d, dense)
    c_opaque, act_opaque, _ = govern(d, opaque)

    assert c_dense <= 0.9 and act_dense is True          # dense: nothing lowered wrongly
    assert c_opaque <= 0.60 and act_opaque is False       # opaque: capped + act revoked
    # The gate is monotone: it can only lower.
    assert c_opaque <= c_dense


def test_govern_revokes_act_in_sparse_even_when_engine_is_confident():
    sparse = classify("Should we change our pricing?")
    d = _FakeDecision(confidence=0.95, act=True)
    conf, act, notes = govern(d, sparse)
    assert act is False
    assert conf <= 0.75
    assert "invalidat" in notes.lower()


# ----------------------------------------------------------------- end to end

def test_genesis_core_gates_an_opaque_question():
    from genesis_core import GenesisMind
    out = GenesisMind().run("Should we expand globally over the next 10 years?")
    assert out["regime"]["regime"] == OPAQUE
    assert out["act"] is False                              # forecast not acted on
    assert out["confidence"] <= 0.60                        # capped
    assert out["confidence"] <= out["engine_confidence"]    # gate only lowered
    assert out["regime"]["require_invalidation"] is True


def test_orchestrator_outer_gate_holds_the_ceiling():
    # multi_self applies an identity bias (Skynet x1.1) that would push the
    # gated 0.60 back up to 0.66. The outer gate in the orchestrator must
    # re-apply the ceiling so no layer's bias exceeds the regime cap.
    from genesis_orchestrator import GenesisOrchestrator
    out = GenesisOrchestrator().run("Should we expand globally over the next 10 years?")
    assert out["regime"]["regime"] == OPAQUE
    assert out["final_decision"]["confidence"] <= 0.60
    assert out["final_decision"]["act"] is False
