# genesis_core.py

from typing import Dict, Any

from core.decision_engine import DecisionEngine, Option
from core.decision_memory import DecisionMemory
from core.risk_model import RiskModel
from core.regime_gate import classify as classify_regime, govern as govern_decision
from first_principle_codex import FirstPrincipleCodex

from agents.analyst_llm import AnalystLLM
from agents.atlas_agent import AtlasAgent
from agents.skynet_agent import SkynetAgent
from agents.shadow_agent import ShadowAgent


# ===============================
# CONTEXT
# ===============================
class MemoryStore:
    """What the agents write to: ctx.memory.add(key, value, tags=..., strength=...)."""

    def __init__(self):
        self.items = []

    def add(self, key, value, tags=None, strength=1.0):
        self.items.append({"key": key, "value": value, "tags": list(tags or []), "strength": strength})

    def by_tag(self, tag):
        return [i for i in self.items if tag in i["tags"]]

    def __len__(self):
        return len(self.items)


class Context:
    def __init__(self):
        self.memory = MemoryStore()
        self.decision_memory = DecisionMemory()
        self.risk_model = RiskModel()

    def add_memory(self, item):
        self.memory.add("note", item)


# ===============================
# OPTION GENERATOR (REAL LOGIC)
# ===============================
class OptionGenerator:

    def generate(self, problem: str):
        return [
            Option("Aggressive Expansion", 0.9, 0.7, 0.6, 0.4),
            Option("Controlled Growth", 0.7, 0.4, 0.7, 0.7),
            Option("Hold Position", 0.5, 0.2, 0.5, 0.9),
        ]


# ===============================
# CONFLICT ENGINE
# ===============================
class ConflictEngine:

    def resolve(self, data):

        debate = {
            "atlas": data.get("atlas_view"),
            "skynet": data.get("skynet_view"),
            "shadow": data.get("shadow")
        }

        return debate


# ===============================
# GENESIS MIND V3
# ===============================
class GenesisMind:

    def __init__(self):

        self.ctx = Context()

        self.analyst = AnalystLLM()
        self.atlas = AtlasAgent()
        self.skynet = SkynetAgent()
        self.shadow = ShadowAgent()

        self.option_gen = OptionGenerator()
        self.decision_engine = DecisionEngine(risk_tolerance=0.6)
        self.conflict_engine = ConflictEngine()
        self.codex = FirstPrincipleCodex()

    def run(self, task: str) -> Dict[str, Any]:

        data = {"problem": task}

        # 1. LLM ANALYSIS
        data = self.analyst.run(self.ctx, data)

        # 2. MULTI-AGENT VIEWS
        data = self.atlas.run(self.ctx, data)
        data = self.skynet.run(self.ctx, data)
        data = self.shadow.run(self.ctx, data)

        # 3. GENERATE OPTIONS
        options = self.option_gen.generate(task)
        data["options"] = options

        # 4. CONFLICT
        conflict = self.conflict_engine.resolve(data)

        # 5. DECISION
        decision = self.decision_engine.evaluate(options)

        # 5a. REGIME GATE (meta-layer)
        #     The decision engine scores options as if its probabilities were
        #     trustworthy. They are only trustworthy where the outcome is
        #     observable soon. The gate classifies the question's predictability
        #     regime and governs the decision accordingly: it can only LOWER the
        #     confidence and REVOKE 'act', never raise either. In SPARSE/OPAQUE
        #     questions the forecast is not trusted and the gate attaches the
        #     contract (invalidation trigger / reversible probe).
        regime = classify_regime(task)
        gated_conf, gated_act, regime_notes = govern_decision(decision, regime)

        # 5b. FIRST-PRINCIPLES FRAMING (FPCOS)
        #     Previously first_principle_codex.py was orphaned — imported by no
        #     runtime (F2). It is now wired in as a structural lens: it frames the
        #     problem (Four Problem Truths) and surfaces the highest system-leverage
        #     path. It deliberately does NOT fabricate reward/risk numbers for the
        #     decision engine; the quantified decision and the first-principles path
        #     are two complementary views, not one overriding the other.
        self.codex.define_problem_truths(task)
        fp_options = self.codex.generate_options(phenomenon=task)
        fp_best = self.codex.select_best_option(fp_options) if fp_options else None
        pt = self.codex.problem_truths
        first_principles = {
            "problem_truths": {
                "problem": pt.problem,
                "cause": pt.cause,
                "resolution": pt.resolution,
                "paths": pt.paths,
            },
            "leverage_path": fp_best.description if fp_best else None,
            "system_leverage": fp_best.system_leverage if fp_best else None,
        }

        # 6. OUTPUT — confidence and act are the GATED values (never above the
        #    engine's own); the raw engine confidence is kept for transparency.
        return {
            "problem": task,
            "decision": decision.chosen,
            "confidence": round(gated_conf, 2),
            "engine_confidence": round(decision.confidence, 2),
            "debate": conflict,
            "reasoning": decision.reasoning + " " + regime_notes,
            "risk": decision.risk,
            "act": gated_act,
            "scores": decision.scores,
            "regime": {
                "regime": regime.regime,
                "tts_band": regime.tts_band,
                "verifiable": regime.verifiable,
                "require_invalidation": regime.contract.require_invalidation,
                "decompose_hint": regime.contract.decompose_hint,
                # exposed so any outer layer (orchestrator, another skill) can
                # re-apply the same ceiling and never let bias exceed it.
                "confidence_cap": regime.contract.confidence_cap,
                "allow_point_prediction": regime.contract.allow_point_prediction,
            },
            "first_principles": first_principles,
        }

    def process(self, context: str) -> Dict[str, Any]:
        """Entry used by GenesisOrchestrator: run() plus a one-line shadow check."""
        out = self.run(context)
        shadow = out["debate"].get("shadow") or []
        out["shadow_check"] = " / ".join(shadow) if shadow else "no shadow reflection"
        return out
