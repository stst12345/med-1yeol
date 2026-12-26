#!/usr/bin/env python3
"""🏥 병원비노트 — 실제 Chromium UI 종단 테스트 + 대표 스크린샷 (모바일 390×844 · 데스크톱 1280×800).

실행:
    LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import local_server as LS  # noqa: E402
from local_server import create_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

SHOTS = ROOT / "screenshots"
SHOTS.mkdir(exist_ok=True)
ATTACH = ROOT.parent.parent / "attachments" / "2026-12-26"
ATTACH.mkdir(parents=True, exist_ok=True)
ADMIN_PW = "ui-test-med-admin-pw"

passes = 0
fails: list[str] = []


def check(name, got, want):
    global passes
    if got == want:
        passes += 1
    else:
        fails.append(name)
        print(f"  FAIL {name}: {got!r} (기대 {want!r})")


def check_true(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(name)
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))


def wait_until(page, expr, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if page.evaluate(expr):
                return True
        except Exception:
            pass
        time.sleep(0.08)
    return False


def overflow_x(page):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def fulfill_ads(route):
    url = route.request.url
    if any(m in url for m in ("googlesyndication.com", "doubleclick.net", "googleadservices.com", "googletagservices.com")):
        route.fulfill(status=200, content_type="application/javascript", body="")
    else:
        route.continue_()


def http_status(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="med-ui-"))
    db = tmp / "ui.db"
    srv = create_server(port=0, db_path=db, admin_password=ADMIN_PW, with_seed=True, fresh=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = srv.base_url

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ══════════════════════════ A. 데스크톱 1280×800 ══════════════════════════
            print("== A. 데스크톱 1280×800 ==")
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
            ctx.route("**/*", fulfill_ads)
            page = ctx.new_page()
            console_errors: list[str] = []
            page_errors: list[str] = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            page.goto(base + "/", wait_until="domcontentloaded")
            page.wait_for_selector("#post-list .post-card")
            check_true("첫 목록 20건", wait_until(page, "document.querySelectorAll('#post-list .post-card').length === 20"))
            check_true("타이틀", "병원비노트" in page.title() and "병원비" in page.title())
            check_true("h1 히어로", "병원 갔다 오면" in page.inner_text(".hero-title"))
            check_true("히어로 통계 24건·평균", wait_until(page, "document.querySelector('#hero-stats').textContent.includes('24건') && document.querySelector('#hero-stats').textContent.includes('420,388원')"))
            check("진료과 요약 카드 11개", page.locator("#dept-cards .dept-card").count(), 11)
            first_card = page.locator("#dept-cards .dept-card").first.inner_text()
            check_true("첫 카드 내과 평균 44,333원", "내과" in first_card and "44,333원" in first_card and "최저 6,800원" in first_card, first_card)
            check("진료과 칩 12개(전체+11)", page.locator("#dept-chips .chip").count(), 12)
            check("지역 옵션 18개(전국+17)", page.locator("#filter-region option").count(), 18)
            check("급여 구분 옵션 4개", page.locator("#filter-costtype option").count(), 4)
            check("실손 옵션 4개", page.locator("#filter-insurance option").count(), 4)
            check_true("병원 특정 금지 안내", LS.PRIVACY_NOTICE in page.inner_text(".safety-note"))
            check_true("고정 의료 면책 문구", LS.DISCLAIMER in page.inner_text(".disclaimer-fixed"))
            check_true("면책 문구 2곳 이상", page.inner_text("body").count("의학적 진단이나 처방을 대신하지 않습니다") >= 2)
            check("광고 플레이스홀더 3개", page.locator("[data-ad-placeholder]").count(), 3)
            check_true("상단 슬롯 ins 주입(9499928838)", page.locator('[data-med-ad="top"] ins.adsbygoogle[data-ad-slot="9499928838"]').count() == 1)
            check_true("하단 슬롯 ins 주입(4056030467)", page.locator('[data-med-ad="bottom"] ins.adsbygoogle[data-ad-slot="4056030467"]').count() == 1)
            check_true("상단 플레이스홀더 숨김", page.locator('[data-ad-placeholder="top"]').is_hidden())
            check_true("하단 플레이스홀더 숨김", page.locator('[data-ad-placeholder="bottom"]').is_hidden())
            check("광고 예약 높이(상단) ≥ 100", page.evaluate("document.querySelector('[data-med-ad=\"top\"]').getBoundingClientRect().height >= 100"), True)
            check("목록 화면 ins 2개(상단·하단, 숨은 상세 중간은 미주입)", page.locator("ins.adsbygoogle").count(), 2)
            check_true("사이드 위젯 링크 4개", page.locator(".widget-links a").count() == 4)
            check("가로 넘침 0 (홈)", overflow_x(page), 0)
            page.screenshot(path=str(SHOTS / "ui-01-home-desktop.png"))
            shutil.copyfile(SHOTS / "ui-01-home-desktop.png", ATTACH / "med-preview-desktop.png")

            # ── 필터: 진료과 카드 클릭 ──
            page.click('#dept-cards .dept-card:has-text("치과")')
            check_true("치과 필터 → 3건", wait_until(page, "document.querySelectorAll('#post-list .post-card').length === 3 && location.hash.includes('dept=dental')"))
            check_true("치과 칩 active", "is-active" in page.locator('#dept-chips .chip[data-value="dental"]').get_attribute("class"))
            page.select_option("#filter-costtype", "mixed")
            check_true("치과+혼합 → 2건", wait_until(page, "document.querySelectorAll('#post-list .post-card').length === 2 && location.hash.includes('costType=mixed')"))
            page.click('#dept-chips .chip[data-value=""]')
            check_true("진료과 해제 → 혼합 10건", wait_until(page, "!location.hash.includes('dept=') && document.querySelectorAll('#post-list .post-card').length === 10"))
            page.select_option("#filter-costtype", "")
            check_true("필터 해제 → 20건", wait_until(page, "document.querySelectorAll('#post-list .post-card').length === 20 && location.hash === '#/'"))

            # ── 검색 ──
            page.fill("#search-input", "스케일링")
            page.click('#search-form button[type="submit"]')
            check_true("검색 스케일링 1건", wait_until(page, "document.querySelectorAll('#post-list .post-card').length === 1 && location.hash.includes('q=')"))
            check_true("검색 결과에 스케일링", "스케일링" in page.inner_text("#post-list .post-card"))
            check("검색어 input 유지", page.input_value("#search-input"), "스케일링")
            page.fill("#search-input", "없는검색어zzz")
            page.click('#search-form button[type="submit"]')
            check_true("검색 0건 → 빈 안내", wait_until(page, "!document.querySelector('#list-empty').hidden"))
            page.goto(base + "/", wait_until="domcontentloaded")
            page.wait_for_selector("#post-list .post-card")

            # ── 정렬 · 페이지 ──
            page.select_option("#filter-sort", "cost_high")
            check_true("금액 높은순 첫 글 2,650,000원", wait_until(page, "document.querySelector('#post-list .post-cost') && document.querySelector('#post-list .post-cost').textContent.includes('2,650,000원')"))
            page.goto(base + "/", wait_until="domcontentloaded")
            page.wait_for_selector("#post-list .post-card")
            page.click('#pagination [data-page="2"]')
            check_true("2페이지 4건", wait_until(page, "document.querySelectorAll('#post-list .post-card').length === 4 && location.hash.includes('page=2')"))
            page.goto(base + "/", wait_until="domcontentloaded")
            page.wait_for_selector("#post-list .post-card")

            # ── 상세 화면 ──
            page.click('#post-list .post-hit[data-post-id="1"]')
            check_true("상세 진입", wait_until(page, "!document.querySelector('#view-detail').hidden && document.querySelector('.detail-symptom') !== null && location.hash === '#/p/1'"))
            check("상세 증상", page.inner_text(".detail-symptom"), "감기 몸살 진료")
            check_true("상세 금액", "6,800원" in page.inner_text(".detail-cost"))
            check("상세 댓글 2개", page.locator("#comment-list .comment").count(), 2)
            check("댓글 수 표시", page.inner_text("#comment-count"), "2")
            check_true("목록 화면 숨김", page.is_hidden("#view-list"))
            check_true("상세 진입 시 중간 인아티클 ins 주입(3639071371)", page.locator('[data-med-ad="mid"] ins.adsbygoogle[data-ad-slot="3639071371"][data-ad-layout="in-article"]').count() == 1)
            check("상세 화면 ins 3개", page.locator("ins.adsbygoogle[data-ad-slot]").count(), 3)
            check_true("중간 광고 예약 높이 ≥ 240", page.evaluate("document.querySelector('[data-med-ad=\"mid\"]').getBoundingClientRect().height >= 240"))
            check("가로 넘침 0 (상세)", overflow_x(page), 0)

            # 도움됐어요
            check("도움됐어요 초기 14", page.inner_text("#helpful-count"), "14")
            page.click("#btn-helpful")
            check_true("도움됐어요 +1 → 15", wait_until(page, "document.querySelector('#helpful-count').textContent === '15'"))
            check_true("도움됐어요 버튼 is-on", "is-on" in page.locator("#btn-helpful").get_attribute("class"))

            # 댓글 작성 → 삭제
            page.fill("#c-body", "저도 비슷하게 나왔어요. 만 원 안쪽이었어요.")
            page.fill("#c-password", "1234")
            page.click("#btn-submit-comment")
            check_true("댓글 등록 → 3개", wait_until(page, "document.querySelectorAll('#comment-list .comment').length === 3"))
            check("댓글 수 3", page.inner_text("#comment-count"), "3")
            check_true("댓글 작성 후 입력칸 비움", page.input_value("#c-body") == "")
            page.locator("#comment-list .comment").last.locator("[data-comment-delete]").click()
            check_true("댓글 삭제 모달 열림", wait_until(page, "!document.querySelector('#modal').hidden"))
            page.fill("#m-password", "1234")
            page.click("#modal-confirm")
            check_true("댓글 삭제 → 2개", wait_until(page, "document.querySelectorAll('#comment-list .comment').length === 2 && document.querySelector('#modal').hidden"))

            # 금지 패턴 댓글 차단
            page.fill("#c-body", "OO병원 다녀왔어요")
            page.fill("#c-password", "0000")
            page.click("#btn-submit-comment")
            check_true("댓글 병원명 차단 문구", wait_until(page, "document.querySelector('#comment-error').textContent.includes('병원명·원장명')"))
            check("차단된 댓글은 등록 안 됨", page.locator("#comment-list .comment").count(), 2)
            page.fill("#c-body", "")

            # 신고 모달
            page.click("#btn-report-post")
            check_true("신고 모달 열림", wait_until(page, "!document.querySelector('#modal').hidden"))
            page.select_option("#m-reason", "abuse")
            page.fill("#m-detail", "욕설이 있어요")
            page.click("#modal-confirm")
            check_true("신고 접수 후 모달 닫힘", wait_until(page, "document.querySelector('#modal').hidden && !document.querySelector('#toast').hidden"))
            check_true("신고 토스트 문구", "신고" in page.inner_text("#toast"))

            # 시드 글 삭제 시도 → 비번 불일치
            page.click("#btn-delete-post")
            check_true("삭제 모달 열림", wait_until(page, "!document.querySelector('#modal').hidden"))
            page.fill("#m-password", "1234")
            page.click("#modal-confirm")
            check_true("시드 글 삭제 불가 안내", wait_until(page, "document.querySelector('#modal-error').textContent.includes('비밀번호가 일치하지 않아요')"))
            page.click("#modal-cancel")
            page.screenshot(path=str(SHOTS / "ui-02-detail-desktop.png"))

            # ── 기록 작성 ──
            page.click("#btn-write")
            check_true("작성 화면 진입", wait_until(page, "!document.querySelector('#view-write').hidden && location.hash === '#/write'"))
            check_true("작성 안내 문구", "병원명·원장명·정확한 위치는 쓰지 말아 주세요." in page.inner_text(".write-note"))
            check("작성 폼 안 광고 0개", page.locator("#write-form ins.adsbygoogle, #write-form [data-med-ad], #write-form .ad-slot-placeholder").count(), 0)
            check_true("고정 면책 폼 하단", LS.DISCLAIMER in page.inner_text(".form-disclaimer"))
            page.select_option("#w-region", "seoul")
            page.select_option("#w-dept", "dental")
            page.fill("#w-symptom", "충치 치료")
            page.fill("#w-cost", "15000")
            check("금액 미리보기", page.inner_text("#cost-preview"), "= 15,000원 (본인부담금)")
            page.fill("#w-treatment", "OO병원에서 레진 때웠어요")
            check_true("병원명 입력 → 실시간 경고", wait_until(page, "!document.querySelector('#write-filter-warn').hidden && document.querySelector('#write-filter-warn').textContent.includes('병원명·원장명')"))
            page.fill("#w-password", "5678")
            page.click("#btn-submit-post")
            check_true("병원명 있는 글 제출 차단", wait_until(page, "document.querySelector('#write-error').textContent.includes('병원명·원장명') && location.hash === '#/write'"))
            page.fill("#w-treatment", "레진으로 충치를 때웠어요. 스케일링도 같이 했어요.")
            check_true("수정 후 경고 사라짐", wait_until(page, "document.querySelector('#write-filter-warn').hidden"))
            page.click('.cost-quick button[data-cost="50000"]')
            check("빠른 금액 버튼 → 50000", page.input_value("#w-cost"), "50000")
            page.fill("#w-cost", "15000")
            page.fill("#w-nickname", "치과경험자")
            page.screenshot(path=str(SHOTS / "ui-03-write-desktop.png"))
            page.click("#btn-submit-post")
            check_true("작성 완료 → 새 글 상세", wait_until(page, "location.hash === '#/p/25' && document.querySelector('.detail-symptom') && document.querySelector('.detail-symptom').textContent === '충치 치료'"))
            check_true("새 글 금액 15,000원", "15,000원" in page.inner_text(".detail-cost"))
            check_true("새 글 작성자 표시", "치과경험자" in page.inner_text(".detail-foot"))
            check("새 글 댓글 0개", page.locator("#comment-list .comment").count(), 0)

            page.click("#btn-back")
            check_true("목록 복귀 → 새 글이 첫 글", wait_until(page, "!document.querySelector('#view-list').hidden && document.querySelector('#post-list .post-hit') && document.querySelector('#post-list .post-hit').getAttribute('data-post-id') === '25'"))
            check_true("통계 25건 반영", wait_until(page, "document.querySelector('#hero-stats').textContent.includes('25건')"))
            check("가로 넘침 0 (목록 복귀)", overflow_x(page), 0)

            # ── 관리자 ──
            page.goto(base + "/admin", wait_until="domcontentloaded")
            check_true("관리자 로그인 화면", wait_until(page, "!document.querySelector('#login-view').hidden && document.querySelector('#app-view').hidden"))
            page.fill("#admin-password", "wrong-password")
            page.click("#btn-login")
            check_true("오계정 오류 표시", wait_until(page, "document.querySelector('#login-error').textContent.includes('비밀번호가 올바르지 않습니다') || document.querySelector('#login-error').textContent.includes('비밀번호가 올바르지 않아요')"))
            page.fill("#admin-password", ADMIN_PW)
            page.click("#btn-login")
            check_true("관리자 로그인 성공", wait_until(page, "!document.querySelector('#app-view').hidden && document.querySelectorAll('#tab-overview .stat-card').length === 8"))
            check_true("개요 진료과 표", "내과" in page.inner_text("#tab-overview"))
            page.screenshot(path=str(SHOTS / "ui-06-admin-desktop.png"))

            page.click('#admin-tabs [data-tab="posts"]')
            check_true("관리자 글 탭 목록", wait_until(page, "document.querySelectorAll('#posts-list .admin-item').length >= 20"))
            first_item = page.locator("#posts-list .admin-item").first
            check_true("첫 항목이 새 글", "#25" in first_item.inner_text() and "충치 치료" in first_item.inner_text())
            first_item.locator('[data-action="hide-post"]').click()
            check_true("관리자 가리기 반영", wait_until(page, "document.querySelector('#posts-list .admin-item.is-hidden') !== null"))
            check("가린 글 공개 API 404", http_status(base, "/api/posts/25"), 404)
            page.locator('#posts-list .admin-item.is-hidden [data-action="restore-post"]').first.click()
            check_true("관리자 복원 반영", wait_until(page, "document.querySelector('#posts-list .admin-item.is-hidden') === null"))
            check("복원 글 공개 API 200", http_status(base, "/api/posts/25"), 200)

            page.click('#admin-tabs [data-tab="reports"]')
            check_true("신고함 목록", wait_until(page, "document.querySelectorAll('#reports-list .admin-item').length >= 1"))
            page.click('#admin-tabs [data-tab="comments"]')
            check_true("댓글 관리 목록", wait_until(page, "document.querySelectorAll('#comments-list .admin-item').length >= 20"))
            page.click('#admin-tabs [data-tab="blocks"]')
            check_true("차단 목록 탭", wait_until(page, "document.querySelector('#blocks-list .admin-empty') !== null || document.querySelectorAll('#blocks-list .admin-item').length > 0"))
            page.click("#btn-logout")
            check_true("로그아웃 → 로그인 화면", wait_until(page, "!document.querySelector('#login-view').hidden"))

            # ── 개인정보처리방침 ──
            page.goto(base + "/privacy", wait_until="domcontentloaded")
            check_true("개인정보처리방침 페이지", "개인정보처리방침" in page.inner_text("h1") and "병원명·원장명" in page.inner_text("main"))
            page.screenshot(path=str(SHOTS / "ui-07-privacy-desktop.png"))

            # 부정 경로 테스트(시드 글 삭제 403, 관리자 오계정 401)에서 브라우저가 자동 기록하는 리소스 상태 로그만 제외
            expected_resource = [e for e in console_errors if e.startswith("Failed to load resource: the server responded with a status of 403") or e.startswith("Failed to load resource: the server responded with a status of 401")]
            real_console = [e for e in console_errors if e not in expected_resource]
            print(f"  (의도한 부정 경로 리소스 로그 {len(expected_resource)}건은 제외)")
            check("데스크톱 pageerror 0", len(page_errors), 0)
            check("데스크톱 console error 0 (부정 경로 리소스 로그 제외)", len(real_console), 0)
            if real_console:
                print("  console errors:", real_console[:5])
            if page_errors:
                print("  page errors:", page_errors[:5])
            ctx.close()

            # ══════════════════════════ B. 모바일 390×844 ══════════════════════════
            print("== B. 모바일 390×844 ==")
            # 모바일은 시드 그대로의 새 DB로 검증 (데스크톱 테스트가 만든 글과 무관하게 24건 기준 스크린샷)
            srv_m = create_server(port=0, db_path=tmp / "ui-mobile.db", admin_password=ADMIN_PW, with_seed=True, fresh=True)
            threading.Thread(target=srv_m.serve_forever, daemon=True).start()
            base_m = srv_m.base_url
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                       device_scale_factor=2, locale="ko-KR")
            mctx.route("**/*", fulfill_ads)
            mpage = mctx.new_page()
            m_console_errors: list[str] = []
            m_page_errors: list[str] = []
            mpage.on("console", lambda m: m_console_errors.append(m.text) if m.type == "error" else None)
            mpage.on("pageerror", lambda e: m_page_errors.append(str(e)))

            mpage.goto(base_m + "/", wait_until="domcontentloaded")
            mpage.wait_for_selector("#post-list .post-card")
            check_true("모바일 목록 20건", wait_until(mpage, "document.querySelectorAll('#post-list .post-card').length === 20"))
            check_true("모바일 통계 24건", wait_until(mpage, "document.querySelector('#hero-stats').textContent.includes('24건')"))
            check("모바일 가로 넘침 0 (홈)", overflow_x(mpage), 0)
            check_true("모바일 히어로 버튼 보임", mpage.locator("#btn-write-hero").is_visible())
            check_true("모바일 진료과 카드 가로 스크롤", mpage.evaluate("(() => { const el = document.querySelector('#dept-cards'); return el.scrollWidth > el.clientWidth; })()"))
            check("모바일 진료과 카드 11개", mpage.locator("#dept-cards .dept-card").count(), 11)
            check_true("모바일 하단 고정 면책", LS.DISCLAIMER in mpage.inner_text(".disclaimer-fixed"))
            check_true("모바일 상단 광고 예약", mpage.evaluate("document.querySelector('[data-med-ad=\"top\"]').getBoundingClientRect().height >= 100"))
            check_true("모바일 본문 폭 390", mpage.evaluate("document.documentElement.scrollWidth <= 390"))
            mpage.screenshot(path=str(SHOTS / "ui-04-home-mobile.png"))
            shutil.copyfile(SHOTS / "ui-04-home-mobile.png", ATTACH / "med-preview-mobile.png")

            # 모바일 상세
            mpage.locator("#post-list .post-hit").first.click()
            check_true("모바일 상세 진입", wait_until(mpage, "!document.querySelector('#view-detail').hidden && document.querySelector('.detail-symptom') !== null"))
            check("모바일 가로 넘침 0 (상세)", overflow_x(mpage), 0)
            check_true("모바일 도움됐어요 버튼", mpage.locator("#btn-helpful").is_visible())
            check_true("모바일 댓글 폼", mpage.locator("#comment-form").is_visible())
            check_true("모바일 중간 광고 예약", mpage.evaluate("document.querySelector('[data-med-ad=\"mid\"]').getBoundingClientRect().height >= 240"))
            mpage.screenshot(path=str(SHOTS / "ui-05-detail-mobile.png"))

            # 모바일 작성 화면
            mpage.goto(base_m + "/#/write", wait_until="domcontentloaded")
            check_true("모바일 작성 화면", wait_until(mpage, "!document.querySelector('#view-write').hidden && document.querySelector('#btn-submit-post') !== null"))
            check("모바일 가로 넘침 0 (작성)", overflow_x(mpage), 0)
            check_true("모바일 제출 버튼 보임", mpage.evaluate("(() => { const b = document.querySelector('#btn-submit-post'); b.scrollIntoView(); const r = b.getBoundingClientRect(); return r.width > 0 && r.height > 0; })()"))

            check("모바일 pageerror 0", len(m_page_errors), 0)
            check("모바일 console error 0", len(m_console_errors), 0)
            if m_console_errors:
                print("  mobile console errors:", m_console_errors[:5])
            if m_page_errors:
                print("  mobile page errors:", m_page_errors[:5])
            mctx.close()
            srv_m.shutdown()
            browser.close()
    finally:
        srv.shutdown()

    check_true("데스크톱 스크린샷 저장", (ATTACH / "med-preview-desktop.png").exists() and (ATTACH / "med-preview-desktop.png").stat().st_size > 10000)
    check_true("모바일 스크린샷 저장", (ATTACH / "med-preview-mobile.png").exists() and (ATTACH / "med-preview-mobile.png").stat().st_size > 10000)

    print(f"\ntest_ui: {passes} PASS / {len(fails)} FAIL")
    if fails:
        print("FAILED:", fails)
        sys.exit(1)


if __name__ == "__main__":
    main()
