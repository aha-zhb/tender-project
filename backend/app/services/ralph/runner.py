"""
Ralph-style stage loop runner.
"""

from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

from loguru import logger

from .contracts import RalphCompletionDecision, RalphLoopAttempt, RalphLoopTrace
from .policies import RalphLoopPolicy


class StageLoopRunner:
    def __init__(self, stage_name: str, policy: RalphLoopPolicy | None = None):
        self.stage_name = stage_name
        self.policy = policy or RalphLoopPolicy()

    async def run(
        self,
        handler: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
        verifier: Callable[[dict[str, Any]], RalphCompletionDecision],
        initial_feedback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        feedback = dict(initial_feedback or {})
        trace = RalphLoopTrace(
            stage_name=self.stage_name,
            max_iterations=self.policy.max_iterations,
        )
        start = time.monotonic()
        repeated_reason_count = 0
        previous_reason = ""
        last_artifact: dict[str, Any] = {}
        logger.info(
            f"[ralph stage={self.stage_name}] started: max_iterations={self.policy.max_iterations} "
            f"timeout={self.policy.max_stage_duration_seconds}s stop_on_score={self.policy.stop_on_score}"
        )

        for iteration in range(1, self.policy.max_iterations + 1):
            if time.monotonic() - start > self.policy.max_stage_duration_seconds:
                trace.stopped_by = "timeout"
                logger.warning(
                    f"[ralph stage={self.stage_name}] stage timeout before iteration {iteration}: "
                    f"elapsed={round(time.monotonic() - start, 2)}s"
                )
                break

            logger.info(
                f"[ralph stage={self.stage_name}] iteration {iteration} started "
                f"with_feedback_keys={sorted(list(feedback.keys()))}"
            )
            artifact = await handler(feedback)
            last_artifact = dict(artifact or {})
            decision = verifier(last_artifact)
            artifact_summary = self._summarize_artifact(last_artifact)
            logger.info(
                f"[ralph stage={self.stage_name}] iteration {iteration} completed: "
                f"complete={decision.complete} score={decision.score} reason={decision.reason!r} "
                f"blocking_items={decision.blocking_items} artifact_summary={artifact_summary}"
            )
            trace.attempts.append(
                RalphLoopAttempt(
                    iteration=iteration,
                    complete=decision.complete,
                    reason=decision.reason,
                    score=decision.score,
                    blocking_items=decision.blocking_items,
                    next_actions=[item.model_dump(mode="json") for item in decision.next_actions],
                    artifact_summary=artifact_summary,
                )
            )
            trace.iterations = iteration
            trace.last_reason = decision.reason

            if decision.complete or decision.score >= self.policy.stop_on_score:
                trace.completed = True
                trace.stopped_by = "verifier_passed"
                logger.info(
                    f"[ralph stage={self.stage_name}] verifier passed at iteration {iteration}: "
                    f"elapsed={round(time.monotonic() - start, 2)}s"
                )
                return self._attach_trace(last_artifact, trace)

            if decision.reason and decision.reason == previous_reason:
                repeated_reason_count += 1
            else:
                repeated_reason_count = 1
                previous_reason = decision.reason

            if repeated_reason_count >= self.policy.breaker_on_repeated_reason:
                trace.stopped_by = "circuit_breaker"
                logger.warning(
                    f"[ralph stage={self.stage_name}] circuit breaker triggered at iteration {iteration}: "
                    f"reason={decision.reason!r} repeated={repeated_reason_count}"
                )
                break

            feedback = {
                "iteration": iteration,
                "reason": decision.reason,
                "score": decision.score,
                "blocking_items": decision.blocking_items,
                "next_actions": [item.model_dump(mode="json") for item in decision.next_actions],
                "metadata": decision.metadata,
            }

        if not trace.stopped_by or trace.stopped_by == "unknown":
            trace.stopped_by = "max_iterations"
        logger.info(
            f"[ralph stage={self.stage_name}] finished without verifier pass: stopped_by={trace.stopped_by} "
            f"iterations={trace.iterations} elapsed={round(time.monotonic() - start, 2)}s"
        )
        return self._attach_trace(last_artifact, trace)

    def _attach_trace(self, artifact: dict[str, Any], trace: RalphLoopTrace) -> dict[str, Any]:
        payload = dict(artifact or {})
        meta = dict(payload.get("meta") or {})
        meta["ralph_loop"] = trace.model_dump(mode="json")
        payload["meta"] = meta
        return payload

    @staticmethod
    def _summarize_artifact(artifact: dict[str, Any]) -> dict[str, Any]:
        return {
            "keys": sorted(list((artifact or {}).keys()))[:20],
            "chapter_nodes": len((artifact.get("chapter_nodes") or [])) if isinstance(artifact, dict) else 0,
            "slot_list": len((artifact.get("slot_list") or [])) if isinstance(artifact, dict) else 0,
            "template_records": len((artifact.get("template_records") or [])) if isinstance(artifact, dict) else 0,
        }
