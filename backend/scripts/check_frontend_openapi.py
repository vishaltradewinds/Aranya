"""Check frontend API route builders against the actual FastAPI OpenAPI surface.

This is a source-contract check only. It imports the app in an isolated test
profile while disabling the module-import schema bootstrap; it never starts the
lifespan, opens a connection, or runs database initialization.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_API = ROOT / "frontend/lib/aranya-api.ts"
FRONTEND_CONTRACTS = ROOT / "frontend/lib/aranya-contracts.ts"

# These builders intentionally point to an unmounted credential lab. Their UI
# remains capability-gated and must not be mistaken for supported API routes.
EXPECTED_FRONTEND_BUILDER_COUNT = 51

# These builders are path prefixes used to compose concrete routes, not endpoints.
NON_ENDPOINT_BUILDER_NAMES = {"unit", "wildfireUnit"}

INTENTIONALLY_UNMOUNTED = {
    "/api/v1/identity/credential/challenge",
    "/api/v1/identity/credential/exchange",
}


def _builder_paths(source: str) -> dict[str, set[str]]:
    paths: dict[str, set[str]] = {}
    in_api_paths = False
    for raw in source.splitlines():
        line = raw.strip()
        if line.startswith("export const apiPaths = {"):
            in_api_paths = True
            continue
        if not in_api_paths:
            continue
        if line == "}":
            break
        match = re.match(r"([A-Za-z][A-Za-z0-9]*):\s*(.*?)[,;]?$", line)
        if not match:
            continue
        name, expression = match.groups()
        if expression in {"{", "}"} or expression.endswith(": {"):
            continue
        arrow = re.search(r"=>\s*(.*)$", expression)
        expression = arrow.group(1).strip() if arrow else expression.strip()
        if expression.endswith(","):
            expression = expression[:-1].rstrip()

        # Explicitly expand the small set of route builders whose paths contain
        # a bounded conditional or a closed string union.
        if name == "wildfireLifecycleAction":
            paths[name] = {
                "/api/v1/wildfire/units/{unit}/observations/{observation}/open-synthetic-incident",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/assign-synthetic-response",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/record-synthetic-execution",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/close-synthetic-incident",
                "/api/v1/wildfire/units/{unit}/incidents/{observation}/assess-synthetic-recovery",
            }
            continue
        if name == "taskEvidence":
            paths[name] = {
                "/api/v1/work/tasks/{id}/evidence",
                "/api/v1/work/tasks/{id}/evidence/{evidenceId}",
            }
            continue
        if name == "dossierExport":
            paths[name] = {
                "/api/v1/forest/units/{unit}/dossiers/{id}/engineering-export",
                "/api/v1/forest/units/{unit}/dossier-review/{id}/engineering-export",
            }
            continue
        if name in {"deviceKeyAction", "gatewayKeyAction"}:
            root = "devices" if name == "deviceKeyAction" else "gateway-keys"
            paths[name] = {
                f"/api/v1/forest/units/{{unit}}/asu-sets/{{set}}/{root}/{{key}}/approve-test",
                f"/api/v1/forest/units/{{unit}}/asu-sets/{{set}}/{root}/{{key}}/revoke-test",
            }
            continue

        # Evaluate the restricted concatenation grammar used by apiPaths:
        # quoted literals, segment(parameter), and direct parameter segments.
        pieces = re.split(r"\s*\+\s*", expression)
        rendered = ""
        valid = True
        for piece in pieces:
            piece = piece.strip()
            literal = re.fullmatch(r'"([^"]*)"', piece)
            segment = re.fullmatch(r"segment\(([A-Za-z_][A-Za-z0-9_]*)\)", piece)
            parameter = re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", piece)
            if literal:
                rendered += literal.group(1)
            elif segment:
                rendered += "{" + segment.group(1) + "}"
            elif parameter:
                rendered += "{" + piece + "}"
            else:
                valid = False
                break
        if valid and rendered.startswith("/api/"):
            paths[name] = {rendered}
    return paths


def _normalize_path(path: str) -> str:
    return re.sub(r"\{[^{}]+\}", "{}", path)


def _openapi_document() -> dict:
    # Pin a harmless isolated runtime profile before importing application
    # modules. No lifespan is entered and no endpoint is invoked.
    os.environ.update({
        "ARANYA_ENV": "test",
        "ARANYA_APPLICATION_DOMAIN": "combined_lab",
        "ARANYA_SIMULATION": "true",
        "ARANYA_ALLOW_CREATE_ALL": "false",
        "DATABASE_URL": "sqlite://",
        # Import-time authentication configuration only; no token is issued.
        "ARANYA_JWT_SECRET": "aranya-openapi-contract-check-only-not-for-authentication",
    })
    sys.path.insert(0, str(ROOT / "backend"))
    # Importing the application constructs routes and OpenAPI metadata only.
    # Database initialization belongs exclusively to the ASGI lifespan.
    import app.main as main  # noqa: E402

    document = main.app.openapi()
    if document.get("info", {}).get("title") != "ARANYA API":
        raise RuntimeError("Unexpected OpenAPI application identity")
    return document


def _typescript_fields(source: str, type_name: str) -> set[str]:
    match = re.search(
        rf"export type\s+{re.escape(type_name)}\s*=\s*\{{",
        source,
    )
    if not match:
        # Resolve a simple generic type alias (for example,
        # JourneyPageContract = DiscoveryPage<JourneyListItemContract>) to
        # the generic object's declared top-level fields. The item type is
        # checked independently by its own contract binding.
        alias = re.search(
            rf"export type\s+{re.escape(type_name)}\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\s*<[^;\n]+>",
            source,
        )
        if alias:
            generic_name = alias.group(1)
            match = re.search(
                rf"export type\s+{re.escape(generic_name)}\s*<[^>]+>\s*=\s*\{{",
                source,
            )
        if not match:
            raise RuntimeError(f"Missing frontend request contract: {type_name}")

    # Walk the type literal rather than requiring its closing brace to occupy
    # a line by itself. This supports compact and multiline contracts while
    # excluding properties of nested object types.
    fields: set[str] = set()
    depth = 1
    quote: str | None = None
    escaped = False
    index = match.end()
    while index < len(source) and depth:
        char = source[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in {"'", '"', chr(96)}:
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        elif depth == 1 and (index == match.end() or source[index - 1] in ";\n,"):
            field = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\??\s*:", source[index:])
            if field:
                fields.add(field.group(1))
        index += 1
    if depth:
        raise RuntimeError(f"Unterminated frontend contract: {type_name}")
    return fields

def _schema_ref_name(schema: dict) -> str | None:
    reference = schema.get("$ref")
    return reference.rsplit("/", 1)[-1] if isinstance(reference, str) else None


def _check_capability_response_contract(document: dict, source: str) -> int:
    path = "/api/v1/platform/capabilities"
    paths = {_normalize_path(route): methods for route, methods in document.get("paths", {}).items()}
    operation = paths.get(path, {}).get("get")
    if not isinstance(operation, dict):
        raise RuntimeError(f"Missing capability response operation: GET {path}")
    schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
    if _schema_ref_name(schema) != "PlatformCapabilitiesResponse":
        raise RuntimeError("Platform capability response schema changed")
    schemas = document.get("components", {}).get("schemas", {})
    bindings = {
        "AranyaCapabilities": "PlatformCapabilitiesResponse",
        "RuntimeCapability": "RuntimeCapabilityResponse",
        "DomainCapabilities": "DomainCapabilityResponse",
        "FeatureCapabilities": "FeatureSetCapabilityResponse",
        "FeatureCapability": "FeatureCapabilityResponse",
    }
    for frontend_type, backend_type in bindings.items():
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_type, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_type}")
    return len(bindings)


def _check_request_schema_contracts(document: dict, source: str) -> int:
    bindings = {
        ("/api/v1/forest/units/{unit_id}/site-design", "post"): ("SiteDesignRequest", "SiteDesign"),
        ("/api/v1/forest/units/{unit_id}/site-design/preparedness", "post"): ("PreparednessPreviewRequest", "PreparednessPreview"),
        ("/api/v1/forest/units/{unit_id}/site-design/ecology", "post"): ("EcologyPreviewRequest", "EcologyPreview"),
    }
    paths = {
        _normalize_path(path): operations
        for path, operations in document.get("paths", {}).items()
    }
    schemas = document.get("components", {}).get("schemas", {})
    for (path, method), (frontend_type, backend_schema) in bindings.items():
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing OpenAPI operation: {method.upper()} {path}")
        request_schema = (
            operation.get("requestBody", {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
        )
        actual_ref = _schema_ref_name(request_schema)
        if actual_ref != backend_schema:
            raise RuntimeError(
                f"{method.upper()} {path} request schema changed: "
                f"expected {backend_schema}, found {actual_ref}"
            )
        backend_fields = set(schemas.get(backend_schema, {}).get("properties", {}))
        frontend_fields = _typescript_fields(source, frontend_type)
        if frontend_fields != backend_fields:
            raise RuntimeError(
                f"{frontend_type} fields differ from OpenAPI {backend_schema}: "
                f"frontend-only={sorted(frontend_fields - backend_fields)}, "
                f"backend-only={sorted(backend_fields - frontend_fields)}"
            )

    # The site-design request embeds LoadLine[]; verify its nested field names
    # against the Pydantic component referenced by the OpenAPI array item.
    site_schema = schemas.get("SiteDesign", {})
    item_schema = site_schema.get("properties", {}).get("equipment", {}).get("items", {})
    item_ref = _schema_ref_name(item_schema)
    if item_ref != "LoadLine":
        raise RuntimeError(f"Unexpected site-design equipment schema: {item_ref}")
    if _typescript_fields(source, "SiteDesignLoadLine") != set(
        schemas.get(item_ref, {}).get("properties", {})
    ):
        raise RuntimeError("SiteDesignLoadLine fields differ from OpenAPI LoadLine")
    return len(bindings) + 1


def _check_response_schema_contracts(document: dict, source: str) -> int:
    bindings = {
        ("/api/v1/forest/units/{unit_id}/context", "get"): ("ForestContextContract", "ForestContextResponse"),
        ("/api/v1/wildfire/units/{unit_id}/observations", "get"): ("ObservationHistoryContract", "ObservationHistoryResponse"),
        ("/api/v1/wildfire/units/{unit_id}/observations", "post"): ("ObservationSubmitReceipt", "ObservationReceiptResponse"),
        ("/api/v1/wildfire/units/{unit_id}/review-queue", "get"): ("ForestObservationQueueResponse", "ReviewQueueResponse"),
        ("/api/v1/wildfire/units/{unit_id}/reviewed-candidates", "get"): ("ReviewedCandidatePage", "ReviewedCandidateResponse"),
        ("/api/v1/wildfire/units/{unit_id}/observations/{observation_id}/review", "post"): ("WildfireReviewReceiptContract", "ReviewReceiptResponse"),
    }
    paths = {_normalize_path(path): operations for path, operations in document.get("paths", {}).items()}
    schemas = document.get("components", {}).get("schemas", {})
    for (path, method), (frontend_type, backend_schema) in bindings.items():
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing response operation: {method.upper()} {path}")
        response_schema = (
            operation.get("responses", {}).get("200" if method == "get" else "201", {})
            .get("content", {}).get("application/json", {}).get("schema", {})
        )
        actual_ref = _schema_ref_name(response_schema)
        if actual_ref != backend_schema:
            raise RuntimeError(
                f"{method.upper()} {path} response schema changed: "
                f"expected {backend_schema}, found {actual_ref}"
            )
        backend_fields = set(schemas.get(backend_schema, {}).get("properties", {}))
        frontend_fields = _typescript_fields(source, frontend_type)
        if frontend_fields != backend_fields:
            raise RuntimeError(
                f"{frontend_type} fields differ from OpenAPI {backend_schema}: "
                f"frontend-only={sorted(frontend_fields - backend_fields)}, "
                f"backend-only={sorted(backend_fields - frontend_fields)}"
            )

    nested = {
        ("ObservationHistoryResponse", "items", "ObservationHistoryItemResponse", "ObservationHistoryItem"),
        ("ReviewQueueResponse", "items", "ReviewQueueItemResponse", "ForestObservationQueueItem"),
        ("ReviewedCandidateResponse", "items", "ReviewedCandidateItemResponse", "ReviewedCandidateContract"),
    }
    schemas = document.get("components", {}).get("schemas", {})
    for parent, field, backend_item, frontend_item in nested:
        item_schema = schemas.get(parent, {}).get("properties", {}).get(field, {}).get("items", {})
        if _schema_ref_name(item_schema) != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response item schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return len(bindings) + len(nested)


def _check_economy_response_schema_contracts(document: dict, source: str) -> int:
    bindings = {
        ("/api/v1/journeys", "post"): ("JourneyContract", "JourneyContractResponse", "201"),
        ("/api/v1/journeys/{journey_id}", "get"): ("JourneyContract", "JourneyContractResponse", "200"),
        ("/api/v1/journeys/{journey_id}/advance", "post"): ("JourneyContract", "JourneyContractResponse", "200"),
        ("/api/v1/journeys", "get"): ("JourneyPageContract", "JourneyPageResponse", "200"),
        ("/api/v1/work/tasks", "post"): ("TaskContract", "TaskContractResponse", "201"),
        ("/api/v1/work/tasks/{task_id}", "get"): ("TaskContract", "TaskContractResponse", "200"),
        ("/api/v1/work/tasks/{task_id}/state", "post"): ("TaskContract", "TaskContractResponse", "200"),
        ("/api/v1/work/tasks", "get"): ("TaskPageContract", "TaskPageResponse", "200"),
    }
    paths = {_normalize_path(path): operations for path, operations in document.get("paths", {}).items()}
    schemas = document.get("components", {}).get("schemas", {})
    for (path, method), (frontend_type, backend_schema, status) in bindings.items():
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing Economy response operation: {method.upper()} {path}")
        response_schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        actual_ref = _schema_ref_name(response_schema)
        if actual_ref != backend_schema:
            raise RuntimeError(f"{method.upper()} {path} response schema changed: expected {backend_schema}, found {actual_ref}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")

    nested = {
        ("JourneyPageResponse", "items", "JourneyListItemResponse", "JourneyListItemContract"),
        ("TaskPageResponse", "items", "TaskListItemResponse", "TaskListItemContract"),
    }
    for parent, field, backend_item, frontend_item in nested:
        item_schema = schemas.get(parent, {}).get("properties", {}).get(field, {}).get("items", {})
        if _schema_ref_name(item_schema) != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response item schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return len(bindings) + len(nested)


def _check_recovery_response_contract(document: dict, source: str) -> int:
    path = "/api/v1/work/tasks/{task_id}/recovery"
    operation = {
        _normalize_path(route): methods
        for route, methods in document.get("paths", {}).items()
    }.get(_normalize_path(path), {}).get("get")
    if not isinstance(operation, dict):
        raise RuntimeError(f"Missing recovery response operation: GET {path}")
    schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
    backend_name = _schema_ref_name(schema)
    if backend_name != "RecoveryResponse":
        raise RuntimeError(f"Recovery response schema changed: expected RecoveryResponse, found {backend_name}")
    schemas = document.get("components", {}).get("schemas", {})
    if _typescript_fields(source, "RecoveryContract") != set(schemas.get(backend_name, {}).get("properties", {})):
        raise RuntimeError("RecoveryContract fields differ from OpenAPI RecoveryResponse")
    nested = {
        ("RecoveryResponse", "evidence", "RecoveryEvidenceResponse", "EvidenceContract"),
        ("RecoveryResponse", "outcome", "RecoveryOutcomeResponse", "RecoveryOutcomeContract"),
        ("RecoveryResponse", "handover", "RecoveryHandoverResponse", "RecoveryHandoverContract"),
    }
    for parent, field, backend_item, frontend_item in nested:
        property_schema = schemas.get(parent, {}).get("properties", {}).get(field, {})
        if field == "evidence":
            item_schema = property_schema.get("items", {})
            actual_item = _schema_ref_name(item_schema)
        else:
            actual_item = _schema_ref_name(property_schema)
            if actual_item is None:
                actual_item = next(
                    (_schema_ref_name(option) for option in property_schema.get("anyOf", [])
                     if _schema_ref_name(option) is not None),
                    None,
                )
        if actual_item != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return 1 + len(nested)


def _check_review_assignment_response_contract(document: dict, source: str) -> int:
    path = "/api/v1/work/review-assignments"
    paths = {_normalize_path(route): methods for route, methods in document.get("paths", {}).items()}
    operation = paths.get(path, {}).get("get")
    if not isinstance(operation, dict):
        raise RuntimeError(f"Missing review assignment response operation: GET {path}")
    schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
    backend_name = _schema_ref_name(schema)
    if backend_name != "ReviewAssignmentPageResponse":
        raise RuntimeError(f"Review assignment response schema changed: expected ReviewAssignmentPageResponse, found {backend_name}")
    schemas = document.get("components", {}).get("schemas", {})
    if _typescript_fields(source, "ReviewAssignmentPageContract") != set(schemas.get(backend_name, {}).get("properties", {})):
        raise RuntimeError("ReviewAssignmentPageContract fields differ from OpenAPI")
    item_schema = schemas.get(backend_name, {}).get("properties", {}).get("items", {}).get("items", {})
    if _schema_ref_name(item_schema) != "ReviewAssignmentItemResponse":
        raise RuntimeError("Unexpected review assignment page item schema")
    if _typescript_fields(source, "ReviewAssignmentContract") != set(schemas.get("ReviewAssignmentItemResponse", {}).get("properties", {})):
        raise RuntimeError("ReviewAssignmentContract fields differ from OpenAPI")
    return 2


def _check_economy_outcome_response_contracts(document: dict, source: str) -> int:
    bindings = {
        ("/api/v1/work/tasks/{task_id}/outcomes", "post", "201"): ("OutcomeClaimContract", "OutcomeClaimResponse"),
        ("/api/v1/work/tasks/{task_id}/evidence", "post", "201"): ("EvidenceContract", "EvidenceCaptureResponse"),
        ("/api/v1/work/tasks/{task_id}/outcomes/{outcome_id}/review", "get", "200"): ("DocumentaryReviewContract", "OutcomeReviewInspectionResponse"),
        ("/api/v1/work/tasks/{task_id}/outcomes/{outcome_id}/review", "post", "201"): ("OutcomeReviewReceiptContract", "OutcomeReviewReceiptResponse"),
    }
    paths = {_normalize_path(route): methods for route, methods in document.get("paths", {}).items()}
    schemas = document.get("components", {}).get("schemas", {})
    for (path, method, status), (frontend_type, backend_schema) in bindings.items():
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing outcome/evidence response operation: {method.upper()} {path}")
        response_schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        actual_ref = _schema_ref_name(response_schema)
        if actual_ref != backend_schema:
            raise RuntimeError(f"{method.upper()} {path} response schema changed: expected {backend_schema}, found {actual_ref}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")
    nested = {
        ("OutcomeReviewInspectionResponse", "manifest", "ReviewManifestResponse", "ReviewManifestContract"),
        ("ReviewManifestResponse", "items", "ReviewManifestItemResponse", "ReviewItemContract"),
    }
    for parent, field, backend_item, frontend_item in nested:
        prop = schemas.get(parent, {}).get("properties", {}).get(field, {})
        actual = _schema_ref_name(prop)
        if actual is None:
            actual = next((_schema_ref_name(x) for x in prop.get("anyOf", []) if _schema_ref_name(x)), None)
        if field == "items":
            actual = _schema_ref_name(prop.get("items", {}))
        if actual != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return len(bindings) + len(nested)


def _check_handover_response_contracts(document: dict, source: str) -> int:
    bindings = {
        ("/api/v1/transactions/tasks/{task_id}/handover", "post", "201"): ("HandoverProposalContract", "HandoverProposalResponse"),
        ("/api/v1/transactions/handovers", "get", "200"): ("IncomingHandoverPageContract", "IncomingHandoverPageResponse"),
        ("/api/v1/transactions/handovers/{handover_id}/packet", "get", "200"): ("HandoverPacketContract", "HandoverPacketResponse"),
        ("/api/v1/transactions/handovers/{handover_id}/accept", "post", "200"): ("HandoverAcceptanceContract", "HandoverAcceptanceResponse"),
    }
    paths = {_normalize_path(route): methods for route, methods in document.get("paths", {}).items()}
    schemas = document.get("components", {}).get("schemas", {})
    for (path, method, status), (frontend_type, backend_schema) in bindings.items():
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing handover response operation: {method.upper()} {path}")
        response_schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        actual_ref = _schema_ref_name(response_schema)
        if actual_ref != backend_schema:
            raise RuntimeError(f"{method.upper()} {path} response schema changed: expected {backend_schema}, found {actual_ref}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")
    nested = {
        ("IncomingHandoverPageResponse", "items", "IncomingHandoverItemResponse", "IncomingHandoverContract"),
        ("HandoverPacketResponse", "packet", "HandoverPacketBodyResponse", "HandoverPacketBodyContract"),
        ("HandoverPacketBodyResponse", "evidence", "HandoverEvidenceManifestResponse", "HandoverEvidenceManifestContract"),
        ("HandoverEvidenceManifestResponse", "items", "HandoverEvidenceManifestItemResponse", "HandoverEvidenceManifestItemContract"),
    }
    for parent, field, backend_item, frontend_item in nested:
        prop = schemas.get(parent, {}).get("properties", {}).get(field, {})
        actual = _schema_ref_name(prop)
        if actual is None:
            actual = next((_schema_ref_name(x) for x in prop.get("anyOf", []) if _schema_ref_name(x)), None)
        if field == "items":
            actual = _schema_ref_name(prop.get("items", {}))
        if actual != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return len(bindings) + len(nested)


def _check_receipt_response_contracts(document: dict, source: str) -> int:
    bindings = {
        ("/api/v1/work/tasks/{task_id}/outcomes/{outcome_id}/review/receipt", "get"): ("DocumentaryReceiptContract", "DocumentaryReceiptResponse"),
        ("/api/v1/transactions/handovers/{handover_id}/receipt", "get"): ("HandoverReceiptContract", "HandoverReceiptResponse"),
    }
    paths = {_normalize_path(route): methods for route, methods in document.get("paths", {}).items()}
    schemas = document.get("components", {}).get("schemas", {})
    for (path, method), (frontend_type, backend_schema) in bindings.items():
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing receipt response operation: GET {path}")
        schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_schema:
            raise RuntimeError(f"Receipt response schema changed for {path}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")
    return len(bindings)



def _check_forest_workspace_response_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    routes = {
        "/api/v1/forest/units/{unit_id}/device-health": ("DeviceHealthSnapshot", "DeviceHealthResponse"),
        "/api/v1/forest/units/{unit_id}/equipment-workspace": ("EquipmentWorkspaceContract", "EquipmentWorkspaceResponse"),
        "/api/v1/forest/units/{unit_id}/gateway-workspace": ("GatewayWorkspaceContract", "GatewayWorkspaceResponse"),
        "/api/v1/forest/units/{unit_id}/spatial-workspace": ("SpatialWorkspaceContract", "SpatialWorkspaceResponse"),
    }
    for route, (frontend_type, backend_schema) in routes.items():
        operation = paths.get(_normalize_path(route), {}).get("get")
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing Forest workspace response operation: GET {route}")
        schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_schema:
            raise RuntimeError(f"Forest workspace response schema changed for {route}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")

    nested = {
        ("DeviceHealthResponse", "items", "DeviceHealthItemResponse", "DeviceHealthItem"),
        ("EquipmentWorkspaceResponse", "items", "EquipmentSetResponse", "EquipmentSetRecord"),
        ("EquipmentSetResponse", "devices", "EquipmentDeviceResponse", "EquipmentDeviceRecord"),
        ("GatewayWorkspaceResponse", "items", "GatewaySetResponse", "GatewaySetRecord"),
        ("GatewaySetResponse", "keys", "GatewayKeyResponse", "GatewayKeyRecord"),
        ("GatewayKeyResponse", "latest_verified_receipt", "GatewayReceiptResponse", "GatewayReceiptContract"),
        ("SpatialWorkspaceResponse", "bounds", "SpatialBoundsResponse", "SpatialBoundsContract"),
        ("SpatialWorkspaceResponse", "items", "SpatialPointResponse", "SpatialPointContract"),
    }
    for parent, field, backend_item, frontend_item in nested:
        prop = schemas.get(parent, {}).get("properties", {}).get(field, {})
        actual = _schema_ref_name(prop)
        if actual is None:
            actual = next((_schema_ref_name(option) for option in prop.get("anyOf", []) if _schema_ref_name(option)), None)
        if field in {"items", "devices", "keys"}:
            actual = _schema_ref_name(prop.get("items", {}))
        if actual != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return len(routes) + len(nested)



def _check_dossier_and_specialist_response_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    routes = {
        ("/api/v1/forest/units/{unit_id}/dossiers", "get"): ("DossierQueueContract", "DossierPageResponse"),
        ("/api/v1/forest/units/{unit_id}/dossiers/{dossier_id}/engineering-export", "get"): ("EngineeringDossierExportContract", "EngineeringDossierExportResponse"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/spatial-assessment", "get"): ("SpatialAssessmentContract", "SpatialAssessmentResponse"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/spatial-assessment/task-history", "get"): ("AdvisoryTaskHistoryContract", "AdvisoryTaskHistoryResponse"),
        ("/api/v1/forest/units/{unit_id}/dossier-review", "get"): ("DossierQueueContract", "DossierPageResponse"),
        ("/api/v1/forest/units/{unit_id}/dossier-review/{dossier_id}/engineering-export", "get"): ("EngineeringDossierExportContract", "EngineeringDossierExportResponse"),
        ("/api/v1/wildfire/units/{unit_id}/incident-lifecycle", "get"): ("LifecycleSnapshotContract", "IncidentLifecycleResponse"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices/{key_id}/measurements", "get"): ("MeasurementPageContract", "MeasurementPageResponse"),
    }
    for (route, method), (frontend_type, backend_schema) in routes.items():
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing Forest response operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_schema:
            raise RuntimeError(f"Forest response schema changed for {route}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")

    dossier_mutations = {
        ("/api/v1/forest/units/{unit_id}/dossiers", "post", "201"),
        ("/api/v1/forest/units/{unit_id}/dossiers/{dossier_id}/request-review", "post", "200"),
    }
    for route, method, status_code in dossier_mutations:
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing dossier receipt operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get(status_code, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != "DossierReceiptResponse":
            raise RuntimeError(f"Dossier mutation receipt schema changed for {route}")

    review_operation = paths.get(_normalize_path("/api/v1/forest/units/{unit_id}/dossier-review/{dossier_id}"), {}).get("post")
    if not isinstance(review_operation, dict):
        raise RuntimeError("Missing independent dossier review receipt operation")
    review_schema = review_operation.get("responses", {}).get("201", {}).get("content", {}).get("application/json", {}).get("schema", {})
    if _schema_ref_name(review_schema) != "DossierReviewReceiptResponse":
        raise RuntimeError("Independent dossier review receipt schema changed")
    if _typescript_fields(source, "DossierReviewReceiptContract") != set(schemas.get("DossierReviewReceiptResponse", {}).get("properties", {})):
        raise RuntimeError("DossierReviewReceiptContract fields differ from OpenAPI")

    nested = {
        ("DossierPageResponse", "items", "DossierReceiptResponse", "DossierReceiptContract"),
        ("AdvisoryTaskHistoryResponse", "events", "AdvisoryTaskEventResponse", "AdvisoryTaskEventContract"),
        ("IncidentLifecycleResponse", "items", "IncidentLifecycleItemResponse", "LifecycleRowContract"),
        ("MeasurementPageResponse", "items", "MeasurementFrameResponse", "MeasurementFrameContract"),
        ("MeasurementPageResponse", "diagnostics", "GatewayDiagnosticFrameResponse", "GatewayDiagnosticFrameContract"),
    }
    for parent, field, backend_item, frontend_item in nested:
        prop = schemas.get(parent, {}).get("properties", {}).get(field, {})
        actual = _schema_ref_name(prop.get("items", {}))
        if actual != backend_item:
            raise RuntimeError(f"Unexpected {parent}.{field} response schema")
        if _typescript_fields(source, frontend_item) != set(schemas.get(backend_item, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_item} fields differ from OpenAPI {backend_item}")
    return len(routes) + len(dossier_mutations) + 1 + len(nested)



def _check_scientific_planning_response_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    routes = {
        ("/api/v1/forest/units/{unit_id}/site-design", "post"): ("SiteDesignPreviewResponse", "SiteDesignPreviewResponse"),
        ("/api/v1/forest/units/{unit_id}/site-design/preparedness", "post"): ("PreparednessPreviewResponse", "PreparednessPreviewResponse"),
        ("/api/v1/forest/units/{unit_id}/site-design/ecology", "post"): ("EcologyPreviewResponse", "EcologyPreviewResponse"),
    }
    for (route, method), (frontend_type, backend_schema) in routes.items():
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing planning response operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_schema:
            raise RuntimeError(f"Planning response schema changed for {route}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")
    return len(routes)



def _check_ai_and_network_response_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    bindings = {
        ("/api/v1/ai/health", "get", "200"): ("AIHealthContract", "AIHealthResponse"),
        ("/api/v1/ai/session", "get", "200"): ("CommercialIdentitySessionContract", "CommercialSessionResponse"),
        ("/api/v1/ai/understand", "post", "200"): ("AIUnderstandContract", "AIUnderstandResponse"),
        ("/api/v1/networks", "post", "201"): ("NetworkContract", "NetworkResponse"),
        ("/api/v1/networks", "get", "200"): ("NetworkContract[]", "NetworkResponse"),
        ("/api/v1/networks/{network_id}", "get", "200"): ("NetworkContract", "NetworkResponse"),
        ("/api/v1/networks/{network_id}/links", "post", "201"): ("NetworkLinkContract", "NetworkLinkResponse"),
        ("/api/v1/networks/{network_id}/matches", "get", "200"): ("NetworkMatchContract[]", "NetworkMatchResponse"),
    }
    for (route, method, status), (frontend_type, backend_schema) in bindings.items():
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing AI/network response operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if frontend_type.endswith("[]"):
            if _schema_ref_name(schema.get("items", {})) != backend_schema:
                raise RuntimeError(f"Expected array response of {backend_schema} for {route}")
            frontend_type = frontend_type[:-2]
        elif _schema_ref_name(schema) != backend_schema:
            raise RuntimeError(f"Response schema changed for {route}: expected {backend_schema}")
        if _typescript_fields(source, frontend_type) != set(schemas.get(backend_schema, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_type} fields differ from OpenAPI {backend_schema}")

    nested = {
        ("AIUnderstandResponse", "intent", "IntentResultResponse", "AIIntentResultContract"),
        ("AIUnderstandResponse", "ai", "AIInterpretationResponse", "AIInterpretationContract"),
        ("AIUnderstandResponse", "journey", "AdvisoryJourneyResponse", "AdvisoryJourneyContract"),
        ("NetworkMatchResponse", "network", "NetworkResponse", "NetworkContract"),
        ("MutationScopeResponse", "__self__", "MutationScopeResponse", "MutationScopeContract"),
    }
    for parent, field, backend_child, frontend_child in nested:
        prop = schemas.get(backend_child, {}) if field == "__self__" else schemas.get(parent, {}).get("properties", {}).get(field, {})
        actual = backend_child if field == "__self__" else _schema_ref_name(prop)
        if actual is None:
            actual = next((_schema_ref_name(option) for option in prop.get("anyOf", []) if _schema_ref_name(option)), None)
        if actual != backend_child:
            raise RuntimeError(f"Unexpected {parent}.{field} response schema")
        if _typescript_fields(source, frontend_child) != set(schemas.get(backend_child, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_child} fields differ from OpenAPI {backend_child}")

    # Commercial session's optional mutation scope is a nested object contract.
    mutation_scope = schemas.get("CommercialSessionResponse", {}).get("properties", {}).get("mutation_scope", {})
    mutation_schema = _schema_ref_name(mutation_scope)
    if mutation_schema is None:
        mutation_schema = next((_schema_ref_name(option) for option in mutation_scope.get("anyOf", []) if _schema_ref_name(option)), None)
    if mutation_schema != "MutationScopeResponse":
        raise RuntimeError("Commercial session mutation_scope response schema changed")
    return len(bindings) + len(nested) + 1



def _check_evidence_object_response_contracts(document: dict, source: str) -> int:
    route = "/api/v1/evidence-objects"
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    schemas = document.get("components", {}).get("schemas", {})
    for path, method, status in (
        (route, "post", "201"),
        (route + "/{object_id}", "get", "200"),
    ):
        operation = paths.get(_normalize_path(path), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing evidence object response operation: {method.upper()} {path}")
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != "EvidenceObjectResponse":
            raise RuntimeError(f"Evidence object response schema changed for {path}")
    if _typescript_fields(source, "EvidenceObjectContract") != set(schemas.get("EvidenceObjectResponse", {}).get("properties", {})):
        raise RuntimeError("EvidenceObjectContract fields differ from OpenAPI EvidenceObjectResponse")
    return 2



def _check_evidence_storage_lifecycle(source: str) -> int:
    start = source.find("async def upload_evidence(")
    end = source.find("\n@router.get(", start)
    if start < 0 or end < 0:
        raise RuntimeError("Evidence upload route not found for lifecycle inspection")
    route = source[start:end]
    required = (
        "Durable evidence storage is not configured",
        'storage_status="STORAGE_PENDING"',
        "db.commit()",
        "store_object(key,data,file.content_type,digest,object_id)",
        'obj.storage_status="STORAGE_FAILED"',
        'obj.storage_status="STORED"',
        "Evidence object storage failed; object is not accepted",
        "Evidence object stored but metadata finalization is pending",
    )
    positions = [route.find(token) for token in required]
    if any(position < 0 for position in positions):
        raise RuntimeError("Evidence storage lifecycle is missing a fail-closed state or error path")
    if not (positions[0] < positions[1] < positions[2] < positions[3] < positions[5]):
        raise RuntimeError("Evidence metadata must be reserved before object storage and marked STORED only after success")
    if positions[4] < positions[3] or positions[6] < positions[3]:
        raise RuntimeError("Evidence storage failure must not be represented as accepted evidence")
    if '"RECEIVED"' in route or "evidence://" in route:
        raise RuntimeError("Evidence upload must not emit a synthetic received URI without durable storage")
    return 1


def _check_evidence_metadata_read_guard(source: str) -> int:
    start = source.find("def get_evidence_object(")
    if start < 0:
        raise RuntimeError("Evidence metadata read route not found")
    route = source[start:]
    required = (
        'o.storage_status=="STORAGE_PENDING"',
        'raise HTTPException(409,"Evidence object storage is still pending")',
        'o.storage_status!="STORED"',
        'raise HTTPException(410,"Evidence object is not available")',
    )
    positions = [route.find(token) for token in required]
    if any(position < 0 for position in positions) or not (positions[0] < positions[1] < positions[2] < positions[3]):
        raise RuntimeError("Evidence metadata read must hide pending and failed storage states")
    return 1


def _check_asu_and_satellite_response_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    bindings = (
        ("/api/v1/forest/units/{unit_id}/asu-sets", "get", "200", "ASUSetListResponse", "ASUSetListContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/spatial-assessment/satellite-fixtures", "post", "201", "SatelliteFixtureReceiptResponse", "SatelliteFixtureReceiptContract"),
    )
    for route, method, status, backend_model, frontend_model in bindings:
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing ASU/satellite response operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_model:
            raise RuntimeError(f"Response schema changed for {route}")
        if _typescript_fields(source, frontend_model) != set(schemas.get(backend_model, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_model} fields differ from OpenAPI {backend_model}")
    return len(bindings)



def _check_device_gateway_receipt_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = {_normalize_path(path): methods for path, methods in document.get("paths", {}).items()}
    bindings = (
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices", "post", "201", "DeviceProvisionReceiptResponse", "DeviceProvisionReceiptContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices/{key_id}/approve-test", "post", "200", "DeviceProvisionReceiptResponse", "DeviceProvisionReceiptContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices/{key_id}/revoke-test", "post", "200", "DeviceProvisionReceiptResponse", "DeviceProvisionReceiptContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/gateway-keys", "post", "201", "GatewayKeyReceiptResponse", "GatewayKeyReceiptContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/gateway-keys/{key_id}/approve-test", "post", "200", "GatewayKeyReceiptResponse", "GatewayKeyReceiptContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/gateway-keys/{key_id}/revoke-test", "post", "200", "GatewayKeyReceiptResponse", "GatewayKeyReceiptContract"),
        ("/api/v1/forest/units/{unit_id}/asu-sets/{set_id}/gateway-keys/{key_id}/diagnostics", "post", "201", "GatewayDiagnosticReceiptResponse", "GatewayDiagnosticReceiptContract"),
    )
    for route, method, status, backend_model, frontend_model in bindings:
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing device/gateway receipt operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_model:
            raise RuntimeError(f"Response schema changed for {route}")
        if _typescript_fields(source, frontend_model) != set(schemas.get(backend_model, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_model} fields differ from OpenAPI {backend_model}")
    wildfire_bindings = (
        ("/api/v1/wildfire/units/{unit_id}/observations/{observation_id}/open-synthetic-incident", "post", "201", "SyntheticIncidentReceiptResponse", "SyntheticIncidentReceiptContract"),
        ("/api/v1/wildfire/units/{unit_id}/incidents/{observation_id}/assign-synthetic-response", "post", "201", "SyntheticResponseAssignmentReceiptResponse", "SyntheticResponseAssignmentReceiptContract"),
        ("/api/v1/wildfire/units/{unit_id}/incidents/{observation_id}/record-synthetic-execution", "post", "201", "SyntheticExecutionReceiptResponse", "SyntheticExecutionReceiptContract"),
        ("/api/v1/wildfire/units/{unit_id}/incidents/{observation_id}/close-synthetic-incident", "post", "201", "SyntheticClosureReceiptResponse", "SyntheticClosureReceiptContract"),
        ("/api/v1/wildfire/units/{unit_id}/incidents/{observation_id}/assess-synthetic-recovery", "post", "201", "SyntheticRecoveryAssessmentReceiptResponse", "SyntheticRecoveryAssessmentReceiptContract"),
    )
    for route, method, status, backend_model, frontend_model in wildfire_bindings:
        operation = paths.get(_normalize_path(route), {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing synthetic wildfire receipt operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != backend_model:
            raise RuntimeError(f"Response schema changed for {route}")
        if _typescript_fields(source, frontend_model) != set(schemas.get(backend_model, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_model} fields differ from OpenAPI {backend_model}")
    return len(bindings) + len(wildfire_bindings)




def _check_root_health_and_legacy_evidence(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    paths = document.get("paths", {})
    bindings = (
        ("/health/live", "get", "HealthStatusResponse", "HealthStatusContract"),
        ("/health/ready", "get", "HealthStatusResponse", "HealthStatusContract"),
        ("/health", "get", "ServiceHealthResponse", "ServiceHealthContract"),
        ("/api/v1/audit/{entity_id}", "get", "AuditRecordResponse", "AuditRecordContract"),
        ("/api/v1/lots/{lot_id}/evidence", "post", "LotEvidenceCreateResponse", "LotEvidenceCreateContract"),
        ("/api/v1/lots/{lot_id}/evidence", "get", "LotEvidenceItemResponse", "LotEvidenceItemContract"),
        ("/api/v1/evidence/{evidence_id}/verify", "post", "LotEvidenceVerifyResponse", "LotEvidenceVerifyContract"),
    )
    for route, method, backend_model, frontend_model in bindings:
        operation = paths.get(route, {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing health/audit/evidence operation: {method.upper()} {route}")
        # FastAPI defaults POST responses to 200 unless the route explicitly
        # declares 201 (the evidence-creation route is the only such binding).
        response_status = "201" if route == "/api/v1/lots/{lot_id}/evidence" and method == "post" else "200"
        response = operation.get("responses", {}).get(response_status, {})
        if method == "get" and backend_model in {"AuditRecordResponse", "LotEvidenceItemResponse"}:
            schema = response.get("content", {}).get("application/json", {}).get("schema", {})
            if schema.get("type") != "array" or _schema_ref_name(schema.get("items", {})) != backend_model:
                raise RuntimeError(f"Response schema changed for {route}")
        else:
            schema = response.get("content", {}).get("application/json", {}).get("schema", {})
            if _schema_ref_name(schema) != backend_model:
                raise RuntimeError(f"Response schema changed for {route}")
        if _typescript_fields(source, frontend_model) != set(schemas.get(backend_model, {}).get("properties", {})):
            raise RuntimeError(f"{frontend_model} fields differ from OpenAPI {backend_model}")
    return len(bindings)



def _check_signed_telemetry_receipt(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    route = "/api/v1/virtual-lab/units/{unit_id}/telemetry"
    operation = document.get("paths", {}).get(route, {}).get("post")
    if not isinstance(operation, dict):
        raise RuntimeError(f"Missing signed telemetry operation: POST {route}")
    for status in ("200", "201"):
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != "SignedTelemetryReceiptResponse":
            raise RuntimeError(f"Signed telemetry {status} response schema changed")
    if _typescript_fields(source, "SignedTelemetryReceiptContract") != set(schemas.get("SignedTelemetryReceiptResponse", {}).get("properties", {})):
        raise RuntimeError("SignedTelemetryReceiptContract fields differ from OpenAPI")
    return 1



def _check_blocked_settlement_contracts(document: dict, source: str) -> int:
    schemas = document.get("components", {}).get("schemas", {})
    bindings = (
        ("/api/v1/transactions/tasks/{task_id}/settlements", "post", "409"),
        ("/api/v1/transactions/settlements/{settlement_id}/accept", "post", "404"),
    )
    for route, method, status in bindings:
        operation = document.get("paths", {}).get(route, {}).get(method)
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing blocked settlement operation: {method.upper()} {route}")
        schema = operation.get("responses", {}).get(status, {}).get("content", {}).get("application/json", {}).get("schema", {})
        if _schema_ref_name(schema) != "SettlementOperationErrorResponse":
            raise RuntimeError(f"Blocked settlement response schema changed for {route}")
    if _typescript_fields(source, "SettlementOperationErrorContract") != set(schemas.get("SettlementOperationErrorResponse", {}).get("properties", {})):
        raise RuntimeError("SettlementOperationErrorContract fields differ from OpenAPI")
    return len(bindings)



def _check_binary_evidence_download_contracts(document: dict) -> int:
    bindings = (
        "/api/v1/work/tasks/{task_id}/evidence/{evidence_id}",
        "/api/v1/transactions/handovers/{handover_id}/packet/evidence/{evidence_id}",
    )
    required_headers = {"Content-Disposition", "X-Content-Type-Options", "Cache-Control", "Content-Length"}
    for route in bindings:
        operation = document.get("paths", {}).get(route, {}).get("get")
        if not isinstance(operation, dict):
            raise RuntimeError(f"Missing binary evidence download: GET {route}")
        response = operation.get("responses", {}).get("200", {})
        content = response.get("content", {})
        schema = content.get("application/octet-stream", {}).get("schema", {})
        if schema != {"type": "string", "format": "binary"}:
            raise RuntimeError(f"Binary evidence media contract changed for {route}")
        if not required_headers.issubset(set(response.get("headers", {}))):
            raise RuntimeError(f"Binary evidence headers are incomplete for {route}")
    return len(bindings)


def main() -> int:
    source = FRONTEND_API.read_text(encoding="utf-8")
    contracts = FRONTEND_CONTRACTS.read_text(encoding="utf-8")
    source = source + "\n" + contracts
    builders = _builder_paths(source)
    if len(builders) != EXPECTED_FRONTEND_BUILDER_COUNT:
        raise SystemExit(
            f"Expected {EXPECTED_FRONTEND_BUILDER_COUNT} frontend API builders, discovered {len(builders)}; "
            "update the parser deliberately when apiPaths changes."
        )

    document = _openapi_document()
    backend_paths = {_normalize_path(path) for path in document.get("paths", {})}
    capability_contract_count = _check_capability_response_contract(document, source)
    schema_contract_count = _check_request_schema_contracts(document, source)
    response_contract_count = _check_response_schema_contracts(document, source)
    economy_response_contract_count = _check_economy_response_schema_contracts(document, source)
    recovery_response_contract_count = _check_recovery_response_contract(document, source)
    review_assignment_contract_count = _check_review_assignment_response_contract(document, source)
    outcome_response_contract_count = _check_economy_outcome_response_contracts(document, source)
    handover_response_contract_count = _check_handover_response_contracts(document, source)
    receipt_response_contract_count = _check_receipt_response_contracts(document, source)
    forest_workspace_contract_count = _check_forest_workspace_response_contracts(document, source)
    dossier_specialist_contract_count = _check_dossier_and_specialist_response_contracts(document, source)
    scientific_planning_contract_count = _check_scientific_planning_response_contracts(document, source)
    ai_network_contract_count = _check_ai_and_network_response_contracts(document, source)
    evidence_object_contract_count = _check_evidence_object_response_contracts(document, source)
    evidence_storage_source = (ROOT / "backend/app/evidence_objects_api.py").read_text(encoding="utf-8")
    evidence_storage_lifecycle_count = _check_evidence_storage_lifecycle(evidence_storage_source)
    evidence_metadata_guard_count = _check_evidence_metadata_read_guard(evidence_storage_source)
    asu_satellite_contract_count = _check_asu_and_satellite_response_contracts(document, source)
    device_gateway_contract_count = _check_device_gateway_receipt_contracts(document, source)
    root_legacy_contract_count = _check_root_health_and_legacy_evidence(document, source)
    signed_telemetry_contract_count = _check_signed_telemetry_receipt(document, source)
    blocked_settlement_contract_count = _check_blocked_settlement_contracts(document, source)
    binary_download_contract_count = _check_binary_evidence_download_contracts(document)
    missing: list[str] = []
    checked = 0
    for builder, patterns in sorted(builders.items()):
        if builder in NON_ENDPOINT_BUILDER_NAMES:
            continue
        for pattern in patterns:
            checked += 1
            if _normalize_path(pattern) in {_normalize_path(path) for path in INTENTIONALLY_UNMOUNTED}:
                continue
            if _normalize_path(pattern) not in backend_paths:
                missing.append(f"{builder}: {pattern}")

    if missing:
        print("Frontend API builders missing from backend OpenAPI:")
        print("\n".join(f" - {item}" for item in missing))
        return 1

    print(
        f"OpenAPI route contract passed: {len(builders)} frontend builders, "
        f"{checked} path variants, {len(backend_paths)} backend paths; "
        f"{len(INTENTIONALLY_UNMOUNTED)} credential-lab paths explicitly gated, "
        f"{capability_contract_count} capability, {schema_contract_count} request and {response_contract_count + economy_response_contract_count + recovery_response_contract_count + review_assignment_contract_count + outcome_response_contract_count + handover_response_contract_count + receipt_response_contract_count + forest_workspace_contract_count + dossier_specialist_contract_count + scientific_planning_contract_count + ai_network_contract_count + evidence_object_contract_count + asu_satellite_contract_count + device_gateway_contract_count + root_legacy_contract_count + signed_telemetry_contract_count + blocked_settlement_contract_count} response/nested schemas field-checked; {evidence_storage_lifecycle_count + evidence_metadata_guard_count} evidence storage lifecycle/read guard(s) checked; {binary_download_contract_count} binary evidence download(s) contract-checked."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
