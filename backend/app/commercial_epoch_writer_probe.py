"""Native epoch-bound variants of existing synthetic write routines.

Reuse the exact original SQL body; add a required session epoch and expiry
check immediately before its first mutation. Actor row locks in the original
routine serialize with canonical lifecycle transitions (which lock users
before updating epochs). The definer has SELECT only on epoch records.
No production grants or application adapter changes.
"""
import time
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from .db_security_probe import identity,require,scalar,expect_sqlstate

GUARD="""    IF p_epoch IS NULL OR p_exp IS NULL OR p_epoch NOT BETWEEN 0 AND 2147483647
       OR p_exp<=extract(epoch FROM clock_timestamp())
       OR NOT EXISTS(SELECT 1 FROM public.commercial_identity_epochs e WHERE e.user_id=actor AND e.epoch=p_epoch)
       THEN RAISE EXCEPTION 'Current identity epoch required' USING ERRCODE='42501'; END IF;
"""

def qualify(owner,engine,*,ddl,fn,definer,role,actor,signature,mutation,args,params,expected):
    base_sig=",".join("text" for _ in signature.split(","))
    variant=fn+"_epoch"
    full_sig=base_sig+",bigint,bigint"
    old=f"CREATE FUNCTION public.{fn}({signature})"
    require(ddl.count(old)==1 and ddl.count(mutation)==1,"Unexpected routine shape")
    require("FOR SHARE OF u,o;" in ddl,"Existing actor lock required")
    candidate=ddl.replace(old,f"CREATE FUNCTION public.{variant}({signature},p_epoch bigint,p_exp bigint)",1)
    candidate=candidate.replace(mutation,GUARD+mutation,1)
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regprocedure(:f) IS NULL",{"f":f"public.{variant}({full_sig})"}),"Variant exists")
        require(scalar(c,"SELECT count(*) FROM public.commercial_identity_epochs WHERE user_id=:id",{"id":actor})==0,"Epoch fixture exists")
        c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,3)"),{"id":actor})
        c.exec_driver_sql(f"GRANT SELECT ON public.commercial_identity_epochs TO {definer}")
        c.exec_driver_sql(candidate)
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION public.{variant}({full_sig}) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {definer}")
        c.exec_driver_sql(f"ALTER FUNCTION public.{variant}({full_sig}) OWNER TO {definer}")
        c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {definer}")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{variant}({full_sig}) TO {role}")
    statement=text(f"SELECT public.{variant}({args},:epoch,:expires)")
    def denied(c,epoch,expires):
        sp=c.begin_nested()
        try:
            c.execute(statement,{**params,"epoch":epoch,"expires":expires})
        except DBAPIError as exc:
            sp.rollback()
            require(getattr(exc.orig,"sqlstate",None)=="42501","Unexpected epoch denial")
        else:
            sp.rollback()
            raise RuntimeError("Epoch denial failed")
    def valid_rollback(epoch):
        with engine.connect() as c:
            tx=c.begin()
            try:
                require(c.execute(statement,{**params,"epoch":epoch,"expires":int(time.time())+120}).scalar_one()==expected,"Epoch-bound operation failed")
            finally:
                tx.rollback()
    checks=0
    try:
        with engine.begin() as c:
            for sql in ("SELECT * FROM public.commercial_identity_epochs",
                        "UPDATE public.commercial_identity_epochs SET epoch=0 WHERE false"):
                expect_sqlstate(c,sql,"42501");checks+=1
            for epoch,expiry in ((2,int(time.time())+120),(4,int(time.time())+120),(None,int(time.time())+120),(3,1),(3,None)):
                denied(c,epoch,expiry);checks+=1
        valid_rollback(3);checks+=1
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=4 WHERE user_id=:id"),{"id":actor})
        with engine.begin() as c:
            denied(c,3,int(time.time())+120);checks+=1
        valid_rollback(4);checks+=1
        return checks
    finally:
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"DROP FUNCTION public.{variant}({full_sig})")
            c.exec_driver_sql(f"REVOKE SELECT ON public.commercial_identity_epochs FROM {definer}")
            c.execute(text("DELETE FROM public.commercial_identity_epochs WHERE user_id=:id"),{"id":actor})
