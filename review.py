"""One-client review grants. The viewer owns consent. A tool can never select a job."""
import base64, binascii, hashlib, io, json, math, re, secrets, threading, time
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
import pipeline as pipe
import shutil, tempfile

def require(ok,msg="허용되지 않은 검수 요청입니다."):
    if not ok:raise pipe.InputError(msg)

def string(v,limit):
    require(type(v)==str and 0<len(v.strip())<=limit and all((c=='\n' or ord(c)>=32) and not (0xD800<=ord(c)<=0xDFFF) for c in v))
    return v.strip()

def ratings(value):
    if not value:return None
    require(type(value)==dict and type(value.get("applied"))==bool)
    move=value['maxShiftMm'];count=value['moved']
    require(type(move) in (float,int) and math.isfinite(move) and 0<=move<10000 and type(count)==int and 0<=count<=1000000)
    metrics=[]
    for m in value['changes'][:6]:
        require(all(type(m[k]) in (int,float) and math.isfinite(m[k]) for k in ['before','after']))
        metrics.append(dict(label=string(m['label'],100),unit=string(m['unit'],30),before=m['before'],after=m['after']))
    return dict(applied=value['applied'],maxShiftMm=move,moved=count,summary=string(value['summary'],500),changes=metrics)

def record(key):
    with pipe.LOCK:
        require(type(key)==str and pipe.VALID_ID.fullmatch(key))
        r=pipe.records.get(key)
        require(r and r['status']=='done' and pipe.file_for(key,'model.glb'),"생성이 완료된 작업을 먼저 선택해 주세요.")
        return r.copy()

def digest(f):
    with f.open('rb') as inp:return hashlib.file_digest(inp,'sha256').hexdigest()

def jpeg(im):
    out=io.BytesIO()
    im.convert("RGB").save(out,format="JPEG",quality=92,subsampling=0)
    return base64.b64encode(out.getvalue()).decode('ascii')

def decode_image(data,mode):
    require(type(data)==str and 100<len(data)<4500000)
    with Image.open(io.BytesIO(base64.b64decode(data,validate=True)),formats=['JPEG']) as image:
        require(image.size==((1792,896) if mode=='face' else (1024,1024)),"검수 시트 크기가 맞지 않습니다.")
        return jpeg(image)

def source_sheet(r):
    grid=r['mode']=='face' or bool(r.get('views'))
    size=448 if grid else 512
    im=Image.new("RGB",(size*4,size*2) if grid else (size*(1+int(r['side'])),size),'#f0f1f2')
    drawer=ImageDraw.Draw(im)
    ids=[0,*(r.get('views',[]) if grid else ([1] if r['side'] else []))]
    if r.get('portrait'):
        grid=False
        im=Image.new('RGB',(size*len(ids),size),'#f0f1f2')
        drawer=ImageDraw.Draw(im)
    for index,i in enumerate(ids):
        name=('view%d.png'%i if grid or r.get('portrait') else 'side.png') if i else 'front.png'
        path=pipe.file_for(r['id'],name);require(path)
        x,y=index%4*size,index//4*size
        with Image.open(path,formats=['PNG']) as orig:
            require(max(orig.size)<=4096)
            thumb=ImageOps.contain(orig.convert('RGB'),(size-8,size-38))
            im.paste(thumb,(x+(size-thumb.width)//2,y+(size-30-thumb.height)//2))
        label=(['Front','L 45','L 90','L 135','Back','R 135','R 90','R 45'][i] if grid or r.get('portrait') else ['Front','Side'][i])
        drawer.text((x+14,y+size-25),label,fill='#20262b',font_size=16)
    return jpeg(im)

def review_metrics(record):
    """Expose typed measurements only, never job metadata or arbitrary stored strings."""
    raw=record.get('stats')
    stats={}
    if isinstance(raw,dict):
        for field in ('vertices','triangles'):
            value=raw.get(field)
            if type(value) is int and 0<value<=10000000:stats[field]=value
        for field in ('textured','chestApplied'):
            if type(raw.get(field)) is bool:stats[field]=raw[field]
        side=raw.get('profileUsed')
        if type(side) is int and side in (0,2,6):stats['profileUsed']=side
    settings=record.get('settings')
    keys=('nose','jaw','back','texture')
    if isinstance(settings,dict) and all(type(settings.get(k)) is int and 0<=settings[k]<=100 for k in keys):
        settings={k:settings[k] for k in keys}
    else:settings=None
    raw=record.get('autoReport')
    auto=None
    if isinstance(raw,dict) and type(raw.get('applied')) is bool:
        auto=dict(applied=raw['applied'])
        moved=raw.get('moved')
        if type(moved) is int and 0<=moved<=1000000:auto['moved']=moved
        shift=raw.get('maxShiftMm')
        if type(shift) in (int,float) and 0<=shift<10000:auto['maxShiftMm']=shift
    return dict(stats=stats,settings=settings,auto=auto)

def clean_report(payload,allow_weights):
    require(type(payload)==dict and set(payload) in ({'reviewId','summary','findings'},{'reviewId','summary','findings','weights'}))
    summary=string(payload['summary'],500)
    rows=payload['findings'];require(type(rows)==list and len(rows)<=10)
    clean=[]
    for f in rows:
        require(type(f)==dict and set(f)=={'part','observation','severity'} and f['severity'] in ('info','warning','critical'))
        clean.append(dict(part=string(f['part'],40),observation=string(f['observation'],300),severity=f['severity']))
    result=dict(summary=summary,findings=clean)
    if 'weights' in payload:
        w=payload['weights']
        require(allow_weights and type(w)==dict and set(w)=={'nose','jaw','back','texture'} and
                all(type(x)==int and 0<=x<=100 for x in w.values()),"가중치는 여러 방향으로 생성한 얼굴에만 0~100 사이로 제안할 수 있습니다.")
        result['weights']=w
    return result

class Review:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=threading.RLock()
        self.pending={}
        self.grant=None
        self.done={}
        self.serial=0
    def expire(self):
        with self.lock:
            now=self.clock()
            self.pending={k:v for k,v in self.pending.items() if v[1]>now}
            self.done={k:t for k,t in self.done.items() if t>now}
            if self.grant and self.grant['until']<=now:self.grant=None
    def left(self,end):return max(0,math.ceil(end-self.clock()))
    def state(self):
        with self.lock:
            self.expire()
            a=self.grant
            return dict(pending=[dict(code=c,expiresIn=self.left(t),edit=edit) for c,t,edit in self.pending.values()],
                        active=dict(id=a['record']['id'],code=a['code'],expiresIn=self.left(a['until']),sources=a['sources'],edit=a['edit'],revision=a['revision'],
                                    refresh=a['refresh'],previous=a['record'].get('editOf')) if a else None,serial=self.serial)
    def latest(self,key):
        r=record(key)
        file=pipe.JOBS/key/'ai-review.json'
        if not pipe._local(file) or file.stat().st_size>64000:return None
        result=json.loads(file.read_text('utf8'))
        if result.get('model')!=digest(pipe.file_for(r['id'],'model.glb')):return None
        return result
    def edit(self,who,d):
        """Compute outside the grant lock so a user can still revoke a running edit."""
        from engine import mesh_edit
        with self.lock:
            self.expire()
            a=self.grant
            require(a and a['who']==who and a['edit'] and not a['refresh'] and
                    not a['working'] and set(d)=={'reviewId','changes'} and
                    d['reviewId']==a['reviewId'], "A current edit grant is required.")
            require(a['read']&{'clay','texture','wire'}, "Inspect the current mesh before editing.")
            r=record(a['record']['id'])
            require(not pipe.active and pipe._local(pipe.JOBS,directory=True), "Studio is busy.")
            require(shutil.disk_usage(pipe.JOBS).free>=512*1024**2, "Free 512 MiB for an edit.")
            try:mesh_edit.validate_edits(d['changes'],r['mode'])
            except ValueError as exc:raise pipe.InputError('Check the controls and ranges for this mesh.') from exc
            src=pipe.file_for(r['id'],'model.glb')
            require(src and digest(src)==a['model'])
            a['working']=True
        try:
            with tempfile.TemporaryDirectory(dir=pipe.JOBS,prefix='.edit-') as tmp:
                folder=Path(tmp)/'copy'
                folder.mkdir()
                # Only copy normalized inputs required by the Studio history viewer.
                # The protocol cannot pass a path, photo, mesh, code or a target job ID.
                for name in pipe.ALLOWED:
                    if not name.endswith('.png'):continue
                    original=pipe.file_for(r['id'],name)
                    if original is None:continue
                    dst=folder/original.relative_to(pipe.JOBS/r['id'])
                    dst.parent.mkdir(exist_ok=True)
                    shutil.copyfile(original,dst)
                require((folder/'front.png').is_file())
                shutil.copyfile(src,folder/'base.glb')
                require(digest(folder/'base.glb')==a['model'])
                info=mesh_edit.write_copy(folder/'base.glb',folder,r['mode'],d['changes'])
                key=secrets.token_hex(16)
                stats=dict(r['stats'])
                (folder/'stats.json').write_text(json.dumps(stats,ensure_ascii=False),encoding='utf8')
                new={k:r[k] for k in ('mode','combined','portrait','side','views','headViews','identity','earDetail',
                                      'profileSide','distance','settings','chest','skinFill','auto') if k in r}
                revision=a['revision']+1
                new.update(id=key,created=time.time(),status='done',progress=100,stats=stats,compare=True,
                           editOf=r['id'],editInfo=dict(changes=d['changes'],revision=revision,**info))
                (folder/'state.json').write_text(json.dumps(new,ensure_ascii=False),encoding='utf8')
                model_hash=digest(folder/'model.glb')
                with self.lock,pipe.LOCK:
                    self.expire()
                    require(self.grant is a and a['who']==who and not pipe.active and
                            pipe._local(pipe.JOBS,directory=True) and
                            digest(pipe.file_for(r['id'],'model.glb'))==a['model'],
                            "The edit was cancelled or access ended.")
                    require(not (pipe.JOBS/key).exists() and key not in pipe.records)
                    folder.rename(pipe.JOBS/key)
                    pipe.records[key]=new
                    # Only the new revision may be viewed or edited now. The original
                    # 15-minute expiry is unchanged. Reuse no stale render as evidence.
                    images={'source':a['images']['source']} if a['sources'] else {}
                    a.update(record=new,reviewId=secrets.token_hex(16),revision=revision,
                             model=model_hash,images=images,priorClay=a['images']['clay'],read=set(),refresh=True)
                    return dict(saved=True,revision=revision,**info)
        except pipe.InputError:raise
        except Exception as exc:
            raise pipe.InputError('Cannot safely apply this edit. Check local GNM models and try smaller adjustments.') from exc
        finally:
            with self.lock:a['working']=False

    def refresh(self,d):
        # Only the authenticated Studio tab can supply fresh renders after an edit.
        with self.lock:
            self.expire();a=self.grant
            require(a and a['refresh'] and set(d)=={'id','revision','images'} and
                    type(d['revision']) is int and d['id']==a['record']['id'] and d['revision']==a['revision'])
            require(type(d['images']) is dict and set(d['images'])=={'clay','texture','wire','before'})
            mode=a['record']['mode']
        try:images={n:decode_image(value,mode) for n,value in d['images'].items()}
        except (ValueError,TypeError,OSError,binascii.Error,Image.DecompressionBombError) as exc:
            raise pipe.InputError('Unable to refresh preview images.') from exc
        with self.lock:
            self.expire()
            require(self.grant is a and a['refresh'] and d['id']==a['record']['id'] and
                    digest(pipe.file_for(d['id'],'model.glb'))==a['model'])
            # Retain the exact approved comparison frame. A second WebGL render of
            # the same mesh can differ slightly in shading or camera framing.
            images['before']=a.pop('priorClay')
            a['images'].update(images);a['refresh']=False
            return {'ok':True}


    def web(self,action,d):
        if action=='refresh':return self.refresh(d)
        with self.lock:
            self.expire()
            if action=='revoke':
                require(d=={});self.grant=None;self.pending.clear();self.done.clear()
                return {'ok':True}
            if action=='decline':
                require(set(d)=={'code'} and type(d['code'])==str)
                self.pending={k:v for k,v in self.pending.items() if v[0]!=d['code']}
                return {'ok':True}
            require(action=='grant' and set(d)-{'edit'}=={'id','code','images','sources'} and type(d['sources'])==bool and type(d.get('edit',False))==bool)
            require(not self.grant,"기존 검수 연결을 해제한 뒤 다시 시도해 주세요.")
            who=next((k for k,v in self.pending.items() if v[0]==d['code']),None)
            require(who,"연결 요청이 만료됐습니다. 에이전트에서 다시 요청해 주세요.")
            require(not d.get('edit') or self.pending[who][2])
            rec=record(d['id']);key=rec['id']
            model_hash=digest(pipe.file_for(key,'model.glb'))
            names=['clay','texture','wire']+(['before'] if rec.get('compare') else [])
            require(type(d['images'])==dict and set(d['images'])==set(names))
        try:
            images={n:decode_image(d['images'][n],rec['mode']) for n in names}
            if d['sources']:images['source']=source_sheet(rec)
        except (ValueError,TypeError,OSError,binascii.Error,Image.DecompressionBombError) as e:
            raise pipe.InputError('검수 이미지를 읽지 못했습니다. 다시 시도해 주세요.') from e
        with self.lock:
            self.expire()
            require(not self.grant and who in self.pending and self.pending[who][0]==d['code'] and (not d.get('edit') or self.pending[who][2]) and model_hash==digest(pipe.file_for(key,'model.glb')))
            self.grant=dict(who=who,code=d['code'],until=self.clock()+900,record=rec,images=images,sources=d['sources'],
                            reviewId=secrets.token_hex(16),model=model_hash,read=set(),edit=d.get('edit',False),revision=0,refresh=False,working=False)
            self.pending.clear()
            return {'ok':True,'expiresIn':900}
    def bridge(self,who,action,d):
        if action=='edit':return self.edit(who,d)
        with self.lock:
            self.expire()
            if action in ('status','disconnect'):require(d=={})
            a=self.grant
            match=bool(a and a['who']==who)
            if action=='disconnect':
                self.pending.pop(who,None);self.done.pop(who,None)
                if match:self.grant=None
                return {'ok':True}
            if action=='request':
                require(set(d)<={'edit'} and type(d.get('edit',False)) is bool)
                edit=d.get('edit',False)
                if who in self.pending and self.pending[who][2]!=edit:self.pending.pop(who)
                require(not a,"현재 검수 세션이 진행 중입니다. 검수 상태를 먼저 확인하세요.")
                if who not in self.pending:
                    require(len(self.pending)<5,"연결 요청이 많습니다. 잠시 후 다시 시도하세요.")
                    code=f'{secrets.randbelow(1000000):06d}'
                    while code in {c for c,t,edit in self.pending.values()}:code=f'{secrets.randbelow(1000000):06d}'
                    self.pending[who]=(code,self.clock()+120,edit)
                    self.done.pop(who,None)
                code,end,_=self.pending[who]
                return dict(code=code,expiresIn=self.left(end))
            if action=='status':
                if who in self.done:return dict(state='submitted')
                if who in self.pending:return dict(state='pending',code=self.pending[who][0],expiresIn=self.left(self.pending[who][1]))
                if not match:return dict(state='idle')
                r=a['record']
                return dict(state='approved',reviewId=a['reviewId'],mode=r['mode'],sources=a['sources'],
                            expiresIn=self.left(a['until']),available=[] if a['refresh'] else list(a['images']),
                            canEdit=a['edit'],revision=a['revision'],preparing=a['refresh'] or a['working'],**review_metrics(r))
            require(match and d.get('reviewId')==a['reviewId'],"유효한 검수 승인이 없습니다. 작업실에서 연결 상태를 확인하세요.")
            require(not a['refresh'] and not a['working'], "Wait for updated views in Studio.")
            rec=a['record']
            if action=='view':
                name=d.get('kind');require(set(d)=={'reviewId','kind'} and type(name)==str and name in a['images'])
                label={'clay':'현재 메시 · 클레이','texture':'현재 메시 · 색상','wire':'삼각형 구조','before':'보정 전 · 클레이','source':'허용된 입력 사진 축소본'}[name]
                a['read'].add(name)
                return dict(mimeType='image/jpeg',data=a['images'][name],label=label)
            require(action=='submit' and bool(a['read']&{'clay','wire','texture'}),"현재 메시의 검수 이미지를 먼저 확인하세요.")
            report=clean_report(d,rec['mode']=='face' and bool(rec.get('settings')))
            require(digest(pipe.file_for(rec['id'],'model.glb'))==a['model'],"대상 메시가 변경되었습니다.")
            report.update(model=a['model'],created=time.time(),viewed=sorted(a['read']))
            base=pipe.JOBS/rec['id'];out=base/'ai-review.json';tmp=base/('review-'+secrets.token_hex(10)+'.tmp')
            require(pipe._local(base,directory=True))
            with tmp.open('x',encoding='utf8') as f:json.dump(report,f,ensure_ascii=False)
            tmp.replace(out)
            self.done[who]=self.clock()+600
            self.grant=None
            self.serial+=1
            return dict(accepted=True)

def route(h,post):
    """Browser API and process bridge have disjoint authorization paths."""
    path=h.path
    bridge=path.startswith('/bridge/')
    if not bridge and not path.startswith('/api/review/'):return False
    app=h.server; headers=h.headers
    def fail(code,msg='잘못된 검수 요청입니다.'):
        h.error(code,msg);return True
    if bridge:
        token=headers.get('X-GNM-Client','')
        if (not post or headers.get_all('Host')!=[app.host] or len(headers.get_all('X-GNM-Client',[]))!=1
                or not re.fullmatch('[0-9a-f]{64}',token) or any(k in headers for k in ('Origin','Cookie','Sec-Fetch-Site','Referer','X-Studio-Key'))):
            return fail(403)
        who=hashlib.sha256(token.encode('ascii')).digest()
    elif not h.auth(post) or 'X-GNM-Client' in headers:return fail(403)
    g=app.review
    if not post:
        if path=='/api/review/status':h.reply(200,g.state());return True
        m=re.fullmatch('/api/review/report/([0-9a-f]{32})',path)
        if m:h.reply(200,dict(report=g.latest(m[1])));return True
        return fail(404)
    if 'Transfer-Encoding' in headers or len(headers.get_all('Content-Length',[]))!=1 or headers.get_content_type()!='application/json':return fail(400)
    try:n=int(headers['Content-Length'])
    except ValueError:return fail(400)
    if not 0<=n<=(14000000 if path in ('/api/review/grant','/api/review/refresh') else 32768):return fail(413)
    if not app.slots.acquire(False):return fail(429)
    try:
        try:d=json.loads(h.rfile.read(n).decode('utf-8'))
        except (ValueError,RecursionError):return fail(400)
        if type(d)!=dict:return fail(400)
        action=path.rsplit('/',1)[1]
        if bridge and path in ('/bridge/request','/bridge/status','/bridge/disconnect','/bridge/view','/bridge/submit','/bridge/edit'):
            try:res=g.bridge(who,action,d)
            except pipe.InputError as e:return fail(403,str(e))
        elif not bridge and path in ('/api/review/grant','/api/review/revoke','/api/review/decline','/api/review/refresh'):
            res=g.web(action,d)
        else:return fail(404)
        h.reply(200,res);return True
    finally:app.slots.release()
