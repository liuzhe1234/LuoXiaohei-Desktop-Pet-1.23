"""Build a signed .xh without passing the private key to the web application."""
import argparse, hashlib, io, json, subprocess, tempfile, zipfile
from pathlib import Path
from urllib.parse import urlsplit
def pack(key,kind,seq,version,notes,payload,output,rollback=False):
    if not (seq>0 and 0<len(notes)<=450 and 0<len(version)<=24):raise ValueError('metadata')
    if kind=='assets':
        stream=io.BytesIO()
        sizes=json.loads(Path(__file__).with_name('catalog.json').read_text())
        with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted(payload.rglob('*')):
                if not path.is_file():continue
                name=path.relative_to(payload).as_posix()
                if name=='behavior.json':
                    settings=json.loads(path.read_text())
                    if set(settings)!={'pause'} or not 2<=settings['pause']<=30:raise ValueError('pause must be 2–30 seconds')
                else:
                    from PIL import Image
                    with Image.open(path) as im:
                        if im.format!='PNG' or list(im.size)!=sizes.get(name):raise ValueError(name)
                        im.verify()
                z.write(path,name)
            if not z.namelist():raise ValueError('empty package')
        data=stream.getvalue()
    else:
        data=payload.read_bytes()
        if kind=='source':
            u=urlsplit(data.decode().strip())
            if u.scheme!='https' or not u.hostname or u.username or u.query or u.fragment:raise ValueError('HTTPS origin required')
    meta=dict(schema=1,kind=kind,seq=seq,version=version,notes=notes,rollback=rollback,size=len(data),sha256=hashlib.sha256(data).hexdigest())
    raw=json.dumps(meta,ensure_ascii=False,separators=(',',':')).encode()
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'manifest'; f.write_bytes(raw)
        sig=subprocess.check_output(['openssl','pkeyutl','-sign','-rawin','-inkey',str(key),'-in',str(f)])
    with output.open('xb') as out:out.write(sig+raw+b'\n'+data)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('key',type=Path)
    p.add_argument('kind',choices=['assets','darwin','windows','source'])
    p.add_argument('seq',type=int)
    p.add_argument('version')
    p.add_argument('notes')
    p.add_argument('payload',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--rollback',action='store_true',help='reissue known good content with a higher sequence number')
    pack(**vars(p.parse_args()))
