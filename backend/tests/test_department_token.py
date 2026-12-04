"""Offline verification contract and fail-closed process configuration tests."""
import os
import subprocess
import sys
import time
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.department_token import ISSUER,AUDIENCE,DOSSIER_AUDIENCE,KEY_ID,public_key,verify

@pytest.fixture
def material():
    signer=Ed25519PrivateKey.generate()
    key=public_key(signer.public_key().public_bytes_raw().hex())
    now=int(time.time())
    claims=dict(sub='field',org='synthetic-lab',role='FOREST_FIELD',
                iat=now-1,exp=now+299,iss=ISSUER,aud=AUDIENCE)
    return signer,key,claims

def sign(signer,claims,**headers):
    return jwt.encode(claims,signer,algorithm='EdDSA',headers={'kid':KEY_ID,**headers})

@pytest.mark.parametrize('audience',[AUDIENCE,DOSSIER_AUDIENCE])
def test_exact_audience(material,audience):
    signer,key,claims=material
    claims['aud']=audience
    assert verify(sign(signer,claims),key,audience=audience)==claims
    with pytest.raises(jwt.InvalidAudienceError):
        verify(sign(signer,claims),key,audience=DOSSIER_AUDIENCE if audience==AUDIENCE else AUDIENCE)

@pytest.mark.parametrize('change',[
    {'iss':'other'},{'aud':['aranya-department-read-fixture']},
    {'sub':None},{'iat':True},{'exp':False},
])
def test_invalid_claim(material,change):
    signer,key,claims=material
    with pytest.raises((jwt.InvalidTokenError,ValueError,TypeError)):
        verify(sign(signer,{**claims,**change}),key)

@pytest.mark.parametrize('claim',['sub','org','role','iat','exp','iss','aud'])
def test_required_claim(material,claim):
    signer,key,claims=material
    del claims[claim]
    with pytest.raises(jwt.InvalidTokenError):
        verify(sign(signer,claims),key)

@pytest.mark.parametrize('offset,lifetime',[(60,120),(-301,300),(-1,301),(-1,0)])
def test_temporal_boundary(material,offset,lifetime):
    signer,key,claims=material
    claims['iat']=int(time.time())+offset
    claims['exp']=claims['iat']+lifetime
    with pytest.raises((jwt.InvalidTokenError,ValueError)):
        verify(sign(signer,claims),key)

@pytest.mark.parametrize('headers',[{'kid':'unknown'},{'jku':'https://example.invalid/keys'},{'typ':'other'},{'crit':['custom']}])
def test_closed_header_contract(material,headers):
    signer,key,claims=material
    token=sign(signer,claims,**headers)
    # PyJWT may reject unsupported critical headers before our closed header check.
    with pytest.raises((jwt.InvalidTokenError,ValueError)):
        verify(token,key)

def test_key_replacement_and_algorithm_confusion(material):
    signer,key,claims=material
    other=Ed25519PrivateKey.generate()
    with pytest.raises(jwt.InvalidSignatureError):
        verify(sign(other,claims),key)
    with pytest.raises(ValueError):
        verify(jwt.encode(claims,signer.public_key().public_bytes_raw(),algorithm='HS256',
                          headers={'kid':KEY_ID}),key)

@pytest.mark.parametrize('value',[None,'','A'*64,'0'*63,'g'*64])
def test_reject_invalid_key_encoding(value):
    with pytest.raises(RuntimeError):
        public_key(value)

@pytest.mark.parametrize('token',[None,'','x'*8193])
def test_bounded_token(token,material):
    with pytest.raises(ValueError):
        verify(token,material[1])

@pytest.mark.parametrize('profile',['READ','DOSSIER'])
def test_process_verifier_cannot_sign(profile,material):
    env={k:v for k,v in os.environ.items() if not k.startswith('ARANYA_')}
    env.update(ARANYA_ENV='test',ARANYA_SIMULATION='true')
    env['ARANYA_REDUCED_'+profile+'_FIXTURE']='true'
    env['ARANYA_SYNTHETIC_'+profile+'_VERIFY_KEY']=material[0].public_key().public_bytes_raw().hex()
    code="""from app.auth import Principal,Role,issue_token
try:
    issue_token(Principal('field','synthetic-lab',Role.FOREST_FIELD))
except RuntimeError:
    pass
else:
    raise SystemExit(2)
"""
    result=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,timeout=10)
    assert result.returncode==0

@pytest.mark.parametrize('change',[
    {'ARANYA_JWT_SECRET':'synthetic-shared-secret'},
    {'ARANYA_ENV':'production'},
    {'ARANYA_ENV':'staging'},
    {'ARANYA_SIMULATION':'false'},
    {'ARANYA_REDUCED_READ_FIXTURE':'false'},
    {'ARANYA_REDUCED_DOSSIER_FIXTURE':'true'},
    {'ARANYA_SYNTHETIC_DOSSIER_VERIFY_KEY':'0'*64},
])
def test_process_rejects_conflicting_configuration(change,material):
    env={k:v for k,v in os.environ.items() if not k.startswith('ARANYA_')}
    env.update(ARANYA_ENV='test',ARANYA_SIMULATION='true',ARANYA_REDUCED_READ_FIXTURE='true',
        ARANYA_SYNTHETIC_READ_VERIFY_KEY=material[0].public_key().public_bytes_raw().hex())
    env.update(change)
    result=subprocess.run([sys.executable,'-c','import app.auth'],env=env,capture_output=True,timeout=10)
    assert result.returncode!=0 and b'RuntimeError' in result.stderr


@pytest.mark.parametrize('profile',['READ','DOSSIER'])
@pytest.mark.parametrize('secret',[None,'synthetic-shared-secret'])
def test_fixture_cannot_fall_back_to_symmetric_signing(profile,secret):
    env={k:v for k,v in os.environ.items() if not k.startswith('ARANYA_')}
    env.update(ARANYA_ENV='test',ARANYA_SIMULATION='true')
    env['ARANYA_REDUCED_'+profile+'_FIXTURE']='true'
    if secret is not None:
        env['ARANYA_JWT_SECRET']=secret
    result=subprocess.run([sys.executable,'-c','import app.auth'],env=env,capture_output=True,timeout=10)
    assert result.returncode!=0
    assert b'Restricted fixture requires its public verification key' in result.stderr


@pytest.mark.parametrize('audience',[AUDIENCE,DOSSIER_AUDIENCE])
def test_rollover_and_retirement(material,audience):
    import json
    from app.department_token import NEXT_KEY_ID,verification_keys
    old,_,claims=material
    new=Ed25519PrivateKey.generate()
    claims['aud']=audience
    pub=lambda k:k.public_key().public_bytes_raw().hex()
    old_token=sign(old,claims)
    new_token=sign(new,claims,kid=NEXT_KEY_ID)
    before=verification_keys(pub(old))
    overlap=verification_keys(json.dumps({KEY_ID:pub(old),NEXT_KEY_ID:pub(new)}))
    after=verification_keys(json.dumps({NEXT_KEY_ID:pub(new)}))
    assert verify(old_token,before,audience=audience)==claims
    with pytest.raises(ValueError):
        verify(new_token,before,audience=audience)
    for token in (old_token,new_token):
        assert verify(token,overlap,audience=audience)==claims
    assert verify(new_token,after,audience=audience)==claims
    with pytest.raises(ValueError):
        verify(old_token,after,audience=audience)
    with pytest.raises(jwt.InvalidSignatureError):
        verify(sign(old,claims,kid=NEXT_KEY_ID),overlap,audience=audience)
    with pytest.raises(TypeError):
        overlap.keys[KEY_ID]=after.keys[NEXT_KEY_ID]

@pytest.mark.parametrize('raw',[
    '{}',
    '{"unknown":"'+('a'*64)+'"}',
    '{"synthetic-ed25519-v1":"'+('a'*64)+'","synthetic-ed25519-v1":"'+('b'*64)+'"}',
    '{"synthetic-ed25519-v1":"'+('a'*64)+'","synthetic-ed25519-v2":"'+('a'*64)+'"}',
    '{"synthetic-ed25519-v1":null}',
    '{"synthetic-ed25519-v1":{"nested":true}}',
    'x'*513,
    '{"synthetic-ed25519-v1":"'+('a'*63)+'"}',
])
def test_invalid_trust_snapshot(raw):
    from app.department_token import verification_keys
    with pytest.raises(RuntimeError):
        verification_keys(raw)

@pytest.mark.parametrize('profile',['READ','DOSSIER'])
def test_process_restarted_verifier_rejects_retired_key(profile,material):
    import json
    from app.department_token import NEXT_KEY_ID
    old,_,claims=material
    new=Ed25519PrivateKey.generate()
    claims['aud']=AUDIENCE if profile=='READ' else DOSSIER_AUDIENCE
    pub=lambda k:k.public_key().public_bytes_raw().hex()
    tokens=[sign(old,claims),sign(new,claims,kid=NEXT_KEY_ID)]
    env={k:v for k,v in os.environ.items() if not k.startswith('ARANYA_')}
    env.update(ARANYA_ENV='test',ARANYA_SIMULATION='true')
    env['ARANYA_REDUCED_'+profile+'_FIXTURE']='true'
    code="""import json,sys
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app.auth import current_forest_principal
accepted=[]
for token in json.load(sys.stdin):
    try:
        p=current_forest_principal(HTTPAuthorizationCredentials(scheme='Bearer',credentials=token))
        assert p.user_id=='field'
        accepted.append(True)
    except HTTPException as e:
        assert e.status_code==401
        accepted.append(False)
print(json.dumps(accepted))
"""
    for keys,expected in [({KEY_ID:pub(old)},[True,False]),
                          ({KEY_ID:pub(old),NEXT_KEY_ID:pub(new)},[True,True]),
                          ({NEXT_KEY_ID:pub(new)},[False,True])]:
        env['ARANYA_SYNTHETIC_'+profile+'_VERIFY_KEY']=json.dumps(keys)
        result=subprocess.run([sys.executable,'-c',code],env=env,input=json.dumps(tokens),
                              text=True,capture_output=True,timeout=10)
        assert result.returncode==0
        assert json.loads(result.stdout)==expected
