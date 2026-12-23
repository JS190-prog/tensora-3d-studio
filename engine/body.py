"""Offline whole-body fit. Coordinates are measured in thousandths of subject height."""
import os
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
os.environ["JAX_PLATFORMS"] = "cpu"

import json
import shutil
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation


if __package__:
    from .runtime import BODY as MODEL
else:
    from runtime import BODY as MODEL

cv2.setNumThreads(3)


class PhotoError(Exception):
    pass


def progress(percent, label):
    print(f"PROGRESS {percent} {label}", flush=True)


def intervals(mask):
    """Half-open interval enclosing each occupied row, in pixel boundary units."""
    row = np.column_stack((mask.argmax(1), mask.shape[1] - mask[:, ::-1].argmax(1)))
    row[~mask.any(1)] = -1
    return row


def recover_leg_space(mask, raw, top, height, cx):
    """Keep long, central background runs, even if the soles touch below them."""
    # RETR_EXTERNAL intentionally fills holes in clothes. A floor shadow can
    # turn the entire inter-leg space into one such hole. Inspect only missing
    # background near the lower midline; never cut into foreground pixels.
    y0, y1 = top + int(.46*height), top + int(.985*height)
    x0, x1 = max(0, int(cx-.21*height)), min(mask.shape[1], int(cx+.21*height))
    region = mask[y0:y1,x0:x1]
    lost = region & (1-raw[y0:y1,x0:x1])
    if not lost.any():
        return
    _, ids, stats, _ = cv2.connectedComponentsWithStats(lost)
    for k, (x,y,w,h,area) in enumerate(stats[1:],1):
        if h < .04*height or w > .34*height or abs(x+x0+w*.5-cx) > .045*height:
            continue
        if y+y0+h < top+.665*height or y+y0 > top+.92*height:
            continue
        # Both legs must flank this gap, excluding an outer edge or a floor patch.
        ys, xs = np.nonzero(ids[y:y+h,x:x+w]==k)
        ys += y
        xs += x
        rows = intervals(region)
        ok = (xs-rows[ys,0] >= .014*height) & (rows[ys,1]-xs >= .014*height)
        if np.mean(ok) >= .95:
            region[ys,xs] = 0


class Photo:
    def __init__(self, path, side=False, view=0):
        label = "옆면" if side else "정면"
        im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        if im is None or min(im.shape[:2]) < 100:
            raise PhotoError(f"{label} 사진을 읽을 수 없거나 너무 작습니다.")
        original_width = im.shape[1]
        scale = min(1.0, 1800 / max(im.shape[:2]))
        if scale < 1.0:
            im = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        # Robust border colour. The largest foreground component has to pass
        # independent silhouette checks before the model is loaded.
        h, w = im.shape[:2]
        b = max(2, min(w,h) // 100)
        border = np.concatenate([a.reshape(-1,3) for a in
                                 (im[:b], im[-b:], im[:, :b], im[:, -b:])])
        bg = np.median(border, axis=0)
        spread = np.percentile(np.abs(border - bg).max(1), 88)
        bad_bg = f"{label}에서 한 사람의 윤곽을 찾지 못했습니다. 옷과 대비되는 단색 배경을 사용해 주세요."
        if spread > 45:
            raise PhotoError(bad_bg)
        diff = cv2.absdiff(cv2.GaussianBlur(im, (3,3), 0), tuple(bg) + (0.,))
        binary = (diff.max(2) > max(6, 1.35 * spread + 3)).astype("uint8")
        k = max(3, round(h/400) | 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k,k))
        raw = binary
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(binary)
        if count < 2:
            raise PhotoError(bad_bg)
        ranked = np.argsort(stats[1:, 4])[::-1] + 1
        x, y, width, height, area = map(int, stats[ranked[0]])
        if (height < max(220, h*.36) or area < .04*height**2 or
                (len(ranked)>1 and stats[ranked[1],4] > .15*area)):
            raise PhotoError(bad_bg)
        if min(x,y,w-x-width,h-y-height) < 1:
            raise PhotoError(f"{label} 사진 가장자리에 여백을 두고 머리부터 손끝·발끝까지 모두 넣어 주세요.")
        self.mask = (labels == ranked[0]).astype("uint8")
        self.foreground = self.mask.copy()
        contours, _ = cv2.findContours(self.mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(self.mask, contours, -1, 1, cv2.FILLED)
        self.image = im
        self.step = height / 1000
        self.source_step = self.step * original_width / w
        self.top = y
        self.rows = intervals(self.mask)
        self.cols = intervals(self.mask.T)
        profile = self.rows[self.iy(np.arange(1000))]
        centre = profile.mean(1)
        widths = np.diff(profile, axis=1).ravel() / self.step
        self.cx = float(np.median(centre[300:520]))
        self.width_ratio = width / height
        if not side and view in (0,4):
            recover_leg_space(self.mask,raw,y,height,self.cx)
            self.foreground &= self.mask
        if view in (1,3,4,5,7):
            if not .34 < self.width_ratio < 1.42 or not 68 < np.median(widths[300:485]) < 390:
                raise PhotoError("사선과 뒷면은 양팔을 벌린 전신 사진을 사용해 주세요.")
            return
        if side:
            if (not .09 < width/height < .52 or
                    not 55 < np.median(widths[270:490]) < 240 or
                    np.median(widths[705:885]) > 157):
                raise PhotoError("옆면에는 몸을 90도 돌려 옆에서 촬영한 한 사람의 전신을 넣어 주세요.")
            toe = np.median(centre[968:988]) - np.median(centre[855:913])
            self.direction = 1 if toe > 0 else -1
            return
        t_message = "단색 배경에서 양팔을 어깨 높이로 수평으로 벌린 정면 전신 사진을 사용해 주세요."
        if (not .69 < width/height < 1.38 or
                not 95 < np.median(widths[315:495]) < 355 or
                not 45 < np.median(widths[35:87]) < 240 or
                not 68 < np.median(widths[700:895]) < 480 or
                abs(np.median(centre[40:95]) - self.cx) > .095 * height):
            raise PhotoError(t_message)
        self.span = min(self.cx-x, x+width-self.cx)/self.step
        if self.span < 337 or abs(self.cx-(x+width*.5))/height > .075:
            raise PhotoError(t_message)
        for sign in (-1, 1):
            ids = np.arange(.42, .86, .01) * self.span * sign
            arms = (self.cols[self.ix(ids)] - self.top)/self.step
            thickness = np.diff(arms, axis=1).ravel()
            if (not 105 < np.median(arms.mean(1)) < 278 or
                    not 15 < np.median(thickness) < 110 or
                    np.ptp(arms.mean(1)) > 100):
                raise PhotoError(t_message)
        split = int(round(self.cx))
        self.legs = [intervals(self.mask[:,:split]), intervals(self.mask[:,split:])+split]
        lower = self.iy(np.arange(678,921))
        for leg in self.legs:
            if not 19 < np.median(np.diff(leg[lower], axis=1))/self.step < 163:
                raise PhotoError(t_message)
        gap = (self.legs[1][lower,0] - self.legs[0][lower,1])/self.step
        # Narrow but persistent negative space is a measurement, even at 1 px.
        # If the calves touch, use only the observed outer edges and GNM prior.
        self.contact = np.percentile(gap,80) < 3
        if self.contact and np.count_nonzero(gap>0) < .04*len(gap):
            ankle = np.median(widths[880:928])
            calf = np.median(widths[730:810])
            if not (50 < ankle < 190 and .38*calf < ankle < .96*calf
                    and np.median(widths[945:978]) > 1.04*ankle):
                raise PhotoError("정면 사진에서 다리와 발목 윤곽을 확인하기 어렵습니다. 두 발이 보이는 전신 사진을 사용해 주세요.")

    def iy(self, y):
        return np.clip((self.top+self.step*y).astype(int), 0, len(self.rows)-1)

    def ix(self, x):
        return np.clip((self.cx+self.step*x).astype(int), 0, len(self.cols)-1)


def unit(x):
    return x / max(np.linalg.norm(x), 1e-9)


def align(a, b):
    a, b = unit(a), unit(b)
    return Rotation.from_rotvec(unit(np.cross(a,b))*np.arccos(np.clip(a@b,-1,1))).as_matrix()


class Body:
    def __init__(self):
        from gnm.shape import gnm_numpy
        self.model = gnm_numpy.GNM.from_custom_file(str(MODEL))
        with np.load(MODEL) as archive:
            self.tri = archive["triangles"].astype(np.int32)
            self.joints = archive["template_joint_positions"].astype(float)
            self.parents = archive["joint_parent_indices"]
            self.template = archive["template_vertex_positions"]
            self.groups = dict(zip(archive["vertex_group_names"],archive["vertex_groups"]>.5))
            skeletal = np.zeros((61,352))
            skeletal[:,:61] = archive["skeletal_pca_mapping"]
        # Share bone length controls between corresponding limbs.
        for start, other, size in [(5,29,24),(53,57,4)]:
            a, b = skeletal[:,start:start+size], skeletal[:,other:other+size]
            a[:] = b[:] = (a+b)/2
        # SVD removes redundant symmetric skeletal directions without changing the prior.
        _, weights, directions = np.linalg.svd(skeletal[:,:61],full_matrices=False)
        rank = int(np.count_nonzero(weights>1e-6))
        basis = np.zeros((rank+48+6,352))
        basis[:rank,:61] = weights[:rank,None]*directions[:rank]
        basis[rank:] = np.eye(352)[np.r_[61:109,161:167]]
        self.basis = basis.astype("f")
        self.prior = np.r_[np.full(rank,6.8), np.full(48,6.1), np.full(6,9.0),
                           np.full(7,5.), 6., 6., 5.]
        self.identity_size = len(basis)

    def pose(self, controls):
        # Convert a horizontal T stance from world to GNM's joint frames.
        up, fore, hand, thigh, shin, hip_z, knee_z = (
            np.array([.006,.0,-.07,.002,.0,.034,-.021]) +
            np.array([.021,.022,.106,.027,.025,.018,.016])*controls)
        joints = self.joints
        worlds = np.tile(np.eye(3), (64,1,1))
        for arm,leg,sign in [(8,56,-1),(32,60,1)]:
            for index, target in [(arm+1,[sign*.257,up,0]),
                                  (arm+2,[sign*.249,fore,.006]),
                                  (leg,[sign*thigh,-.423,hip_z]),
                                  (leg+1,[sign*shin,-.41,knee_z])]:
                worlds[index] = align(joints[index+1]-joints[index],np.array(target))
            forward = unit(joints[arm+12]-joints[arm+3])
            normal = unit(np.cross(joints[arm+8]-joints[arm+20],forward))
            target = unit(np.array([sign,hand,.065]))
            palm = unit(np.cross([0,0,1.],target))
            source_frame = np.column_stack((forward,normal,np.cross(forward,normal)))
            target_frame = np.column_stack((target,palm,np.cross(target,palm)))
            worlds[arm+3:arm+24] = target_frame @ source_frame.T
            worlds[leg+2:leg+4] = Rotation.from_rotvec([0,-sign*.1,0]).as_matrix()
        local = worlds.copy()
        local[1:] = worlds[self.parents[1:]].transpose(0,2,1) @ worlds[1:]
        rotations = Rotation.from_matrix(local).as_rotvec().astype("f")
        return self.model.world_aligned_to_bone_aligned_rotations(rotations)

    def vertices(self,x):
        identity = x[:self.identity_size].astype("f") @ self.basis
        angles = self.pose(x[self.identity_size:-3])
        return self.model(identity=identity,rotations=angles)

    def project(self,x,v):
        s = (1000 / 1.71) * (1 + x[-3]*.04)
        return v*np.array([s,-s,s]) + [0,1000+x[-2]*14,x[-1]*17]

    def linearize(self,x,v):
        """Finite differences in batches, restricted to the statistical subspace."""
        count = self.identity_size
        identity = x[:count].astype("f") @ self.basis
        angles = self.pose(x[count:-3])
        jac = np.zeros((*v.shape,len(x)),dtype=np.float32)
        s = (1000 / 1.71) * (1 + x[-3]*.04)
        for start in range(0,count,12):
            delta = self.basis[start:start+12] * .15
            vv = self.model(identity=identity+delta,
                            rotations=np.broadcast_to(angles,(len(delta),64,3)).copy())
            jac[:,:,start:start+len(delta)] = ((vv-v)/.15).transpose(1,2,0)
        for j in range(count,count+7):
            z = x.copy()
            z[j] += .02
            jac[:,:,j] = (self.vertices(z)-v)/.02
        jac *= np.array([s,-s,s])[None,:,None]
        jac[:,:,-3] = v*np.array([1,-1,1])*(1000/1.71)*.04
        jac[:,1,-2] = 14
        jac[:,2,-1] = 17
        return jac


def profile(edges, axis, coord, levels, points):
    """Exact projected mesh intersections and their local derivatives."""
    a,b = edges.T
    ua, ub = points[a,axis],points[b,axis]
    first = np.searchsorted(levels,np.minimum(ua,ub))
    counts = np.searchsorted(levels,np.maximum(ua,ub))-first
    hit = np.repeat(np.arange(len(edges)),counts)
    if not len(hit):
        raise PhotoError("신체 윤곽이 불분명합니다. 정면 전신 사진과 자세를 확인해 주세요.")
    row = np.arange(len(hit))-np.repeat(counts.cumsum()-counts-first,counts)
    a, b = a[hit], b[hit]
    span = points[b,axis]-points[a,axis]
    p = (levels[row]-points[a,axis])/span
    distance = points[b,coord]-points[a,coord]
    value = points[a,coord] + p*distance
    order = np.lexsort((value,row))
    cut = np.flatnonzero(np.diff(row[order])) + 1
    keep = np.column_stack((order[np.r_[0,cut]],order[np.r_[cut-1,len(order)-1]])).ravel()
    return (value[keep], row[keep], a[keep], b[keep], p[keep],
            distance[keep]/span[keep])


class Fitter:
    def __init__(self, model, front, side):
        self.body = model
        self.front = front
        self.side = side
        x = np.zeros(len(model.prior))
        base = model.project(x,model.vertices(x))
        skin = model.groups["skin_exterior"]
        faces = model.tri[skin[model.tri].all(1)]
        edges = np.unique(np.sort(faces[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),1),axis=0)
        self.regions = []
        self.contours = {}
        def register(selection, axis, coord, levels, target, weight, name=None):
            local = edges[selection[edges].all(1)]
            self.regions.append((local,axis,coord,levels,target,weight))
            if name is not None:
                self.contours[name] = self.regions[-1]
        def horizontal(photo, rows, y):
            return (rows[photo.iy(y)]-photo.cx)/photo.step
        central = abs(base[:,0]) < 165
        y = np.arange(252,558,5)
        register(central,1,0,y,horizontal(front,front.rows,y),1.,"torso")
        y = np.arange(24,113,5)
        register(model.groups['head'],1,0,y,horizontal(front,front.rows,y),.62)
        for i, sign in enumerate((-1,1)):
            columns = np.sort(sign*np.arange(154,.88*front.span,5))
            arm = (front.cols[front.ix(columns)]-front.top)/front.step
            register(base[:,0]*sign>110,0,1,columns,arm,.94)
            y = np.arange(550,932,5)
            target = horizontal(front,front.legs[i],y)
            name = ("left","right")[i]
            if front.contact:
                # Do not treat an arbitrary midline as a measured inner contour.
                touching = front.legs[1][front.iy(y),0] <= front.legs[0][front.iy(y),1]
                target[touching,1-i] = np.nan
                if touching.any():
                    name = None  # skip local stretching against unobserved edges
            register((model.template[:,0]*sign>0)&(base[:,1]>440),1,0,y,target,.88,name)
        if side:
            y = np.arange(236,928,5)
            target = np.sort(side.direction*horizontal(side,side.rows,y),axis=1)
            register(central,1,2,y,target,.83,"side")
        self.skin_ids = np.flatnonzero(skin)
        self.extrema = [(0,np.argmin,-front.span,3.),(0,np.argmax,front.span,3.),
                        (1,np.argmin,3.,3.5),(1,np.argmax,994.,4.)]

    def residuals(self,points,jac=None):
        errors, derivatives = [], []
        for edges,axis,k,levels,target,weight in self.regions:
            value,row,a,b,alpha,slope = profile(edges,axis,k,levels,points)
            err = value-target[row,np.arange(len(value))%2]
            if np.isnan(err).any():
                observed = ~np.isnan(err)
                err,a,b,alpha,slope = (v[observed] for v in (err,a,b,alpha,slope))
            # Suppress hair, shoe, costume and local segmentation outliers.
            scale = weight / ((1+(err/12)**2)**.25 * np.sqrt(1+slope*slope))
            errors.append(err*scale)
            if jac is not None:
                derivative = ((jac[a,k]-slope[:,None]*jac[a,axis])*(1-alpha[:,None]) +
                              (jac[b,k]-slope[:,None]*jac[b,axis])*alpha[:,None])
                derivatives.append(derivative*scale[:,None])
        for axis,op,target,weight in self.extrema:
            i = self.skin_ids[op(points[self.skin_ids,axis])]
            errors.append(np.atleast_1d((points[i,axis]-target)*weight))
            if jac is not None:
                derivatives.append(jac[i:i+1,axis]*weight)
        if getattr(self,'multiview',None):
            extra,rows = self.multiview(points,jac)
            if len(extra):
                errors.append(extra)
                if jac is not None:derivatives.append(rows)
        return np.concatenate(errors), np.vstack(derivatives) if derivatives else None

    def run(self):
        m = self.body
        x = np.zeros(len(m.prior))
        v = m.vertices(x)
        precision = m.prior**2
        for iteration in range(9):
            progress(30+iteration*5,"전신 골격과 체형 조정")
            if iteration in (0,2,5):
                jac = m.linearize(x,v)
            points = m.project(x,v)
            errors, J = self.residuals(points,jac)
            cost = errors@errors + precision@(x*x)
            matrix = J.T@J + np.diag(precision)
            direction = -np.linalg.solve(matrix + np.diag(.007*matrix.diagonal()),
                                         J.T@errors + precision*x)
            for factor in (.8,.37,.15,.055):
                candidate = np.clip(x+direction*factor,-2.95,2.95)
                new_v = m.vertices(candidate)
                r, _ = self.residuals(m.project(candidate,new_v))
                new_cost = r@r + precision@(candidate*candidate)
                if new_cost < cost:
                    break
            else:
                break
            x, v = candidate, new_v
            if cost-new_cost < .0004*cost:
                break
        points = m.project(x,v)
        # Ease contacting thighs away from the midline using material coordinates.
        x0 = m.template[:,0]
        weights = np.clip((points[:,1]-462)/95,0,1)*np.clip((990-points[:,1])/90,0,1)
        gap = np.minimum(np.abs(x0)*155,3.5)
        offset = weights*np.sign(x0)*np.maximum(0,gap-np.sign(x0)*points[:,0])
        legs = (np.abs(x0)<.12) & (points[:,1]>462)
        if np.any(offset[legs]):
            offset[~legs] = 0.
            a,b = m.tri[:,[0,1,2]].ravel(),m.tri[:,[1,2,0]].ravel()
            degree = np.maximum(np.bincount(a,minlength=len(v)),1)
            for _ in range(4):
                offset = .6*offset + .4*np.bincount(a,weights=offset[b],minlength=len(v))/degree
            v[:,0] += offset / ((1000 / 1.71)*(1+x[-3]*.04))
            points = m.project(x,v)
        return v,points


def normals(vertices, faces):
    a,b,c = vertices[faces].transpose(1,0,2)
    raw = np.cross(b-a,c-a)
    normal = np.zeros_like(vertices)
    for j in range(3):
        np.add.at(normal,faces[:,j],raw)
    normal /= np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-10)
    return normal


def export(job, model, v, points, photo, chart_normals=None, multi=None, chest=None):
    tri = model.tri
    n = normals(v,tri)
    if not np.isfinite(v).all() or np.ptp(v[:,1]) < 1.1:
        raise PhotoError("모델을 맞추지 못했습니다. 다른 정면 전신 사진을 사용해 주세요.")
    if multi is not None and multi.diagonals:
        # Only exported coordinates receive the local hidden-surface correction.
        # Keep the body fit and all texture projections independent of diagonals.
        from body_silhouettes import hidden_shape
        raw_normals=n
        change,report=hidden_shape(model,multi.photos|multi.diagonals,points,v,n)
        multi.info['hiddenShape']=report
        v=v+change
        n=normals(v,tri)
    else:
        raw_normals=n
    shape_report=None
    if chest is not None:
        from chest import refine as refine_chest
        profiles,amount=chest
        v,shape_report=refine_chest(model,v,points,photo,profiles,amount)
        if shape_report['applied']:
            n=normals(v,tri)
            if chart_normals is None:chart_normals=raw_normals
        if multi is not None:multi.info['chestShape']=shape_report
    if multi is not None and multi.head is not None:
        # The original full-body fit remains the camera calibration. The
        # transferred surface is used by OBJ, GLB, skeleton and morph export.
        v,shape=multi.head.shape(model,v)
        multi.info['portraitShape']=shape
        if multi.head.percent or multi.head.detail:n=normals(v,tri)
    v[:,1] -= v[:,1].min()
    with (job/"model.obj").open("w",encoding="ascii",newline="\n") as f:
        f.write("# TENSORA 3D Studio by CHIEFLEE - body, Y up, metres\n")
        np.savetxt(f,v,fmt="v %.7f %.7f %.7f")
        np.savetxt(f,tri+1,fmt="f %d %d %d")

    # Use a separate back chart for unobserved regions. No duplicate face.
    if multi is not None:
        pos, norm, uv, gl_faces, png = multi.texture(model,points,v,n,raw_normals)
    else:
        pos, norm, uv, gl_faces, png = texture(photo,points,v,n,tri,chart_normals)
    doc = dict(asset={"version":"2.0","generator":"TENSORA 3D Studio by CHIEFLEE"},scene=0,
               scenes=[dict(nodes=[0])],nodes=[dict(mesh=0,name="Body")],
               meshes=[dict(primitives=[])],materials=[],buffers=[],bufferViews=[],accessors=[])
    data = bytearray()
    def view(block):
        i = len(doc["bufferViews"])
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(data),byteLength=len(block)))
        data.extend(block)
        data.extend(b"\0"*((-len(data))%4))
        return i
    def attrib(a,kind,index=False,limits=False):
        block = a.astype("<u4" if index else "<f4",copy=False).tobytes()
        item = dict(bufferView=view(block),componentType=5125 if index else 5126,
                    count=int(len(a)),type=kind)
        if limits:
            item.update(min=a.min(0).tolist(),max=a.max(0).tolist())
        doc["accessors"].append(item)
        return len(doc["accessors"])-1
    attributes = dict(POSITION=attrib(pos,"VEC3",limits=True),NORMAL=attrib(norm,"VEC3"),
                      TEXCOORD_0=attrib(uv,"VEC2"))
    doc["images"] = [dict(bufferView=view(png),mimeType="image/png")]
    doc["textures"] = [dict(source=0)]
    zones = np.zeros(len(tri),dtype=int)
    for index,key in enumerate(("eye_interiors","irises","pupils","lip","eye_exteriors"),1):
        mask = (model.groups["upper_lip"]|model.groups["lower_lip"] if key=="lip"
                else model.groups[key])
        zones[mask[tri].sum(1)>=2] = index
    for index,name in enumerate(("Body","Eyes","Irises","Pupils","Lips","Corneal surface")):
        indices = gl_faces[zones==index].ravel()
        surface = dict(metallicFactor=0.,roughnessFactor=.85)
        material = dict(name=name,pbrMetallicRoughness=surface)
        if name=="Corneal surface":
            # GNM includes a closed outer shell over the pupil and iris.
            material["alphaMode"] = "BLEND"
            # Clear means no colour of its own: a white film turns dark irises grey.
            surface.update(baseColorFactor=[0.,0.,0.,.07],roughnessFactor=.14)
        else:
            surface["baseColorTexture"] = dict(index=0)
        doc["materials"].append(material)
        doc["meshes"][0]["primitives"].append(dict(attributes=attributes,material=index,
                                  indices=attrib(indices,"SCALAR",index=True)))
    doc["buffers"] = [dict(byteLength=len(data))]
    encoded = json.dumps(doc, separators=(",",":")).encode()
    encoded += b" "*((-len(encoded))%4)
    with (job/"model.glb").open("wb") as f:
        f.write(struct.pack("<4sIII4s",b"glTF",2,28+len(encoded)+len(data),len(encoded),b"JSON"))

        f.write(encoded)
        f.write(struct.pack("<I4s",len(data),b"BIN\x00"))
        f.write(data)
    stats = dict(vertices=int(len(v)),triangles=int(len(tri)),textured=True,
                 note="정면 색상을 투영했습니다. 머리카락·옷은 별도 형상이 아니며 뒷면과 실측 크기는 추정값입니다.")
    if multi is not None:
        stats['note']=multi.note()
        if multi.head is not None:
            stats['note']+=f" 얼굴 형상 {multi.head.percent}%."
            if multi.head.detail:
                done=sum(r['applied'] for r in multi.head.ear_reports.values())
                stats['note']+=(" 귀 측면 텍스처 적용. 윤곽 검출이 어려운 귀는 기본 굴곡을 유지했습니다."
                                if done<2 else " 귀는 양쪽 측면 사진으로 정밀 보정했습니다.")
        if multi.skin_fill:
            count=multi.info['skinFill']['vertices']
            stats['note']+=f" 주변 피부로 정점 {count:,}곳을 보완했습니다." if count else " 주변 피부를 확실히 찾을 수 있는 빈 곳이 없습니다."
        (job/'body-views.json').write_text(json.dumps(multi.info,ensure_ascii=False,indent=2),encoding='utf8')
    if shape_report is not None:
        stats['chestApplied']=shape_report['applied']
        stats['note']+=(f" 가슴 입체 보정 {shape_report['percent']}%." if shape_report['applied']
                        else " 가슴 윤곽의 근거가 부족해 기본 형상을 유지했습니다.")
    (job/"stats.json").write_text(json.dumps(stats,ensure_ascii=False),encoding="utf-8")



def texture(photo,points,v,n,tri,chart_normals=None):
    h,w = photo.mask.shape
    # Pad silhouette with nearest interior colours to avoid a background halo.
    inside = cv2.erode(photo.mask,np.ones((3,3),np.uint8))
    _, labels = cv2.distanceTransformWithLabels(1-inside,cv2.DIST_L2,5,
                                               labelType=cv2.DIST_LABEL_PIXEL)
    palette = np.zeros((int(labels.max())+1,3),np.uint8)
    keep = inside.astype(bool)
    palette[labels[keep]] = photo.image[keep]
    image = palette[labels]
    xy = points[:,:2]*photo.step + [photo.cx,photo.top]
    xy = np.clip(xy,[1,1],[w-1,h-1])
    # A back-of-head chart uses the visible crown colour, never the facial features.
    crown = image[photo.iy(np.arange(12,30))[:,None],photo.ix(np.arange(-18,19))]
    hair = np.median(crown,axis=(0,1))
    back = cv2.GaussianBlur(image,(0,0),max(1.,photo.step*3.2))
    fade = np.clip(((np.arange(h)-photo.top)/photo.step-103)/29.,0.,1.)[:,None,None]
    back[:int(photo.top+134*photo.step)] = (
        hair*(1-fade[:int(photo.top+134*photo.step)]) +
        back[:int(photo.top+134*photo.step)]*fade[:int(photo.top+134*photo.step)]).astype(np.uint8)
    reference = n if chart_normals is None else chart_normals
    is_back = reference[tri,2].mean(axis=1)<-.14
    # Duplicate vertices only at the chart seam.
    chart = tri + is_back[:,None]*len(v)
    unique, remap = np.unique(chart.ravel(),return_inverse=True)
    src = unique % len(v)
    uv = xy[src] / [w,h*2]
    uv[:,1] += (unique>=len(v))*.5
    ok, encoded = cv2.imencode(".png",np.vstack((image,back)),[cv2.IMWRITE_PNG_COMPRESSION,3])
    if not ok:
        raise RuntimeError("texture encoding failed")
    return v[src],n[src],uv,remap.reshape(tri.shape),encoded.tobytes()


def main(job, head=None):
    progress(6,"전신 사진 확인")
    front = Photo(job/"front.png")
    side = Photo(job/"side.png",True) if (job/"side.png").is_file() else None
    photos={0:front}
    for i,label in enumerate(("왼쪽 45°","왼쪽 90°","왼쪽 135°","뒷면","오른쪽 135°","오른쪽 90°","오른쪽 45°"),1):
        path=job/f"view{i}.png"
        if path.is_file():
            try:photos[i]=Photo(path,i in (2,6),view=i)
            except PhotoError as e:raise PhotoError(f"{label} 사진을 확인해 주세요. {e}") from e
    multi=None
    setting=job/'skin-fill.json'
    fill=setting.is_file() and json.loads(setting.read_text('utf8')).get('enabled') is True
    if len(photos)>1 or fill:
        from body_views import BodyViews
        multi=BodyViews(photos,MODEL)
        multi.head=head
        multi.skin_fill=fill
        side=photos.get(2) or photos.get(6) or side
        progress(15,f"{len(photos)}방향 전신 윤곽 추출")
    else:
        progress(15,"정면과 옆면 윤곽 추출" if side else "정면 윤곽 추출")
    chest=None
    setting=job/'chest.json'
    if setting.is_file():
        amount=json.loads(setting.read_text('utf8'))['percent']
        if type(amount) is not int or not 0<=amount<=100:
            raise PhotoError('가슴 입체 보정은 0~100 사이 정수로 지정해 주세요.')
        if amount:
            profiles={k:photos[k] for k in (2,6) if k in photos}
            if not profiles and side is not None:profiles[2]=side
            chest=(profiles,amount)
    model = Body()
    progress(25,"GNM 전신 모델 준비")
    fitter = Fitter(model,front,side)
    if multi is not None and len(photos)>2:
        from body_silhouettes import extra_profiles
        fitter.multiview=extra_profiles(fitter,multi.photos,profile)
    v,points = fitter.run()
    progress(80,"가려진 윤곽 보완과 기본 방향 색상 연결" if multi else "표면과 정면 색상 연결")
    auto = job/"auto.json"
    if auto.is_file() and json.loads(auto.read_text(encoding="utf-8")).get("enabled") is True:
        from body_auto import refine
        export(job,model,v.copy(),points,front,multi=multi,chest=chest)
        (job/"model.glb").replace(job/"base.glb")
        progress(86,"몸통과 다리 윤곽의 오차 측정")
        updated,projection,report = refine(fitter,v,points,profile)
        if front.contact and 'left' not in fitter.contours and report['applied']:
            report['summary'] = '가려진 다리 안쪽은 기본 피팅을 유지하고 몸통 윤곽을 보정했습니다.'
        progress(93,"윤곽 오차와 표면 변형 검증")
        if report["applied"]:
            export(job,model,updated,projection,front,normals(v,model.tri),multi,chest)
        else:
            shutil.copyfile(job/"base.glb",job/"model.glb")
        (job/"auto-report.json").write_text(json.dumps(report,ensure_ascii=False),encoding="utf-8")
    else:
        export(job,model,v,points,front,multi=multi,chest=chest)
    progress(98,"전신 3D 파일 저장")


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except PhotoError as error:
        print("ERROR",error,flush=True)
        sys.exit(2)
