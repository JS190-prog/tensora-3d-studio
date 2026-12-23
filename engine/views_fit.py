"""One GNM Head identity for the front photo and the reference profile (millimetres).

Community fork addition (head-fit-shape). A single front photo cannot tell a long
chin from a tilted head. This solve shares one identity and one expression between
the photos, gives every photo its own head pose, neck pose and distance, and reads
the 729 landmarks of each photo and the outline of the face in the profile.
"""
import cv2
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

if __package__:
    from .runtime import HEAD
    from .t_face import indices, profile_border, ramp
else:
    from runtime import HEAD
    from t_face import indices, profile_border, ramp

LANDMARK = 1.0    # mm, spread of a landmark that both photos see well
OUTLINE = .30     # mm, spread of the profile outline between brow and throat
EXPRESSION = .25  # spread of the expression weights; the portraits are near neutral
NECK = .12        # rad, spread of the neck against the head in one photo
ROUNDS = 24


class Model:
    """The linear part of GNM Head and the rigid neck and head joints."""
    def __init__(self):
        with np.load(HEAD, allow_pickle=False) as d:
            self.template = d['template_vertex_positions'].astype(float)*1000.
            self.count = len(d['vertex_identity_basis'])
            basis = np.concatenate((d['vertex_identity_basis'], d['expression_basis']))
            # One contiguous 3 x weights block per vertex: the solve reads a few vertices at a time.
            self.basis = np.ascontiguousarray(basis.transpose(1, 2, 0))*1000.
            self.tri = d['triangles']
            self.neck = d['skinning_weights'][0].astype(float)
            self.pivot = d['template_joint_positions'][1].astype(float)*1000.
            self.groups = dict(zip(d['vertex_group_names'], d['vertex_groups'] > .5))

    def shape(self, weights):
        return self.template + self.basis[:, :, :len(weights)]@weights

    def nod(self, xyz, angle):
        """Turn the neck about the left-right axis through the head joint (radians)."""
        p = xyz-self.pivot
        turned = Rotation.from_rotvec([angle, 0., 0.]).apply(p)
        return self.pivot+p+self.neck[:, None]*(turned-p)

    def report(self, theta, views):
        """JSON-safe summary. Distances in millimetres on the face."""
        ids, posed = indices(), self.shape(theta)
        out = dict(method='multi-view-729', identityNorm=round(float(np.linalg.norm(theta[:self.count])), 3),
                   expressionNorm=round(float(np.linalg.norm(theta[self.count:])), 3), views={})
        for slot, view in views.items():
            gap = np.linalg.norm(view.project(self, posed[ids], self.neck[ids])-view.points, axis=1)/view.scale()
            face = (view.weights > .5) & (self.template[ids, 1] > 176.)
            out['views'][str(slot)] = dict(landmarkMeanMm=round(float(gap[face].mean()), 3), used=int(face.sum()),
                neckBendDeg=np.degrees(view.pose[6:]).round(1).tolist(), cameraMm=round(float(view.pose[5]), 1))
        return out


class View:
    """A photo: landmarks (px), their weights and a pinhole camera of known focal length."""
    def __init__(self, model, points, weights, size, focal, yaw, outline=None):
        self.points, self.weights = points, weights
        self.focal, self.center, self.outline = focal, np.asarray(size)*.5, outline
        # Camera axes: x right, y down, z away. The pose is a rotation around the
        # head joint, the position of that joint and the bend of the neck.
        self.base = Rotation.from_euler('y', yaw, degrees=True)*Rotation.from_euler('x', 180, degrees=True)
        rows = weights > 0.
        flat = self.base.apply(model.template[indices()][rows]-model.pivot)[:, :2]
        a, b = flat-flat.mean(0), points[rows]-points[rows].mean(0)
        depth = focal*np.sqrt((a**2).sum()/(b**2).sum())
        place = (points[rows].mean(0)-self.center)*depth/focal-flat.mean(0)
        self.pose = np.r_[np.zeros(3), place, depth, np.zeros(3)]

    def rotations(self, pose):
        head = Rotation.from_rotvec(pose[:3])*self.base
        return head.as_matrix(), (head*Rotation.from_rotvec(pose[6:])).as_matrix()

    def camera(self, model, xyz, neck, pose=None):
        """Points in front of the camera. The neck turns about the head joint."""
        pose = self.pose if pose is None else pose
        head, bend = self.rotations(pose)
        p = xyz-model.pivot
        return (1.-neck)[:, None]*(p@head.T)+neck[:, None]*(p@bend.T)+pose[3:6]

    def project(self, model, xyz, neck, pose=None):
        p = self.camera(model, xyz, neck, pose)
        return p[:, :2]/p[:, 2:]*self.focal+self.center

    def scale(self):
        return self.focal/self.pose[5]


def orientation(view, model, xyz, faces):
    """Camera points, their normals and how far each one turns to the camera (1: straight)."""
    p = view.camera(model, xyz, model.neck)
    a, b, c = p[faces].transpose(1, 0, 2)
    face = np.cross(b-a, c-a)
    normal = np.column_stack([np.bincount(faces.ravel(), np.repeat(n, 3), len(p)) for n in face.T])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1.e-12)[:, None]
    return p, normal, -(normal*p).sum(1)/np.linalg.norm(p, axis=1)


def coverage(view, model, xyz, mask):
    """How well the photo shows each skin vertex, 0 to 1: facing, not hidden, inside the outline.

    Also returns how far the vertex turns to the camera (1: straight).
    """
    from portrait_surface import visibility
    faces = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    p, _, toward = orientation(view, model, xyz, faces)
    uv = view.project(model, xyz, model.neck)
    used = np.unique(faces)
    lookup = np.zeros(len(xyz), int)
    lookup[used] = np.arange(len(used))
    seen = np.zeros(len(xyz))
    seen[used] = visibility(uv[used], -p[used, 2], lookup[faces])
    inside = cv2.distanceTransform(mask.astype('uint8'), cv2.DIST_L2, 5)
    depth = cv2.remap(inside, uv.astype('f')[:, None], None, cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_CONSTANT)[:, 0]/view.scale()
    seen *= ramp(toward, .12, .70)*ramp(depth, .8, 4.)
    # Fade towards every hidden vertex, so no photo ends in a hard edge.
    a, b = faces.ravel(), faces[:, [1, 2, 0]].ravel()
    a, b = np.r_[a, b], np.r_[b, a]
    count = np.maximum(np.bincount(a, minlength=len(xyz)), 1)
    for _ in range(4):
        seen = np.minimum(seen, np.bincount(a, seen[b], len(xyz))/count)
    return seen, toward


def rim(view, model, xyz, skin, faces):
    """Vertices that form the visible outline of the face, with their image normals."""
    _, normal, toward = orientation(view, model, xyz, faces)
    ids = np.flatnonzero(skin & (abs(toward) < .30))
    flat = normal[ids, :2]
    return ids, flat/np.maximum(np.linalg.norm(flat, axis=1), 1.e-9)[:, None]


def outline(mask, slot, points, scale):
    """Samples of the photo's profile from the brow to the throat, with outward normals."""
    line = profile_border(mask, slot)
    if len(line) < 40:
        return None
    step = max(2, round(1.2*scale))
    smooth = cv2.GaussianBlur(line.astype('f'), (1, 2*step+1), 0, borderType=cv2.BORDER_REPLICATE)
    tangent = np.gradient(smooth.astype(float), axis=0)
    normal = np.column_stack((tangent[:, 1], -tangent[:, 0]))
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1.e-9)[:, None]
    # The profile runs down the side the nose points to.
    if (normal[:, 0]*(1. if slot == 6 else -1.)).sum() < 0.:
        normal = -normal
    return smooth[step::step].astype(float), normal[step::step]


def matches(view, model, xyz, skin, faces):
    """Pair each outline sample with the rim vertex that lies on its normal."""
    samples, normal = view.outline
    ids, facing = rim(view, model, xyz, skin, faces)
    if len(ids) < 40:
        return None
    uv = view.project(model, xyz[ids], model.neck[ids])
    scale = view.scale()
    # Distance along the outline counts more than distance across it.
    near = cKDTree(uv).query(samples, k=24)[1]
    gap = samples[:, None]-uv[near]
    across = (gap*normal[:, None]).sum(2)/scale
    along = np.linalg.norm(gap/scale-across[..., None]*normal[:, None], axis=2)
    agree = (facing[near]*normal[:, None]).sum(2)
    cost = along+.35*abs(across)+np.where(agree < .75, 1.e3, 0.)
    pick = cost.argmin(1)
    at = np.arange(len(samples))
    across = across[at, pick]
    use = (cost[at, pick] < 1.e2) & (along[at, pick] < 3.) & (abs(across) < 14.)
    return ids[near[at, pick]][use], normal[use], across[use]


def solve(model, views, known=None):
    """Gauss-Newton on identity, expression and poses. With known weights only the poses move."""
    ids = indices()
    size = model.basis.shape[2]
    theta = np.zeros(size) if known is None else known.copy()
    prior = np.r_[np.ones(model.count), np.full(size-model.count, EXPRESSION**-2)]
    skin = model.groups['skin_exterior'] & ~model.groups['ears']
    faces = model.tri[skin[model.tri].all(1)]
    total = size+9*len(views)
    for step in range(ROUNDS):
        # Poses first, then the broad shape, then the outline.
        free = step >= 3 and known is None
        xyz = model.shape(theta)
        lhs, rhs = np.zeros((total, total)), np.zeros(total)
        if free:
            lhs[np.arange(size), np.arange(size)] = prior
            rhs[:size] = -prior*theta
        else:
            lhs[np.arange(size), np.arange(size)] = 1.
        for number, view in enumerate(views):
            rows = view.weights > 0.
            vertex, amount = ids[rows], view.weights[rows]
            scale = view.scale()
            error = (view.points[rows]-view.project(model, xyz[vertex], model.neck[vertex]))/scale
            # A landmark that stays far away is a wrong guess, not anatomy.
            amount = amount/(1.+(error**2).sum(1)/3.**2)/LANDMARK**2
            blocks = [(vertex, np.tile(np.eye(2), (len(vertex), 1, 1)), error, amount)]
            if view.outline is not None and step >= 8:
                found = matches(view, model, xyz, skin, faces)
                if found is not None:
                    vertex, normal, across = found
                    amount = 1./(1.+(across/3.)**2)/OUTLINE**2
                    # Neighbouring samples are not independent observations.
                    blocks.append((vertex, normal[:, None], across[:, None], amount*.35))
            head, bend = view.rotations(view.pose)
            place = slice(size+9*number, size+9*number+9)
            for vertex, axes, error, amount in blocks:
                neck = model.neck[vertex]
                p = view.camera(model, xyz[vertex], neck)
                flat = np.zeros((len(vertex), 2, 3))
                flat[:, 0, 0] = flat[:, 1, 1] = 1.
                flat[:, :, 2] = -p[:, :2]/p[:, 2:]
                flat *= (view.focal/p[:, 2]/scale)[:, None, None]
                flat = axes@flat
                turn = (1.-neck)[:, None, None]*head+neck[:, None, None]*bend
                jac = np.zeros((len(vertex), flat.shape[1], total))
                if free:
                    jac[:, :, :size] = flat@turn@model.basis[vertex]
                move = np.empty((len(vertex), 3, 9))
                for k in range(9):
                    pose = view.pose.copy()
                    h = 1.e-3 if 3 <= k < 6 else 1.e-5
                    pose[k] += h
                    move[:, :, k] = (view.camera(model, xyz[vertex], neck, pose)-p)/h
                jac[:, :, place] = flat@move
                weight = np.repeat(amount, flat.shape[1])
                jac = jac.reshape(-1, total)
                lhs += (jac.T*weight)@jac
                rhs += jac.T@(weight*error.ravel())
            bent = np.arange(place.start+6, place.stop)
            lhs[bent, bent] += NECK**-2
            rhs[bent] -= view.pose[6:]*NECK**-2
        change = np.linalg.solve(lhs+1.e-9*np.eye(total), rhs)
        theta += change[:size]
        for number, view in enumerate(views):
            view.pose = view.pose+change[size+9*number:size+9*number+9]
        if not np.isfinite(change).all() or any(not 100. < v.pose[5] < 20000. for v in views):
            raise ValueError('얼굴 정점 위치를 확인할 수 없습니다.')
        if step > 10 and abs(change[:size]).max() < 2.e-3 and abs(change[size:]).max() < 2.e-2:
            break
    return theta


def foreground(image):
    """Largest region that differs from the plain backdrop of the front photo."""
    border = np.median(np.vstack((image[0], image[:len(image)//2, 0], image[:len(image)//2, -1])), axis=0)
    mask = (abs(image.astype('f')-border).max(2) > 18.).astype('uint8')
    line = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    out = np.zeros_like(mask)
    if line:
        cv2.drawContours(out, [max(line, key=cv2.contourArea)], -1, 1, cv2.FILLED)
    return out


def view_front(model, points, size, focal):
    ids = indices()
    x, y, z = model.template[ids].T
    skin, ears = model.groups['skin_exterior'][ids], model.groups['ears'][ids]
    # The front camera sees the face. The back of the head and the neck are guesses.
    weights = skin*(.05+.95*ramp(z, -10., 60.))
    weights[ears] = .35
    weights[(y < 172.) & ~ears] *= .5
    return View(model, points, weights, size, focal, 0.)


def view_side(model, slot, points, sigma, mask, distance):
    ids = indices()
    x, y, z = model.template[ids].T
    sign = 1. if slot == 2 else -1.
    skin, ears = model.groups['skin_exterior'][ids], model.groups['ears'][ids]
    near = ramp(sign*x, -12., 6.)*skin
    spread = np.sqrt(((points[near > .5]-points[near > .5].mean(0))**2).sum(1).mean())
    flat = model.template[ids][near > .5][:, 1:]
    scale = spread/np.sqrt(((flat-flat.mean(0))**2).sum(1).mean())
    weights = near/(1.+(sigma/scale/2.)**2)
    weights[y < 172.] *= .5
    h, w = mask.shape
    weights *= ((points > 1.) & (points < [w-2., h-2.])).all(1)
    line = outline(mask, slot, points, scale)
    if line is not None:
        brow = (model.groups['left_brow_region'] | model.groups['right_brow_region'])[ids]
        lo, hi = points[brow, 1].min(), points[y < 150., 1].min()
        keep = (line[0][:, 1] > lo) & (line[0][:, 1] < hi)
        line = tuple(part[keep] for part in line) if keep.sum() > 20 else None
    return View(model, points, weights, (w, h), scale*distance, 90.*sign, line)
