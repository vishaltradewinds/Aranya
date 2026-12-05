"""Explicit server-authenticated loopback HTTPS transport for diagnostic lab.

No redirects, proxies, arbitrary host, live deployment or key persistence.
The gateway signature and bearer credential are separate from TLS identity.
"""
import http.client
import json
import re
import ssl
from .diagnostic_delivery import MAX_ENVELOPE
from .virtual_edge import ReceiptError
from .oem_interoperability import canonical

PATH=re.compile(r'/api/v1/forest/units/[A-Za-z0-9_-]{1,40}/asu-sets/[A-Za-z0-9_-]{1,36}/gateway-keys/[a-z0-9-]{1,36}/diagnostics')

def loopback_tls_transport(*,port,cafile,token):
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError('Invalid local TLS port')
    if type(token) is not str or not re.fullmatch(r'[A-Za-z0-9_.-]{1,4096}',token):
        raise ValueError('Explicit lab bearer token required')
    context=ssl.create_default_context(cafile=str(cafile))
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    if not context.check_hostname or context.verify_mode!=ssl.CERT_REQUIRED:
        raise ValueError('Server authentication required')
    def send(path,packet):
        if type(path) is not str or not PATH.fullmatch(path):
            raise ReceiptError('Invalid diagnostic TLS path')
        body=canonical(packet).encode('ascii')
        if not 1<=len(body)<=MAX_ENVELOPE:
            raise ReceiptError('Diagnostic TLS envelope exceeds limit')
        connection=http.client.HTTPSConnection('127.0.0.1',port,context=context,timeout=10)
        try:
            connection.request('POST',path,body=body,headers={
                'Authorization':'Bearer '+token,'Content-Type':'application/json','Connection':'close'})
            response=connection.getresponse()
            if response.status not in (200,201):
                return response.status,None
            if response.getheader('Content-Type')!='application/json':
                raise ReceiptError('Unexpected diagnostic response type')
            data=response.read(4097)
            if not 1<=len(data)<=4096:
                raise ReceiptError('Diagnostic receipt exceeds limit')
            try:
                value=json.loads(data)
                if canonical(value).encode('ascii')!=data:
                    raise ValueError('Noncanonical receipt')
            except (ValueError,TypeError,RecursionError,OverflowError):
                raise ReceiptError('Invalid diagnostic receipt JSON') from None
            return response.status,value
        except ssl.SSLError:
            raise ReceiptError('Diagnostic TLS authentication failed') from None
        except (http.client.RemoteDisconnected,http.client.IncompleteRead):
            raise OSError('Diagnostic response interrupted') from None
        except http.client.HTTPException:
            raise ReceiptError('Invalid diagnostic HTTP response') from None
        finally:
            connection.close()
    return send
