# genesis_orchestrator.py

from typing import Dict, Any

from genesis_core import GenesisMind
from multi_self import MultiSelfSystem
from decision_engine import DecisionEngine
from shadow_wrapper import ShadowWrapper
from shadow_genesis import ShadowGenesis
from core.regime_gate import enforce as regime_enforce


class GenesisOrchestrator:

    def __init__(self):
        self.core = GenesisMind()
        self.multi_self = MultiSelfSystem()
        self.decision_engine = DecisionEngine()
        self.shadow = ShadowWrapper(ShadowGenesis())

    def run(self, context: str) -> Dict[str, Any]:

        # 1. Core processing (ของเดิม)
        core_output = self.core.process(context)

        # 2. Shadow reflection
        shadow_echo = self.shadow.apply(context)

        # 3. Base decision — threaded from the real option-scoring engine.
        #    Previously hardcoded {"choice": "Act", "confidence": 0.6}, which
        #    discarded core.decision_engine's result entirely (F3 fix). Now the
        #    orchestrator's final decision is actually governed by the engine.
        base_decision = {
            "choice": core_output["decision"],
            "confidence": core_output["confidence"],
            "reason": core_output["reasoning"],
            "act": core_output["act"],
            "risk": core_output["risk"],
        }

        # 4. Multi-self evaluation
        evaluated = self.multi_self.evaluate(base_decision)

        # 5. Final decision
        final = self.decision_engine.choose(evaluated)

        # 5a. OUTER REGIME GATE — multi_self applies an identity bias that
        #     multiplies confidence (e.g. Skynet x1.1), which can push the value
        #     back above the ceiling the gate set inside the core. Re-apply the
        #     SAME gate here so the regime ceiling holds end-to-end: no bias in
        #     any layer may exceed it. This is why the orchestrator, not the core,
        #     is the single gate every run passes through.
        rg = core_output["regime"]
        final["confidence"], final["act"] = regime_enforce(
            final.get("confidence", 0.0), final.get("act", False),
            confidence_cap=rg["confidence_cap"],
            allow_point_prediction=rg["allow_point_prediction"],
        )

        return {
            "context": context,
            "core": core_output,
            "shadow": shadow_echo,
            "multi_self": evaluated,
            "final_decision": final,
            "regime": rg,
        }
