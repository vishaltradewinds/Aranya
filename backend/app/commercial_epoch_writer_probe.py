"""Native epoch-bound variants of existing synthetic write routines.

Reuse the exact original SQL body; add a required session epoch and expiry
check immediately before its first mutation. Actor row locks in the original
routine serialize with canonical lifecycle transitions (which lock users
before updating epochs). The definer has SELECT only on epoch records.
No production grants or application adapter changes.
"""
import time
from secrets import token_hex
from sqlalchemy import text,create_engine
from sqlalchemy.pool import NullPool
from .schema_readiness import check_runtime_role
from sqlalchemy.exc import DBAPIError
from .db_security_probe import identity,require,scalar,expect_sqlstate

GUARD="""    IF p_epoch IS NULL OR p_exp IS NULL OR p_epoch NOT BETWEEN 0 AND 2147483647
       OR p_exp<=extract(epoch FROM clock_timestamp())
       OR NOT EXISTS(SELECT 1 FROM public.commercial_identity_epochs e WHERE e.user_id=actor AND e.epoch=p_epoch)
       THEN RAISE EXCEPTION 'Current identity epoch required' USING ERRCODE='42501'; END IF;
"""

def qualify(owner,engine,*,ddl,fn,definer,role,actor,signature,mutation,args,params,expected,commit_params=None,application_params=None,browser_callback=None):
    base_sig=",".join("text" for _ in signature.split(","))
    variant=fn+"_epoch"
    epoch_role=role+"_epoch"
    password=token_hex(32)
    full_sig=base_sig+",bigint,bigint"
    old=f"CREATE FUNCTION public.{fn}({signature})"
    require(ddl.count(old)==1 and ddl.count(mutation)==1,"Unexpected routine shape")
    require("FOR SHARE OF u,o;" in ddl,"Existing actor lock required")
    candidate=ddl.replace(old,f"CREATE FUNCTION public.{variant}({signature},p_epoch bigint,p_exp bigint)",1)
    candidate=candidate.replace(mutation,GUARD+mutation,1)
    require(candidate.count("'"+role+"'")==1,"Unexpected actor mapping")
    candidate=candidate.replace("'"+role+"'","'"+epoch_role+"'",1)
    with owner.begin() as c:
        identity(c)
        require(scalar(c,"SELECT to_regprocedure(:f) IS NULL",{"f":f"public.{variant}({full_sig})"}),"Variant exists")
        require(scalar(c,"SELECT count(*) FROM public.commercial_identity_epochs WHERE user_id=:id",{"id":actor})==0,"Epoch fixture exists")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":epoch_role})==0,"Epoch login exists")
        c.exec_driver_sql(f"CREATE ROLE {epoch_role} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {epoch_role}")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {epoch_role}")
        c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,3)"),{"id":actor})
        c.exec_driver_sql(f"GRANT SELECT ON public.commercial_identity_epochs TO {definer}")
        c.exec_driver_sql(candidate)
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION public.{variant}({full_sig}) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {definer}")
        c.exec_driver_sql(f"ALTER FUNCTION public.{variant}({full_sig}) OWNER TO {definer}")
        c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {definer}")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION public.{variant}({full_sig}) TO {epoch_role}")
    epoch_engine=create_engine(engine.url.set(username=epoch_role,password=password),poolclass=NullPool,hide_parameters=True)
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
        with epoch_engine.connect() as c:
            tx=c.begin()
            try:
                require(c.execute(statement,{**params,"epoch":epoch,"expires":int(time.time())+120}).scalar_one()==expected,"Epoch-bound operation failed")
            finally:
                tx.rollback()
    checks=0
    try:
        with epoch_engine.begin() as c:
            check_runtime_role(c)
            require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==("aranya_lab",epoch_role,epoch_role),"Wrong epoch login")
            checks+=1
            for sql in (f"SELECT public.{fn}("+",".join("NULL::text" for _ in signature.split(","))+")",
                        f"SET ROLE {role}", f"SET ROLE {definer}",
                        "SELECT * FROM public.commercial_identity_epochs",
                        "UPDATE public.commercial_identity_epochs SET epoch=0 WHERE false"):
                expect_sqlstate(c,sql,"42501");checks+=1
            for epoch,expiry in ((2,int(time.time())+120),(4,int(time.time())+120),(None,int(time.time())+120),(3,1),(3,None)):
                denied(c,epoch,expiry);checks+=1
        with engine.begin() as c:
            expect_sqlstate(c,f"SELECT public.{variant}("+",".join("NULL::text" for _ in signature.split(","))+",3::bigint,2147483647::bigint)","42501");checks+=1
        valid_rollback(3);checks+=1
        with owner.begin() as c:
            identity(c)
            c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=4 WHERE user_id=:id"),{"id":actor})
        with epoch_engine.begin() as c:
            denied(c,3,int(time.time())+120);checks+=1
        valid_rollback(4);checks+=1
        from .commercial_epoch_http_lab import qualify_http
        http_checks=qualify_http(epoch_engine,params,expected)
        print({"epoch_http_rollback_checks":http_checks,"production_authorized":False})
        if commit_params is not None:
            from .commercial_epoch_http_lab import qualify_commit
            commit_checks=qualify_commit(owner,epoch_engine,commit_params,expected)
            print({"epoch_http_commit_checks":commit_checks,"production_authorized":False})
        if application_params is not None:
            from .commercial_epoch_application_write_probe import qualify_application
            app_checks=qualify_application(owner,epoch_engine,password,application_params,expected)
            print({"epoch_application_write_checks":app_checks,"production_authorized":False})
        if browser_callback is not None:
            browser_callback(owner,epoch_engine,password)
        return checks
    finally:
        epoch_engine.dispose()
        with owner.begin() as c:
            identity(c)
            c.exec_driver_sql(f"DROP FUNCTION public.{variant}({full_sig})")
            c.exec_driver_sql(f"DROP OWNED BY {epoch_role}")
            c.exec_driver_sql(f"DROP ROLE {epoch_role}")
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":epoch_role})==0,"Epoch login leaked")
            c.exec_driver_sql(f"REVOKE SELECT ON public.commercial_identity_epochs FROM {definer}")
            c.execute(text("DELETE FROM public.commercial_identity_epochs WHERE user_id=:id"),{"id":actor})
