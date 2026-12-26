#!/usr/bin/env python3
"""🏥 병원비노트 — 금지 필터(병원명·전화번호·주소), 검증, 시드, SQL 집계, 관리자 토큰 단위 테스트.

실행: python3 tests/test_core.py
"""
from __future__ import annotations

import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import local_server as LS  # noqa: E402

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


def fresh_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    LS.init_db(conn, with_seed=True)
    return conn


def main() -> None:
    # ══════ 1. 병원명·의사명 차단 ══════
    blocked_hospital = [
        "OO병원 다녀왔어요", "서울대학교병원", "연세치과", "OO한의원", "OO성형외과", "OO약국", "OO클리닉",
        "행복의원", "강남피부과", "튼튼정형외과", "OO요양병원", "OO응급의료센터", "강남안과",
        "OO내과의원", "성모한의원", "미소소아과", "SKY병원", "365병원",
        "김 원장님 친절해요", "김철수 원장님", "박지민 선생님", "이 교수님", "최원장",
        "Seoul Hospital", "Happy dental Clinic", "OO medical center",
    ]
    for text in blocked_hospital:
        check(f"병원명 차단 {text!r}", LS.has_hospital_name(text), True)

    allowed_hospital = [
        "동네병원 갔다 왔어요", "우리동네치과", "치과에서 스케일링 받았어요", "한의원에서 추나요법",
        "내과 진료 받았어요", "가정의학과에서 검진", "약국에서 약 받았어요", "병원비가 5만원 나왔어요",
        "친절한 원장님이었어요", "동네 약국", "응급실 갔다 왔어요", "건강검진 받았어요",
        "산부인과 초음파", "정형외과 물리치료", "피부과 진료", "안과 시력검사", "치과의원", "내과의원",
        "대학병원에서 검사", "종합병원 갔어요", "의사가 친절했어요", "가정의학과의원",
    ]
    for text in allowed_hospital:
        check(f"일반 표현 허용 {text!r}", LS.has_hospital_name(text), False)

    # ══════ 2. 전화번호·연락처·링크 ══════
    blocked_contact = [
        "010-1234-5678로 연락", "01012345678", "02-123-4567", "031 123 4567", "051-123-4567",
        "1588-1234", "abc@naver.com", "https://blog.naver.com/abc", "www.example.com",
        "naver.com 에서 봤어요", "900101-1234567",
    ]
    for text in blocked_contact:
        check(f"연락처 차단 {text!r}", LS.has_contact(text), True)
    allowed_contact = ["15000000원 나왔어요", "3,000원", "2026-12-26에 갔어요", "10,000원", "1,500,000원", "MRI 1.5T", "비용은 25,000원이었어요"]
    for text in allowed_contact:
        check(f"금액 표현 허용 {text!r}", LS.has_contact(text), False)

    # ══════ 3. 상세 주소 ══════
    blocked_address = ["테헤란로 123", "강남대로 45-6", "역삼동 123-45", "서초동 12번지", "종로 12", "한강대로 100", "테헤란로45길 12"]
    for text in blocked_address:
        check(f"주소 차단 {text!r}", LS.has_address(text), True)
    allowed_address = ["앞으로 10분 걸려요", "집으로 30분", "무료로 3회", "비급여로 200만원 나왔어요", "운동 30-40분 했어요", "그대로 3일", "따로 5,000원 냈어요", "한 3만원", "비급여로 50000원 냈어요"]
    for text in allowed_address:
        check(f"주소 오인 허용 {text!r}", LS.has_address(text), False)

    # ══════ 4. 금칙어·스팸 ══════
    for text in ["바카라 사이트 추천", "무직자대출 상담", "t.me/joinchat", "카톡 문의 주세요", "ㅋ" * 20]:
        check(f"금칙어·스팸 차단 {text[:12]!r}", LS.classify_content(text) in ("banned_word", "spam"), True)
    check("링크는 연락처로 차단", LS.classify_content("정상적인 링크 https://example.com/x 하나"), "contact")
    check("링크 1개도 차단", LS.classify_content("http://example.com"), "contact")

    # ══════ 5. 분류 우선순위 + 메시지 ══════
    check("병원명+전화 → hospital_id 우선", LS.classify_content("OO병원 010-1234-5678"), "hospital_id")
    check("전화+욕설 → contact 우선", LS.classify_content("010-1234-5678 시발"), "contact")
    check("주소+욕설 → address 우선", LS.classify_content("테헤란로 123 시발"), "address")
    check("빈 값 → None", LS.classify_content("", None), None)
    msgs = {code: LS.content_message(code) for code in ["hospital_id", "address", "contact", "banned_word", "spam"]}
    check("메시지 5종 서로 다름", len(set(msgs.values())), 5)
    check_true("병원명 메시지 문구", "병원명·원장명" in msgs["hospital_id"] and "진료과·지역·비용" in msgs["hospital_id"])

    # ══════ 6. parse_cost ══════
    for raw, want in [("15,000", 15000), ("15000원", 15000), (" 5 000 ", 5000), (15000, 15000), ("0", 0), (0, 0),
                      (100000000, 100000000), ("100000000", 100000000), ("-1", None), (-1, None), (100000001, None),
                      ("100000001", None), ("abc", None), ("12.5", None), (1000.5, None), ("", None), (None, None),
                      (True, None), ("5만원", None), ("1e5", None)]:
        check(f"parse_cost {raw!r}", LS.parse_cost(raw), want)

    # ══════ 7. validate_post ══════
    base = {"region": "seoul", "dept": "dental", "symptom": "스케일링", "treatment": "스케일링 받고 왔어요",
            "cost": "20000", "costType": "covered", "insurance": "claimed", "memo": "", "nickname": "", "password": "1234"}
    v = LS.validate_post(base)
    check("validate_post 기본 ok", v["code"], "ok")
    check("validate_post 기본 data", [v["data"]["cost"], v["data"]["nickname"], v["data"]["memo"]], [20000, "익명", ""])

    variants = [
        ({**base, "region": ""}, "validation", "region"),
        ({**base, "region": "xx"}, "validation", "region"),
        ({**base, "dept": ""}, "validation", "dept"),
        ({**base, "dept": "cosmetic"}, "validation", "dept"),
        ({**base, "symptom": "가"}, "validation", "symptom"),
        ({**base, "symptom": "가" * 51}, "validation", "symptom"),
        ({**base, "treatment": "짧음"}, "validation", "treatment"),
        ({**base, "treatment": "가" * 301}, "validation", "treatment"),
        ({**base, "cost": "-1"}, "validation", "cost"),
        ({**base, "cost": "100000001"}, "validation", "cost"),
        ({**base, "cost": "abc"}, "validation", "cost"),
        ({**base, "cost": "12.5"}, "validation", "cost"),
        ({**base, "costType": "xx"}, "validation", "costType"),
        ({**base, "insurance": "xx"}, "validation", "insurance"),
        ({**base, "memo": "가" * 401}, "validation", "memo"),
        ({**base, "nickname": "병원비노트"}, "validation", "nickname"),
        ({**base, "nickname": "admin"}, "validation", "nickname"),
        ({**base, "nickname": "가" * 13}, "validation", "nickname"),
        ({**base, "password": "12a4"}, "validation", "password"),
        ({**base, "password": "123"}, "validation", "password"),
        ({**base, "treatment": "OO병원에서 스케일링 받았어요"}, "hospital_id", "treatment"),
        ({**base, "treatment": "김철수 원장님께 받았어요"}, "hospital_id", "treatment"),
        ({**base, "memo": "010-1234-5678로 예약했어요"}, "contact", "treatment"),
        ({**base, "memo": "테헤란로 123에서 받았어요"}, "address", "treatment"),
        ({**base, "memo": "바카라 사이트"}, "banned_word", "treatment"),
        ({**base, "nickname": "OO치과"}, "hospital_id", "treatment"),
    ]
    for body, code, field in variants:
        r = LS.validate_post(body)
        check(f"validate_post {code}/{field} {str(body.get('symptom'))[:8]!r}", (r["code"], r.get("field")), (code, field))

    r = LS.validate_post({**base, "cost": "100000000"})
    check("validate_post 최대 금액 ok", r["code"], "ok")
    r = LS.validate_post({**base, "cost": 0})
    check("validate_post 0원 ok", r["code"], "ok")
    r = LS.validate_post({**base, "cost": "15,000"})
    check("validate_post 콤마 금액", r["data"]["cost"], 15000)
    r = LS.validate_post({**base, "memo": "  줄  바꿈\n\n\n\n두번째  "})
    check("validate_post 메모 정규화", r["data"]["memo"], "줄 바꿈\n\n두번째")
    r = LS.validate_post({**base, "symptom": "  스케일링   받음 "})
    check("validate_post 증상 정규화", r["data"]["symptom"], "스케일링 받음")

    # ══════ 8. validate_comment ══════
    cbase = {"body": "저도 비슷하게 나왔어요", "nickname": "", "password": "0000"}
    r = LS.validate_comment(cbase)
    check("validate_comment 기본 ok", (r["code"], r["data"]["nickname"]), ("ok", "익명"))
    for body, code, field in [
        ({**cbase, "body": ""}, "validation", "body"),
        ({**cbase, "body": "가" * 301}, "validation", "body"),
        ({**cbase, "body": "OO병원 다녀왔어요"}, "hospital_id", "body"),
        ({**cbase, "body": "010-1234-5678"}, "contact", "body"),
        ({**cbase, "body": "바카라"}, "banned_word", "body"),
        ({**cbase, "password": "abcd"}, "validation", "password"),
        ({**cbase, "nickname": "관리자"}, "validation", "nickname"),
        ({**cbase, "nickname": "가" * 13}, "validation", "nickname"),
    ]:
        r = LS.validate_comment(body)
        check(f"validate_comment {code}/{field} {body.get('body','')[:8]!r}", (r["code"], r.get("field")), (code, field))

    # ══════ 9. 시드 데이터 무결성 ══════
    conn = fresh_conn()
    check("시드 기록 24건", conn.execute("SELECT COUNT(*) FROM med_posts").fetchone()[0], 24)
    check("시드 댓글 30건", conn.execute("SELECT COUNT(*) FROM med_comments").fetchone()[0], 30)
    check("시드 숨김 0건", conn.execute("SELECT COUNT(*) FROM med_posts WHERE is_hidden = 1").fetchone()[0], 0)
    dept_counts = dict(conn.execute("SELECT dept, COUNT(*) FROM med_posts GROUP BY dept").fetchall())
    check("진료과 11개 모두 ≥1건", [k for k in LS.DEPT_KEYS if dept_counts.get(k, 0) < 1], [])
    region_counts = dict(conn.execute("SELECT region, COUNT(*) FROM med_posts GROUP BY region").fetchall())
    check_true("지역 12곳 이상", len(region_counts) >= 12, str(len(region_counts)))
    leaks = []
    for row in conn.execute("SELECT id, symptom, treatment, memo, author_nick FROM med_posts").fetchall():
        if LS.classify_content(row["symptom"], row["treatment"], row["memo"], row["author_nick"]) is not None:
            leaks.append(("post", row["id"]))
    for row in conn.execute("SELECT id, body, author_nick FROM med_comments").fetchall():
        if LS.classify_content(row["body"], row["author_nick"]) is not None:
            leaks.append(("comment", row["id"]))
    check("시드 전체 금지 패턴 0건", leaks, [])
    seed_pw = conn.execute("SELECT COUNT(*) FROM med_posts WHERE password_hash = 'seed-account-disabled'").fetchone()[0]
    check("시드 비밀번호 비활성", seed_pw, 24)

    # ══════ 10. SQL 집계 (compute_stats) ══════
    st = LS.compute_stats(conn)
    t = st["totals"]
    check("통계 posts/comments/helpful", (t["posts"], t["comments"], t["helpful"]), (24, 30, 276))
    check("통계 avg/min/max", (t["avgCost"], t["minCost"], t["maxCost"]), (420388, 6800, 2650000))
    check("byDept 11개", len(st["byDept"]), 11)
    by_dept = {d["key"]: d for d in st["byDept"]}
    check("내과 avg/min/max", (by_dept["internal"]["avg"], by_dept["internal"]["min"], by_dept["internal"]["max"]), (44333, 6800, 115000))
    check("안과 avg", by_dept["ophth"]["avg"], 2275000)
    check("비뇨의학과 1건", by_dept["uro"]["count"], 1)
    check("byDept count 합", sum(d["count"] for d in st["byDept"]), 24)
    by_type = {d["key"]: d for d in st["byCostType"]}
    check("급여 구분별 건수", [by_type["covered"]["count"], by_type["noncovered"]["count"], by_type["mixed"]["count"]], [10, 4, 10])
    check("byRegion count 합", sum(d["count"] for d in st["byRegion"]), 24)

    # 새 기록을 넣으면 집계에 바로 반영
    conn.execute(
        "INSERT INTO med_posts (region, dept, symptom, treatment, cost, cost_type, insurance, created_at, updated_at) VALUES ('seoul','dental','충치 치료','레진 때웠어요',10000,'covered','none','2026-12-26T04:00:00.000Z','2026-12-26T04:00:00.000Z')"
    )
    st2 = LS.compute_stats(conn)
    by_dept2 = {d["key"]: d for d in st2["byDept"]}
    check("새 글 반영 posts 25", st2["totals"]["posts"], 25)
    check("치과 4건 + 평균 재계산", by_dept2["dental"]["count"], 4)
    check("치과 새 평균", by_dept2["dental"]["avg"], 177500)
    conn.execute("UPDATE med_posts SET is_hidden = 1 WHERE symptom = '충치 치료'")
    st3 = LS.compute_stats(conn)
    check("가려진 글은 집계 제외", st3["totals"]["posts"], 24)

    # ══════ 11. 관리자 토큰 ══════
    pw = "med-local-admin-password-1"
    now_ms = 1_800_000_000_000
    token = LS.create_admin_token(pw, now_ms)
    check("관리자 토큰 검증", bool(LS.verify_admin_token(pw, token, now_ms)), True)
    check("토큰 변조 실패", LS.verify_admin_token(pw, token[:-2] + "aa", now_ms), None)
    check("다른 비밀번호 실패", LS.verify_admin_token("other-password-123", token, now_ms), None)
    check("만료 실패", LS.verify_admin_token(pw, token, now_ms + (LS.ADMIN_SESSION_TTL + 1) * 1000), None)
    check("형식 오류 토큰", LS.verify_admin_token(pw, "abc", now_ms), None)
    check("admin_configured 짧음", LS.admin_configured("short"), False)
    check("admin_configured 8자", LS.admin_configured("12345678"), True)

    # ══════ 12. 잡다한 유틸 ══════
    check("ip_prefix IPv4", LS.ip_prefix("121.134.55.66"), "121.134")
    check("ip_prefix IPv6", LS.ip_prefix("2001:db8:85a3::8a2e"), "2001:db8")
    check("ip_hash 결정적", LS.ip_hash("121.134.1.1"), LS.ip_hash("121.134.1.1"))
    check_true("ip_hash 32자", len(LS.ip_hash("121.134.1.1")) == 32)
    check("normalize_query", LS.normalize_query("  배달  수수료  "), "배달 수수료")
    check("like_escape", LS.like_escape("100%_상승"), "100\\%\\_상승")
    check("make_excerpt 말줄임", LS.make_excerpt("가" * 90, 70).endswith("…"), True)
    check("make_excerpt 짧으면 그대로", LS.make_excerpt("짧은 문장", 70), "짧은 문장")
    check("escalate 없는 정상 문장", LS.classify_content("스케일링 받고 레진 때웠어요. 9만 2천원 나왔어요."), None)

    print(f"\ntest_core: {passes} PASS / {len(fails)} FAIL")
    if fails:
        print("FAILED:", fails)
        sys.exit(1)


if __name__ == "__main__":
    main()
