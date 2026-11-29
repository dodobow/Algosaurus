# 🌳🦖 알고사우루스 (Algosaurus) 🦕🌴

![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![Chrome](https://img.shields.io/badge/Chrome_Extension-4285F4?style=for-the-badge&logo=google-chrome&logoColor=white)

> Solved.ac 데이터를 활용하여 나에게 딱 맞는 알고리즘 문제를 추천해주는 PS계의 포식자. **알고사우루스!**


무슨 문제를 풀어야 할까? 어떤 자료구조와 알고리즘을 공부해야 하지?
알고사우루스는 사용자의 **Solved.ac 티어와 목표를 분석**하여 **적당한 난이도와 태그**를 보여주고 풀기 **좋은 문제를 추천**해줍니다.

<br/>

## ✨ 주요 기능 (Key Features)

- **🧩 맞춤형 문제 추천** - 이제 문제 난이도 고민은 그만!
  - 사용자의 Solved.ac 티어와 목표를 기반으로 적절한 난이도의 문제를 추천합니다.
  - 공부 목적(입문, 취업, 대회)에 따라 추천 범위를 자동으로 보정합니다.
  - 사용자의 약점을 보완하기 위한 문제도 추천받을 수 있습니다.

- **📚 목표별 10대 태그 그룹** - 목표에 따른 자세한 태그 분석!
  - 목표를 위한 주요 태그들을 10개의 그룹으로 묶어 강점 / 균형 / 약점으로 나누어 분석합니다.
  - 기존 Solved.ac 8대 태그의 부족한 점을 보완했습니다.
  - 어떤 자료구조, 알고리즘을 공부할지 방향성을 제시합니다.

- **📊 섬세한 난이도 조절** - 스스로 조절해가며 찾아가는 적정 수준
  - "조금 더 쉽게", "조금 더 어렵게"와 같은 옵션을 통해, 추천 범위를 미세 조정할 수 있습니다.
  - 옵션 변경 시 추천되는 티어 범위를 실시간으로 확인 할 수 있습니다.

<br/>

## 📸 스크린샷 (Screenshots)

| **팝업 메인 (Popup)** | **설정 페이지 (Options)** |
|:---:|:---:|
| <img src="./assets/preview_popup.png" width="300"> | <img src="./assets/preview_option.png" width="600"> |
| 내 티어 확인 및 문제 뽑기 | 목표 설정 및 난이도 조절 |

<br/>

## 🚀 설치 및 실행 방법 (Installation)

이 프로젝트는 현재 크롬 웹 스토어에 등록되지 않았으며, **개발자 모드**를 통해 설치할 수 있습니다.

1. 이 저장소를 다운로드하거나 클론(Clone)합니다.
2. 크롬 브라우저 주소창에 `chrome://extensions/`를 입력하여 이동합니다.
3. 우측 상단의 **'개발자 모드(Developer mode)'** 스위치를 켭니다.
4. 좌측 상단의 **'압축 해제된 확장 프로그램을 로드합니다(Load unpacked)'** 버튼을 클릭합니다.
5. 다운로드 받은 프로젝트 폴더(`Algosaurus`)를 선택합니다.

<br/>

## 🛠️ 기술 스택 (Tech Stack)

- **Frontend:** HTML, CSS, JavaScript (Vanilla)
- **API:** [solved.ac 공식 API v4](https://backstage.solved.ac/ko/developer/docs#description/introduction)
- **Platform:** Chrome Extension Manifest V3

<br/>

## 📝 License

This project is licensed under the MIT License.

## API v4 실행 설정

## 준비

- Python 3.11 이상, Manifest V3를 지원하는 Chrome
- [solved.ac Backstage](https://backstage.solved.ac/developer/apps)에 등록한 앱의 Client ID와 Client Secret
- 본인의 **solved.ac 핸들**. BOJ 핸들과 다를 수 있어.
- 검증 명령을 실행하려면 Node.js 20 이상. npm 설치와 외부 패키지는 필요 없어.

## 실행과 확장 설치

```powershell
cd C:\Projects\Algosaurus
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

`.env`를 열어 `SOLVED_CLIENT_ID`와 `SOLVED_CLIENT_SECRET`을 입력한 뒤 실행해. 비밀값을 Git이나 확장 코드에 넣지 마. 기존 환경변수가 있으면 `.env`보다 우선해.

```powershell
python -m server.app
```

기본 주소는 `http://127.0.0.1:8765`야. 서버는 이 컴퓨터의 loopback에만 열리고 외부 패키지는 설치하지 않아.

1. Chrome에서 `chrome://extensions/`를 열고 개발자 모드를 켜.
2. **압축 해제된 확장 프로그램을 로드**에서 `C:\Projects\Algosaurus`를 선택해. 기존 사용자는 같은 위치의 확장을 새로고침해.
3. 팝업에 solved.ac 핸들을 입력하고 **조회**를 눌러. 기존 프로필 카드의 이름에 마우스를 올리면 solved.ac와 연결된 BOJ 핸들을 구분해서 확인할 수 있어.
4. **My Page**에서 입문·취업·대회 목표와 난이도(-2~2)를 골라. 목표가 없으면 기존처럼 먼저 선택하라는 안내가 나와. 난이도 기본값은 보통이야.
5. 설정 페이지에서는 마지막으로 조회한 BOJ 풀이로 태그·내실을 계산해. 목표·태그 모드를 바꿔도 외부 프로필을 갱신하지 않아. 난이도 변경은 추천 범위만 바꿔.
6. 팝업에서 **목표 맞춤** 또는 **약점 보충**으로 추천받고 BOJ 링크를 열어.

추천은 설정 난이도, 한국어 문제문, BOJ 제출 가능 조건을 적용하고 조회한 solved.ac 사용자의 풀이를 제외해. 실제 링크는 문제 상세의 `ojLinks`에서 받아. solved.ac 문제 번호로 BOJ URL을 만들지 않아.

**조회 버튼**을 누를 때만 프로필·태그·내실용 풀이 데이터를 함께 갱신해. 조회 대상 solved.ac 프로필별 **하루 20회 성공**까지 가능하고, 한국시간 자정에 초기화돼. 실패는 차감하지 않아. 팝업·설정 페이지 열기와 문제 추천에는 이 횟수가 들지 않아. 추천 검색에는 solved.ac 자체 호출 제한이 별도로 적용돼.

조회 버튼에 마우스를 올리면 남은 횟수와 마지막 갱신 시각을 볼 수 있어. 갱신 중 팝업을 닫아도 이미 서버에 도착한 작업은 완료될 수 있으며, 정상 저장되면 1회로 계산돼. 자정을 넘긴 작업은 시작한 날짜에 계산해.

마지막 성공 데이터와 횟수는 `.local/algosaurus.sqlite3`에 저장해서 서버 재시작 후에도 유지해. 이 파일을 삭제하거나 `DATA_PATH`를 바꾸면 데이터와 횟수가 초기화되므로 동일한 파일을 계속 사용해. 기존 Chrome 설정은 보존하고, 서버에 저장 데이터가 없는 기존 사용자는 처음 한 번 조회를 눌러야 해.

프로필 카드의 공식 레이팅·티어는 solved.ac 전체 OJ 기준 값을 표시해. **기본·목표 맞춤 태그 및 내실 분석은 BOJ 풀이만** 대상으로 원래 프로젝트 공식을 사용해. DOJ·JUNGOL 선택 기능은 아직 제공하지 않아. 아카이브 카드 기능은 삭제했어.

실제/모의 검증 구분은 [검증 기록](docs/verification.md), 계산·API 근거는 [전환 설계](docs/api-v4.md), 새 문구 전수 목록은 [문구 검토](docs/messages.md)를 참고해.

## 설정값

| 값 | 용도 |
| --- | --- |
| `SOLVED_CLIENT_ID` | Backstage 앱 ID. 필수 |
| `SOLVED_CLIENT_SECRET` | 서버 전용 앱 시크릿. 필수 |
| `PORT` | 기본 8765. 변경하면 `shared/api.js`의 `API_BASE`도 맞춰 줘 |
| `ALLOWED_EXTENSION_IDS` | 선택. `chrome://extensions/`의 ID를 쉼표로 지정하면 해당 확장만 허용해 |
| `DAILY_REFRESH_LIMIT` | 기본 20. 대상 solved.ac 프로필별 한국시간 하루 성공 갱신 횟수 |
| `DATA_PATH` | 기본 `.local/algosaurus.sqlite3`. 마지막 데이터·횟수 영구 저장 경로 |

이 구성은 개인 로컬 실행용이야. 공용 서버 배포는 포함하지 않아. 배포할 때는 별도 서버 인증·HTTPS·정확한 확장 Origin과 host 권한 구성이 필요해.
