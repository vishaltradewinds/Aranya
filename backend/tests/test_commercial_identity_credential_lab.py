"""Qualification only: independent provider and issuer, single-use challenge."""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import time,jwt,pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.commercial_identity_credential_lab import ExchangeLab,CurrentAccount,PROVIDER_ISSUER,PROVIDER_AUDIENCE,PROVIDER_KID
from app.commercial_identity_token import verify,verification_keys

@pytest.fixture
def lab():
    now=int(time.time())
    provider=Ed25519PrivateKey.generate()
    signer=Ed25519PrivateKey.generate()
    account=CurrentAccount("enrolled-user","org","FPO",True,1,"a"*64,"COMMERCIAL",True)
    state={"account":account,"now":now}
    exchange=ExchangeLab(provider.public_key(),signer,lambda subject,binding:state["account"] if subject=="opaque-subject" and binding=="a"*64 else None,clock=lambda:state["now"],capacity=2)
    def proof(challenge_nonce,key=None,header=None,**changes):
        claims=dict(iss=PROVIDER_ISSUER,aud=PROVIDER_AUDIENCE,sub="opaque-subject",binding="a"*64,nonce=challenge_nonce,iat=now,exp=now+120,purpose="SESSION_EXCHANGE")
        claims.update(changes)
        return jwt.encode(claims,key or provider,algorithm="EdDSA",headers=header or {"kid":PROVIDER_KID})
    return exchange,proof,state,signer,provider

def test_valid_claims_and_replay(lab):
    exchange,proof,state,signer,_=lab
    nonce=exchange.challenge()["nonce"]
    assertion=proof(nonce)
    result=exchange.exchange(assertion)
    claims=verify(result["access_token"],verification_keys(signer.public_key().public_bytes_raw().hex()))
    assert (claims["sub"],claims["org"],claims["role"],claims["epoch"])==("enrolled-user","org","FPO",1)
    assert result["production_authorized"] is False
    with pytest.raises(ValueError):exchange.exchange(assertion)

@pytest.mark.parametrize("changes",[{"iss":"foreign"},{"aud":"foreign"},{"purpose":"ENROLLMENT"},{"binding":"b"*64},{"sub":"other"},{"epoch":1},{"role":"ADMIN"},{"exp":1},{"iat":1},{"iat":True},{"nonce":"b"*64}])
def test_assertion_rejected(lab,changes):
    exchange,proof,*_=lab
    nonce=exchange.challenge()["nonce"]
    with pytest.raises((ValueError,jwt.InvalidTokenError)):exchange.exchange(proof(nonce,**changes))

def test_wrong_signer_and_key_id(lab):
    exchange,proof,_,signer,_=lab
    nonce=exchange.challenge()["nonce"]
    for assertion in (proof(nonce,key=signer),proof(nonce,header={"kid":"other"})):
        with pytest.raises((ValueError,jwt.InvalidTokenError)):exchange.exchange(assertion)

@pytest.mark.parametrize("change",[{"active":False},{"proof_current":False},{"domain":"FOREST_DEPARTMENT"},{"role":"ADMIN"},{"role":"COMPLIANCE"},{"identity_binding":"b"*64},{"epoch":-1},{"epoch":True}])
def test_account_state_denial(lab,change):
    exchange,proof,state,*_=lab
    state["account"]=replace(state["account"],**change)
    with pytest.raises(ValueError):exchange.exchange(proof(exchange.challenge()["nonce"]))

def test_concurrent_single_use(lab):
    exchange,proof,*_=lab
    assertion=proof(exchange.challenge()["nonce"])
    def submit():
        try:exchange.exchange(assertion);return "issued"
        except ValueError:return "denied"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _:submit(),range(2)))==["denied","issued"]

def test_capacity_expiry_and_key_separation(lab):
    exchange,proof,state,signer,provider=lab
    nonce=exchange.challenge()["nonce"];exchange.challenge()
    with pytest.raises(ValueError):exchange.challenge()
    state["now"]+=120
    with pytest.raises(ValueError):exchange.exchange(proof(nonce))
    assert exchange.challenge()["nonce"]!=nonce
    with pytest.raises(ValueError):ExchangeLab(provider.public_key(),provider,lambda *_:None)

def test_lookup_failure_no_token(lab):
    exchange,proof,state,*_=lab
    nonce=exchange.challenge()["nonce"]
    account=state["account"];state["account"]=None
    with pytest.raises(ValueError):exchange.exchange(proof(nonce))
    state["account"]=account
    assert exchange.exchange(proof(nonce))["access_token"]
