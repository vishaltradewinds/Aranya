"""Offline orchestration regression only: never connect to a database.

Stub the PostgreSQL CLIs to verify the real shell's archive handoff, failure
branches and cleanup. Native PostgreSQL qualification remains mandatory.
"""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.forest_identity_restricted_record_lab import routine

SCRIPT=Path(__file__).resolve().parents[2]/"infra/postgres/forest_identity_consent_recovery_acceptance.sh"

STUB=r'''
import os,sys
from pathlib import Path
name=Path(sys.argv[0]).name
args=sys.argv[1:]
root=Path(os.environ["STUB_ROOT"])
mode=os.environ["STUB_MODE"]
state=root/"restored"
with (root/"calls").open("a") as f:f.write(name+"\n")
if name=="pg_dump":
    archive=Path(next(a.split("=",1)[1] for a in args if a.startswith("--file=")))
    (root/"archive").write_text(str(archive))
    if mode!="missing_archive":archive.write_text("synthetic archive, not a database")
elif name=="createdb":
    assert not state.exists()
    state.touch()
elif name=="dropdb":
    assert state.exists()
    state.unlink()
elif name=="pg_restore":
    archive=Path(args[-1])
    assert state.exists() and archive.is_file()
    assert str(archive)==(root/"archive").read_text()
    if mode=="restore_error":sys.exit(7)
elif name=="psql":
    db=args[args.index("-d")+1]
    if "-c" not in args:
        assert db=="aranya_forest_consent_restore"
        assert "DO $consent_restore$" in sys.stdin.read()
        if mode=="guard_failure":sys.exit(8)
        sys.exit(0)
    q=args[args.index("-c")+1]
    if "current_database()" in q:out="aranya_lab:aranya_lab:aranya_lab"
    elif "server_version_num" in q:out="t"
    elif "version_num FROM" in q:out="0033_forest_identity_consent"
    elif "FROM pg_database" in q:out="1" if state.exists() else "0"
    elif "count(*)::text" in q:
        out="1:"+("b" if mode=="manifest_mismatch" and db!="aranya_lab" else "a")*64
    elif "count(*)=1 AND" in q or "count(*)=5 AND" in q:out="t"
    elif "SELECT NOT u.active" in q:out="t"
    elif "count(*)>0" in q:out="t"
    elif "string_agg(action" in q:out="ENROLL:0,REVOKE:1"
    elif "WHERE p.revoked" in q:out="2"
    elif "WHERE NOT d.active" in q:out="1"
    elif "LIKE 'synthetic-fi-root-%'" in q:out="0"
    elif "FROM pg_trigger" in q:out="3"
    elif "SELECT count(*) FROM public.forest_identity_consents" in q or "SELECT count(*) FROM public.forest_identity_receipts" in q:out="4"
    else:raise AssertionError("Unrecognized fixture query")
    print(out)
else:raise AssertionError("Unexpected command")
'''

@pytest.mark.parametrize("stage,table",[
    ("REQUEST","forest_identity_requests"),("APPROVE","forest_identity_approvals")])
def test_recorder_composite_body_avoids_driver_placeholder(stage,table):
    sql=routine(stage)
    assert "%" not in sql
    assert f"DECLARE q public.{table};" in sql
    assert f"INSERT INTO public.{table} SELECT q.*;" in sql
    assert "INSERT INTO public.forest_identity_consents SELECT v.*;" in sql

def test_recovery_shell_parses():
    subprocess.run(["/bin/sh","-n",str(SCRIPT)],check=True)

@pytest.mark.parametrize("mode,success,expect_restore,expect_drop",[
    ("success",True,True,True),
    ("missing_archive",False,False,False),
    ("restore_error",False,True,True),
    ("manifest_mismatch",False,True,True),
    ("guard_failure",False,True,True)])
def test_recovery_archive_handoff_and_cleanup(tmp_path,mode,success,expect_restore,expect_drop):
    bindir=tmp_path/"bin";bindir.mkdir()
    for name in ("psql","pg_dump","createdb","pg_restore","dropdb"):
        f=bindir/name
        f.write_text("#!"+sys.executable+"\n"+STUB)
        f.chmod(0o700)
    env=dict(os.environ,PATH=str(bindir)+os.pathsep+os.environ["PATH"],
        POSTGRES_DB="aranya_lab",POSTGRES_USER="aranya_lab",STUB_ROOT=str(tmp_path),STUB_MODE=mode)
    result=subprocess.run(["/bin/sh",str(SCRIPT)],env=env,capture_output=True,text=True,timeout=45)
    assert (result.returncode==0)==success,result.stderr
    assert ("Authenticated provenance recovery: 11 populated" in result.stdout)==success
    calls=(tmp_path/"calls").read_text().splitlines()
    assert ("pg_restore" in calls)==expect_restore
    assert ("dropdb" in calls)==expect_drop
    assert not (tmp_path/"restored").exists()
    archive=Path((tmp_path/"archive").read_text())
    assert archive.name=="consent.dump" and not archive.parent.exists()
