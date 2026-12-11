"""Committed synthetic contention only in a fresh disposable CI lab.

The workflow destroys the whole isolated volume afterward. Never use a
populated lab, production database, or actual identities.
"""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
import time
import json
import sqlalchemy as sa
from .db import engine,RUNTIME
from .db_security_probe import identity,require
from .forest_identity_lifecycle import Action
from .forest_identity_executor_lab import execute,ORG
from .forest_identity_execution_probe import stage_fixture
from .forest_identity_login_lab import RestrictedSessionLab
from .forest_identity_write_lab import qualify as qualify_restricted_write


def run():
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql","Disposable native lab required")
    with engine.begin() as c:
        identity(c)
        require(c.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one()=="0033_forest_identity_consent","Wrong revision")
        require(c.execute(sa.text("SELECT count(*) FROM organizations")).scalar_one()==0
                and c.execute(sa.text("SELECT count(*) FROM users")).scalar_one()==0,"Fresh lab required")
        stage,count,target,_=stage_fixture(c)
        enroll,_=stage(Action.ENROLL,None,"race-enroll")
        require(execute(c,enroll)["next_epoch"]==0,"Enrollment failed")
        revoke=[stage(Action.REVOKE,0,"race-revoke-"+str(i))[0] for i in range(2)]
        react=[stage(Action.REACTIVATE,1,"race-react-"+str(i))[0] for i in range(2)]
        final_revoke,final_authority=stage(Action.REVOKE,2,"recovery-revoke")

    def race(keys,epoch,active):
        pid_queue=Queue()
        def competing():
            with engine.begin() as c:
                identity(c)
                c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                c.exec_driver_sql("SET LOCAL statement_timeout='15s'")
                pid_queue.put(c.execute(sa.text("SELECT pg_backend_pid()")).scalar_one())
                try:
                    execute(c,keys[1])
                except ValueError as exc:
                    require(str(exc)=="Forest identity lifecycle denied","Unexpected losing transition rejection")
                    return "STALE_EPOCH"
                raise RuntimeError("Competing transition unexpectedly succeeded")
        with ThreadPoolExecutor(max_workers=1) as pool:
            with engine.begin() as winner:
                identity(winner)
                winner.exec_driver_sql("SET LOCAL statement_timeout='15s'")
                winner_pid=winner.execute(sa.text("SELECT pg_backend_pid()")).scalar_one()
                result=execute(winner,keys[0])
                require(result["next_epoch"]==epoch and result["active"] is active,"Unexpected winner")
                future=pool.submit(competing)
                loser_pid=pid_queue.get(timeout=5)
                require(loser_pid!=winner_pid,"Expected independent PostgreSQL connections")
                deadline=time.monotonic()+5
                blocked=False
                with engine.connect() as observer:
                    identity(observer)
                    while time.monotonic()<deadline:
                        blocked=observer.execute(sa.text("SELECT :winner = ANY(pg_blocking_pids(:loser))"),
                                                 {"winner":winner_pid,"loser":loser_pid}).scalar_one()
                        if blocked:break
                        time.sleep(.05)
                require(blocked,"No observed database lock contention")
            # Winner commits before blocked competing transaction can proceed.
            require(future.result(timeout=20)=="STALE_EPOCH","Competing transition not denied")
        with engine.connect() as c:
            identity(c)
            current=c.execute(sa.text("SELECT e.epoch,u.active,e.last_request_id FROM forest_identity_epochs e JOIN users u ON u.id=e.user_id WHERE u.id=:id"),{"id":target}).one()
            require(tuple(current)==(epoch,active,keys[0]),"Unexpected committed identity state")
            receipts=c.execute(sa.text("SELECT request_id FROM forest_identity_receipts WHERE request_id IN (:first,:second)"),{"first":keys[0],"second":keys[1]}).scalars().all()
            require(receipts==[keys[0]],"Expected exactly one competing receipt")
    with RestrictedSessionLab(engine) as sessions:
        old_token=sessions.token(0)
        sessions.qualify_initial(old_token)
        race(revoke,1,False)
        sessions.check(old_token,None)
        sessions.check(sessions.token(1),None)
        race(react,2,True)
        sessions.check(old_token,None)
        sessions.check(sessions.token(2),2)
    with engine.connect() as c:
        identity(c)
        for table,expected in (("receipts",3),("epochs",1),("bindings",1)):
            require(c.execute(sa.text("SELECT count(*) FROM forest_identity_"+table)).scalar_one()==expected,"Unexpected identity ledger")
    # Leave a genuinely executed revoked account for the immediately following
    # disposable backup/restore step, not a hand-written receipt or active flag.
    writer_report=qualify_restricted_write(engine,final_revoke,final_authority)
    with engine.begin() as c:
        identity(c)
        require(c.execute(sa.text("UPDATE forest_identity_proofs SET revoked=true WHERE request_id=:id RETURNING request_id"),
                          {"id":react[0]}).scalar_one()==react[0],"Proof revocation fixture failed")
        require(c.execute(sa.text("UPDATE forest_identity_authorities SET active=false WHERE id=:id RETURNING id"),
                          {"id":final_authority}).scalar_one()==final_authority,"Delegation revocation fixture failed")
    return dict(independent_transaction_races=2,observed_lock_waits=2,stale_epoch_denials=2,
                race_receipts=3,race_final_epoch=2,committed_receipts=4,final_epoch=3,final_active=False,synthetic=True,production_authorized=False,
                disposable_volume_required=True,production_token_issued=False,
                restricted_login_verified=True,restricted_login_denials=22,identity_lock_conflicts=2,
                signed_session_checks=5,**writer_report)


if __name__=="__main__":print(json.dumps(run(),sort_keys=True))
