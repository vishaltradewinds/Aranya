"""Offline SmartShunt 500A/50mV battery-monitor response profile.

VE.Direct 3.34 pages 6, 7, 11, 14. Reuse the text block integrity parser.
Reported SOC/TTG are device estimates, not independently verified battery
capacity, state of health, remaining autonomy or a power continuity claim.
"""
from hashlib import sha256
import re
from .vedirect_solar_profile import parse_block,number,SOURCE

PROFILE='VICTRON-SMARTSHUNT-500A-TEXT-FIXTURE/1'
# Conservative project parser bounds, not OEM electrical operating limits.
MEASUREMENTS={'V':('battery_voltage','V',1000,0,1000000),
    'I':('battery_current','A',1000,-1000000,1000000),
    'P':('reported_power','W',1,-1000000000,1000000000),
    'CE':('reported_consumed_charge','Ah',1000,-1000000000,1000000000),
    'SOC':('reported_state_of_charge','%',10,0,1000),
    'TTG':('reported_time_to_go','min',1,-1,1000000000)}
ALARMS={1:'LOW_VOLTAGE',2:'HIGH_VOLTAGE',4:'LOW_SOC',8:'LOW_STARTER_VOLTAGE',
        16:'HIGH_STARTER_VOLTAGE',32:'LOW_TEMPERATURE',64:'HIGH_TEMPERATURE',
        128:'MIDPOINT_VOLTAGE',4096:'SHORT_CIRCUIT',8192:'BMS_LOCKOUT'}
UNAVAILABLE={'CE','SOC','TTG'}

def decode_fixture(*,frame,expected_firmware,expected_serial):
    if (type(expected_firmware) is not str or not re.fullmatch(r'[0-9A-Za-z.-]{1,40}',expected_firmware)
            or type(expected_serial) is not str or not re.fullmatch(r'FIXTURE-[A-Za-z0-9-]{1,40}',expected_serial)):
        raise ValueError('Explicit synthetic identity required')
    fields=parse_block(frame)
    if (fields.get('PID','').upper()!='0XA389' or fields.get('FW')!=expected_firmware
            or fields.get('SER#')!=expected_serial):
        raise ValueError('Fixture identity mismatch')
    items=[]
    for key,(quantity,units,divisor,lower,upper) in MEASUREMENTS.items():
        raw=fields.get(key)
        if raw is None:
            status='MISSING';value=None
        elif raw=='---' and key in UNAVAILABLE:
            status='UNAVAILABLE_UNSYNCHRONISED_OR_DC_MODE';value=None
        else:
            value=number(fields,key,lower,upper)
            if key=='TTG' and value==-1:
                status='DEVICE_REPORTS_NOT_DISCHARGING';value=None
            else:
                status='DECODED_SYNTHETIC';value=value/divisor
        items.append(dict(quantity=quantity,unit=units,value=value,status=status))
    alarm=fields.get('ALARM')
    if alarm not in (None,'ON','OFF'):
        raise ValueError('Invalid alarm state')
    reason=number(fields,'AR',0,4294967295)
    known=sum(ALARMS)
    unknown=None if reason is None else reason&~known
    reasons=[] if reason is None else [label for bit,label in ALARMS.items() if reason&bit]
    review=any(x['status'] not in ('DECODED_SYNTHETIC','DEVICE_REPORTS_NOT_DISCHARGING') for x in items)
    return dict(profile=PROFILE,source=SOURCE,source_revision='3.34',equipment_function='EQ11',
        model='SmartShunt 500A/50mV',declared_firmware=expected_firmware,fixture_serial=expected_serial,
        items=items,reported_alarm_active=None if alarm is None else alarm=='ON',
        reported_alarm_reason_mask=reason,reported_alarm_reasons=reasons,unknown_alarm_bits=unknown,
        review_required=bool(review or alarm!='OFF' or reason!=0),
        ignored_fields=sorted(set(fields)-set(MEASUREMENTS)-{'PID','FW','SER#','ALARM','AR'}),
        response_hex=frame.hex(),response_sha256=sha256(frame).hexdigest(),evidence_basis='SYNTHETIC_RESPONSE',
        device_identity_verified=False,exact_firmware_verified=False,checksum_authenticated=False,
        measurement_freshness_verified=False,monitor_configuration_verified=False,
        battery_state_of_charge_verified=False,battery_state_of_health_verified=False,
        autonomy_verified=False,power_continuity_verified=False,physical_acceptance_verified=False,
        physical_activation_authorized=False)
