import subprocess
import pytest
from app import specialist_qualification as qualification


@pytest.mark.parametrize('case',tuple(qualification.CASES))
def test_offline_qualification_never_calls_provider(case,monkeypatch):
    monkeypatch.setattr(qualification.subprocess,'run',lambda *a,**k:pytest.fail('Unexpected child'))
    result=qualification.run_case(case)
    assert result['status']=='OFFLINE_BASELINE'
    assert result['elapsed_ms'] is None
    assert 'SCIENTIFIC_METHOD_NOT_APPROVED' in result['mandatory_review_codes']


def test_live_client_deadline_is_bounded(monkeypatch):
    def timeout(args,**kwargs):
        assert kwargs['timeout']==5 and kwargs['env']=={}
        raise subprocess.TimeoutExpired(args,5)
    monkeypatch.setattr(qualification.subprocess,'run',timeout)
    result=qualification.run_case('empty',live=True)
    assert result['status']=='CLIENT_DEADLINE_EXCEEDED'
    assert result['elapsed_ms']>=0
    assert 'SCIENTIFIC_METHOD_NOT_APPROVED' in result['mandatory_review_codes']
