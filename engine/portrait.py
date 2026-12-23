"""Portrait Studio: solve the neutral GNM Head identity from the photos, export its native topology."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace

import cv2
import numpy as np
from PIL import Image

import body
import body_views
import face
from combined import portrait, progress
from face_texture import HEAD, packed_glb
from portrait_surface import bake_ears


def fit_shape(head):
    # The identity comes from GNM Head itself, so no body mesh is involved. The
    # influence setting blends it with the mean head.
    template, groups, tri, _ = head.surface
    result = template.astype(float)
    report = dict(percent=head.percent, earDetail=head.detail)
    if head.percent or head.detail:
        from profile_symmetry import frame, refine_ears, select_side
        side, report['profile'] = select_side(head, result * 1000.) if not head.views else (
            head.selection['selected'], head.selection)
        if head.percent:
            solved, report['face'] = head.neutral()
            result += (solved - result) * (head.percent / 100.)
            report['face'].update(percent=head.percent, detection=head.detections)
        normal, origin = frame(result * 1000., template * 1000., groups, head.mirror)
        report['profile'].update(planeNormal=normal.tolist(), offsetMm=float(origin))
        if head.detail:
            head.mapping = np.arange(len(template))
            refine_ears(head, SimpleNamespace(tri=tri), result, side, normal, head.mirror, report)
    if not np.isfinite(result).all():
        raise face.InputError('얼굴 정점 위치를 확인할 수 없습니다.')
    return result.astype('f'), report


def texture(head, uv, skin):
    template, groups, faces, _ = head.surface
    surface = faces[skin]
    coords = uv[skin].copy()
    coords[:, :, 1] = 1 - coords[:, :, 1]
    native = np.arange(len(template))
    weights, _, fill = head.head_sources(native, groups['skin'])
    attrs, images = [], []
    for slot in head.slots:
        index = slot // 2
        image, points, _ = head.cameras[index]
        attrs.append(np.column_stack((points, weights[:, index])).astype('f'))
        images.append(image)
    atlas = body_views.bake(coords * body_views.SIZE - .5, surface, attrs, images, fill.astype('f'))
    tiles = []
    if head.detail:
        # Keep distinct UVs at the seam. There is one photographic source per
        # ear even when a single profile determines both ears' geometry.
        pairs, inv = np.unique(np.column_stack((surface.ravel(), coords.reshape(-1, 2))),
                               axis=0, return_inverse=True)
        src, packed, remap, atlas, tiles = bake_ears(
            head, pairs[:, 0].astype(int), pairs[:, 1:], inv.reshape(surface.shape),
            atlas, native_head=True)
        if not np.array_equal(src[remap], surface):
            raise ValueError('귀 텍스처 정점 대응을 확인해 주세요.')
        uv[skin] = packed[remap]
        uv[skin, :, 1] = 1 - uv[skin, :, 1]
    info = dict(slots=head.slots, scores=head.scores, coverage=head.coverage,
                weightSum=weights.sum(0).round(2).tolist(), earTiles=tiles,
                headSize=body_views.SIZE, atlas=list(atlas.shape[1::-1]))
    return Image.fromarray(cv2.cvtColor(atlas, cv2.COLOR_BGR2RGB)), info


def inner_projection(head, internal):
    # Eyes retain photo detail. Hidden oral surfaces use the same calibrated
    # palette as the full-body export, away from the lips in the source.
    pts = head.pt[internal]
    lo = np.maximum(np.floor(pts.min(0)).astype(int) - 10, 0)
    hi = np.minimum(np.ceil(pts.max(0)).astype(int) + 11, head.front.shape[1::-1])
    if (hi <= lo).any() or (pts < lo).any() or (pts >= hi).any():
        raise face.InputError('정면에서 눈과 입이 모두 보이도록 촬영해 주세요.')
    patch = head.front[lo[1]:hi[1], lo[0]:hi[0]]
    template, groups, _, _ = head.surface
    h, w = patch.shape[:2]
    atlas = cv2.copyMakeBorder(patch, 0, 224, 0, max(0, 512-w), cv2.BORDER_REPLICATE)
    origin = np.array([0, h + 32])
    coords = head.pt - lo + .5 - origin
    body_views.oral_strip(template, groups, np.arange(len(template)), coords,
                          atlas[h+32:h+224, :512])
    coords = (coords + origin) / atlas.shape[1::-1]
    coords[:, 1] = 1 - coords[:, 1]
    return Image.fromarray(cv2.cvtColor(atlas, cv2.COLOR_BGR2RGB)), coords


def write_info(job, name, data):
    (job / name).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf8')


def run(job):
    if job.parent != face.ROOT / 'jobs' or not job.is_dir():
        raise face.InputError('작업 경로를 확인해 주세요.')
    for name in ('front.png', 'view2.png', 'view4.png', 'view6.png', 'portrait.json', 'fit'):
        p = job / name
        if p.is_symlink() or p.resolve().parent != job:
            raise face.InputError('입력 사진 경로를 확인해 주세요.')
    head = portrait(job, standalone=True)
    template, groups, faces, _ = head.surface
    progress(52, 'T자 기준 두상에 정면과 측면 형상 맞추기')
    vertices, shape = fit_shape(head)
    with np.load(HEAD, allow_pickle=False) as ref:
        uv, quads = ref['triangle_uvs'].copy(), ref['quads']
    skin, eyes, cornea = [groups[k][faces].all(1) for k in ('skin', 'eye_interiors', 'eye_exteriors')]
    progress(73, '얼굴과 목의 텍스처 합성')
    image, info = texture(head, uv, skin)
    projection = inner_projection(head, np.unique(faces[~skin]))
    write_info(job, 'portrait-report.json', dict(portraitShape=shape, head=info))

    def pack(v):
        return packed_glb(v, faces, uv, groups, body.normals(v, faces), skin, eyes, cornea,
                          image, projection=projection)

    automatic = (job / 'auto.json').is_file()
    if automatic:
        from face_auto import correct, unchanged
        progress(89, '목과 턱, 귀의 접힘 검사')
        (job / 'base.glb').write_bytes(pack(vertices))
        try:
            # No legacy settings.json. Only geometry repair may run after the
            # one-profile solve. Never re-fit against two competing side views.
            updated, report = correct(job, vertices, faces, quads, groups, template)
            if report['applied']:
                vertices = updated
        except (ValueError, ArithmeticError, IndexError, np.linalg.LinAlgError) as exc:
            print('접힘 검사 보류', type(exc).__name__, file=sys.stderr)
            report = unchanged('안전 검사를 통과하지 못해 기존 형상을 유지했습니다.')
        write_info(job, 'auto-report.json', report)
    elif head.percent or head.detail:
        (job / 'base.glb').write_bytes(pack(template))

    progress(96, '얼굴 전용 GLB와 OBJ 저장')
    (job / 'model.glb').write_bytes(pack(vertices))
    with (job / 'model.obj').open('w', encoding='ascii', newline='\n') as stream:
        stream.write('# TENSORA 3D Studio by CHIEFLEE - head, Y up, metres\n')
        np.savetxt(stream, vertices, fmt='v %.8f %.8f %.8f')
        np.savetxt(stream, faces + 1, fmt='f %d %d %d')
    selected = shape.get('profile', {}).get('selected')
    note = f'얼굴 {len(head.slots)}방향 · 형상 {head.percent}%. '
    if head.percent or head.detail:
        note += f'{selected:02}번 측면을 기준으로 좌우를 맞췄습니다. ' if selected else '측면 형상은 추정값입니다. '
    if len(head.slots) < 4:
        note += '보이지 않는 부분은 주변 피부색으로 채웠습니다. '
    if head.detail:
        note += '귀는 양쪽 측면 사진으로 각각 채웠습니다.'
    write_info(job, 'stats.json', dict(vertices=len(vertices), triangles=len(faces), textured=True, note=note.strip()))
    progress(99, '얼굴 메시 생성 완료')


if __name__ == '__main__':
    sys.addaudithook(face.offline)
    try:
        run(Path(sys.argv[1]).resolve(strict=True))
    except (face.InputError, ValueError) as exc:
        msg = str(exc)
        print('ERROR', msg if any('가' <= c <= '힣' for c in msg) else '사진의 방향과 구도를 확인해 주세요.', flush=True)
        print(type(exc).__name__, file=sys.stderr)
        sys.exit(2)
