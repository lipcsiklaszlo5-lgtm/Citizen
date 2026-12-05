import json, re, threading, tempfile, http.client
from pathlib import Path
from codespaces_demo import seed
from work_demo import build_server

ORIGIN='https://synthetic-citizen-8765.app.github.dev'

def test_forwarded_preview(tmp_path):
    p=tmp_path/'db.sqlite';seed(p,'synthetic-test-password')
    srv,w=build_server(p,0,authenticated=True,forwarded_origin=ORIGIN)
    # SQLite and server must stay on the owning thread; client alone runs in another thread.
    result=[]
    def client():
        def req(method,path,body=None,host=ORIGIN[8:],origin=None,token=None,cookie=None):
            c=http.client.HTTPConnection('127.0.0.1',srv.server_port,timeout=10)
            headers={'Host':host}
            if origin:headers['Origin']=origin
            if token:headers['X-Citizen-Token']=token
            if cookie:headers['Cookie']=cookie
            if body is not None:headers['Content-Type']='application/json';body=json.dumps(body).encode()
            try:
                c.request(method,path,body=body,headers=headers);r=c.getresponse();return r.status,r.read(),r.getheader('Set-Cookie')
            finally:c.close()
        try:
            status,html,_=req('GET','/');assert status==200 and b'alt="Citizen"' in html and b'const token=' in html
            token=re.search(rb"const token='([^']+)'",html)[1].decode()
            assert req('GET','/',host='evil.example')[0]==404
            login={'action':'login','username':'polgarmester','password':'synthetic-test-password'}
            assert req('POST','/api',login,origin='https://evil.example',token=token)[0]==403
            assert req('POST','/api',login,token=token)[0]==403
            assert req('POST','/api',login,origin=ORIGIN)[0]==403
            status,_,cookie=req('POST','/api',login,origin=ORIGIN,token=token);assert status==200 and 'Secure' in cookie and 'HttpOnly' in cookie
            c=cookie.split(';')[0]
            status,b,_=req('POST','/api',{'action':'submit','text':'Készíts városvezetői döntési jelentést 2026-11'},origin=ORIGIN,token=token,cookie=c);assert status==200
            j=json.loads(b);assert j['result']['status']=='complete' and len(j['result']['data']['city_brief']['sites'])==9
            assert req('POST','/api',{'action':'history'},origin=ORIGIN,token=token)[0]==401
            assert req('POST','/api',{'action':'history','actor':'c'},origin=ORIGIN,token=token,cookie=c)[0]==403
            assert req('POST','/api',{'action':'logout'},origin=ORIGIN,token=token,cookie=c)[0]==200
            assert req('POST','/api',{'action':'history'},origin=ORIGIN,token=token,cookie=c)[0]==401
            result.append(True)
        except BaseException as e:result.append(e)
    t=threading.Thread(target=client);t.start();srv.timeout=.3
    try:
        while t.is_alive():srv.handle_request()
        t.join();assert result and result[0] is True,result
        assert w.k.verify()
    finally:srv.server_close();w.db.close()
