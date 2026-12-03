"""Bounded local synthetic delivery cache; server receipts remain authoritative."""
import argparse
from contextlib import contextmanager, closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .edge_adapter import FixtureSource
from .virtual_edge import DeviceKey, ReceiptError, prepare_set, validate_receipt, localhost_transport


class QueueError(RuntimeError):
    pass


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def checked_cached_item(body, event_key, scope):
    """Validate cached routing and receipt expectations against the signed bytes.

    This detects malformed or internally inconsistent cache records even when
    their unkeyed checksum was recomputed. It is not signature authentication;
    the MQTT bridge and canonical API remain responsible for that boundary.
    """
    from .virtual_lab import VirtualFrame
    if not isinstance(body,str) or not 1<=len(body)<=8192:
        raise ValueError('Invalid cached envelope size')
    item=json.loads(body)
    if not isinstance(item,dict) or set(item)!={'path','packet','key_id','run','device','sequence','digest','expected'} or encode(item)!=body:
        raise ValueError('Invalid cached envelope')
    packet=item['packet']
    if not isinstance(packet,dict) or set(packet)!={'payload_hex','signature_hex'}:
        raise ValueError('Invalid cached packet')
    raw_hex,sig=packet['payload_hex'],packet['signature_hex']
    if not isinstance(raw_hex,str) or not re.fullmatch(r'[0-9a-f]{2,4096}',raw_hex) or not isinstance(sig,str) or not re.fullmatch(r'[0-9a-f]{128}',sig):
        raise ValueError('Invalid cached packet encoding')
    raw=bytes.fromhex(raw_hex)
    data=json.loads(raw)
    if not isinstance(data,dict) or set(data)!={'organization_id','unit_id','actor_id','set_id','key_id','frame'} or encode(data).encode('ascii')!=raw:
        raise ValueError('Invalid cached payload')
    if (data['organization_id'],data['unit_id'],data['actor_id'],data['set_id'])!=(scope['organization'],scope['unit'],scope['actor'],scope['set_id']):
        raise ValueError('Cached scope mismatch')
    key=data['key_id']
    if not isinstance(key,str) or not re.fullmatch(r'[a-z0-9-]{1,36}',key):
        raise ValueError('Invalid cached key')
    frame=VirtualFrame.model_validate_json(encode(data['frame']))
    if frame.model_dump(mode='json')!=data['frame']:
        raise ValueError('Invalid cached frame')
    expected='OBSERVATION_ONLY' if frame.observation() else 'TELEMETRY_ONLY'
    if (item['key_id'],item['run'],item['device'],item['sequence'],item['digest'],item['expected'],item['path'])!=(
        key,frame.run,frame.device,frame.sequence,sha256(raw).hexdigest(),expected,
        '/api/v1/virtual-lab/units/'+scope['unit']+'/telemetry') or type(item['sequence']) is not int:
        raise ValueError('Cached routing or receipt expectation mismatch')
    if event_key!=encode([key,frame.run,frame.sequence]):
        raise ValueError('Cached event identity mismatch')
    return item


class Outbox:
    def __init__(self, path, *, organization, unit, actor, set_id, capacity=1000):
        if type(capacity) is not int or not 1 <= capacity <= 10000:
            raise ValueError('Invalid queue capacity')
        if (any(not isinstance(v,str) or not 1 <= len(v) <= 40 or v.strip()!=v for v in (organization,unit,actor))
                or not re.fullmatch(r'[A-Za-z0-9_-]+',unit)
                or not isinstance(set_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,36}',set_id)):
            raise ValueError('Invalid queue scope')
        self.path = Path(path)
        self.scope = dict(organization=organization,unit=unit,actor=actor,set_id=set_id)
        self.capacity = capacity
        # Create with restrictive permissions on POSIX; existing paths must be private.
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600) if not self.path.exists() else None
        if fd is not None: os.close(fd)
        if self.path.is_symlink() or not self.path.is_file() or (os.name=='posix' and self.path.stat().st_mode & 0o077):
            raise QueueError('Use a private regular queue file')
        with self.transaction() as db:
            db.execute('CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL)')
            db.execute('''CREATE TABLE IF NOT EXISTS pending (
                id INTEGER PRIMARY KEY, event_key TEXT NOT NULL UNIQUE, body TEXT NOT NULL,
                checksum TEXT NOT NULL, blocked TEXT)''')
            db.execute('''CREATE TABLE IF NOT EXISTS diagnostic_captures (
                run TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence BETWEEN 1 AND 10000),
                body TEXT NOT NULL, checksum TEXT NOT NULL, PRIMARY KEY(run,sequence))''')
            db.execute('''CREATE TABLE IF NOT EXISTS diagnostic_delivery (
                run TEXT NOT NULL, sequence INTEGER NOT NULL,
                gateway_id TEXT NOT NULL, key_id TEXT NOT NULL,
                body TEXT NOT NULL, checksum TEXT NOT NULL,
                receipt TEXT, receipt_checksum TEXT, blocked TEXT,
                PRIMARY KEY(run,sequence), FOREIGN KEY(run,sequence) REFERENCES diagnostic_captures(run,sequence),
                CHECK((receipt IS NULL)=(receipt_checksum IS NULL)))''')
            config = encode({'version':1,'scope':self.scope,'capacity':capacity})
            db.execute('INSERT OR IGNORE INTO metadata VALUES (1,?)',(config,))
            if db.execute('SELECT config FROM metadata WHERE id=1').fetchone()[0]!=config:
                raise QueueError('Queue scope or capacity differs')

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path,timeout=10,isolation_level=None)) as db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('BEGIN IMMEDIATE')
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def stage(self, *, run, keys, source=None):
        items = prepare_set(run=run,keys=keys,source=source,**self.scope)
        with self.transaction() as db:
            for item in items:
                body = encode(item)
                if len(body)>8192: raise QueueError('Envelope exceeds cache limit')
                ident = encode([item['key_id'],item['run'],item['sequence']])
                old = db.execute('SELECT body FROM pending WHERE event_key=?',(ident,)).fetchone()
                if old:
                    if old[0]!=body: raise QueueError('Pending event identity conflict')
                    continue
                if db.execute('SELECT COUNT(*) FROM pending').fetchone()[0]>=self.capacity:
                    raise QueueError('Queue full; no batch staged')
                db.execute('INSERT INTO pending(event_key,body,checksum) VALUES (?,?,?)',
                           (ident,body,sha256(body.encode()).hexdigest()))
        return self.status()

    def status(self):
        with self.transaction() as db:
            count, blocked = db.execute('SELECT COUNT(*),COUNT(blocked) FROM pending').fetchone()
        return {'pending':count,'blocked':blocked,'capacity':self.capacity,'simulated':True}


    def _diagnostic_scope(self):
        return dict(organization_id=self.scope['organization'],unit_id=self.scope['unit'],set_id=self.scope['set_id'])

    def stage_diagnostics(self, *, run, sequence, profiles):
        """Retain synthetic diagnostic capture in the same private SQLite file.

        Separate bounded quota prevents diagnostics from consuming telemetry
        queue slots. Source records are retained even after diagnostic delivery.
        """
        from .edge_oem_capture import capture,MAX_BYTES
        from .oem_interoperability import canonical
        value=capture(**self._diagnostic_scope(),run=run,sequence=sequence,profiles=profiles)
        body=canonical(value)
        if len(body.encode('ascii'))>MAX_BYTES:
            raise QueueError('Diagnostic capture exceeds local limit')
        checksum=sha256(body.encode('ascii')).hexdigest()
        with self.transaction() as db:
            old=db.execute('SELECT body,checksum FROM diagnostic_captures WHERE run=? AND sequence=?',(run,sequence)).fetchone()
            if old is not None:
                if old!=(body,checksum):
                    raise QueueError('Diagnostic capture identity conflict')
            else:
                if db.execute('SELECT COUNT(*) FROM diagnostic_captures').fetchone()[0]>=min(self.capacity,100):
                    raise QueueError('Diagnostic cache full; no record staged')
                db.execute('INSERT INTO diagnostic_captures(run,sequence,body,checksum) VALUES (?,?,?,?)',
                           (run,sequence,body,checksum))
        return self.diagnostic_status()

    def diagnostic_status(self):
        with self.transaction() as db:
            count=db.execute('SELECT COUNT(*) FROM diagnostic_captures').fetchone()[0]
        return dict(retained_diagnostics=count,diagnostic_capacity=min(self.capacity,100),
                    simulated=True,delivery_authorized=False,physical_activation_authorized=False)

    def read_diagnostics(self, *, run, sequence):
        """Recheck identity, checksum and exact fixture before local export."""
        from .edge_oem_capture import verify_capture,MAX_BYTES
        from .oem_interoperability import canonical
        if type(run) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}',run) or type(sequence) is not int or not 1<=sequence<=10000:
            raise ValueError('Invalid diagnostic capture identity')
        with self.transaction() as db:
            row=db.execute('SELECT body,checksum FROM diagnostic_captures WHERE run=? AND sequence=?',(run,sequence)).fetchone()
            if row is None:
                raise QueueError('Diagnostic capture not found')
            body,checksum=row
            try:
                if type(body) is not str or not 1<=len(body)<=MAX_BYTES or not body.isascii() or sha256(body.encode('ascii')).hexdigest()!=checksum:
                    raise ValueError('Invalid diagnostic cache checksum or size')
                value=json.loads(body)
                result=verify_capture(value,**self._diagnostic_scope())
                if canonical(result)!=body or result['scope']['run']!=run or result['sequence']!=sequence:
                    raise ValueError('Diagnostic cache identity mismatch')
            except (ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError):
                raise QueueError('Diagnostic cache integrity failure') from None
        return result

    def sign_diagnostics(self, *, run, sequence, gateway_id, key_id, private_key):
        """Export a signed diagnostic envelope; retain the original cache record.

        The caller supplies the signing key. This method never persists the
        private key, contacts a recipient, or claims current gateway authority.
        """
        from .signed_oem_diagnostics import sign_capture
        record=self.read_diagnostics(run=run,sequence=sequence)
        return sign_capture(record,**self._diagnostic_scope(),actor_id=self.scope['actor'],
            gateway_id=gateway_id,key_id=key_id,private_key=private_key)

    def stage_diagnostic_delivery(self, *, run, sequence, gateway_id, key_id, private_key):
        """Persist exact signed bytes before any delivery attempt."""
        from .diagnostic_delivery import checked_packet,MAX_ENVELOPE
        from .oem_interoperability import canonical
        record=self.read_diagnostics(run=run,sequence=sequence)
        packet=self.sign_diagnostics(run=run,sequence=sequence,gateway_id=gateway_id,key_id=key_id,private_key=private_key)
        checked_packet(packet,scope=self.scope,gateway_id=gateway_id,key_id=key_id,
            public_key=private_key.public_key(),source=record)
        body=canonical(packet)
        if len(body)>MAX_ENVELOPE:raise QueueError('Diagnostic envelope too large')
        checksum=sha256(body.encode('ascii')).hexdigest()
        with self.transaction() as db:
            old=db.execute('SELECT gateway_id,key_id,body,checksum FROM diagnostic_delivery WHERE run=? AND sequence=?',(run,sequence)).fetchone()
            if old is not None:
                if old!=(gateway_id,key_id,body,checksum):raise QueueError('Diagnostic delivery identity conflict')
            else:
                db.execute('INSERT INTO diagnostic_delivery(run,sequence,gateway_id,key_id,body,checksum) VALUES (?,?,?,?,?,?)',
                    (run,sequence,gateway_id,key_id,body,checksum))
        return self.diagnostic_delivery_status()

    def diagnostic_delivery_status(self):
        """Local counts only; not a fresh server authority check."""
        with self.transaction() as db:
            count,ack,blocked=db.execute('SELECT count(*),count(CASE WHEN blocked IS NULL THEN receipt END),count(blocked) FROM diagnostic_delivery').fetchone()
        return dict(staged=count,locally_acknowledged=ack,pending=count-ack,blocked=blocked,
            simulated=True,physical_activation_authorized=False)

    def deliver_diagnostic(self, send, *, run, sequence, gateway_id, key_id, public_key, retry_blocked=False):
        """One bounded attempt. Trusted authenticated transport required.

        Keep original capture and signed packet even after acknowledgement.
        A lost response or local transaction failure causes exact-byte replay.
        This is a simulation-only client, not a production transport.
        """
        from .diagnostic_delivery import checked_packet,checked_local_json,path_for,validate_diagnostic_receipt,MAX_ENVELOPE
        from .edge_oem_capture import verify_capture,MAX_BYTES
        from .oem_interoperability import canonical
        if type(run) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}',run) or type(sequence) is not int or not 1<=sequence<=10000:
            raise ValueError('Invalid diagnostic delivery identity')
        if type(retry_blocked) is not bool:raise ValueError('Explicit retry flag required')
        with self.transaction() as db:
            args=(run,sequence)
            row=db.execute('SELECT gateway_id,key_id,body,checksum,receipt,receipt_checksum,blocked FROM diagnostic_delivery WHERE run=? AND sequence=?',args).fetchone()
            if row is None:raise QueueError('Diagnostic delivery not staged')
            stored_gateway,stored_key,body,checksum,receipt,receipt_checksum,blocked=row
            if (stored_gateway,stored_key)!=(gateway_id,key_id):raise QueueError('Diagnostic delivery credential mismatch')
            def block(reason):
                db.execute('UPDATE diagnostic_delivery SET blocked=? WHERE run=? AND sequence=?',(reason,*args))
                return dict(outcome='BLOCKED',reason=reason,simulated=True,physical_activation_authorized=False)
            try:
                source_row=db.execute('SELECT body,checksum FROM diagnostic_captures WHERE run=? AND sequence=?',args).fetchone()
                if source_row is None:raise ValueError('Missing source')
                source=verify_capture(checked_local_json(*source_row,limit=MAX_BYTES),**self._diagnostic_scope())
                if (source['scope']['run'],source['sequence'])!=args:raise ValueError('Source identity mismatch')
                packet=checked_local_json(body,checksum,limit=MAX_ENVELOPE)
                expected=checked_packet(packet,scope=self.scope,gateway_id=gateway_id,key_id=key_id,public_key=public_key,source=source)
                if receipt is not None:
                    saved=checked_local_json(receipt,receipt_checksum,limit=4096)
                    validate_diagnostic_receipt(expected,200,saved)
                    if blocked is not None: return dict(outcome='BLOCKED',reason=blocked,simulated=True,physical_activation_authorized=False)
                    return dict(outcome='ALREADY_ACKNOWLEDGED',receipt=saved,simulated=True,physical_activation_authorized=False)
                if receipt_checksum is not None:raise ValueError('Orphan receipt checksum')
            except (ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError,ReceiptError):
                return block('CACHE_INTEGRITY')
            if blocked is not None and not retry_blocked:
                return dict(outcome='BLOCKED',reason=blocked,simulated=True,physical_activation_authorized=False)
            try:
                status,reply=send(path_for(expected),packet)
            except ReceiptError:
                return block('TRANSPORT_INTEGRITY')
            except (OSError,ValueError):
                return dict(outcome='RETRY_LATER',simulated=True,physical_activation_authorized=False)
            if type(status) is int and (status in (408,429) or 500<=status<=599):
                return dict(outcome='RETRY_LATER',simulated=True,physical_activation_authorized=False)
            try:
                validate_diagnostic_receipt(expected,status,reply)
                raw=canonical(reply)
                if len(raw)>4096:raise ReceiptError('Receipt exceeds cache limit')
            except (ReceiptError,ValueError,TypeError):
                return block('RECEIPT_OR_AUTHORITY')
            db.execute('UPDATE diagnostic_delivery SET receipt=?,receipt_checksum=?,blocked=NULL WHERE run=? AND sequence=?',
                (raw,sha256(raw.encode('ascii')).hexdigest(),*args))
            return dict(outcome='ACKNOWLEDGED',receipt=reply,simulated=True,physical_activation_authorized=False)

    def drain(self, send, *, limit=100, retry_blocked=False):
        """One bounded attempt per head; never discard without canonical receipt.

        Hold the local writer lock across each delivery (local single-writer lab).
        A crash after remote commit causes identical packet replay on restart.
        """
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError('Invalid drain limit')
        delivered = 0
        outcome = 'LIMIT_REACHED'
        for _ in range(limit):
            with self.transaction() as db:
                row = db.execute('SELECT id,event_key,body,checksum,blocked FROM pending ORDER BY id LIMIT 1').fetchone()
                if row is None:
                    outcome='EMPTY'; break
                ident,event_key,body,checksum,blocked = row
                if blocked and not retry_blocked:
                    outcome='BLOCKED'; break
                if sha256(body.encode()).hexdigest()!=checksum:
                    db.execute("UPDATE pending SET blocked='CACHE_INTEGRITY' WHERE id=?",(ident,))
                    outcome='BLOCKED'; break
                try:
                    item=checked_cached_item(body,event_key,self.scope)
                except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
                    db.execute("UPDATE pending SET blocked='CACHE_STRUCTURE' WHERE id=?",(ident,))
                    outcome='BLOCKED'; break
                try:
                    status,receipt=send(item['path'],item['packet'])
                except ReceiptError:
                    db.execute("UPDATE pending SET blocked='TRANSPORT_INTEGRITY' WHERE id=?",(ident,))
                    outcome='BLOCKED'; break
                except (OSError,ValueError):
                    outcome='RETRY_LATER'; break
                if type(status) is int and (status in (408,429) or 500<=status<=599):
                    outcome='RETRY_LATER'; break
                try:
                    validate_receipt(item,status,receipt)
                except ReceiptError:
                    db.execute("UPDATE pending SET blocked='RECEIPT_OR_AUTHORITY' WHERE id=?",(ident,))
                    outcome='BLOCKED'; break
                db.execute('DELETE FROM pending WHERE id=?',(ident,))
                delivered+=1
        result=self.status()
        if not result['pending']: outcome='EMPTY'
        return {**result,'delivered':delivered,'outcome':outcome,'physical_activation_authorized':False}


def main():
    parser=argparse.ArgumentParser(description='Persistent virtual ASU edge delivery cache')
    parser.add_argument('action',choices=['stage','drain','status','stage-diagnostics','read-diagnostics','diagnostic-status'])
    for arg in ('queue','organization','unit','actor','set-id'):
        parser.add_argument('--'+arg,required=True)
    parser.add_argument('--capacity',type=int,default=1000)
    parser.add_argument('--run'); parser.add_argument('--key-file'); parser.add_argument('--frame-file')
    parser.add_argument('--sequence',type=int)
    parser.add_argument('--profile',action='append')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--retry-blocked',action='store_true')
    args=parser.parse_args()
    try:
        queue=Outbox(args.queue,organization=args.organization,unit=args.unit,actor=args.actor,set_id=args.set_id,capacity=args.capacity)
        if args.action=='stage':
            if not args.run or not args.key_file: raise ValueError('Stage requires run and key file')
            config=json.loads(Path(args.key_file).read_text(encoding='utf-8'))
            keys={d:DeviceKey(v['key_id'],Ed25519PrivateKey.from_private_bytes(bytes.fromhex(v['private_key_hex']))) for d,v in config.items()}
            result=queue.stage(run=args.run,keys=keys,source=FixtureSource(args.frame_file) if args.frame_file else None)
        elif args.action=='drain':
            result=queue.drain(localhost_transport(args.port,os.environ.get('ARANYA_LAB_TOKEN','')),retry_blocked=args.retry_blocked)
        elif args.action=='stage-diagnostics':
            result=queue.stage_diagnostics(run=args.run,sequence=args.sequence,profiles=args.profile)
        elif args.action=='read-diagnostics':
            result=queue.read_diagnostics(run=args.run,sequence=args.sequence)
        elif args.action=='diagnostic-status':
            result=queue.diagnostic_status()
        else: result=queue.status()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,QueueError):
        parser.exit(1,'Virtual outbox operation failed; inspect local configuration.\n')
    print(encode(result))
    if result.get('outcome') in ('BLOCKED','RETRY_LATER'): parser.exit(2)


if __name__=='__main__':
    main()
