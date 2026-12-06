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
    if principal.identity_epoch is not None or principal.session_expires is not None:
        return _epoch_execute(runtime,principal,"transition",task_id,{"task":task_id,"target":target},target)
    return _execute(runtime,principal,runtime.commercial_writer_passwords,ACTOR_BINDINGS,CALL,
                    {'task':task_id,'target':target},target)

REVIEW_BINDINGS={
    ('commercial-native-reviewer','commercial-native-b','COMPLIANCE'):('aranya_probe_review_writer_b',0),
    ('commercial-native-same','commercial-native-a','COMPLIANCE'):('aranya_probe_review_writer_a',1),
}
REVIEW_CALL=text('SELECT public.aranya_probe_documentary_review(:outcome,:digest,:note)')

def execute_review(runtime,principal,outcome_id,digest,note):
    if principal.identity_epoch is not None or principal.session_expires is not None:
        return _epoch_execute(runtime,principal,"review",outcome_id,{"outcome":outcome_id,"digest":digest,"note":note},"DOCUMENTED")
    return _execute(runtime,principal,runtime.commercial_review_passwords,REVIEW_BINDINGS,REVIEW_CALL,
                    {'outcome':outcome_id,'digest':digest,'note':note},'DOCUMENTED')

HANDOVER_BINDINGS={
    ('commercial-native-receiver','commercial-native-a','PRODUCER'):('aranya_probe_handover_recipient',0),
    ('commercial-native-foreign','commercial-native-b','PRODUCER'):('aranya_probe_handover_foreign',1),
}
HANDOVER_CALL=text('SELECT public.aranya_probe_handover_ack(:handover,:digest,:note)')

def execute_handover(runtime,principal,handover_id,digest,note):
    if principal.identity_epoch is not None or principal.session_expires is not None:
        return _epoch_execute(runtime,principal,"handover",handover_id,{"handover":handover_id,"digest":digest,"note":note},"ACCEPTED")
    return _execute(runtime,principal,runtime.commercial_handover_passwords,HANDOVER_BINDINGS,HANDOVER_CALL,
                    {'handover':handover_id,'digest':digest,'note':note},'ACCEPTED')

EPOCH_WRITERS={
    "transition":(("commercial-native-owner","commercial-native-a","PRODUCER"),"aranya_commercial_writer_a_epoch",
                  text("SELECT public.aranya_probe_commercial_transition_epoch(:task,:target,:epoch,:expires)")),
    "review":(("commercial-native-reviewer","commercial-native-b","COMPLIANCE"),"aranya_probe_review_writer_b_epoch",
              text("SELECT public.aranya_probe_documentary_review_epoch(:outcome,:digest,:note,:epoch,:expires)")),
    "handover":(("commercial-native-receiver","commercial-native-a","PRODUCER"),"aranya_probe_handover_recipient_epoch",
                text("SELECT public.aranya_probe_handover_ack_epoch(:handover,:digest,:note,:epoch,:expires)")),
}

def epoch_write_capability(runtime,principal):
    """Advertise only the explicitly bound laboratory actor and object."""
    fixture=getattr(runtime,"commercial_epoch_write_fixture",None)
    if not (fixture and getattr(runtime,"commercial_epoch_read_key",None)
            and runtime.integrated_lab and runtime.environment=="test"
            and runtime.simulation and runtime.application_domain=="combined_lab"
            and type(principal.identity_epoch) is int and type(principal.session_expires) is int):
        return None
    binding=EPOCH_WRITERS.get(fixture[0])
    if binding is None or binding[0]!=(principal.user_id,principal.organization_id,principal.role.value):
        return None
    return {"operation":fixture[0],"object_id":fixture[1]}

def _epoch_execute(runtime,principal,operation,object_id,params,expected):
    import time
    fixture=getattr(runtime,"commercial_epoch_write_fixture",None)
    if not (fixture and getattr(runtime,"commercial_epoch_read_key",None)
            and runtime.integrated_lab and runtime.environment=="test" and runtime.simulation
            and runtime.application_domain=="combined_lab"
            and fixture[:2]==(operation,object_id)):
        raise HTTPException(503,"Epoch-bound restricted execution not qualified")
    if (type(principal.identity_epoch) is not int or not 0<=principal.identity_epoch<=2147483647
            or type(principal.session_expires) is not int or principal.session_expires<=int(time.time())):
        raise HTTPException(403,"Current commercial session required")
    actor,role,statement=EPOCH_WRITERS[operation]
    return _execute(runtime,principal,(fixture[2],),{actor:(role,0)},statement,
                    {**params,"epoch":principal.identity_epoch,"expires":principal.session_expires},
                    expected,epoch_bound=True)

def _execute(runtime,principal,passwords,bindings,statement,params,expected,*,epoch_bound=False):
    # These legacy synthetic SQL routines do not receive an epoch or expiry.
    # Never let a newer authenticated profile bypass transaction-level checks.
    if not epoch_bound and (principal.identity_epoch is not None or principal.session_expires is not None
                            or getattr(runtime,"commercial_epoch_write_fixture",None) is not None):
        raise HTTPException(503,"Epoch-bound restricted execution not qualified")
    if not (runtime.integrated_lab and runtime.environment=="test" and runtime.simulation and passwords):
        raise HTTPException(503,"Restricted transition execution unavailable")
    binding=bindings.get((principal.user_id,principal.organization_id,principal.role.value))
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
            result=connection.execute(statement,params).scalar_one()
            if result!=expected:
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
