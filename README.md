# 🏥 병원비노트 — 익명 병원비·치료 정보 공유 커뮤니티 (med.1yeol.com)

사람들이 **어디가 아파서 병원에 갔는데 얼마가 나왔는지**를 익명으로 남기고 비교하는 한국형 모바일 퍼스트 커뮤니티.
**병원명·원장명·약국명·상세 주소·전화번호·링크는 입력 칸 자체가 없고, 서버(Functions)와 클라이언트 양쪽에서 금지 패턴으로 차단**한다. 구조화된 5초 입력 + 진료과별 실시간 평균/최저/최고 집계 + 도움됐어요·익명 댓글·신고 3회 자동 블라인드·`/admin`.

- 대상 도메인: `https://med.1yeol.com` (이 단계에서는 **로컬 제작·검증만** 완료, GitHub/Cloudflare/DNS 배포는 아직 안 함)
- 스택: HTML/CSS/JS + Cloudflare Pages Functions + Cloudflare D1 (`kw-analyzer-db` 공용, `med_` 프리픽스) — 서버비 0원
- 참고 구현: `work/sajang-talk/`(사장톡)과 같은 파이프라인·구조

## 구조

```
migrations/0001_init.sql   D1/SQLite 스키마 — kw-analyzer-db 안에 med_ 프리픽스 테이블
seed.sql                   시드 데이터 (tools/build_seed.py로 생성): 기록 24건 · 댓글 30건 · 도움됐어요 276건
tools/build_seed.py        시드 생성기 (금지 필터 자체 검증 포함)
tools/make_og.py           og-image.png (1200×630)
functions/api/[[path]].js  Pages Functions API (D1) — Cloudflare 배포용
public/                    정적 프론트엔드 (index.html · app.js · style.css · admin.* · privacy.html · robots/sitemap/favicon/og-image/404/_headers/ads.txt)
local_server.py            로컬 D1(SQLite) 에뮬레이션 + API 서버 (Functions와 같은 계약)
tests/                     test_core · test_functions_js(QuickJS) · test_api · test_ui(Playwright)
screenshots/               로컬 UI 검증 스크린샷
wrangler.toml              Pages 프로젝트 이름 · D1 바인딩
```

## 핵심 설계

### 1. 병원 특정 원천 차단 (명예훼손·개인정보 방어)
- 입력 폼에는 병원명·의사명·주소·전화번호 칸이 **없다**. (지역은 시/도 17개 선택, 진료과 11개 선택)
- 서버(`functions/api/[[path]].js` · `local_server.py`)와 클라이언트(`public/app.js`)에 같은 필터가 있고, 서버가 최종 차단한다.
  - `hospital_id` — `○○병원·의원·치과·한의원·성형외과·약국·클리닉·의료원·요양병원·응급의료센터`, 부서명이 붙은 고유 상호(`강남피부과` 등), 영문 `Hospital/Clinic/Medical Center`, 의사명(`김 원장님`, `김철수 선생님`, `박 교수님` — 성씨+원장/선생님/교수)
  - `address` — 도로명(`테헤란로 123`, `강남대로 45-6`), 지번(`역삼동 123-45`, `서초동 12번지`)
  - `contact` — 전화번호(`010-…`, `02-…`, `051-…`, `1588-…`), 이메일, URL/도메인, 주민등록번호
  - `banned_word` / `spam` — 광고·불법 금융·도박·성인·욕설, 텔레그램/카톡 유도, 단축 링크, 반복 문자
- 오인 방지 규칙: `동네병원`, `우리동네치과`, `치과에서 스케일링`, `한의원 추나요법`, `가정의학과`, `내과의원`, `친절한 원장님`, `앞으로 10분`, `집으로 30분`, `무료로 3회`, `비급여로 200만원`, `운동 30-40분`, `15000000원` 등은 통과.
- 안내 문구: **"병원명·원장명·정확한 위치는 쓰지 말아 주세요. 단순 비용·치료 정보만 나눠요."** (상단·작성 폼)
- 고정 면책: **"이곳의 기록은 참고용 비용·치료 경험 공유이며 의학적 진단이나 처방을 대신하지 않습니다."** (작성 폼 하단·하단 고정·푸터·사이드)

### 2. 구조화된 5초 익명 입력
- 지역(시/도) · 진료과(내과·이비인후과·정형외과·치과·피부과·안과·산부인과·비뇨의학과·한의원·응급실·기타)
- 증상/진료명(2~50자) · 치료/처치 요약(5~300자) · 본인부담금(0~100,000,000원, 콤마 허용·빠른 금액 버튼)
- 급여 구분(급여/비급여/혼합) · 실손보험(청구함/미청구/미가입) · 한줄 메모(선택, 400자) · 닉네임(비우면 `익명`) · 숫자 4자리 비밀번호(수정/삭제용, salt+SHA-256)
- 실시간 금지 패턴 경고(입력 중 빨간 배너) + 서버 400 차단 + 필드별 오류 표시

### 3. 재방문 · SEO · 애드센스
- **진료과별 평균·최저·최고 본인부담금 카드** — `/api/stats`가 DB에서 실시간 집계. 카드 클릭 → 해당 진료과 필터
- 필터(진료과 칩, 지역, 급여 구분, 실손, 정렬) + 증상·치료 검색
- 상세: 구조화 정보 그리드 + **도움됐어요(토글)** + **익명 댓글(4자리 비번 삭제)** + **신고(3회 자동 블라인드)** + 내 글 삭제
- **/admin**: 개요(공개 기록·댓글·도움됐어요·조회·미처리 신고, 진료과별 평균 표, 최근 14일, 조회 TOP 5) · 기록/댓글 가리기·복원·삭제·IP 해시 차단 · 신고함(처리/기각/대상 삭제) · 차단 목록
- 시드: 현실적인 한국 진료비 기준 **가상** 기록 24건(11개 진료과 모두 1건 이상) + 댓글 30건 + 도움됐어요 276건. 병원명·실제 개인정보 0건
- SEO: meta description · canonical · OG/Twitter · JSON-LD(WebSite+FAQPage) · robots.txt · sitemap.xml · favicon · 404 · privacy
- 애드센스(`ca-pub-3132562341790872`): `google-adsense-account` 메타 + 스크립트 + **슬롯 3개 플레이스홀더**(`data-med-ad="top|mid|bottom"`, 발급 전에는 렌더하지 않고 예약 높이만 유지 → CLS 0). **입력 폼 내부 광고 0개.** 슬롯 발급 후 `functions/api/[[path]].js`·`local_server.py`·`public/app.js`의 `ADSENSE_SLOTS`/`ADSENSE_ENABLED`에 값만 넣으면 `renderAdSlots()`가 실제 `<ins class="adsbygoogle">`를 주입한다.

### 4. 데이터 모델 (`kw-analyzer-db`, `med_` 프리픽스 — `sj_`·`wf_`·`tr_`와 충돌 없음)
| 테이블 | 내용 |
|---|---|
| `med_posts` | 기록(지역·진료과·증상·치료·비용·급여구분·실손·메모·닉네임·IP 해시·비번 해시·조회·숨김·시드·시각) |
| `med_comments` | 익명 댓글 |
| `med_reactions` | 도움됐어요 (post_id, reactor_key UNIQUE) |
| `med_reports` | 신고 (target_type post/comment, reason, status open/resolved, 신고자 UNIQUE) |
| `med_rate_events` | 속도 제한(24h 후 정리) |
| `med_views_daily` | 일별 조회수(운영자 통계) |
| `med_blocks` | 차단 IP 해시 |

## API 요약

- `GET /api/health` → `{ok:true, db:"ok", runtime}`
- `GET /api/config` → 사이트 정보·지역·진료과·옵션·신고사유·한도·adsense·통계 요약 (시크릿 없음)
- `GET /api/stats` → `{totals:{posts,comments,helpful,avgCost,minCost,maxCost,todayPosts}, byDept[11], byRegion, byCostType}`
- `GET /api/posts?dept=&region=&costType=&insurance=&q=&sort=recent|helpful|cost_high|cost_low&page=` · `GET /api/posts/:id` (조회수+1, 댓글 포함)
- `GET /api/posts/:id/comments` · `GET /api/comments?postId=:id`
- `POST /api/posts` · `POST /api/posts/:id/(verify|delete|helpful|report)`
- `POST /api/comments` `{postId, body, nickname, password}` · `POST /api/posts/:id/comments` · `POST /api/comments/:id/(verify|delete|report)`
- `POST /api/helpful` `{postId, voter}` · `POST /api/report` `{targetType, targetId, reason, detail, voter}`
- `POST /api/admin/login` · `/logout` · `GET /api/admin/(me|overview|posts|comments|reports|blocks)` · `POST /api/admin/blocks` · `DELETE /api/admin/blocks/:hash`
- `POST /api/admin/posts/:id/(hide|restore)` · `DELETE /api/admin/posts/:id` · `POST /api/admin/comments/:id/(hide|restore)` · `DELETE /api/admin/comments/:id` · `POST /api/admin/reports/:id/(resolve|dismiss)`

오류 응답: `{ok:false, error, message, fields?}` — 금지 코드 `hospital_id` / `address` / `contact` / `banned_word` / `spam`, 검증 `validation`, 제한 `rate_limited`·`duplicate`, `blocked`, `already_reported`, `already_hidden`, `invalid_password`, `unauthorized`.

## 환경 값

| 이름 | 위치 | 설명 |
|---|---|---|
| `DB` (D1) | wrangler.toml | `kw-analyzer-db` (`med_` 테이블) |
| `MED_ADMIN_PASSWORD` | Pages secret (로컬 `--admin-password`, 테스트 `ADMIN_PW`) | `/admin` 비밀번호 (8자 이상). 배포 시 secret으로 등록 |
| `ADSENSE_SLOTS.top/mid/bottom` | 코드 상수 | 슬롯 발급 전 빈 문자열(플레이스홀더). 발급 후 값 + `ADSENSE_ENABLED=true` |

## 테스트

```bash
python3 tests/test_core.py          # 필터·검증·시드·SQL 집계·관리자 토큰 (193건)
python3 tests/test_functions_js.py  # QuickJS로 app.js 코어 + Functions JS 패리티 (469건)
python3 tests/test_api.py           # 로컬 서버 HTTP 종단 (180건)
LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py   # Chromium 1280×800 · 390×844 (109건)
```

로컬 실행: `python3 local_server.py --port 8796 --fresh` → http://127.0.0.1:8796 (관리자 `/admin`, 기본 로컬 비밀번호 `med-local-admin-password-1`)

## 스크린샷

- `attachments/2026-12-26/med-preview-desktop.png` (1280×800 홈)
- `attachments/2026-12-26/med-preview-mobile.png` (390×844 홈)
- `screenshots/ui-01-home-desktop.png` · `ui-02-detail-desktop.png` · `ui-03-write-desktop.png` · `ui-04-home-mobile.png` · `ui-05-detail-mobile.png` · `ui-06-admin-desktop.png` · `ui-07-privacy-desktop.png`

## 배포 (다음 단계 — 아직 안 함)

1. GitHub `stst12345` 새 저장소(예: `med-1yeol`)에 이 폴더(`public`·`functions`·`migrations`·`wrangler.toml`) 푸시
2. D1 마이그레이션: `migrations/0001_init.sql` 적용 후 `seed.sql` 적용 (`kw-analyzer-db`에 `med_` 테이블 생성)
3. Cloudflare Pages 프로젝트 `med-1yeol` 생성(빌드 명령 없음, 출력 `public`, D1 바인딩 `DB` → `kw-analyzer-db`) + secret `MED_ADMIN_PASSWORD` 등록
4. 커스텀 도메인 `med.1yeol.com` 연결(DNS CNAME `med` → `med-1yeol.pages.dev`) → HTTP 200·SSL 확인
5. 애드센스 슬롯 3개 발급 → 코드의 `ADSENSE_SLOTS`/`ADSENSE_ENABLED` 반영 → 서치콘솔 사이트맵 제출·색인 요청 → 소개 글(1포스팅 1웹사이트)
