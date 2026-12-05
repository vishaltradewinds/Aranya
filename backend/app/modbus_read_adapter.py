"""Offline Modbus read-response validation for synthetic adapter qualification.

No network/serial I/O, writes, OEM address assumptions or field activation.
The request context must come from a separately qualified read profile.
"""
from dataclasses import dataclass
from struct import unpack


@dataclass(frozen=True)
class ReadContext:
    unit: int
    function: int
    address: int
    count: int

    def __post_init__(self):
        if any(type(v) is not int for v in (self.unit,self.function,self.address,self.count)):
            raise ValueError('Integer read context required')
        if not (1<=self.unit<=247 and self.function in (3,4) and
                0<=self.address<=65535 and 1<=self.count<=125 and self.address+self.count<=65536):
            raise ValueError('Unsupported read context')


def crc16(data):
    crc=0xffff
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc=(crc>>1)^0xa001 if crc&1 else crc>>1
    return crc


def decode_pdu(pdu, context):
    if not isinstance(context,ReadContext) or type(pdu) is not bytes:
        raise ValueError('Invalid response context')
    if len(pdu)==2 and pdu[0]==(context.function|0x80):
        raise ValueError('Device exception response; no sample')
    if len(pdu)!=2+2*context.count or pdu[0]!=context.function or pdu[1]!=2*context.count:
        raise ValueError('Unexpected read response')
    return unpack('>'+str(context.count)+'H',pdu[2:])


def decode_rtu(response, context):
    if not isinstance(context,ReadContext) or type(response) is not bytes or not 5<=len(response)<=255:
        raise ValueError('Invalid RTU response')
    if response[0]!=context.unit or crc16(response[:-2])!=int.from_bytes(response[-2:],'little'):
        raise ValueError('RTU unit or checksum mismatch')
    return decode_pdu(response[1:-2],context)


def decode_tcp(response, context, transaction_id):
    if not isinstance(context,ReadContext) or type(transaction_id) is not int or not 0<=transaction_id<=65535:
        raise ValueError('Invalid TCP read context')
    if type(response) is not bytes or not 9<=len(response)<=259:
        raise ValueError('Invalid TCP response')
    tx,protocol,length,unit=unpack('>HHHB',response[:7])
    if tx!=transaction_id or protocol!=0 or length!=len(response)-6 or unit!=context.unit:
        raise ValueError('TCP response identity mismatch')
    return decode_pdu(response[7:],context)


def synthetic_register_source(response, context, *, transport, profile, run, sequence, observed_at, quality, transaction_id=None):
    """Decode a captured fictional response into the existing signed frame source.

    Address/function mapping here is intentionally fictional; never use as an
    OEM profile or authorization to poll physical equipment.
    """
    from .register_adapter import RegisterSource
    expected={'SYNTHETIC-WX-1':(4,0,4),'SYNTHETIC-AIR-1':(4,0,2)}
    if not isinstance(context,ReadContext) or expected.get(profile)!=(context.function,context.address,context.count):
        raise ValueError('Unqualified synthetic register mapping')
    if transport=='RTU' and transaction_id is None:
        registers=decode_rtu(response,context)
    elif transport=='TCP':
        registers=decode_tcp(response,context,transaction_id)
    else:
        raise ValueError('Unsupported transport')
    return RegisterSource(profile=profile,registers=registers,run=run,sequence=sequence,
                          observed_at=observed_at,quality=quality,include_source=True)
