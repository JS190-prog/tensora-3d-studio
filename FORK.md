# Community fork notes

This is an unofficial community fork of [TENSORA 3D Studio](https://github.com/DOGMA-Js/tensora-3d-studio) by CHIEFLEE. It is not the official version and is not endorsed by the original authors. It is shared free of charge under the same terms: see [LICENSE](LICENSE), [OUTPUT-LICENSE.md](OUTPUT-LICENSE.md), [NOTICE](NOTICE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Changes from the original

### Camera distance of the front photo (branch `camera-distance`)

The original fits every front photo with a fixed 53 degree field of view, which describes a camera about 0.3 m from the face. A portrait taken from farther away then comes out with a wider jaw, ears set outward and a flatter profile in the fitted GNM head. The fork asks for the camera distance instead and derives the field of view from it and from the size of the detected face.

- New face option "Front photo camera distance (cm)", 20 to 1000, default 200. Request header `X-Studio-Distance`, stored as `distance` in `portrait.json` and in the job record.
- A fit is reused only for the same front photo and the same distance. The fit cache version is now `GNM-Head-v4-portrait-2`, so fits made by the original are computed again.
- `fit/fit.json` also reports `distance_m` and `fov_degrees`.

On one 1254 px test portrait the landmark error of the fit fell from a median of 1.49 px (p90 5.33) to 1.07 px (p90 4.03) at 200 cm. That change alone hardly moved the exported head (0.2 mm on average in that test), because its shape was solved again from the 2D landmarks; the next section replaces that solve.

Modified files: `engine/fit_one.py`, `engine/face.py`, `engine/combined.py`, `engine/runtime.py`, `pipeline.py`, `studio.py`, `review.py`, `static/index.html`, `static/app.js`, `static/i18n.js`, `tools/check-distribution.py`, `README.md`, `README.ko.md`. New file: `FORK.md`.

### Head shape from the photos (branch `head-fit-shape`)

In face mode the original moves the mean head by a few bounded millimetres towards the 2D landmarks, so every export keeps the heavy jaw and thick neck of the mean head. The frontal GNM fit is closer, but one photo cannot tell a long chin from a tilted head. The fork solves one GNM Head identity from the front photo and the reference profile together and exports that identity without expression.

- New `engine/views_fit.py`: least squares on the GNM identity and expression weights. Every photo has its own head pose, neck bend and distance. Inputs are the 729 landmarks of each photo and the outline of the profile from the brow to the throat.
- The reference profile is tracked with the large landmark checkpoint that the front photo already uses. This adds about 30 s to a face job on a CPU.
- The influence setting now blends between the mean head (0%) and the solved identity (100%). Before, 100% stayed close to the mean head. Left and right are still matched, and the ear correction still uses the reference profile.
- The solved cameras also place the photos on the head. The jaw, neck and shoulders now take their colour from the photos instead of one fill colour, and the side photos reach up to the temple.
- `portrait-report.json`: `portraitShape.face` has the method `multi-view-729` with identity and expression size, landmark distance and neck bend per photo. The fields of the former solve (`regions`, `tracking`, `jaw`, `nativeGuard`) are gone in face mode.
- The clear cornea of the face GLB no longer has a white base colour, which turned dark irises grey in other programs.

Measured on one made-up test face (front and two profiles, 1254 px), original solve and then this one: front landmarks 6.6 to 2.8 px on average, along the jaw 23.0 to 4.7 px; jaw width 18% too wide to 1% too wide; outline of the chin in the two profiles 3.8 and 4.0 mm off to 2.7 and 2.5 mm. The combined body and head mode keeps the original solve and gives the same result as before.

Modified files: `engine/combined.py`, `engine/portrait.py`, `engine/side_tracks.py`, `engine/face_texture.py`, `static/i18n.js`, `tools/check-distribution.py`, `FORK.md`. New file: `engine/views_fit.py`.

### Colour bands, neck pose and body cornea (branch `head-fit-checks`)

- The front photo of a face usually darkens where the skin turns away from the camera, while the profile photo sees the same skin head on. Where the texture switched from one to the other, a faint vertical band stayed on the cheek and forehead. The photos now share one broad tone where they overlap (gain 0.78 to 1.28, colour offset up to 14 of 255); fine detail stays untouched. Face mode only.
- The scalp and the tail of the eyebrows also take their colour from the photo that faces them best. Before, the front photo kept the brow tail, where it only grazes the skin, and the side photos kept the top of the forehead, which showed as pale streaks. Face mode only.
- The zero pose of GNM Head pushes the neck forward. The export now carries the forward or backward tilt of the neck in the reference profile. Without a side photo the zero pose stays, because a front photo cannot show the tilt. The head stays in place, so the face, expressions and skeleton do not move. The influence setting blends the tilt together with the shape. `portraitShape.face` reports it as `neckNodDeg`.
- The clear cornea of the full-body GLB has no white base colour any more, like the face GLB.
- Changing only the camera distance of a finished head now offers to create it again, and opening a job from the history restores its camera distance, like the other face settings.

Checked with photos rendered from one known head at 0.4, 0.8, 2 and 5 m (front, back and two profiles, 1254 px). Mean vertex error on the face at the true distance: 1.9, 1.9, 1.5 and 1.6 mm, of which about 1 mm is shape and the rest overall size, which photos cannot show. With the default 200 cm: 3.2, 1.1, 1.5 and 2.2 mm. The default therefore stays; only photos taken at arm's length need their real distance.

Modified files: `engine/combined.py`, `engine/views_fit.py`, `engine/body.py`, `static/app.js`, `static/inspector.js`, `FORK.md`.
