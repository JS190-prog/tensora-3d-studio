# TENSORA 3D Studio 1.0 by CHIEFLEE

> 비공식 커뮤니티 포크입니다. 원작자가 보증하는 판이 아닙니다. 바뀐 내용은 [FORK.md](FORK.md)에 있습니다. 아래 다운로드 링크는 원본입니다.

[프로그램 ZIP 다운로드](https://github.com/DOGMA-Js/tensora-3d-studio/archive/refs/heads/main.zip) · [Windows 설치](#설치) · [English](README.md)

압축을 푼 폴더에서 **index.html**을 열면 메인 소개 페이지와 데모를 볼 수 있습니다.

[Google GNM](https://github.com/google/GNM)을 활용해 사진으로 고해상도 3D 메시를 만들고 리깅과 표정을 조정하는 로컬 도구입니다. CHIEFLEE가 독립적으로 개발했으며 Google의 공식 제품이 아닙니다.

예시 A·B·C의 원본은 CHIEFLEE가 ChatGPT로 생성한 가상의 성인 이미지입니다. 예시 C의 [입력 사진 12장](docs/media/example-c/photos.zip)은 설치 파일에 포함됩니다.

[![A, B, C 세 모델의 미소, 놀람, 윙크 등 표정 변화](docs/media/clean-expressions.gif)](docs/media/clean-expressions.mp4)

[표정 변화 영상 보기 · 15초 · 1080p, 60fps](docs/media/clean-expressions.mp4) · [기본 표정 10종 사용법](#기본-표정)

약 10초부터 세 캐릭터가 같은 대사를 말하는 표정을 짓습니다. [Tears of Steel](https://www.youtube.com/watch?v=uyitxA-FExQ&t=383s)에서 얼굴 움직임만 추적해 옮겼습니다. 영화의 화면과 음성은 포함하지 않았습니다. (CC) Blender Foundation | [mango.blender.org](https://mango.blender.org/sharing/) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) · [데모 제작 방식](docs/dependencies.md#demo-media-inputs-and-exports)

[권장 사양](docs/requirements.ko.md) · [12장 사진 가이드와 프롬프트](docs/photo-guide.ko.md) · [AI 편집](#ai-편집)

[커뮤니티 라이선스](LICENSE) · [결과물 이용](OUTPUT-LICENSE.md) · [상업 계약](COMMERCIAL.md) · [☕ 개발 후원](https://buymeacoffee.com/dogmajs)

사진으로 얼굴이나 전신 캐릭터의 3D 메시를 만들고 웹 브라우저에서 텍스처와 와이어프레임을 확인할 수 있습니다. 결과는 OBJ, 텍스처 GLB, 리깅 GLB로 저장할 수 있습니다. 이 PC에서 Python 서버를 실행합니다.

| 360° 캣워크 | 360° 달리기 |
|:---:|:---:|
| [![여성 C가 한 발씩 중심선을 넘으며 길게 걷는 모습](docs/media/clean-walk.gif)](docs/media/clean-walk.mp4) | [![같은 모델이 맨발로 달리는 모습](docs/media/clean-run.gif)](docs/media/clean-run.mp4) |
| [걷기 영상 보기 · 9초 · 1080p, 120fps](docs/media/clean-walk.mp4) | [달리기 영상 보기 · 8초 · 1080p, 120fps](docs/media/clean-run.mp4) |

왼쪽은 여성 C가 긴 보폭으로 열두 걸음을 걷는 동안 카메라가 한 바퀴 돕니다. 발은 중심선을 살짝 넘고 팔은 골반 앞뒤로 힘차게 오갑니다. 어깨가 골반과 반대로 회전하면 머리가 살짝 늦게 따라옵니다. 오른쪽은 루미의 달리기를 같은 캐릭터에 맞추고 무릎을 들 때 허벅지가 접히는 부분을 보정했습니다.

**런웨이에서 미소 짓고 돌아서는 순간**

[![Google Flow로 AI 생성한 참고 영상과 여성 C의 표정, 신체 추적점, 측면 보행 비교](docs/media/tracked-walk.gif)](docs/media/tracked-walk.mp4)

[걸음과 미소 비교 · 8초 · 1080p, 60fps](docs/media/tracked-walk.mp4) · [여성 C 360° 회전 · 8초 · 1080p, 120fps](docs/media/tracked-orbit.mp4)

미소가 번지는 순간과 돌아선 뒤 발이 땅에 닿는 모습을 비교해 보세요. CHIEFLEE가 **Google Flow에서 AI로 생성한 영상**의 동작 타이밍과 표정을 예시 C 사진 12장으로 새로 만든 리그에 적용했습니다.

캣워크에 맞춰 보폭을 늘리고 골반 회전을 더했습니다. 화면 밖의 걸음은 추정했고 손은 별도 추적 없이 팔의 움직임을 따릅니다. 이 동작 데모는 Studio 외부에서 제작했습니다. [제작 과정과 출처](docs/dependencies.md#demo-media-inputs-and-exports)

[![여성 C의 전신과 얼굴을 입력, 클레이, 텍스처 순으로 비교](docs/media/clean-pipeline.png)](docs/media/clean-pipeline.png)

**12장으로 만든 전신과 얼굴**

같은 합성 성인 여성의 전신 8장과 얼굴 4장으로 만든 모델입니다. 대표 데모는 원본의 등끈 없는 상의와 짙은 원단을 그대로 살렸습니다. 생성 후 속옷 경계와 발바닥 텍스처, 맨발의 형태를 다듬었고 얼굴과 체형은 유지했습니다. [아래 C번 비교](#원본-사진과-3d-출력-비교)에서는 추가 보정 전의 결과를 볼 수 있습니다.

| [![여성 C 보정본 360도 회전 영상](docs/media/clean-360.gif)](docs/media/clean-360.mp4) | [![전신 정면과 사선, 측면, 후면](docs/media/clean-views.png)](docs/media/clean-views.png) |
|:---:|:---:|
| [360° 회전 영상 · MP4](docs/media/clean-360.mp4) | [네 방향 확대 보기](docs/media/clean-views.png) |

[![리깅 GLB의 기본 자세, 관절과 포즈 적용 결과](docs/media/clean-rig.png)](docs/media/clean-rig.png)

전신 리깅 GLB에서 조작 관절 64개와 보조 관절 24개, 모프 타깃 735개를 확인했습니다.

| 라이트 모드 | 다크 모드 |
|:---:|:---:|
| [![라이트 모드의 Studio](docs/media/clean-studio-light.png)](docs/media/clean-studio-light.png) | [![다크 모드의 Studio](docs/media/clean-studio-dark.png)](docs/media/clean-studio-dark.png) |

## 다른 캐릭터의 360° 영상

| A · 남성 | B · 여성 | C · 여성 |
|:---:|:---:|:---:|
| [![A · 남성 · 360°](docs/media/male-360.gif)](docs/media/male-360.mp4) | [![B · 여성 · 360°](docs/media/female-360.gif)](docs/media/female-360.mp4) | [![C · 여성 · 360°](docs/media/female-02-360.gif)](docs/media/female-02-360.mp4) |
| [MP4 · 8초](docs/media/male-360.mp4) | [MP4 · 8초](docs/media/female-360.mp4) | [MP4 · 8초](docs/media/female-02-360.mp4) |

## 원본 사진과 3D 출력 비교

왼쪽은 입력한 정면 사진이고 오른쪽은 같은 작업에서 저장한 3D 메시입니다. 각 이미지를 누르면 확대됩니다. 세 사례 모두 성인 합성 인물을 사용했습니다.

| 사례 | 전신 | 얼굴 |
|:---|:---:|:---:|
| **A · 남성** | [![A · 남성 · 전신 원본과 출력](docs/media/male-body.png)](docs/media/male-body.png) | [![A · 남성 · 얼굴 원본과 출력](docs/media/male-face.png)](docs/media/male-face.png) |
| **B · 여성** | [![B · 여성 · 전신 원본과 출력](docs/media/female-body.png)](docs/media/female-body.png) | [![B · 여성 · 얼굴 원본과 출력](docs/media/female-face.png)](docs/media/female-face.png) |
| **C · 여성** | [![C · 여성 · 전신 원본과 출력](docs/media/female-02-body.png)](docs/media/female-02-body.png) | [![C · 여성 · 얼굴 원본과 출력](docs/media/female-02-face.png)](docs/media/female-02-face.png) |

회전 영상은 각 작업에서 저장한 메시를 한 바퀴 돌려 촬영했습니다. 얼굴 비교에는 근접 카메라를 사용했고 메시 비율은 유지했습니다. 뷰어의 그림자 완화는 53%입니다. A와 B에는 새 측면 보정 방식을 사용했습니다. C는 이전 방식으로 생성한 결과이며 가슴 입체 보정은 꺼져 있습니다. 귀, 턱, 손, 옷의 경계에는 원본과 차이가 남아 있습니다.

## 설치

Studio를 처음 실행하면 **여성 예시 C**의 사진 12장이 채워집니다. **메시 생성**을 눌러 바로 체험하거나 **예시 비우기**로 내 사진을 준비하세요.

### Windows에서 바로 실행하기

**필수 조건**은 Windows x64, 자동 설치에 쓰는 Windows 기본 제공 PowerShell 5.1, 최초 설치 시 인터넷 연결, WebGL 2 지원 브라우저입니다. Python과 Git은 미리 설치하지 않으셔도 됩니다.

1. **ZIP 전체**를 본인만 쓰고 파일을 저장할 수 있는 폴더에 풀어 주세요. `C:\TS`처럼 짧은 영문 경로를 권장합니다.
2. **`Start-TENSORA-3D-Studio.cmd`**를 더블클릭하세요. [구성 요소별 고지](NOTICE)를 확인한 뒤 설치 안내가 나오면 **Y**를 한 번 누르세요.
3. 설치 5단계가 끝날 때까지 창을 열어 두세요. **[2/5]**에서 패키지 설치에 몇 분이 걸릴 수 있습니다. 창에 경과 시간과 새로 기록된 패키지 수가 표시됩니다. 이후 모델 파일 8개를 확인합니다. **Studio is ready**와 함께 주소가 나오면 Studio를 사용할 수 있습니다. Windows의 기본 설치 경로에 어사이드, Microsoft Edge 또는 Google Chrome이 있으면 탭과 주소창이 없는 전용 창이 열립니다. 지원하는 브라우저를 찾지 못하면 기본 브라우저를 사용합니다. 창이 열리지 않으면 브라우저에 해당 주소를 입력하세요. 다음에도 같은 파일을 더블클릭하시면 됩니다.
4. 첫 화면에서 **Studio 시작**(영어로는 **Open Studio**)을 누르면 같은 창에서 작업실이 열립니다.

실행기는 이미 설치된 64비트 CPython 3.12를 우선 사용합니다. 없으면 python.org에서 공식 Python 3.12.10 Windows x64 ZIP을 내려받아 압축 파일의 SHA-256과 실행 파일의 디지털 서명을 확인한 뒤 설치 위치의 `runtime` 폴더에 설치합니다. 관리자 권한이나 시스템 `PATH` 변경 없이 `.venv`를 만들고 패키지와 지정된 버전의 Google GNM 소스, 모델 파일 8개(약 3.6 GB)를 받습니다. GNM 소스 압축 파일도 SHA-256으로 검증합니다.

**설치가 중단됐다면** 같은 실행기를 다시 열고 **Y**를 누르세요. 설치 경로가 길거나 한글이 포함돼 있거나 기존 Python 환경을 시작할 수 없으면 실행기가 `%LOCALAPPDATA%\TS3D` 아래의 짧은 폴더를 사용합니다. 기존 환경과 사진, 작업 기록은 지우지 않습니다. 설치 창에 표시된 드라이브의 여유 공간을 확인하세요. [경로 오류 해결](docs/requirements.ko.md#설치와-실행-조건)

**권장 환경**은 AVX2를 지원하는 x64 CPU의 논리 프로세서 6개 이상, RAM 16 GiB, 설치 전 여유 공간 20 GiB입니다. 3D 편집기를 함께 실행한다면 RAM 32 GiB를 권장합니다. 전신 12장 시험에서 생성 프로세스는 최대 약 9.4 GiB를 사용했습니다. 생성은 CPU에서 처리하며 전용 GPU와 CUDA는 필요하지 않습니다. [실측 범위와 저장 공간 안내](docs/requirements.ko.md)를 참고하세요.

### 수동 설치

아래 명령을 사용하려면 64비트 CPython 3.12와 `py` 실행기를 별도로 설치하세요. `studio.py`가 있는 폴더에서 PowerShell을 열고 순서대로 실행하세요. 관리자 권한은 필요하지 않습니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_models.py
.\.venv\Scripts\python.exe setup_models.py --verify-only
.\Start-TENSORA-3D-Studio.cmd
```

모델 가중치는 공개 소스에 포함하지 않습니다. 설치 도구가 파일 해시와 머리·전신 정점 대응을 검사합니다. `--verify-only`는 다운로드 없이 설치된 모델을 확인합니다.

- **실행 주소**는 기본적으로 [127.0.0.1:18462/welcome/](http://127.0.0.1:18462/welcome/)이며 별도 검수용 설정은 포트 `18468`을 사용합니다. 기존 바로 가기용 `Start-GNM-Studio.cmd`는 `Start-TENSORA-3D-Studio.cmd`를 호출하기만 합니다. 콘솔에 직접 띄우려면 가상환경에서 `python studio.py --port 18462`를 실행하세요.
- **기존 모델을 쓰려면** 설치와 실행 전에 `GNM_HOME`을 `models`의 상위 폴더로 지정하세요. 기본값은 Studio 폴더입니다. 외부 가상환경을 쓰려면 `GNM_PYTHON`에 해당 환경의 Python 실행 파일 전체 경로를 지정하고 실행기를 여세요.
- **한국어로 바꾸려면** 처음에는 영어로 열립니다. **Settings → Language**에서 맨 위의 한국어를 선택하세요. 영어, 일본어, 중국어 간체도 지원합니다. 언어와 테마는 브라우저에 저장됩니다.

## 모델 만들기

1. **얼굴**에서는 정면 한 장으로 시작해 좌측·후면·우측을 추가할 수 있습니다. **전신+얼굴**에서는 전신 T자 8장과 같은 인물의 얼굴 4장을 사용합니다. [사진 가이드](docs/photo-guide.ko.md)에 파일명과 각도, 프롬프트를 정리했습니다. 사진 12장이 든 ZIP은 압축을 풀지 않고 **ZIP 불러오기**로 열거나 스튜디오에 끌어 놓으세요.
2. 화면을 기준으로 02는 코가 왼쪽, 06은 오른쪽을 향해야 합니다. 전신 정면과 얼굴 근접 사진의 인상과 비율이 일치하는지 확인하세요.
3. 생성 후 텍스처·클레이·와이어프레임으로 돌려 보고 자동 보정 결과를 확인하세요. 필요하면 측면 기준과 형상 반영률을 바꿔 새로 만드세요. 100%는 추정한 형상을 최대한 반영하는 설정이며 사진과 완전히 일치한다는 뜻은 아닙니다.
4. 형상은 **OBJ**, 텍스처가 포함된 모델은 **GLB**, 관절과 표정까지 담으려면 **리깅 GLB**로 저장하세요. 전신 예시에서 관절 88개와 모프 타깃 735개를 확인했습니다.

**리깅 모델 납품** · 리깅 GLB를 새로 저장하면 `exports/`에 확장자만 다른 ZIP도 생깁니다. 고객에게는 이 ZIP을 전달하세요. 동일한 GLB와 `NOTICE.txt`, Apache 2.0 라이선스 전문, Salvador Medina의 메시 자료에 대한 MIT 고지가 들어 있습니다. 전달 전에 모델에 포함된 텍스처를 살펴보고 사진과 초상을 공유할 권한이 있는지 확인하세요. [결과물 이용 조건](OUTPUT-LICENSE.md)을 참고하세요.

전신은 GNM의 기본 인체 형상을 바탕으로 실루엣을 맞추고 텍스처를 입힙니다. 가려진 부분은 추정합니다. 원근 차이, 촬영 각도, 헐렁한 옷, 그림자 때문에 이음새나 왜곡이 생길 수 있습니다. 결과의 치수는 추정값입니다.

## 기본 표정

[![여성 C에 적용한 기본 표정 열 가지](docs/media/expression-presets.png)](docs/media/expression-presets.png)

1. 완성한 얼굴이나 전신 모델을 열고 **부위 · 리깅 → 기본 표정**에서 원하는 표정을 고릅니다.
2. **표정 강도**를 0~100%로 조절합니다. 새 표정은 표정 채널 383개만 바꿉니다. 체형과 관절 자세는 유지됩니다. **무표정**을 선택하면 표정만 초기화됩니다. 개별 표정 채널을 수정하면 **직접 조정**으로 표시됩니다.
3. 모델을 바꾸거나 새로고침하기 전에 **리깅 GLB 저장**을 누릅니다. 선택한 표정과 현재 자세가 저장됩니다. 캣워크와 달리기, 말하는 동작은 데모 영상에만 들어 있습니다.

**Blender에서 표정 조정하기** · ZIP으로 받았다면 압축을 풀고 **파일 → 가져오기 → glTF 2.0**에서 리깅 GLB를 선택하세요. 메시를 선택한 뒤 **오브젝트 데이터 속성 → 셰이프 키(Shape Keys)**에서 표정 값을 조절할 수 있습니다. 머리가 여러 메시로 나뉘었다면 눈·각막·입도 각각 확인하세요. [기본 표정 10종](presets/expressions.json) 중 다른 표정을 적용하려면 Studio에서 고른 뒤 리깅 GLB를 다시 저장하세요. 별도 Blender 애드온은 필요 없습니다.

기본 표정은 미소, 활짝 웃기, 놀람, 찡그리기, 눈 가늘게 뜨기, 입술 내밀기, 왼쪽·오른쪽 윙크, 눈 감기, 한쪽 미소입니다. 모델에 따라 눈꺼풀이 많이 접히거나 윗니가 두드러지면 표정 강도를 낮춰 보세요.

## 개인정보와 로컬 저장

신뢰할 수 있는 개인용 PC에서 사용하세요. 서버는 이 PC의 루프백 주소에서만 열리고 브라우저 세션, 요청 키, 출처를 검사합니다. 같은 PC의 프로그램은 자체 세션을 열 수 있습니다. 포트를 외부에 공개하거나 공유 폴더와 클라우드 동기화 폴더에서 실행하지 마세요.

설치 후 형상 계산·자동 보정·3D 미리보기는 로컬에서 처리합니다. 입력 사진, 생성 메시, 검수 보고서는 `jobs/`에, 내보낸 파일은 `exports/`에 남습니다. 저장소나 문의 글에 이 폴더와 `logs/`, 임시 파일, 모델 캐시를 첨부하지 마세요. 배포할 때는 새 소스 사본을 사용하고 처리·공유 권한이 있는 사진만 사용하세요.

## AI 편집

완성한 메시에 원하는 수정 사항을 말하면 연결한 AI가 사본을 만들고 수정 전후를 비교할 수 있습니다. 이 기능을 사용하려면 Node.js 24.2 이상과 stdio를 지원하는 MCP 클라이언트가 필요합니다. **AI 편집 → MCP 연결 방법 → 이 PC용 설정 복사**를 누르고 사용하는 MCP 클라이언트의 설정에 붙여넣으세요. 이미 다른 서버가 있다면 기존 설정을 보존하고 `gnm-studio` 항목만 추가하세요.

실행 중인 Studio의 설치 경로와 포트가 자동으로 들어갑니다. 폴더를 옮기거나 포트를 바꾸면 설정을 다시 복사하세요. 설정에 PC 사용자 이름이 포함될 수 있으니 공개하지 마세요. 브라우저에서 복사가 차단되면 **설정 표시 및 선택**을 누르고 직접 복사한 뒤 설정을 숨기세요.

Studio는 실행 환경에서 Node.js 경로를 찾습니다. 찾지 못하면 클라이언트에서 `node` 명령을 실행할 수 있어야 합니다. 별도로 설치한 Node.js를 쓰려면 Studio를 시작하기 전에 `GNM_NODE` 환경변수에 이 PC의 Node.js 실행 파일 절대 경로를 지정하세요. 설정을 복사하는 것만으로 검수 권한이 생기지는 않습니다.

1. 클라이언트를 다시 시작하고 완성된 모델을 엽니다. **AI 편집 → 사본 편집**에서 요청문을 복사한 뒤 아래 예시처럼 바꿀 부분을 덧붙여 AI에 보내세요.
2. 2분 안에 양쪽의 여섯 자리 번호와 대상 작업을 대조하고 **사본 편집 허용**을 누르세요. **검수만 허용**을 선택하면 AI는 변경 사항을 저장할 수 없습니다. 입력 사진 축소본 공유는 별도 선택입니다.
3. Studio를 열어 두세요. 수정할 때마다 **작업 기록**에 사본이 하나씩 생깁니다. **편집 전 / 편집 후**로 비교하고 원하는 버전을 골라 내보내세요. 원본으로 돌아가려면 작업 기록에서 처음 모델을 열면 됩니다.

> 코끝을 약 2mm 앞으로 내고 턱을 살짝 짧게 해 주세요. 다른 곳은 그대로 두고 정면과 옆모습을 비교해 주세요.

한 번 승인하면 해당 클라이언트가 선택한 작업과 그 작업에서 만든 새 사본의 렌더 이미지, 일부 메시 수치와 설정을 최대 15분 동안 확인할 수 있습니다. 사본을 만들어도 시간이 연장되지 않습니다. 연결 해제, 만료 또는 보고서 제출로 권한이 끝납니다. [지원하는 부위와 MCP 호출 예시](docs/mesh-editing.md)를 확인하세요.

렌더 이미지에서도 인물을 식별할 수 있습니다. 외부 AI를 사용하면 승인한 이미지와 수치를 해당 서비스가 전송받아 보관할 수 있습니다. 이미 받은 자료는 연결을 해제해도 회수할 수 없습니다. 사용 전에 서비스의 처리 조건을 확인하세요.

## 개발과 출처

3D 뷰어와 선택 기능인 MCP 서버의 빌드 결과를 포함했습니다. 소스 수정 후에는 Node.js 24 환경에서 `npm install`과 `npm run build`를 차례로 실행하세요. 모델 계산에는 Python을 사용합니다.

TENSORA 3D Studio는 **[DOGMA-Js](https://github.com/DOGMA-Js)**(CHIEFLEE)가 제작·유지보수하며 Google과 독립적으로 개발한 프로젝트입니다. 위 예시는 개별 작업 결과이며 정밀도 측정 자료로 쓸 수 없습니다.

## 라이선스와 후원

TENSORA 3D Studio는 [커뮤니티 라이선스 v1.1](LICENSE)에 따라 소스를 공개하는 **Source Available** 방식입니다. 개인과 기업은 내부 제작에 무료로 사용하고 수정할 수 있습니다. 필요한 고지를 유지하면 비상업적 포크도 무료로 배포할 수 있습니다.

- **결과물 판매**  직접 만든 모델을 판매하거나 외주로 납품하고 유료 게임과 영상에 사용할 수 있습니다. 사진과 모델에 포함된 제3자 자료는 [결과물 이용 정책](OUTPUT-LICENSE.md)을 확인하세요.
- **고객에게 기능 제공**  프로그램을 상업적으로 배포하거나 고객이 상용 제품·웹 서비스·API에서 피팅·생성·편집·내보내기 기능을 직접 이용할 수 있게 하려면 [별도 서면 계약](COMMERCIAL.md)이 필요합니다. 상용 서비스의 무료 등급, 광고·제휴 수익이나 잠재 고객 확보·데이터 수익화를 위한 생성 서비스, 유료 강의·멤버십에 포함된 배포본이나 이용권도 해당됩니다. 강사 본인이 직접 시연하며 교육비를 받는 것은 가능합니다.
- **코드 기여**  현재는 이슈 제보만 받습니다. 향후 코드 기여 요건은 [기여 안내](CONTRIBUTING.md)와 [기여자 계약 v1.2](CLA.md)에서 확인하세요.

소스나 오프라인 설치본을 배포하기 전에 [배포 점검표](docs/distribution.md)를 확인하세요. [저작권 고지](NOTICE), [제3자 라이선스](THIRD-PARTY-NOTICES.md), [데모 미디어 이용 조건](docs/dependencies.md#demo-media-inputs-and-exports)을 확인하세요. Google GNM과 외부 구성 요소에는 각자의 라이선스가 적용됩니다.

[☕ Buy Me a Coffee로 개발 후원하기](https://buymeacoffee.com/dogmajs) · 후원은 선택 사항이며 별도의 라이선스 권한을 부여하지 않습니다.
