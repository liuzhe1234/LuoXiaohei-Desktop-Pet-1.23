"""Build the resource table from the released Mac sprite bank, never from a preview."""
import json, itertools, sys, struct
from pathlib import Path
from PIL import Image
src = Path(__file__).resolve().parents[2] / 'xiaohei-mac'
art = src / 'Sprites'
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
def read(name):
    return json.loads((art / (name + '.json')).read_text())
Image.open(art/'lick-0.png').save(out/'Pet.ico', sizes=[(i,i) for i in (16,24,32,48,64,128,256)])
clips = read('clips')
eyes = read('eyes')
marks = {**read('hits'), **read('Tiptoe/hits')}
hold = read('Grab/hold')
falls = read('Grab/motion')['clips']
assert (hold['fps'],hold['loopStart'],hold['loopEnd'],hold['recoverSteps']) == (25,8,78,6)
files = {}
def add(name,index,cols,height=240):
    if name not in files:
        p=art/(name+'.png')
        data=p.read_bytes()
        image=Image.open(p)
        image.verify()
        files[name]=(blob.tell(),len(data),image.size)
        blob.write(data)
    off,size,(w,h)=files[name]
    x,y=index%cols*240,index//cols*height
    assert x+240<=w and y+height<=h
    return off,size,x,y,height
with (out/'sprites.bin').open('wb') as blob,(out/'frames.inc').open('w') as manifest:
    def emit(*args): print(*args,file=manifest)
    def seq(items): return '{'+','.join(map(str,items))+'}'
    emit('static const Frame frames[] = {')
    spans=[]
    def record(name,ends,source):
        start=sum(n for _,_,n in spans)
        spans.append((name,start,len(ends)))
        for i,t in enumerate(ends):
            pts=marks[name][i] if name in marks else []
            emit(seq([round(t,7),*add(*source(i)),seq(round(v) for p in pts for v in p),seq(eyes[name][i] if name in eyes else [])])+',')
    for k,dt in clips.items():
        record(k,list(itertools.accumulate(dt)),lambda i:(k,i,4) if k in marks else (f'{k}-{i}',0,1))
    for k in read('Tiptoe/hits'):
        record(k,range(len(marks[k])),lambda i:('Tiptoe/'+k,i,8 if k[-1].isdigit() else 6))
    record('hold',range(len(hold['frames'])),lambda i:('Grab/hold',i,6,288))
    record('recover',range(len(hold['frames'])*6),lambda i:('Grab/recover-'+str(hold['frames'][i//6]['recoverStart']//6),i%6,6,288))
    for k,f in falls.items():
        record(k,[r['t'] for r in f['frames']],lambda i:('Grab/'+k,i,6))
    emit('};\nstatic const std::map<std::string,Clip> clips = {')
    for k,a,n in spans: emit('{"%s",{frames+%d,%d}},'%(k,a,n))
    emit('};')
    for k,f in falls.items(): emit('constexpr double '+k+'Contact='+str(f['contact'])+';')
    emit('static const int bottoms[]='+seq(r['bottom'] for r in hold['frames'])+';')
    emit('static const int recoverBottoms[]='+seq(v for r in hold['frames'] for v in r['recoverBottoms'])+';')
    emit('static const std::map<unsigned,std::wstring> artNames = {')
    for name,(off,_,_) in files.items():emit('{%d,L"%s.png"},'%(off,name.replace('/','\\\\')))
    emit('};')
    print(len(files),'verified source PNGs,',len(spans),'clips,',sum(n for _,_,n in spans),'frames')
notice=(src/'NOTICE.md').read_text().replace('随包 dsh-xiaohei 目录保留原始素材、Git blob 校验值及项目的 MIT LICENSE。','下附上游 MIT LICENSE。')
(out/'NOTICE.txt').write_text(notice+'\n\n'+(src/'Original/dsh-xiaohei/LICENSE').read_text(),encoding='utf-8-sig')
