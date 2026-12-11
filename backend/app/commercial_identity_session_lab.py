"""Explicit synthetic verification-only dependency for commercial APIs.

Explicit laboratory read-only installation; no legacy fallback for commercial requests.
A verified principal carries its epoch into existing transaction rechecks.
"""
import jwt
from fastapi import Depends,HTTPException,Request
from fastapi.security import HTTPAuthorizationCredentials
from .auth import Principal,Role,bearer
from .commercial_identity_token import verify

def make_epoch_principal(trust):
    def dependency(credentials:HTTPAuthorizationCredentials=Depends(bearer))->Principal:
        if credentials is None:
            raise HTTPException(401,"Authentication required")
        try:
            claims=verify(credentials.credentials,trust)
            return Principal(claims["sub"],claims["org"],Role(claims["role"]),
                             claims["epoch"],claims["exp"])
        except (ValueError,TypeError,KeyError,OverflowError,jwt.InvalidTokenError):
            raise HTTPException(401,"Invalid commercial session") from None
    return dependency


def install_read_profile(app,runtime):
    """Override the existing commercial dependency; leave forest auth separate.

    Reject all non-GET commercial operations before endpoint execution.
    A public key is not a credential issuer or a managed release authority.
    """
    from sqlalchemy.engine import make_url
    from .auth import current_principal
    from .commercial_identity_token import verification_keys
    parsed=make_url(runtime.database_url)
    if not (runtime.integrated_lab and runtime.environment=="test" and runtime.simulation
            and runtime.application_domain=="combined_lab" and not runtime.allow_create_all
            and parsed.drivername=="postgresql+psycopg" and parsed.host=="db"
            and parsed.database=="aranya_lab" and parsed.username=="aranya_lab"
            and not parsed.query and runtime.commercial_epoch_read_key
            and runtime.commercial_writer_passwords is None
            and runtime.commercial_review_passwords is None
            and runtime.commercial_handover_passwords is None):
        raise RuntimeError("Isolated epoch read qualification required")
    if current_principal in app.dependency_overrides:
        raise RuntimeError("Commercial authentication profile already installed")
    verify_principal=make_epoch_principal(verification_keys(runtime.commercial_epoch_read_key))
    def read_principal(request:Request,principal:Principal=Depends(verify_principal)):
        if request.method!="GET":
            fixture=runtime.commercial_epoch_write_fixture
            # Match the registered FastAPI route template and the server-bound
            # object identifier. Never grant access from a caller-supplied flag.
            routes={
                "transition":("/api/v1/work/tasks/{task_id}/state","task_id"),
                "review":("/api/v1/work/tasks/{task_id}/outcomes/{outcome_id}/review","outcome_id"),
                "handover":("/api/v1/transactions/handovers/{handover_id}/accept","handover_id"),
            }
            if fixture is None or request.method!="POST" or fixture[0] not in routes:
                raise HTTPException(503,"Epoch-bound application writes not qualified")
            route,param=routes[fixture[0]]
            if getattr(request.scope.get("route"),"path",None)!=route or request.path_params.get(param)!=fixture[1]:
                raise HTTPException(503,"Epoch-bound application writes not qualified")
        return principal
    # Resolve Request annotation at module scope for FastAPI introspection.
    app.dependency_overrides[current_principal]=read_principal
