# Community fork notes

This is an unofficial community fork of [TENSORA 3D Studio](https://github.com/DOGMA-Js/tensora-3d-studio) by CHIEFLEE. It is not the official version and is not endorsed by the original authors. It is shared free of charge under the same terms: see [LICENSE](LICENSE), [OUTPUT-LICENSE.md](OUTPUT-LICENSE.md), [NOTICE](NOTICE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Changes from the original

### Camera distance of the front photo (branch `camera-distance`)

The original fits every front photo with a fixed 53 degree field of view, which describes a camera about 0.3 m from the face. A portrait taken from farther away then comes out with a wider jaw, ears set outward and a flatter profile in the fitted GNM head. The fork asks for the camera distance instead and derives the field of view from it and from the size of the detected face.

- New face option "Front photo camera distance (cm)", 20 to 1000, default 200. Request header `X-Studio-Distance`, stored as `distance` in `portrait.json` and in the job record.
- A fit is reused only for the same front photo and the same distance. The fit cache version is now `GNM-Head-v4-portrait-2`, so fits made by the original are computed again.
- `fit/fit.json` also reports `distance_m` and `fov_degrees`.

On one 1254 px test portrait the landmark error of the fit fell from a median of 1.49 px (p90 5.33) to 1.07 px (p90 4.03) at 200 cm. The exported head changes little so far (0.2 mm on average in that test), because the export shape is solved again from the 2D landmarks; the texture cameras and the stored fit do change.

Modified files: `engine/fit_one.py`, `engine/face.py`, `engine/combined.py`, `engine/runtime.py`, `pipeline.py`, `studio.py`, `review.py`, `static/index.html`, `static/app.js`, `static/i18n.js`, `tools/check-distribution.py`, `README.md`, `README.ko.md`. New file: `FORK.md`.
