#!/usr/bin/env python3
"""🏥 병원비노트 — 로컬 서버 HTTP API 종단 테스트 (SQLite 에뮬레이션, Functions와 같은 계약).

실행: python3 tests/test_api.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import local_server as LS  # noqa: E402
from local_server import create_server  # noqa: E402

ADMIN_PW = "med-api-test-admin-pw"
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


def req(base, method, path, body=None, ip="121.134.10.1", headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {"Content-Type": "application/json"}
    if ip:
        h["CF-Connecting-IP"] = ip
    if headers:
        h.update(headers)
    r = urllib.request.Request(base + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            raw_bytes = resp.read()
            status = resp.status
            rh = dict(resp.headers)
    except urllib.error.HTTPError as e:
        raw_bytes = e.read()
        status = e.code
        rh = dict(e.headers)
    ctype = rh.get("Content-Type", "")
    if "application/json" in ctype:
        raw = raw_bytes.decode("utf-8")
        try:
            return status, json.loads(raw), rh
        except Exception:
            return status, raw, rh
    return status, raw_bytes.decode("utf-8", errors="replace"), rh


def main() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="med-api-"))
    srv = create_server(port=0, db_path=tmp / "api.db", admin_password=ADMIN_PW, with_seed=True, fresh=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = srv.base_url
    conn = srv.conn

    seed_claimed = conn.execute("SELECT COUNT(*) FROM med_posts WHERE insurance = 'claimed' AND is_hidden = 0").fetchone()[0]
    seed_seoul = conn.execute("SELECT COUNT(*) FROM med_posts WHERE region = 'seoul' AND is_hidden = 0").fetchone()[0]

    # ══════ 1. health / config / stats ══════
    s, d, _ = req(base, "GET", "/api/health")
    check("health 200", (s, d.get("ok"), d.get("db")), (200, True, "ok"))
    s, d, _ = req(base, "GET", "/api/config")
    check("config 200", s, 200)
    check("config depts/regions", (len(d["depts"]), len(d["regions"])), (11, 17))
    check("config costTypes/insurance/reportReasons", (len(d["costTypes"]), len(d["insuranceOptions"]), len(d["reportReasons"])), (3, 3, 5))
    check("config adsense client", d["adsense"]["client"], "ca-pub-3132562341790872")
    check("config 안내 문구", d["privacyNotice"], "병원명·원장명·정확한 위치는 쓰지 말아 주세요. 단순 비용·치료 정보만 나눠요.")
    check_true("config disclaimer", "의학적 진단이나 처방을 대신하지 않습니다" in d["disclaimer"])
    check("config stats.posts", d["stats"]["posts"], 24)
    check("config limits", (d["limits"]["costMax"], d["limits"]["reportBlindThreshold"], d["limits"]["pageSize"]), (100000000, 3, 20))

    s, d, _ = req(base, "GET", "/api/stats")
    check("stats 200", s, 200)
    check("stats totals", (d["totals"]["posts"], d["totals"]["comments"], d["totals"]["helpful"]), (24, 30, 276))
    check("stats avg/min/max", (d["totals"]["avgCost"], d["totals"]["minCost"], d["totals"]["maxCost"]), (420388, 6800, 2650000))
    by_dept = {x["key"]: x for x in d["byDept"]}
    check("stats 내과", (by_dept["internal"]["count"], by_dept["internal"]["avg"], by_dept["internal"]["min"], by_dept["internal"]["max"]), (3, 44333, 6800, 115000))
    check("stats 11개 진료과 모두 존재", len(d["byDept"]), 11)
    check("stats 진료과별 개수 합", sum(x["count"] for x in d["byDept"]), 24)

    # ══════ 2. 목록 · 필터 · 검색 · 정렬 ══════
    s, d, _ = req(base, "GET", "/api/posts")
    check("목록 200", s, 200)
    check("목록 total 24 / 2페이지", (d["total"], d["totalPages"], len(d["posts"])), (24, 2, 20))
    check("최신순 첫 3건", [p["id"] for p in d["posts"][:3]], [1, 4, 2])
    check("카드 필드", (d["posts"][0]["costText"], d["posts"][0]["deptLabel"], d["posts"][0]["regionLabel"]), ("6,800원", "🩺 내과", "서울"))
    check_true("카드에 memo/전체 treatment 없음", "memo" not in d["posts"][0] and "treatment" not in d["posts"][0])
    s, d2, _ = req(base, "GET", "/api/posts?page=2")
    check("2페이지 4건", (len(d2["posts"]), d2["page"]), (4, 2))

    s, d, _ = req(base, "GET", "/api/posts?sort=cost_high")
    check("금액 높은순 첫 글", d["posts"][0]["cost"], 2650000)
    s, d, _ = req(base, "GET", "/api/posts?sort=cost_low")
    check("금액 낮은순 첫 글", d["posts"][0]["cost"], 6800)
    s, d, _ = req(base, "GET", "/api/posts?sort=helpful")
    check("도움됐어요순 첫 글", (d["posts"][0]["id"], d["posts"][0]["helpfulCount"]), (17, 24))
    s, d, _ = req(base, "GET", "/api/posts?sort=bogus")
    check("알 수 없는 정렬 → recent", d["sort"], "recent")

    s, d, _ = req(base, "GET", "/api/posts?dept=dental")
    check("진료과 dental 3건", (d["total"], sorted(p["id"] for p in d["posts"])), (3, [2, 11, 23]))
    s, d, _ = req(base, "GET", "/api/posts?region=seoul")
    check("지역 seoul 건수", d["total"], seed_seoul)
    s, d, _ = req(base, "GET", "/api/posts?costType=noncovered")
    check("비급여 4건", d["total"], 4)
    s, d, _ = req(base, "GET", "/api/posts?insurance=claimed")
    check("실손 청구함 건수", d["total"], seed_claimed)
    s, d, _ = req(base, "GET", "/api/posts?dept=dental&costType=mixed")
    check("dental + mixed 결합 2건", sorted(p["id"] for p in d["posts"]), [2, 23])
    s, d, _ = req(base, "GET", "/api/posts?q=%EC%8A%A4%EC%BC%80%EC%9D%BC%EB%A7%81")
    check("검색 스케일링 1건", (d["total"], d["posts"][0]["id"] if d["posts"] else None), (1, 2))
    s, d, _ = req(base, "GET", "/api/posts?q=MRI")
    check("검색 MRI 2건", (d["total"], sorted(p["id"] for p in d["posts"])), (2, [18, 22]))
    s, d, _ = req(base, "GET", "/api/posts?q=%EC%97%86%EB%8A%94%EA%B2%80%EC%83%89%EC%96%B4zzz")
    check("검색 0건", (d["total"], d["posts"], d["totalPages"]), (0, [], 1))
    s, d, _ = req(base, "GET", "/api/posts?dept=xx")
    check("알 수 없는 진료과 필터 무시", d["total"], 24)

    # ══════ 3. 상세 · 댓글 조회 ══════
    s, d, _ = req(base, "GET", "/api/posts/1")
    check("상세 200", (s, d["post"]["id"], len(d["comments"])), (200, 1, 2))
    check("상세 treatment/memo 포함", ("진찰 + 혈액검사" in d["post"]["treatment"], d["post"]["memo"]), (True, "그냥 동네 진료 받으러 갔어요"))
    v1 = d["post"]["views"]
    s, d, _ = req(base, "GET", "/api/posts/1")
    check("상세 조회수 +1", d["post"]["views"], v1 + 1)
    s, d, _ = req(base, "GET", "/api/posts/99999")
    check("없는 글 404", (s, d["error"]), (404, "not_found"))
    s, d, _ = req(base, "GET", "/api/posts/1/comments")
    check("댓글 목록 200", (s, len(d["comments"])), (200, 2))
    s, d, _ = req(base, "GET", "/api/comments?postId=1")
    check("flat 댓글 조회 200", (s, len(d["comments"])), (200, 2))
    s, d, _ = req(base, "GET", "/api/comments")
    check("flat 댓글 postId 없음 400", s, 400)
    s, d, _ = req(base, "GET", "/api/comments?postId=99999")
    check("flat 댓글 없는 글 404", s, 404)

    # ══════ 4. 글 작성 · 검증 · 금지 필터 ══════
    valid = {"region": "seoul", "dept": "internal", "symptom": "두통 진료", "treatment": "진찰과 처방을 받았어요",
             "cost": "12,000", "costType": "covered", "insurance": "claimed", "memo": "", "nickname": "", "password": "1234"}
    s, d, _ = req(base, "POST", "/api/posts", valid, ip="201.1.1.1")
    check("글 작성 201", s, 201)
    new_id = d["post"]["id"]
    check("새 글 필드", (d["post"]["nickname"] if "nickname" in d["post"] else d["post"]["authorNick"], d["post"]["cost"], d["post"]["costText"]),
          ("익명", 12000, "12,000원"))
    check("새 글 카드 필드", (d["post"]["deptLabel"], d["post"]["regionLabel"], d["post"]["costTypeLabel"], d["post"]["insuranceLabel"]),
          ("🩺 내과", "서울", "급여", "실손 청구함"))
    s, d, _ = req(base, "GET", f"/api/posts/{new_id}")
    check("새 글 상세 조회", (s, d["post"]["symptom"]), (200, "두통 진료"))
    s, d, _ = req(base, "GET", "/api/posts")
    check("새 글이 목록 첫 글", d["posts"][0]["id"], new_id)
    s, d, _ = req(base, "GET", "/api/stats")
    check("통계 반영 25건", d["totals"]["posts"], 25)

    forbidden_cases = [
        ({"treatment": "OO병원에서 두통 진료를 받았어요"}, 400, "hospital_id", "treatment"),
        ({"treatment": "연세치과에서 스케일링 받았어요"}, 400, "hospital_id", "treatment"),
        ({"treatment": "김철수 원장님께 진료받았어요"}, 400, "hospital_id", "treatment"),
        ({"memo": "예약 문의 010-1234-5678"}, 400, "contact", "treatment"),
        ({"memo": "테헤란로 123에서 받았어요"}, 400, "address", "treatment"),
        ({"symptom": "바카라"}, 400, "banned_word", "treatment"),
        ({"cost": "-1"}, 400, "validation", "cost"),
        ({"cost": "100000001"}, 400, "validation", "cost"),
        ({"cost": "abc"}, 400, "validation", "cost"),
        ({"cost": "12.5"}, 400, "validation", "cost"),
        ({"region": "xx"}, 400, "validation", "region"),
        ({"dept": "xx"}, 400, "validation", "dept"),
        ({"symptom": "가"}, 400, "validation", "symptom"),
        ({"treatment": "짧음"}, 400, "validation", "treatment"),
        ({"password": "12"}, 400, "validation", "password"),
        ({"nickname": "관리자"}, 400, "validation", "nickname"),
    ]
    for i, (patch, want_s, want_code, want_field) in enumerate(forbidden_cases):
        s, d, _ = req(base, "POST", "/api/posts", {**valid, **patch}, ip=f"202.1.{i // 50}.{i % 50 + 1}")
        check(f"금지·검증 {list(patch.items())[0]!r}", (s, d.get("error"), (d.get("fields") or {}).get(want_field) is not None),
              (want_s, want_code, True))

    s, d, _ = req(base, "POST", "/api/posts", {**valid, "website": "http://spam.example"}, ip="202.9.9.9")
    check("허니팟 website → 400 spam", (s, d.get("error")), (400, "spam"))

    # 중복 등록 방지 (같은 IP + 같은 내용, 5분)
    dup_body = {**valid, "symptom": "중복 테스트", "treatment": "중복 등록 확인용 문장입니다"}
    s, d, _ = req(base, "POST", "/api/posts", dup_body, ip="203.1.1.1")
    check("첫 등록 201", s, 201)
    s, d, _ = req(base, "POST", "/api/posts", dup_body, ip="203.1.1.1")
    check("같은 내용 반복 429 duplicate", (s, d.get("error")), (429, "duplicate"))
    s, d, _ = req(base, "POST", "/api/posts", dup_body, ip="203.1.1.2")
    check("다른 IP 같은 내용 허용", s, 201)

    # 속도 제한: IP당 10분에 5건
    rl_ip = "204.1.1.1"
    for k in range(5):
        s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": f"속도제한 {k}", "treatment": f"속도 제한 확인용 문장 {k}번입니다"}, ip=rl_ip)
        check(f"속도 제한 {k + 1}건째 201", s, 201)
    s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": "속도제한 6", "treatment": "속도 제한 확인용 문장 6번입니다"}, ip=rl_ip)
    check("6건째 429 rate_limited", (s, d.get("error")), (429, "rate_limited"))

    # 비밀번호 확인 · 삭제
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/verify", {"password": "1234"}, ip="205.1.1.1")
    check("비밀번호 확인 200", (s, d.get("verified")), (200, True))
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/verify", {"password": "9999"}, ip="205.1.1.1")
    check("비밀번호 불일치 403", (s, d.get("error")), (403, "invalid_password"))

    # 도움됐어요(공감) 토글
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/helpful", {"voter": "voter-aaaa1111"}, ip="206.1.1.1")
    check("도움됐어요 1", (s, d.get("helpfulCount"), d.get("myHelpful")), (200, 1, True))
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/helpful", {"voter": "voter-aaaa1111"}, ip="206.1.1.1")
    check("도움됐어요 취소", (d.get("helpfulCount"), d.get("myHelpful")), (0, False))
    s, d, _ = req(base, "POST", "/api/helpful", {"postId": new_id, "voter": "voter-bbbb2222"}, ip="206.1.1.2")
    check("flat /api/helpful 동작", (s, d.get("helpfulCount"), d.get("myHelpful")), (200, 1, True))
    s, d, _ = req(base, "POST", "/api/helpful", {"postId": new_id, "voter": "voter-bbbb2222"}, ip="206.1.1.2")
    check("flat /api/helpful 토글 취소", (d.get("helpfulCount"), d.get("myHelpful")), (0, False))
    s, d, _ = req(base, "POST", "/api/posts/99999/helpful", {"voter": "voter-cccc3333"}, ip="206.1.1.3")
    check("없는 글 공감 404", s, 404)

    # ══════ 5. 댓글 작성 · 삭제 ══════
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/comments", {"body": "저도 비슷하게 나왔어요", "nickname": "", "password": "0000"}, ip="207.1.1.1")
    check("댓글 작성 201", s, 201)
    cid = d["comment"]["id"]
    check("댓글 기본 닉네임 익명", d["comment"]["authorNick"], "익명")
    s, d, _ = req(base, "POST", "/api/comments", {"postId": new_id, "body": "병원 이름 없이 공유해요", "nickname": "익명2", "password": "1111"}, ip="207.1.1.2")
    check("flat /api/comments 작성 201", (s, d["comment"]["authorNick"]), (201, "익명2"))
    cid2 = d["comment"]["id"]
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/comments", {"body": "OO병원 다녀왔어요", "password": "0000"}, ip="207.1.1.3")
    check("댓글 병원명 차단 400 hospital_id", (s, d.get("error")), (400, "hospital_id"))
    s, d, _ = req(base, "POST", f"/api/posts/{new_id}/comments", {"body": "010-1234-5678", "password": "0000"}, ip="207.1.1.4")
    check("댓글 전화번호 차단 400 contact", (s, d.get("error")), (400, "contact"))
    s, d, _ = req(base, "POST", "/api/comments", {"postId": 99999, "body": "없는 글 댓글", "password": "0000"}, ip="207.1.1.5")
    check("없는 글 댓글 404", s, 404)
    s, d, _ = req(base, "POST", f"/api/comments/{cid}/verify", {"password": "0000"}, ip="207.1.1.1")
    check("댓글 비밀번호 확인", (s, d.get("verified")), (200, True))
    s, d, _ = req(base, "POST", f"/api/comments/{cid}/delete", {"password": "9999"}, ip="207.1.1.1")
    check("댓글 삭제 비밀번호 불일치 403", s, 403)
    s, d, _ = req(base, "POST", f"/api/comments/{cid}/delete", {"password": "0000"}, ip="207.1.1.1")
    check("댓글 삭제 200", (s, d.get("deleted")), (200, True))
    s, d, _ = req(base, "GET", f"/api/posts/{new_id}/comments")
    check("삭제 후 댓글 1개", [c["id"] for c in d["comments"]], [cid2])
    # 시드 댓글은 비밀번호 삭제 불가
    s, d, _ = req(base, "POST", "/api/comments/1/delete", {"password": "0000"}, ip="207.1.1.6")
    check("시드 댓글 삭제 불가 403", (s, d.get("error")), (403, "invalid_password"))

    # ══════ 6. 신고 · 3회 자동 블라인드 ══════
    s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": "신고 테스트 글", "treatment": "신고 누적 자동 블라인드 확인용입니다"}, ip="208.1.1.1")
    rid_post = d["post"]["id"]
    s, d, _ = req(base, "POST", f"/api/posts/{rid_post}/report", {"reason": "hospital_info", "detail": "병원 이름이 적혀 있어요", "voter": "reporter-aaaa1"}, ip="208.1.1.2")
    check("신고 1회", (s, d.get("reportCount"), d.get("autoBlinded")), (201, 1, False))
    s, d, _ = req(base, "POST", f"/api/posts/{rid_post}/report", {"reason": "abuse", "voter": "reporter-aaaa1"}, ip="208.1.1.2")
    check("같은 신고자 중복 409", (s, d.get("error")), (409, "already_reported"))
    s, d, _ = req(base, "POST", f"/api/posts/{rid_post}/report", {"reason": "bogus", "voter": "reporter-bbbb2"}, ip="208.1.1.3")
    check("잘못된 신고 사유 400", s, 400)
    s, d, _ = req(base, "POST", f"/api/posts/{rid_post}/report", {"reason": "spam", "voter": "reporter-bbbb2"}, ip="208.1.1.3")
    check("신고 2회", (s, d.get("reportCount"), d.get("autoBlinded")), (201, 2, False))
    s, d, _ = req(base, "POST", "/api/report", {"targetType": "post", "targetId": rid_post, "reason": "other", "voter": "reporter-cccc3"}, ip="208.1.1.4")
    check("신고 3회 → 자동 블라인드", (s, d.get("reportCount"), d.get("autoBlinded")), (201, 3, True))
    s, d, _ = req(base, "GET", f"/api/posts/{rid_post}")
    check("블라인드 글 상세 404 hidden", (s, d.get("error")), (404, "hidden"))
    s, d, _ = req(base, "GET", "/api/posts?q=%EC%8B%A0%EA%B3%A0%20%ED%85%8C%EC%8A%A4%ED%8A%B8")
    check("블라인드 글 목록 제외", d["total"], 0)
    s, d, _ = req(base, "POST", f"/api/posts/{rid_post}/report", {"reason": "spam", "voter": "reporter-dddd4"}, ip="208.1.1.5")
    check("이미 가려진 글 신고 409", (s, d.get("error")), (409, "already_hidden"))
    s, d, _ = req(base, "POST", f"/api/posts/{rid_post}/comments", {"body": "가려진 글 댓글", "password": "0000"}, ip="208.1.1.6")
    check("가려진 글 댓글 404 hidden", (s, d.get("error")), (404, "hidden"))

    # 댓글 신고 3회 → 자동 가림
    s, d, _ = req(base, "POST", "/api/posts/1/comments", {"body": "신고될 댓글입니다", "password": "2222"}, ip="209.1.1.1")
    blind_cid = d["comment"]["id"]
    for k, ip in enumerate(["209.1.1.2", "209.1.1.3", "209.1.1.4"]):
        s, d, _ = req(base, "POST", f"/api/comments/{blind_cid}/report", {"reason": "abuse", "voter": f"cr-{k}-aaaa1111"}, ip=ip)
        check(f"댓글 신고 {k + 1}회", (s, d.get("reportCount"), d.get("autoBlinded")), (201, k + 1, k == 2))
    s, d, _ = req(base, "GET", "/api/posts/1/comments")
    check("가려진 댓글 목록 제외", blind_cid not in [c["id"] for c in d["comments"]], True)
    s, d, _ = req(base, "GET", "/api/posts/1")
    check("댓글 수 감소 반영", d["post"]["commentCount"], len(d["comments"]))

    # ══════ 7. 내 글 삭제 ══════
    s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": "삭제 테스트", "treatment": "직접 삭제 확인용 문장입니다"}, ip="210.1.1.1")
    del_id = d["post"]["id"]
    s, d, _ = req(base, "POST", f"/api/posts/{del_id}/comments", {"body": "삭제될 글의 댓글", "password": "0000"}, ip="210.1.1.2")
    s, d, _ = req(base, "POST", f"/api/posts/{del_id}/delete", {"password": "9999"}, ip="210.1.1.1")
    check("글 삭제 비밀번호 불일치 403", s, 403)
    s, d, _ = req(base, "POST", f"/api/posts/{del_id}/delete", {"password": "1234"}, ip="210.1.1.1")
    check("글 삭제 200", (s, d.get("deleted")), (200, True))
    s, d, _ = req(base, "GET", f"/api/posts/{del_id}")
    check("삭제 후 상세 404", s, 404)
    check("삭제 후 댓글도 제거", conn.execute("SELECT COUNT(*) FROM med_comments WHERE post_id = ?", (del_id,)).fetchone()[0], 0)
    check("삭제 후 반응도 제거", conn.execute("SELECT COUNT(*) FROM med_reactions WHERE post_id = ?", (del_id,)).fetchone()[0], 0)
    s, d, _ = req(base, "POST", "/api/posts/1/delete", {"password": "1234"}, ip="210.1.1.3")
    check("시드 글 삭제 불가 403", (s, d.get("error")), (403, "invalid_password"))

    # ══════ 8. 관리자 ══════
    s, d, _ = req(base, "GET", "/api/admin/overview", ip="211.1.1.1")
    check("관리자 미로그인 401", (s, d.get("error")), (401, "unauthorized"))
    s, d, _ = req(base, "POST", "/api/admin/login", {"password": "wrong-password-x"}, ip="211.1.1.1")
    check("관리자 로그인 오계정 401", (s, d.get("error")), (401, "invalid_credentials"))
    s, d, h = req(base, "POST", "/api/admin/login", {"password": ADMIN_PW}, ip="211.1.1.1")
    check("관리자 로그인 200", (s, d.get("authenticated")), (200, True))
    cookie = (h.get("Set-Cookie") or "").split(";")[0]
    check_true("관리자 세션 쿠키", cookie.startswith("med_admin="), cookie[:20])
    check_true("HttpOnly 쿠키", "HttpOnly" in (h.get("Set-Cookie") or ""))
    auth = {"Cookie": cookie}

    s, d, _ = req(base, "GET", "/api/admin/me", headers=auth, ip="211.1.1.1")
    check("관리자 me 200 authenticated true", (s, d.get("authenticated")), (200, True))
    s, d, _ = req(base, "GET", "/api/admin/overview", headers=auth, ip="211.1.1.1")
    check("관리자 overview 200", s, 200)
    st = d["stats"]
    check_true("overview totals 키", all(k in st["totals"] for k in ["posts", "comments", "views", "helpful", "hiddenPosts", "hiddenComments", "openReports", "blockedIps"]))
    check("overview daily 14일", len(st["daily"]), 14)
    check("overview topPosts 5개", len(st["topPosts"]), 5)
    check("overview byDept 11개", len(st["byDept"]), 11)
    check_true("overview 미처리 신고 ≥ 6", st["totals"]["openReports"] >= 6, str(st["totals"]["openReports"]))

    s, d, _ = req(base, "GET", "/api/admin/posts?status=hidden", headers=auth, ip="211.1.1.1")
    check("관리자 숨김 글 목록에 신고 글", rid_post in [p["id"] for p in d["posts"]], True)
    s, d, _ = req(base, "GET", "/api/admin/posts?status=seed", headers=auth, ip="211.1.1.1")
    check("관리자 시드 글 24건", len(d["posts"]), 24)
    s, d, _ = req(base, "GET", "/api/admin/posts?q=%EC%8A%A4%EC%BC%80%EC%9D%BC%EB%A7%81", headers=auth, ip="211.1.1.1")
    check("관리자 글 검색", len(d["posts"]), 1)
    s, d, _ = req(base, "GET", "/api/admin/comments", headers=auth, ip="211.1.1.1")
    check_true("관리자 댓글 목록", s == 200 and len(d["comments"]) > 20)
    s, d, _ = req(base, "GET", "/api/admin/reports", headers=auth, ip="211.1.1.1")
    check_true("관리자 신고함(open)", s == 200 and len(d["reports"]) >= 6)
    check_true("신고 사유 라벨", any(r["reasonLabel"] == "병원·의사 특정" for r in d["reports"]))

    # 글 가리기/복원
    s, d, _ = req(base, "POST", "/api/admin/posts/1/hide", {}, headers=auth, ip="211.1.1.1")
    check("관리자 글 가리기", (s, d.get("isHidden")), (200, True))
    s, d, _ = req(base, "GET", "/api/posts/1")
    check("가린 글 상세 404", (s, d.get("error")), (404, "hidden"))
    s, d, _ = req(base, "GET", "/api/posts")
    check("가린 글 목록 제외", 1 not in [p["id"] for p in d["posts"]], True)
    s, d, _ = req(base, "POST", "/api/admin/posts/1/restore", {}, headers=auth, ip="211.1.1.1")
    check("관리자 글 복원", (s, d.get("isHidden")), (200, False))
    s, d, _ = req(base, "GET", "/api/posts/1")
    check("복원 후 상세 200", s, 200)

    # 댓글 가리기/복원/삭제
    s, d, _ = req(base, "POST", "/api/posts/2/comments", {"body": "관리자 테스트 댓글", "password": "3333"}, ip="212.1.1.1")
    adm_cid = d["comment"]["id"]
    s, d, _ = req(base, "POST", f"/api/admin/comments/{adm_cid}/hide", {}, headers=auth, ip="211.1.1.1")
    check("관리자 댓글 가리기", (s, d.get("isHidden")), (200, True))
    s, d, _ = req(base, "GET", "/api/posts/2/comments")
    check("가린 댓글 목록 제외", adm_cid not in [c["id"] for c in d["comments"]], True)
    s, d, _ = req(base, "POST", f"/api/admin/comments/{adm_cid}/restore", {}, headers=auth, ip="211.1.1.1")
    check("관리자 댓글 복원", (s, d.get("isHidden")), (200, False))
    s, d, _ = req(base, "DELETE", f"/api/admin/comments/{adm_cid}", headers=auth, ip="211.1.1.1")
    check("관리자 댓글 삭제", (s, d.get("deleted")), (200, True))
    s, d, _ = req(base, "GET", "/api/posts/2/comments")
    check("삭제한 댓글 사라짐", adm_cid not in [c["id"] for c in d["comments"]], True)

    # 신고 처리: 1회 신고된 글 → 기각 시 그대로 공개
    s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": "기각 테스트", "treatment": "신고 기각 확인용 문장입니다"}, ip="213.1.1.1")
    dismiss_post = d["post"]["id"]
    s, d, _ = req(base, "POST", f"/api/posts/{dismiss_post}/report", {"reason": "false_info", "voter": "reporter-eeee5"}, ip="213.1.1.2")
    s, d, _ = req(base, "GET", "/api/admin/reports?status=open", headers=auth, ip="211.1.1.1")
    my_report = [r for r in d["reports"] if r["targetType"] == "post" and r["targetId"] == dismiss_post][0]
    s, d, _ = req(base, "POST", f"/api/admin/reports/{my_report['id']}/dismiss", {}, headers=auth, ip="211.1.1.1")
    check("신고 기각 200", (s, d.get("dismissed")), (200, True))
    s, d, _ = req(base, "GET", f"/api/posts/{dismiss_post}")
    check("기각 후 글 표시 유지", s, 200)

    # 블라인드 글 신고 1건 기각해도 남은 신고 → 여전히 가림
    s, d, _ = req(base, "GET", "/api/admin/reports?status=open", headers=auth, ip="211.1.1.1")
    blind_reports = [r for r in d["reports"] if r["targetType"] == "post" and r["targetId"] == rid_post]
    check("블라인드 글 미처리 신고 3건", len(blind_reports), 3)
    s, d, _ = req(base, "POST", f"/api/admin/reports/{blind_reports[0]['id']}/dismiss", {}, headers=auth, ip="211.1.1.1")
    check("블라인드 글 신고 1건 기각", s, 200)
    s, d, _ = req(base, "GET", f"/api/posts/{rid_post}")
    check("남은 신고 있어 여전히 가림", s, 404)
    for r in blind_reports[1:]:
        s, d, _ = req(base, "POST", f"/api/admin/reports/{r['id']}/resolve", {}, headers=auth, ip="211.1.1.1")
        check("신고 처리 완료", (s, d.get("status")), (200, "resolved"))
    s, d, _ = req(base, "POST", f"/api/admin/posts/{rid_post}/restore", {}, headers=auth, ip="211.1.1.1")
    check("관리자 블라인드 글 복원", s, 200)
    s, d, _ = req(base, "GET", f"/api/posts/{rid_post}")
    check("복원 후 상세 200", s, 200)

    # 관리자 글 삭제
    s, d, _ = req(base, "DELETE", f"/api/admin/posts/{rid_post}", headers=auth, ip="211.1.1.1")
    check("관리자 글 삭제", (s, d.get("deleted")), (200, True))
    s, d, _ = req(base, "GET", f"/api/posts/{rid_post}")
    check("관리자 삭제 후 404", s, 404)

    # IP 해시 차단/해제
    s, d, _ = req(base, "GET", "/api/admin/posts?q=%EA%B8%B0%EA%B0%81%20%ED%85%8C%EC%8A%A4%ED%8A%B8", headers=auth, ip="211.1.1.1")
    block_target = d["posts"][0]["id"]
    s, d, _ = req(base, "POST", "/api/admin/blocks", {"postId": block_target, "reason": "운영자 차단 테스트"}, headers=auth, ip="211.1.1.1")
    check("IP 해시 차단 201", (s, d.get("ipHash") is not None), (201, True))
    block_hash = d["ipHash"]
    s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": "차단 확인", "treatment": "차단된 IP에서 작성 시도합니다"}, ip="213.1.1.1")
    check("차단된 IP 글 작성 403 blocked", (s, d.get("error")), (403, "blocked"))
    s, d, _ = req(base, "GET", "/api/admin/blocks", headers=auth, ip="211.1.1.1")
    check("차단 목록에 해시", block_hash in [b["ipHash"] for b in d["blocks"]], True)
    s, d, _ = req(base, "DELETE", f"/api/admin/blocks/{block_hash}", headers=auth, ip="211.1.1.1")
    check("차단 해제 200", s, 200)
    s, d, _ = req(base, "POST", "/api/posts", {**valid, "symptom": "차단 해제 확인", "treatment": "차단 해제 후 다시 작성합니다"}, ip="213.1.1.1")
    check("차단 해제 후 작성 201", s, 201)

    # 로그아웃
    s, d, h = req(base, "POST", "/api/admin/logout", {}, headers=auth, ip="211.1.1.1")
    check("로그아웃 200", (s, d.get("ok")), (200, True))
    check_true("로그아웃 쿠키 만료", "Max-Age=0" in (h.get("Set-Cookie") or ""))
    s, d, _ = req(base, "GET", "/api/admin/me", ip="211.1.1.1")
    check("쿠키 없으면 me → authenticated false (200)", (s, d.get("authenticated")), (200, False))
    s, d, _ = req(base, "GET", "/api/admin/posts", ip="211.1.1.1")
    check("쿠키 없이 관리자 API 401", s, 401)

    # ══════ 9. 404 · OPTIONS · 정적 파일 ══════
    s, d, _ = req(base, "GET", "/api/nope")
    check("없는 API GET 404", (s, d.get("error")), (404, "not_found"))
    s, d, _ = req(base, "POST", "/api/nope", {})
    check("없는 API POST 404", (s, d.get("error")), (404, "not_found"))
    s, raw, h = req(base, "OPTIONS", "/api/posts")
    check("OPTIONS 204", s, 204)

    for path in ["/", "/privacy", "/admin", "/robots.txt", "/sitemap.xml", "/app.js", "/style.css", "/admin.js", "/admin.css", "/favicon.svg", "/og-image.png", "/ads.txt", "/404.html"]:
        s, raw, h = req(base, "GET", path)
        check(f"정적 {path} 200", s, 200)
    s, raw, h = req(base, "GET", "/")
    check_true("홈 HTML 제목", "병원비노트 — 익명 병원비·치료비 공유" in raw)
    check_true("홈 HTML 애드센스 메타", 'name="google-adsense-account" content="ca-pub-3132562341790872"' in raw)
    s, raw, h = req(base, "GET", "/privacy")
    check_true("개인정보처리방침 HTML", "개인정보처리방침" in raw and "병원명·원장명" in raw)
    s, raw, h = req(base, "GET", "/nope-page")
    check("없는 페이지 404", s, 404)

    srv.shutdown()
    print(f"\ntest_api: {passes} PASS / {len(fails)} FAIL")
    if fails:
        print("FAILED:", fails)
        sys.exit(1)


if __name__ == "__main__":
    main()
