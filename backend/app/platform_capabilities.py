"""Backend-authored capability discovery; informational only, never an authorization grant."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel


class FeatureCapabilityResponse(BaseModel):
    available: bool
    mode: Literal["managed", "simulation", "advisory", "unavailable"]
    reason: str


class RuntimeCapabilityResponse(BaseModel):
    environment: str
    application_domain: str
    simulation: bool
    release_state: Literal["HOLD"]


class DomainCapabilityResponse(BaseModel):
    forest: bool
    economy: bool


class FeatureSetCapabilityResponse(BaseModel):
    forest_context: FeatureCapabilityResponse
    forest_observations: FeatureCapabilityResponse
    forest_advanced_workspaces: FeatureCapabilityResponse
    economy_workflows: FeatureCapabilityResponse
    forest_identity_administration: FeatureCapabilityResponse
    economy_identity_administration: FeatureCapabilityResponse
    credential_challenge_exchange: FeatureCapabilityResponse
    reviewer_grant_administration: FeatureCapabilityResponse


class PlatformCapabilitiesResponse(BaseModel):
    contract: Literal["ARANYA-CAPABILITIES/1"]
    api_version: str
    runtime: RuntimeCapabilityResponse
    domains: DomainCapabilityResponse
    features: FeatureSetCapabilityResponse
    authorization_notice: str


def capability_document(app, runtime) -> dict:
    # FastAPI may expose included routers as deferred route wrappers in
    # app.routes. The generated OpenAPI path map resolves those wrappers and
    # represents the routes actually mounted on this application.
    paths = set(app.openapi().get("paths", {}))

    def exact(path: str) -> bool:
        return path in paths

    def suffix(value: str) -> bool:
        return any(path.endswith(value) for path in paths)

    def feature(available: bool, reason: str, mode: str = "unavailable") -> dict:
        return {"available": available, "mode": mode if available else "unavailable", "reason": reason}

    forest_context = runtime.forest_enabled and suffix("/context")
    forest_observations = runtime.forest_enabled and suffix("/observations")
    advanced_routes = (
        "/incident-lifecycle",
        "/device-health",
        "/equipment-workspace",
        "/spatial-workspace",
        "/gateway-workspace",
        "/dossier-review",
        "/review-queue",
        "/reviewed-candidates",
        "/dossiers",
        "/site-design",
        "/asu-sets",
        "/measurements",
    )
    advanced = (
        runtime.forest_enabled
        and runtime.environment in {"development", "test"}
        and runtime.simulation
        and all(suffix(route) for route in advanced_routes)
    )
    economy_routes = (
        "/api/v1/ai/session",
        "/api/v1/journeys",
        "/api/v1/work/tasks",
        "/api/v1/transactions/handovers",
        "/api/v1/evidence-objects",
        "/api/v1/work/review-assignments",
        "/api/v1/transactions/tasks/{task_id}/handover",
        "/api/v1/work/tasks/{task_id}/outcomes/{outcome_id}/review",
    )
    economy = runtime.economy_enabled and all(exact(route) for route in economy_routes)
    simulated = runtime.simulation
    normal_mode = "simulation" if simulated else ("managed" if runtime.managed else "advisory")
    return {
        "contract": "ARANYA-CAPABILITIES/1",
        "api_version": "0.6.0",
        "runtime": {
            "environment": runtime.environment,
            "application_domain": runtime.application_domain,
            "simulation": simulated,
            "release_state": "HOLD",
        },
        "domains": {
            "forest": bool(runtime.forest_enabled),
            "economy": bool(runtime.economy_enabled),
        },
        "features": {
            "forest_context": feature(
                forest_context,
                "Forest context routes are registered." if forest_context else
                "Forest domain routes are not registered in this runtime.",
                normal_mode,
            ),
            "forest_observations": feature(
                forest_observations,
                "Observation routes are registered; each request still requires backend identity and context authorization." if forest_observations else
                "Forest observation routes are not registered in this runtime.",
                "simulation" if simulated else "managed",
            ),
            "forest_advanced_workspaces": feature(
                advanced,
                "Advanced forest routes are registered only for development/test simulation; outputs are synthetic and non-operational." if advanced else
                "Advanced forest workspaces are unavailable outside the registered development/test simulation profile.",
                "simulation",
            ),
            "economy_workflows": feature(
                economy,
                "Economy workflow routes are registered; each request still requires backend identity, permission and organization-scope authorization." if economy else
                "Economy workflow routes are not registered in this runtime.",
                "simulation" if simulated else "managed",
            ),
            "forest_identity_administration": feature(
                False,
                "The forest identity administration API is an isolated fixture and is not mounted in the normal application.",
            ),
            "economy_identity_administration": feature(
                False,
                "A production-grade economy identity lifecycle API is not registered in the normal application.",
            ),
            "credential_challenge_exchange": feature(
                False,
                "Credential challenge and exchange endpoints are not registered in the normal application.",
            ),
            "reviewer_grant_administration": feature(
                False,
                "Reviewer-grant administration is an isolated lab router and is not registered in the normal application.",
            ),
        },
        "authorization_notice": (
            "Capabilities describe route registration only. They are not user permissions, identity proof, "
            "tenant or jurisdiction grants, statutory delegation, physical activation, or approval authority. "
            "Every request must pass backend authorization; writes must revalidate authority in the transaction."
        ),
    }
