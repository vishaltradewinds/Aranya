"""Disposable loopback TLS bridge to the restricted gateway acceptance API.

A real HTTPS socket tests server certificate verification, bearer admission,
independent signature attestation, restricted writer receipts and lost replies.
The bridge is test infrastructure, not a production reverse proxy or service.
"""
from http.server import HTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from subprocess import run,DEVNULL
from hmac import compare_digest
import json
import ssl
from .diagnostic_tls import loopback_tls_transport
from .diagnostic_delivery import MAX_ENVELOPE
from .edge_outbox import Outbox
from .oem_interoperability import canonical,PROFILES
from .virtual_edge import ReceiptError
from .db_security_probe import require

def cert(directory,name):
    crt=directory/(name+'.crt');key=directory/(name+'.key')
    run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=127.0.0.1',
         '-addext','subjectAltName=IP:127.0.0.1','-keyout',str(key),'-out',str(crt)],
         check=True,stdout=DEVNULL,stderr=DEVNULL,timeout=30)
    key.chmod(0o600);crt.chmod(0o600)
    return crt,key

def prove_tls_delivery(writer,verifier,app,headers,private):
    from fastapi.testclient import TestClient
    from .gateway_write_probe import attest,KEY,GATEWAY,RUN,PATH
    from .gateway_native_probe import ORG,UNIT,SET,ACTOR
    state={'drop':True,'admitted':0,'packets':[],'statuses':[]}
    token=headers['Authorization'].removeprefix('Bearer ')
    with TemporaryDirectory(prefix='aranya-diagnostic-tls-') as temp, TestClient(app) as client:
        directory=Path(temp)
        crt,key=cert(directory,'server');wrong,_=cert(directory,'untrusted')
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def setup(self):
                super().setup()
                self.connection.settimeout(10)
            def reply(self,status,value):
                raw=canonical(value).encode('ascii')
                self.send_response(status)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(raw)))
                self.send_header('Connection','close')
                self.end_headers()
                self.wfile.write(raw)
            def do_POST(self):
                if self.path!=PATH:
                    self.reply(404,{});return
                supplied=self.headers.get('Authorization','')
                if not supplied.isascii() or not compare_digest(supplied,'Bearer '+token):
                    self.reply(401,{});return
                try:
                    size=int(self.headers.get('Content-Length','0'))
                    if not 1<=size<=MAX_ENVELOPE or self.headers.get('Content-Type')!='application/json':
                        raise ValueError('Invalid body')
                    raw=self.rfile.read(size)
                    if len(raw)!=size:raise ValueError('Incomplete body')
                    packet=json.loads(raw)
                    if canonical(packet).encode('ascii')!=raw:raise ValueError('Noncanonical packet')
                    attest(verifier,packet)
                except (ValueError,TypeError,KeyError,RecursionError):
                    self.reply(401,{});return
                state['admitted']+=1
                state['packets'].append(packet)
                response=client.post(self.path,headers=headers,json=packet)
                state['statuses'].append(response.status_code)
                if state['drop'] and response.status_code==201:
                    state['drop']=False
                    self.close_connection=True
                    return
                self.reply(response.status_code,response.json())
        server=HTTPServer(('127.0.0.1',0),Handler)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(crt),str(key))
        server.socket=context.wrap_socket(server.socket,server_side=True)
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            port=server.server_address[1]
            trusted=loopback_tls_transport(port=port,cafile=crt,token=token)
            q=Outbox(directory/'gateway.sqlite',organization=ORG,unit=UNIT,actor=ACTOR,set_id=SET)
            q.stage_diagnostics(run=RUN,sequence=3,profiles=list(PROFILES))
            q.stage_diagnostic_delivery(run=RUN,sequence=3,gateway_id=GATEWAY,key_id=KEY,private_key=private)
            kwargs=dict(run=RUN,sequence=3,gateway_id=GATEWAY,key_id=KEY,public_key=private.public_key())
            untrusted=loopback_tls_transport(port=port,cafile=wrong,token=token)
            result=q.deliver_diagnostic(untrusted,**kwargs)
            require(result.get('reason')=='TRANSPORT_INTEGRITY' and state['admitted']==0,'Untrusted server not denied')
            bad=loopback_tls_transport(port=port,cafile=crt,token='invalid-token')
            result=q.deliver_diagnostic(bad,**kwargs,retry_blocked=True)
            require(result.get('reason')=='RECEIPT_OR_AUTHORITY' and state['admitted']==0,'Invalid bearer not denied')
            try:trusted('/unrelated',{})
            except ReceiptError:pass
            else:raise RuntimeError('Unscoped TLS route accepted')
            result=q.deliver_diagnostic(trusted,**kwargs,retry_blocked=True)
            require(result['outcome']=='RETRY_LATER' and state['statuses']==[201],'Lost TLS response not retained')
            reopened=Outbox(directory/'gateway.sqlite',organization=ORG,unit=UNIT,actor=ACTOR,set_id=SET)
            require(reopened.diagnostic_delivery_status()['pending']==1,'Lost acknowledgement cleared')
            # A prior trust/authority block is never silently cleared by
            # a transient failure; explicitly authorize the resumed attempt.
            result=reopened.deliver_diagnostic(trusted,**kwargs,retry_blocked=True)
            require(result['outcome']=='ACKNOWLEDGED' and state['statuses']==[201,200],'TLS replay receipt failed')
            require(state['packets'][0]==state['packets'][1],'TLS replay changed packet')
            require(reopened.diagnostic_delivery_status()['locally_acknowledged']==1,'Local receipt missing')
            require(reopened.diagnostic_status()['retained_diagnostics']==1,'Original capture lost')
            require(reopened.deliver_diagnostic(trusted,**kwargs)['outcome']=='ALREADY_ACKNOWLEDGED' and state['admitted']==2,'Acknowledged evidence retransmitted')
        finally:
            server.shutdown();server.server_close();thread.join(timeout=10)
    return {'server_authenticated_tls':True,'bearer_denial':True,'untrusted_certificate_denial':True,
        'lost_response_replay':True,'independent_attestation':True,'restricted_receipt_writer':True,
        'production_transport_installed':False,'synthetic':True}
