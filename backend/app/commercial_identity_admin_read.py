"""Read-only candidate for canonical commercial identity administration.

Not mounted by main.py. No mutation, credential issuance, or production grant.
The public-key profile and DB connection are supplied by an isolated test harness.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import jwt
from .auth import Principal, Role
from .commercial_identity import assert_current_commercial_identity
from .commercial_identity_token import verify

bearer = HTTPBearer(auto_error=False)


def make_identity_read_router(engine, trust, *, lab_mutations=False, snapshot_lab=False):
    if snapshot_lab:
        from .db import RUNTIME
        if not (RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
                and engine.dialect.name=="postgresql" and engine.url.database=="aranya_identity_browser_fixture"
                and engine.url.username=="aranya_identity_browser_reader" and not lab_mutations):
            raise RuntimeError("Disposable read-only browser fixture required")

    def begin_read(c):
        if snapshot_lab:
            c.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())!=(
                "aranya_identity_browser_fixture","aranya_identity_browser_reader","aranya_identity_browser_reader"):
                raise HTTPException(503,"Administration unavailable")

    router = APIRouter(prefix="/api/v1/identity", tags=["identity-administration"])

    def claims(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
        if credentials is None:
            raise HTTPException(401,"Authentication required")
        try:
            result = verify(credentials.credentials,trust)
        except (ValueError,TypeError,OverflowError,jwt.InvalidTokenError):
            raise HTTPException(401,"Invalid identity token") from None
        if result["role"] != "ADMIN":
            raise HTTPException(403,"Administration authority required")
        return result

    def validate_reader(c, token):
        principal=Principal(token["sub"],token["org"],Role.ADMIN)
        assert_current_commercial_identity(c,principal,lock=not snapshot_lab)
        row=c.execute(text("""SELECT 1 FROM commercial_identity_epochs
            WHERE user_id=:user AND epoch=:epoch"""+
            (" FOR SHARE" if c.dialect.name=="postgresql" and not snapshot_lab else "")),
            {"user":principal.user_id,"epoch":token["epoch"]}).first()
        if row is None:
            raise HTTPException(403,"Current identity epoch required")
        # Require an explicit current authority. ADMIN wildcard is insufficient.
        row=c.execute(text("""SELECT 1 FROM commercial_identity_authorities
            WHERE user_id=:user AND organization_id=:org AND active=true
              AND valid_from<=CURRENT_TIMESTAMP AND valid_until>CURRENT_TIMESTAMP
              AND scope IN ('INVITE','ACTIVATE','REVOKE')"""+
            (" FOR SHARE" if c.dialect.name=="postgresql" and not snapshot_lab else "")),
            {"user":principal.user_id,"org":principal.organization_id}).first()
        if row is None:
            raise HTTPException(403,"Current administration authority required")

    def scoped_query(single=False):
        # Exact authority scope/reference, not merely membership in the org.
        return """SELECT r.id,r.action,r.target_id,r.created_at,r.expires_at,
            CASE WHEN e.request_id IS NOT NULL THEN 'EXECUTED'
                 WHEN r.expires_at<=CURRENT_TIMESTAMP THEN 'EXPIRED'
                 WHEN a.request_id IS NOT NULL THEN 'APPROVED'
                 ELSE 'PENDING' END AS state
            FROM commercial_identity_requests r
            LEFT JOIN commercial_identity_approvals a ON a.request_id=r.id
            LEFT JOIN commercial_identity_execution_receipts e ON e.request_id=r.id
            WHERE r.organization_id=:org AND EXISTS (
                SELECT 1 FROM commercial_identity_authorities g
                WHERE g.user_id=:user AND g.organization_id=r.organization_id
                  AND g.active=true AND g.scope=r.action AND g.authority_ref=r.authority_ref
                  AND g.valid_from<=CURRENT_TIMESTAMP AND g.valid_until>CURRENT_TIMESTAMP
            ) """+(" AND r.id=:id" if single else
                     " ORDER BY r.created_at DESC,r.id LIMIT 100")

    @router.get("/requests")
    def list_requests(token=Depends(claims)):
        try:
            with engine.begin() as c:
                begin_read(c)
                validate_reader(c,token)
                rows=c.execute(text(scoped_query()),{"user":token["sub"],"org":token["org"]}).mappings()
                return {"requests":[dict(r) for r in rows],"mutation_enabled":lab_mutations}
        except SQLAlchemyError:
            raise HTTPException(503,"Administration records unavailable") from None

    @router.get("/requests/{request_id}/receipt")
    def read_receipt(request_id: str, token=Depends(claims)):
        try:
            with engine.begin() as c:
                begin_read(c)
                validate_reader(c,token)
                params={"user":token["sub"],"org":token["org"],"id":request_id}
                if c.execute(text(scoped_query(True)),params).first() is None:
                    raise HTTPException(404,"Receipt unavailable")
                row=c.execute(text("""SELECT request_id,target_id,request_digest,result_digest,
                    before_epoch,after_epoch,executed_at FROM commercial_identity_execution_receipts
                    WHERE request_id=:id"""),params).mappings().one_or_none()
                if row is None:
                    raise HTTPException(404,"Receipt unavailable")
                return dict(row)
        except SQLAlchemyError:
            raise HTTPException(503,"Administration records unavailable") from None

    if lab_mutations:
        from .commercial_identity_admin_write_lab import register
        register(router,engine,claims,validate_reader)
    return router
