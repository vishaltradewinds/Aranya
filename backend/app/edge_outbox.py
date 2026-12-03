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
            config = encode({'version':1,'scope':self.scope,'capacity':capacity})
            db.execute('INSERT OR IGNORE INTO metadata VALUES (1,?)',(config,))
            if db.execute('SELECT config FROM metadata WHERE id=1').fetchone()[0]!=config:
                raise QueueError('Queue scope or capacity differs')

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path,timeout=10,isolation_level=None)) as db:
            db.execute('PRAGMA synchronous=FULL')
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
                row = db.execute('SELECT id,body,checksum,blocked FROM pending ORDER BY id LIMIT 1').fetchone()
                if row is None:
                    outcome='EMPTY'; break
                ident,body,checksum,blocked = row
                if blocked and not retry_blocked:
                    outcome='BLOCKED'; break
                if sha256(body.encode()).hexdigest()!=checksum:
                    db.execute("UPDATE pending SET blocked='CACHE_INTEGRITY' WHERE id=?",(ident,))
                    outcome='BLOCKED'; break
                item=json.loads(body)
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
    parser.add_argument('action',choices=['stage','drain','status'])
    for arg in ('queue','organization','unit','actor','set-id'):
        parser.add_argument('--'+arg,required=True)
    parser.add_argument('--capacity',type=int,default=1000)
    parser.add_argument('--run'); parser.add_argument('--key-file'); parser.add_argument('--frame-file')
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
        else: result=queue.status()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,QueueError):
        parser.exit(1,'Virtual outbox operation failed; inspect local configuration.\n')
    print(encode(result))
    if result.get('outcome') in ('BLOCKED','RETRY_LATER'): parser.exit(2)


if __name__=='__main__':
    main()
