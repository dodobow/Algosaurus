# B11 새 문구 전수 검토 (2026-11-29)

원본 성공 화면·첫 실행·분석 진행·추천 없음 문구는 유지했어. 새 API 예외와 계정 구분, 승인된 수동 갱신 문구만 아래처럼 남겨. 계산식/평균 난이도/재분석을 유도하던 추가 툴팁은 제거했어. 이 목록은 코드의 모든 서버 ApiError 메시지와 새 프런트 문구를 대조했으며, 모든 오류를 실제 외부 API에서 유발했다는 뜻은 아니야.

## 의미와 검증

| 상황 | 문구의 의미·확인 | 검증 |
| --- | --- | --- |
| 갱신 제한 | 로컬 하루 20회 성공과 solved.ac 429를 서로 구분. 로컬 제한은 한국시간 다음 자정 안내 | 모의 20회 성공·21회 차단, HTTP/Node 코드·Retry-After 검증 |
| 저장 데이터 없음 | 처음 조회를 눌러야 함. 화면 진입을 실패한 새 갱신으로 계산하지 않음 | 모의 저장 전 조회·외부 호출 0회 |
| 동시 갱신/다른 revision | 다른 계정·옛 결과를 표시하는 대신 재진입 안내. 자동 갱신/무한 재시도 없음 | 모의 동시 작업 합침·서로 다른 서버 예약·같은 시각 UUID 구분 |
| 갱신 실패 | 시간 초과/누락 페이지/형식·태그 오류에서 이전 데이터와 사용 횟수 보존 | 모의 실패·누락·잘못된 BOJ 메타데이터, 실제 형식 검증 중 실패 후 사용 0회 확인 |
| 인증/네트워크 | 앱 인증 설정, 서버 연결 실패, 응답 실패를 구분. 제품 문구에 환경변수 이름 대신 인증 설정 안내 | 모의 인증정보 없음·잘못된 JSON·429·네트워크·취소/timeout |
| 비공개 티어 | 0티어로 추천 범위를 만들지 않음 | 모의 티어 null |
| 계정·설정 오류 | 잘못된 입력/응답을 정상 계정·점수로 표시하지 않음 | 모의 다른 핸들·지연 응답·설정 변경·원본 설정 이관 |
| 새 계정 구분 툴팁 | solved.ac 핸들과 BOJ 연결 계정·인증 상태를 명시 | 실제 프로필·모의 서로 다른 핸들 |
| 조회 중/남은 횟수 title | 진행 중 버튼 중복 클릭 방지. 조회 성공만 횟수 변경 | 실제 팝업, 서버/Node/DOM 대역 |
| 내부 오류·정적 보안 제한 | 예상치 못한 서버 오류/Host·Origin·임의 경로 거부 | Host·Origin·body·임의 프록시 모의 HTTP. INTERNAL_ERROR fallback은 분기 검토만 수행 |

## 서버 문구 전체

동일 코드의 서로 다른 안내도 각각 기재했어. `{...}`는 실행 시 채워지는 값이야.

| 코드 | 표시 문구 | 발생 코드 |
| --- | --- | --- |
| `APP_NOT_CONFIGURED` | 서버의 API 인증 설정을 확인해 줘. | `server/api.py` |
| `DAILY_REFRESH_LIMIT` | 오늘의 프로필 갱신 {limit}회를 모두 사용했습니다. 한국시간 내일 0시부터 다시 갱신할 수 있습니다. | `server/snapshots.py` |
| `DATA_CHANGED` | 갱신 중 풀이 목록이 바뀌었습니다. 다시 조회해주세요. | `server/service.py` |
| `HOST_DENIED` | 로컬 서버 주소를 확인해 줘. | `server/app.py` |
| `INCOMPLETE_PAGE` | 분석·추천에 필요한 문제 페이지가 누락됐어. | `server/service.py` |
| `INVALID_BODY` | 조회할 계정 정보를 확인해주세요. | `server/app.py` |
| `INVALID_HANDLE` | solved.ac 핸들은 영문·숫자·밑줄 1~64자로 입력해 줘. | `server/service.py` |
| `INVALID_PARAMS` | 중복된 요청 값이 있어. | `server/app.py` |
| `INVALID_PROBLEM` | BOJ 문제의 태그·연결 정보를 읽을 수 없어. | `server/service.py` |
| `INVALID_PROBLEM` | 문제 난이도가 올바르지 않아. | `server/service.py` |
| `INVALID_PROBLEM` | 문제 난이도나 세트 ID가 올바르지 않아. | `server/analysis.py` |
| `INVALID_PROBLEM` | 문제 식별자가 올바르지 않아. | `server/service.py` |
| `INVALID_PROBLEM` | 요청한 소문제와 상세 응답이 일치하지 않아. | `server/service.py` |
| `INVALID_PROBLEMS` | 문제 목록 응답 형식이 올바르지 않아. | `server/service.py` |
| `INVALID_PROFILE` | 프로필 응답에 필요한 정보가 없어. | `server/service.py` |
| `INVALID_RESPONSE` | solved.ac 응답 형식이 올바르지 않아. | `server/api.py` |
| `INVALID_SETTINGS` | 난이도 조정은 -2~2 정수여야 해. | `server/service.py` |
| `INVALID_SETTINGS` | 목표와 분석 모드를 확인해 줘. | `server/service.py` |
| `INVALID_SETTINGS` | 추천 모드를 확인해 줘. | `server/service.py` |
| `INVALID_TAGS` | 태그 목록 형식이 올바르지 않아. | `server/analysis.py` |
| `INVALID_TAGS` | 태그 목록을 읽을 수 없어. | `server/service.py` |
| `INVALID_TAGS` | 태그 연결 정보가 올바르지 않아. | `server/analysis.py` |
| `INVALID_TAGS` | 태그 키 형식이 올바르지 않아. | `server/analysis.py` |
| `NOT_FOUND` | 지원하지 않는 기능이야. | `server/app.py` |
| `ORIGIN_DENIED` | 허용되지 않은 확장 프로그램이야. | `server/app.py` |
| `QUERY_TOO_LONG` | 계정과 태그 조합이 비로그인 검색 제한을 넘어. | `server/analysis.py` |
| `QUERY_TOO_LONG` | 핸들과 태그 조합이 API의 비로그인 검색 100자 제한을 넘어. | `server/service.py` |
| `RATE_LIMITED` | 로컬 요청 대기가 길어졌어. 잠시 후 다시 시도해 줘. | `server/api.py` |
| `REFRESH_BUSY` | 같은 프로필을 갱신 중입니다. 잠시 후 다시 확인해주세요. | `server/service.py` |
| `REFRESH_EXPIRED` | 프로필 갱신 대기 시간이 지났습니다. 다시 조회해주세요. | `server/snapshots.py` |
| `REFRESH_TIMEOUT` | 프로필 갱신 시간이 초과되었습니다. 이전 데이터는 유지되며 갱신 횟수는 차감되지 않습니다. | `server/service.py` |
| `RESERVED_HANDLE` | 검색에서 me는 로그인 계정을 뜻해서 이 핸들은 지원하지 않아. | `server/service.py` |
| `SEARCH_DIAGNOSTIC` | 검색 조건을 적용하지 못했어. 계정·태그와 API 검색 사양을 확인해 줘. | `server/service.py` |
| `SERVER_BUSY` | 처리 중인 요청이 많아. 잠시 후 다시 시도해 줘. | `server/api.py` |
| `SNAPSHOT_CHANGED` | 다른 창에서 프로필이 갱신되었습니다. 화면을 다시 열어 저장된 데이터를 불러와주세요. | `server/service.py` |
| `SNAPSHOT_LIMIT` | 조회 가능한 문제 수를 초과했습니다. 이전 데이터는 유지됩니다. | `server/service.py` |
| `SNAPSHOT_REQUIRED` | 저장된 프로필이 없습니다. 조회 버튼을 눌러 먼저 갱신해주세요. | `server/service.py` |
| `TAG_CATALOG_CHANGED` | {name} 그룹의 태그 사양이 변경됐어. 태그 목록을 확인해야 해. | `server/analysis.py` |
| `TIER_UNAVAILABLE` | 티어가 비공개여서 추천 난이도를 계산할 수 없어. | `server/service.py` |
| `UPSTREAM_COOLDOWN` | solved.ac 호출 제한의 대기 시간이 남아 있어. | `server/api.py` |
| `UPSTREAM_UNAVAILABLE` | solved.ac에 연결하지 못했어. 잠시 후 다시 시도해 줘. | `server/api.py` |
| `INTERNAL_ERROR` | 서버 처리 중 오류가 발생했어. | `server/app.py` |
| `UPSTREAM_401` | 앱 인증 또는 검색 제한을 확인해 줘. | `server/api.py` |
| `UPSTREAM_403` | 앱의 API 접근 권한을 확인해 줘. | `server/api.py` |
| `UPSTREAM_404` | 계정이나 문제를 찾을 수 없어. solved.ac 핸들을 확인해 줘. | `server/api.py` |
| `UPSTREAM_429` | solved.ac 호출 제한에 도달했어. 안내한 시간 뒤 다시 시도해 줘. | `server/api.py` |
| `UPSTREAM_{기타 상태}` | solved.ac 응답에 실패했어. | `server/api.py` |

## 프런트에서 새로 만든 문구 전체

| 위치/조건 | 문구 | 검토 결과 |
| --- | --- | --- |
| 잘못된 서버 JSON | 서버 응답 형식이 올바르지 않아. | 서버 연결 실패와 구분 |
| 서버 오류 메시지 없음 | API 요청에 실패했어. | 예외 fallback |
| 외부/로컬 요청 대기 | ({retryAfter}초 후 재시도) | 일일 제한에는 덧붙이지 않음 |
| client timeout | 요청 대기 시간이 초과됐어. 잠시 후 다시 확인해 줘. | 서버의 완료 여부를 단정하지 않음 |
| 로컬 서버 연결 실패 | 로컬 API 서버에 연결하지 못했어. README대로 서버를 실행해 줘. | 개인 로컬 실행 구성에 맞음 |
| 구형 계산 모델 | 레이팅 계산 방식이 바뀌었어. 로컬 API 서버를 재시작하고 다시 분석해 줘. | 통합 분석 호환 경로에서만 사용 |
| 계정 불일치(팝업) | 계정 정보가 변경되었습니다. 다시 조회해주세요. | 다른 계정 추천 표시 방지 |
| 계정 불일치(설정) | 계정 정보가 변경되었습니다. 프로필을 다시 조회해주세요. | 잘못된 분석 결과 거부 |
| BOJ 링크 오류 | BOJ 문제 링크가 올바르지 않아. | 실제 OJ URL만 허용 |
| 비공개 티어 범위 | 티어가 비공개여서 추천 범위를 계산할 수 없습니다. | 허위 범위/NaN 차단 |
| 예외 message 없음 | 처리 중 오류가 발생했습니다. | 공통 오류 fallback |
| 미연동 알림 | 우선 solved.ac 계정을 연동해주세요. | 원래 BOJ 문구에서 서비스명만 정정 |
| 입력 placeholder/aria | solved.ac 핸들 입력 / solved.ac 핸들 | BOJ 핸들과 구분 |
| 프로필 hover | solved.ac: {handle} · BOJ: {accounts} | A 유지 |
| BOJ 연결 상태 | (인증됨) / (미인증) / 연결된 계정 없음 | API verified·ojAccounts 기준 |
| 조회 진행 | 조회 중... | 승인된 수동 갱신에만 표시 |
| 조회 hover | 오늘 남은 갱신 {remaining}/{limit}회 · 마지막 갱신 {한국시간} (한국시간) | 자정 기준과 시각 명시 |
| 잘못된 태그 점수 | — | NaN/Infinity나 허위 0점으로 표시하지 않음 |

기존의 '약점이 없거나 아직 대시보드에서 태그 분석이 이루어지지 않았어요!', '추천할 문제가 다 떨어졌어요 😭', 부족한 내실 안내와 모든 정상 해설은 B 원복 대상으로 유지했어. 약점 결과가 모두 균형이면 기존 약점 없음 문구를 사용해. API 실패를 이 성공/부족 문구로 바꾸지 않아.
