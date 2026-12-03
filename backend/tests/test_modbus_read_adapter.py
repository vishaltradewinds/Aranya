from datetime import datetime, timezone
from struct import pack
import pytest
from app.modbus_read_adapter import ReadContext, crc16, decode_rtu, decode_tcp, synthetic_register_source

CTX=ReadContext(1,4,0,4)
PDU=bytes.fromhex('0408fff401c2007b000c')
RTU=bytes([1])+PDU
RTU+=crc16(RTU).to_bytes(2,'little')
TCP=pack('>HHHB',123,0,len(PDU)+1,1)+PDU


def test_crc_known_vector():
    assert crc16(b'123456789')==0x4b37


def test_read_responses_and_provenance():
    assert decode_rtu(RTU,CTX)==decode_tcp(TCP,CTX,123)==(65524,450,123,12)
    for transport,response,tx in [('RTU',RTU,None),('TCP',TCP,123)]:
        source=synthetic_register_source(response,CTX,transport=transport,transaction_id=tx,
            profile='SYNTHETIC-WX-1',run='modbus-proof',sequence=1,
            observed_at=datetime(2026,1,1,tzinfo=timezone.utc),quality='SUSPECT')
        frame=source.read('modbus-proof')[0]
        assert frame.register_evidence.registers==(65524,450,123,12)
        assert frame.measurements[0].value==-1.2
        assert frame.observation() is None


@pytest.mark.parametrize('ctx',[(0,4,0,4),(1,6,0,1),(1,4,65535,2),(1,4,0,126),(True,4,0,4)])
def test_invalid_context(ctx):
    with pytest.raises(ValueError): ReadContext(*ctx)


@pytest.mark.parametrize('response',[RTU[:-1],RTU[:-1]+bytes([RTU[-1]^1]),bytes([2])+RTU[1:]])
def test_rtu_rejects_corrupt_response(response):
    with pytest.raises(ValueError): decode_rtu(response,CTX)


@pytest.mark.parametrize('response,tx',[(TCP,124),(TCP[:-1],123),(TCP[:2]+bytes([0,1])+TCP[4:],123),(TCP[:6]+bytes([2])+TCP[7:],123)])
def test_tcp_rejects_wrong_response(response,tx):
    with pytest.raises(ValueError): decode_tcp(response,CTX,tx)


def test_exception_response_and_unqualified_mapping():
    data=bytes([1,0x84,2]);data+=crc16(data).to_bytes(2,'little')
    with pytest.raises(ValueError): decode_rtu(data,CTX)
    with pytest.raises(ValueError):
        synthetic_register_source(RTU,ReadContext(1,4,1,4),transport='RTU',profile='SYNTHETIC-WX-1',
            run='modbus-proof',sequence=1,observed_at=datetime.now(timezone.utc),quality='SUSPECT')
