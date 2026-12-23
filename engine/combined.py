"""Bake four portrait cameras into the body with optional local shape transfer."""
from pathlib import Path
import json, sys
from runtime import HEAD, head_to_body, CAMERA_RANGE
import cv2
import numpy as np
from PIL import Image
import body, body_views, face, face_views
from body_views import ramp

def progress(p,label):
    print("PROGRESS",p,label,file=sys.__stdout__,flush=True)

def portrait(job, *, standalone=False):
    folder=job if standalone else job/'head'
    if folder.is_symlink() or (not standalone and folder.resolve().parent!=job):
        raise face.InputError("얼굴 사진 저장 경로를 확인해 주세요.")
    fit=folder/'fit'
    face.progress=lambda p,label:progress(3+int(.40*p),label)
    config=job/'portrait.json'
    opts=json.loads(config.read_text('utf8')) if config.is_file() else {}
    distance=opts.get('distance',face.CAMERA_CM)
    if type(distance) is not int or not CAMERA_RANGE[0]<=distance<=CAMERA_RANGE[1]:
        raise face.InputError('촬영 거리는 20~1000cm 사이로 설정해 주세요.')
    if not face.cache_valid(folder,fit,distance):
        with Image.open(folder/'front.png') as photo:
            face.fit_portrait(folder,photo.convert('RGB'),fit,distance)
    if not face.cache_valid(folder,fit,distance):
        raise face.InputError("얼굴 기준점 저장 결과를 확인할 수 없습니다.")
    return Portrait(folder,fit,opts.get('identity',0),opts.get('earDetail',False),opts.get('profileSide','auto'), standalone=standalone, distance=distance)

def restrict_ear(slot,photo,points,weight,template,ears):
    """A profile's visible ear must not also be projected on the skull behind it."""
    for sign in (1,-1):
        side=template[:,0]*sign>0
        ear=ears & side
        xy=points[ear]
        lo,hi=xy.min(0),xy.max(0)
        extent=np.maximum(hi-lo,1.)
        center=(lo+hi)*.5
        # Suppress projection of the far ear and the part of the scalp it occludes.
        if slot!=4 and (slot==2)!=(sign>0):
            weight[ear]=0
            continue
        distance=np.linalg.norm((points-center)/extent,axis=1)
        around=side&~ear
        weight[around]*=ramp(distance[around],1.12,1.52)
        if slot==4:continue
        # Locate the visible folds using local contrast inside the expected ear box.
        gray=cv2.cvtColor(photo[0],cv2.COLOR_RGB2GRAY).astype('f')
        sigma=max(1.,extent[1]*.04)
        texture=np.abs(gray-cv2.GaussianBlur(gray,(0,0),sigma))
        yy,xx=np.nonzero((texture>4)&(photo[1]>0))
        offsets=(np.column_stack((xx,yy))-center)/extent
        importance=np.minimum(texture[yy,xx],30)*np.exp(-.5*((offsets/[.50,.32])**2).sum(1))
        if importance.sum()>1:
            shift=np.average(offsets,axis=0,weights=importance)
            points[ear]+=np.clip(shift,[-.42,-.16],[.42,.16])*extent

class Portrait:
    def __init__(self,folder,fit,percent=0,detail=False,profile_side='auto', *, standalone=False, distance=face.CAMERA_CM):
        if type(percent) is not int or not 0<=percent<=100 or type(detail) is not bool:
            raise face.InputError('얼굴 형상 반영률과 귀 설정을 확인해 주세요.')
        if profile_side not in ('auto','2','6'):
            raise face.InputError('얼굴 형상 기준 측면을 확인해 주세요.')
        self.standalone=standalone
        self.profile_side=profile_side
        self.percent=percent
        self.detail=detail
        self.ear_reports={}
        progress(39,"얼굴 정면 기준점과 사진 방향 정렬")
        with np.load(HEAD) as d:
            template=d['template_vertex_positions']
            tri=d['triangles']
            self.mirror=d['mirror_indices']
            if not np.array_equal(self.mirror[self.mirror],np.arange(len(template))):
                raise face.InputError('GNM 머리 좌우 대응표를 확인해 주세요.')
            groups=dict(zip(d['vertex_group_names'],d['vertex_groups']>.5))
        with np.load(fit/'geometry.npz') as d:
            vertices=d['vertices']
            self.pt=d['vertices2d'].astype('f')
            if percent:
                from t_face import indices
                self.observed=d['landmarks'].astype(float)
                ids=indices()
                if (ids.shape!=(729,) or not np.allclose(self.pt[ids],d['projected'],atol=.02)
                        or not np.allclose(d['world'][ids],d['worldLandmarks'],atol=1.e-6)):
                    raise face.InputError('정면 사진의 GNM 추적점 번호가 일치하지 않습니다.')
            if not np.array_equal(tri,d['faces']) or not np.isfinite(self.pt).all():
                raise face.InputError("얼굴 기준점과 모델이 일치하지 않습니다.")
        self.surface=template,groups,tri,None
        self.profiles={}
        self.side_points={}
        self.side_sigma={}
        self.detections={}
        self.views={}
        if standalone and percent:
            vertices=self.fit_views(folder,fit,distance*10.)
        self.vertices=vertices
        self.ear_delta=np.zeros_like(vertices,dtype=float)
        front=cv2.imdecode(np.fromfile(fit/'source.png',np.uint8),1)
        self.front=front
        x,y,z=template.T
        alpha=ramp(z,.039,.089)*ramp(y,.18,.211)*(1-ramp(y,.342,.396))*(1-ramp(abs(x),.054,.074))
        alpha[groups['hockey_mask']&(abs(x)<.052)&(y>.202)&(y<.333)]=1
        alpha[groups['ears']]=0
        border=np.median(np.vstack([front[0],front[:len(front)//2,0],front[:len(front)//2,-1]]),axis=0)
        fg=(np.max(abs(front.astype('f')-border),axis=2)>18).astype('uint8')
        d=cv2.distanceTransform(fg,cv2.DIST_L2,5)
        margin=cv2.remap(d,self.pt[:,None],None,cv2.INTER_LINEAR).ravel()
        alpha*=ramp(margin*627/len(front),2,16)
        shell=face_views.Silhouette(vertices.astype(float)*1000,tri[groups['skin'][tri].all(1)],groups['skin_exterior'])
        normals=body.normals(vertices,tri)
        self.surface=template,groups,tri,margin*627/len(front)
        self.ear_valid={}
        front_tex=body_views.pad_colors(front,cv2.erode(fg,np.ones((3,3),'uint8')))
        self.cameras=[(front_tex,self.pt,alpha)]
        self.scores={}
        self.slots=[0]
        for slot in (2,4,6):
            if standalone and not (folder/f'view{slot}.png').is_file():
                # Fixed camera indices let the texture and ear solvers share
                # the combined layout. Missing views cast no colour/shape vote.
                if slot!=4:
                    if detail or profile_side==str(slot):
                        raise face.InputError('귀와 형상 설정에 필요한 측면 사진이 없습니다.')
                    self.ear_valid[slot//2-1]=np.zeros(len(template))
                self.cameras.append((front_tex,self.pt,np.zeros(len(template))))
                continue
            self.slots.append(slot)
            fit2,photo=face_views.capture(folder,slot,shell)
            if ((self.percent or detail) and slot in (2,6) and
                    profile_side in ('auto',str(slot)) and str(slot) not in self.detections):
                from side_tracks import detect
                progress(40,"얼굴 형상 기준 측면과 GNM 729개 추적점 확인")
                self.profiles[slot]=photo
                self.side_points[slot],self.detections[str(slot)]=detect(slot,photo[0],self.side_sigma)
            _,weight=face_views.tint(photo,fit2,shell,normals,template,groups['skin_exterior'])
            lift=shell.top-shell.xyz[:,1]
            u=fit2['centre']+fit2['scale']*(shell.xyz@fit2['axis']+fit2['tilt']*(lift-105.))
            v=fit2['y'][0]+fit2['scale']*(lift-shell.depth[0])
            points=self.views[slot][1].copy() if slot in self.views else np.column_stack((u,v))
            restrict_ear(slot,photo,points,weight,template,groups['ears'])
            if detail and slot in (2,6):
                from ear_detail import refine
                points,delta,report=refine(slot,photo,points,template,groups,tri,fit2['scale'])
                if not np.isfinite(points).all() or not np.isfinite(delta).all():
                    raise face.InputError('귀 보정 좌표를 확인해 주세요.')
                side=groups['ears']&((template[:,0]>0)==(slot==2))
                self.ear_delta[side]=delta[side]
                self.ear_reports[str(slot)]=report
            margin=cv2.remap(cv2.distanceTransform(photo[1],cv2.DIST_L2,5),
                            points.astype('f')[:,None,:],None,cv2.INTER_LINEAR).ravel()
            self.ear_valid[slot//2-1]=ramp(margin/fit2['scale'],.7,4.)
            padded=body_views.pad_colors(cv2.cvtColor(photo[0],cv2.COLOR_RGB2BGR),
                                         cv2.erode(photo[1],np.ones((3,3),'uint8')))
            self.cameras.append((padded,points,weight))
            self.scores[str(slot)]=round(float(fit2['score']),3)
        self.mapping=head_to_body()
        if detail:
            from portrait_surface import profile_border
            self.ear_border=profile_border(self)

    def fit_views(self,folder,fit,distance):
        """Solve one identity from the front photo and the reference profile (face mode)."""
        import views_fit
        from side_tracks import detect
        from profile_symmetry import select_side
        lens=json.loads((fit/'fit.json').read_text('utf8'))
        size=lens['width'],lens['height']
        focal=.5*max(size)/np.tan(np.radians(lens['fov_degrees'])/2)
        photos,found={},{}
        for slot in (2,6):
            if not (folder/f'view{slot}.png').is_file():continue
            progress(40,"얼굴 형상 기준 측면과 GNM 729개 추적점 확인")
            photos[slot]=face_views.read_photo(folder/f'view{slot}.png',slot)[:2]
            points,info=detect(slot,photos[slot][0],self.side_sigma)
            found[slot]=points
            if self.profile_side in ('auto',str(slot)):
                self.profiles[slot]=photos[slot]
                self.side_points[slot],self.detections[str(slot)]=points,info
        template=self.surface[0].astype(float)*1000.
        side,self.selection=select_side(self,template)
        model=views_fit.Model()
        views={0:views_fit.view_front(model,self.observed,size,focal)}
        def lateral(slot,points):
            return views_fit.view_side(model,slot,points,self.side_sigma[slot],photos[slot][1],distance)
        if side:
            progress(43,"기준 측면 정밀 추적")
            points,info=detect(side,photos[side][0],self.side_sigma,precise=True)
            if points is not None:
                found[side],self.side_points[side],self.detections[str(side)]=points,points,info
            views[side]=lateral(side,found[side])
        progress(48,"정면과 측면에서 얼굴 형상 계산")
        theta=views_fit.solve(model,list(views.values()))
        # The other profile gets a camera for its colours, never a vote on the shape.
        for slot,points in found.items():
            if points is not None and slot not in views:
                views[slot]=lateral(slot,points)
                views_fit.solve(model,[views[slot]],theta)
        self.solution=model,theta,views
        posed=model.shape(theta)
        for slot,view in views.items():
            mask=photos[slot][1] if slot else views_fit.foreground(cv2.imdecode(np.fromfile(fit/'source.png',np.uint8),1))
            self.views[slot]=(view,view.project(model,posed,model.neck).astype('f'),
                              *views_fit.coverage(view,model,posed,mask))
        # The frontal fit stays the reference for the features of the face. Only
        # the neck follows the pose that the photos agree on.
        low=(model.neck*self.surface[1]['skin'])[:,None].astype('f')
        self.pt=self.pt*(1-low)+self.views[0][1]*low
        return (posed/1000.).astype('f')

    def neutral(self):
        """The solved identity without expression, left and right matched (metres).

        GNM Head's own zero pose pushes the neck forward. Carry the nod of the neck
        in the reference profile; the head stays in place, so expressions and the
        face do not move. A front photo alone cannot show the nod.
        """
        model,theta,views=self.solution
        delta=model.shape(theta[:model.count])-model.template
        delta=.5*(delta+delta[self.mirror]*[-1.,1.,1.])
        side=self.selection['selected']
        nod=views[side].pose[6] if side else 0.
        report=model.report(theta,views)
        report['neckNodDeg']=round(float(np.degrees(nod)),2)
        return model.nod(model.template+delta,nod)/1000.,report

    def shape(self,model,v):
        from portrait_surface import apply_shape
        return apply_shape(self,model,v)

    def ear_tiles(self,src,uv,faces,texture):
        from portrait_surface import bake_ears
        return bake_ears(self,src,uv,faces,texture)

    def head_sources(self,ids,head):
        # Keep the facial cameras independent of body colour. Do not normalize
        # near-zero confidence into a bright background or a displaced ear.
        template,groups,tri,front_margin=self.surface
        x,y,z=template.T
        active=np.zeros(len(x),bool)
        active[ids[head]]=True
        front=self.cameras[0][2].copy()
        core=groups['nose_region']|groups['upper_lip']|groups['lower_lip']
        for key in ('left_orbital_region','right_orbital_region','chin_region','left_brow_region','right_brow_region','middle_brow_region'):
            core|=groups[key]
        front[core]=1.
        # A reliable frontal sample owns the centre, with the profile cameras
        # taking over along the sides. Never mix through the opposite ear.
        front=np.maximum(front,ramp(z,.062,.108)*ramp(y,.172,.195)*(1-ramp(y,.342,.396))*
                         (1-ramp(abs(x),.049,.080))*ramp(front_margin,1.5,9))
        # A profile shot can place the tail of an eyebrow on the temple.
        # Let the high-resolution frontal photo keep ownership through the brow.
        front=np.maximum(front,ramp(z,.045,.079)*ramp(y,.277,.301)*(1-ramp(y,.325,.36))*
                         (1-ramp(abs(x),.054,.071))*ramp(front_margin,3.,12.))
        front[groups['ears']]=0.
        front[core]=1.
        aux=np.column_stack([c[2] for c in self.cameras[1:]])
        for slot,(_,_,shown,_) in self.views.items():
            # A solved camera places the photo exactly, so visibility decides.
            if slot:aux[:,slot//2-1]=shown
            else:front=np.where(core,front,front*ramp(shown,.05,.45))
        ear=groups['ears']
        aux[ear,1]=0.
        for col,sign in ((0,1),(2,-1)):
            use=ear&(sign*x>0)
            aux[use,col]=self.ear_valid[col][use]
            aux[ear&~use,col]=0.
        # Do not project the outer end of a second eyebrow across the temple.
        # Missing samples are filled along the scalp, never from the T image.
        temple=ramp(y,.264,.286)*(1-ramp(y,.321,.341))*ramp(z,.029,.052)
        if not self.views:aux[~ear]*=1-temple[~ear,None]
        aux=aux**2
        tot=aux.sum(1)
        aux/=np.maximum(tot[:,None],1e-10)
        # Smooth the transition to interpolation only where no camera has
        # a useful incidence angle. Never consult the T image for this fill.
        reliability=ramp(np.sqrt(tot),.006,.073)
        front=np.where((tot<1e-5)&(front>.15),1.,front)
        other=aux*((1-front)*reliability)[:,None]
        weights=np.column_stack((front,other))
        if self.views:
            # Each view has its own neck pose here, so the jaw and neck can keep
            # their photographed colour. Weigh the photos by what they show. The
            # same goes for the scalp and for the tail of the eyebrows, which the
            # front photo only grazes.
            free=np.maximum(1-ramp(y,.190,.232),ramp(y,.334,.352))
            free=np.maximum(free,ramp(y,.284,.294)*ramp(abs(x),.046,.054))
            seen=np.zeros_like(weights)
            for slot,(_,_,shown,_) in self.views.items():seen[:,slot//2]=shown**2
            total=seen.sum(1)
            seen*=(ramp(np.sqrt(total),.04,.35)/np.maximum(total,1.e-10))[:,None]
            weights+=free[:,None]*(seen-weights)
        elif self.percent or self.detail:
            # Under the jaw the frontal silhouette can otherwise duplicate the
            # chin across the neck. Keep measured colour on front-facing skin.
            facing=body.normals(self.vertices.astype(float),tri)[:,2]
            underside=(1-ramp(y,.183,.217))*ramp(z,.032,.068)*(1-ramp(facing,.03,.58))
            weights[:,0]*=1-underside
            # An almost tangent jaw or neck projects into the backdrop or a
            # very different patch of skin. Extrapolate over the hidden strip.
            jaw=(1-ramp(y,.185,.215))*ramp(z,.035,.07)*(1-ramp(z,.104,.123))
            weights*=1-jaw[:,None]
        visible=weights.sum(1)
        good=active&(visible>.60)
        pixels=[cv2.remap(img,uv.astype('f')[:,None,:],None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)[:,0].astype(float)
                for img,uv,_ in self.cameras]
        gain,cast=self.level(pixels,active) if self.views else (np.ones_like(weights),np.zeros((len(x),4,3)))
        colors=np.zeros((len(x),3),np.float64)
        for j,px in enumerate(pixels):
            colors+=weights[:,j,None]*(gain[:,j,None]*px+cast[:,j])
        colors/=np.maximum(visible[:,None],1e-10)
        # Harmonic extension on connected head skin. Unlike nearest UV padding,
        # this cannot copy an eyelid into the temple across an atlas cut.
        from scipy.sparse import coo_matrix,diags
        from scipy.sparse.linalg import spsolve
        surface=tri[active[tri].all(1)]
        a=surface.ravel();b=surface[:,[1,2,0]].ravel()
        graph=coo_matrix((np.ones(len(a)),(a,b)),shape=(len(x),len(x))).tocsr()
        graph=graph+graph.T
        if self.detail:
            seam,border=self.ear_border
            weights[seam]=0.
            colors[seam]=border[seam]
            # Use the same measured seam colours as boundary conditions for
            # the scalp solve. Without them it inherits canal shadows.
            good[seam]=active[seam]
            ring=(graph@seam.astype(float)>0)&active&~seam&~ear
            good[ring]=False
            weights[ring]=0.
        low=np.flatnonzero(active&~good)
        if len(low):
            if not good.any():raise ValueError('유효한 얼굴 표면 색상이 없습니다.')
            prior=np.median(colors[good],axis=0)
            L=diags(np.asarray(graph.sum(1)).ravel()+1.e-6)-graph
            colors[low]=spsolve(L[low][:,low],graph[low][:,good]@colors[good]+1.e-6*prior)
        # A separate head has no body camera below the chin. Continue
        # measured portrait colour down its neck on the skin graph instead.
        neck=np.zeros_like(y) if self.standalone else 1-ramp(y,.136,.175)
        weights*=1-neck[:,None]
        fill=np.clip(1-neck-weights.sum(1),0,1)
        if not np.isfinite(colors[active]).all() or np.any(weights.sum(0)[np.asarray(self.slots)//2]<1):
            raise ValueError("방향별 얼굴 텍스처 영역을 찾지 못했습니다.")
        self.coverage=dict(bodyAboveNeckMax=float(neck[active&(y>=.175)].max()),
                           frontCoreMin=float(weights[core&active,0].min()),
                           interpolatedVertices=int(np.count_nonzero(active&(fill>.01))),
                           weightError=float(np.max(abs(neck+fill+weights.sum(1)-1))))
        return weights*gain,neck,colors*fill[:,None]+(weights[:,:,None]*cast).sum(1)

    def level(self,pixels,active):
        """Brightness factor and colour offset per vertex and photo that hide where photos meet.

        Skin darkens towards the outline of every photo. Compare the broad tone of
        each photo with the photo that faces the skin best; its detail stays as is.
        """
        from scipy.sparse import coo_matrix,diags
        from scipy.sparse.linalg import splu
        tri=self.surface[2]
        surface=tri[active[tri].all(1)]
        a=surface.ravel();b=surface[:,[1,2,0]].ravel()
        graph=coo_matrix((np.ones(len(a)),(a,b)),shape=(len(active),)*2).tocsr()
        graph=((graph+graph.T)>0).astype(float)
        smooth=diags(np.asarray(graph.sum(1)).ravel()+1.e-6)-graph
        trust=np.zeros((len(active),len(pixels)))
        for slot,(_,_,shown,facing) in self.views.items():trust[:,slot//2]=shown*np.maximum(facing,0.)**3
        trust[:,2]=self.cameras[2][2]
        trust*=active[:,None]
        used=np.flatnonzero(trust.max(0)>.1)
        tone=np.zeros((*trust.shape,3))
        for j in used:
            solve=splu((diags(trust[:,j]+1.e-6)+4.*smooth).tocsc()).solve
            tone[:,j]=solve(trust[:,j,None]*pixels[j])
        share=(trust**2+1.e-9)[:,:,None]
        best=(share*tone)[:,used].sum(1)/share[:,used].sum(1)
        gain,cast=np.ones_like(trust),np.zeros_like(tone)
        for j in used:
            gain[active,j]=np.clip(best.mean(1)/np.maximum(tone[:,j].mean(1),8.),.78,1.28)[active]
            cast[active,j]=np.clip(best-gain[:,j,None]*tone[:,j],-14.,14.)[active]
        return gain,cast


    def apply(self,model,src,uv,faces,texture):
        progress(86,"전신 비율을 유지하며 얼굴 4방향 텍스처 합성")
        reverse=np.full(len(model.template),-1,int)
        reverse[self.mapping]=np.arange(len(self.mapping))
        ids=reverse[src]
        xy=uv*[2048,2304]
        tile=xy[:,1]>=2048
        head=(xy[:,0]<1024)&(xy[:,1]<1024)
        if np.any(ids[head|tile]<0) or np.any(head[faces].any(1)^head[faces].all(1)):
            raise ValueError("전신 머리 영역의 UV 구조가 변경되었습니다.")
        tris=faces[head[faces].all(1)]
        if not np.array_equal(src[faces],model.tri):
            raise ValueError("전신 정점 순서를 확인해 주세요.")
        weights,neck,fill=self.head_sources(ids,head)
        attrs=[np.column_stack([xy-.5,neck[ids]]).astype('f')]
        images=[texture]
        for (image,pt,_),weight in zip(self.cameras,weights.T):
            images.append(image)
            attrs.append(np.column_stack((pt[ids],weight[ids])).astype('f'))
        face_atlas=body_views.bake((xy[tris]*2-.5).astype('f'),tris,attrs,images,fill[ids].astype("f"))
        xy[head]=xy[head]*2+[2048,0]
        # Use a dedicated native-resolution patch only for inner eye and mouth UVs.
        pts=self.pt[ids[tile]]
        lo=np.maximum(np.floor(pts.min(0)).astype(int)-10,0)
        hi=np.minimum(np.ceil(pts.max(0)).astype(int)+11,self.front.shape[1::-1])
        if (hi<=lo).any() or (pts<lo).any() or (pts>=hi).any():
            raise ValueError("정면에서 눈과 입이 모두 보이도록 촬영해 주세요.")
        patch=self.front[lo[1]:hi[1],lo[0]:hi[0]]
        atlas=np.zeros((max(2304,2048+len(patch)),4096,3),np.uint8)
        atlas[:2304,:2048]=texture
        atlas[:2048,2048:]=face_atlas
        atlas[2048:2048+len(patch),2048:2048+patch.shape[1]]=patch
        xy[tile]=pts-lo+[2048.5,2048.5]
        return xy/atlas.shape[1::-1],atlas,dict(slots=[0,2,4,6],scores=self.scores,coverage=self.coverage,
            weightSum=weights.sum(0).round(2).tolist(),headSize=2048,atlas=list(atlas.shape[1::-1]))

if __name__=='__main__':
    sys.addaudithook(face.offline)
    try:
        job=Path(sys.argv[1]).resolve(strict=True)
        if job.parent!=face.ROOT/'jobs':raise face.InputError("작업 경로가 올바르지 않습니다.")
        head=portrait(job)
        body.progress=lambda p,label:progress(41+int(p*.54),label)
        body.main(job,head)
        progress(99,"전신과 얼굴 통합 완료")
    except (face.InputError,body.PhotoError,ValueError) as exc:
        msg=str(exc)
        print("ERROR",msg if any('가'<=c<='힣' for c in msg) else "사진의 방향과 구도를 확인해 주세요.",flush=True)
        print(type(exc).__name__, file=sys.stderr)
        sys.exit(2)
