"""Narrow synthetic API write adapter. No owner-write fallback.

Fixed lab actor mapping is a qualification fixture, not a production credential
broker. Other APIs and identity/response reads still use the lab connection.
"""
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError, DBAPIError
from sqlalchemy.pool import NullPool

from .schema_readiness import check_runtime_role

ACTOR_BINDINGS={
    ("commercial-native-owner","commercial-native-a","PRODUCER"):("aranya_commercial_writer_a",0),
    ("commercial-native-foreign","commercial-native-b","PRODUCER"):("aranya_commercial_writer_b",1),
}
CALL=text("SELECT public.aranya_probe_commercial_transition(:task,:target)")

def execute_transition(runtime,principal,task_id,target):
    passwords=runtime.commercial_writer_passwords
    if not (runtime.integrated_lab and runtime.environment=="test" and runtime.simulation and passwords):
        raise HTTPException(503,"Restricted transition execution unavailable")
    binding=ACTOR_BINDINGS.get((principal.user_id,principal.organization_id,principal.role.value))
    if binding is None:
        raise HTTPException(404,"Task not found")
    role,index=binding
    engine=None
    try:
        url=make_url(runtime.database_url).set(username=role,password=passwords[index])
        engine=create_engine(url,poolclass=NullPool,hide_parameters=True,
                             connect_args={"connect_timeout":5})
        with engine.begin() as connection:
            check_runtime_role(connection)
            if tuple(connection.execute(text("SELECT current_database(),session_user,current_user")).one())!=("aranya_lab",role,role):
                raise RuntimeError("Restricted writer identity mismatch")
            result=connection.execute(CALL,{"task":task_id,"target":target}).scalar_one()
            if result!=target:
                raise RuntimeError("Unexpected transition result")
            return result
    except DBAPIError as exc:
        code=getattr(exc.orig,"sqlstate",None)
        if code=="42501":
            raise HTTPException(404,"Task not found") from None
        if code=="23514":
            raise HTTPException(409,"Work transition not qualified") from None
        raise HTTPException(503,"Restricted transition execution unavailable") from None
    except (SQLAlchemyError,RuntimeError,ValueError):
        raise HTTPException(503,"Restricted transition execution unavailable") from None
    finally:
        if engine is not None:
            engine.dispose()
