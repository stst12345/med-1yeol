#!/usr/bin/env python3
"""🏥 병원비노트 — 프론트엔드 코어 JS · Functions JS 순수 로직 검사 (Node 없이 QuickJS) + Python↔JS 패리티.

실행: python3 tests/test_functions_js.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import local_server as LS  # noqa: E402

PUBLIC = ROOT / "public"
app_src = (PUBLIC / "app.js").read_text(encoding="utf-8")
fn_src = (ROOT / "functions" / "api" / "[[path]].js").read_text(encoding="utf-8")
index_html = (PUBLIC / "index.html").read_text(encoding="utf-8")
style_css = (PUBLIC / "style.css").read_text(encoding="utf-8")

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


PREAMBLE = r"""
var window = globalThis;
var document = {
  readyState: 'loading',
  addEventListener: function () {},
  querySelector: function () { return null; },
  querySelectorAll: function () { return []; },
  getElementById: function () { return null; },
  createElement: function () { return {}; },
  head: { appendChild: function () {} }
};
var location = { hash: '#/' };
var localStorage = { getItem: function () { return null; }, setItem: function () {}, removeItem: function () {} };
function URLSearchParams(init) {
  this.map = new Map();
  if (typeof init === 'string') {
    var self = this;
    init.split('&').filter(function (p) { return p.length > 0; }).forEach(function (p) {
      var i = p.indexOf('=');
      var k = decodeURIComponent(i < 0 ? p : p.slice(0, i)).replace(/\+/g, ' ');
      var v = i < 0 ? '' : decodeURIComponent(p.slice(i + 1).replace(/\+/g, ' '));
      self.map.set(k, v);
    });
  }
}
URLSearchParams.prototype.set = function (k, v) { this.map.set(String(k), String(v)); };
URLSearchParams.prototype.get = function (k) { return this.map.has(k) ? this.map.get(k) : null; };
URLSearchParams.prototype.has = function (k) { return this.map.has(k); };
URLSearchParams.prototype.toString = function () {
  return Array.from(this.map.entries()).map(function (e) {
    return encodeURIComponent(e[0]) + '=' + encodeURIComponent(e[1]);
  }).join('&');
};
function URL(u) {
  var m = String(u).match(/^(https?):\/\/([^\/?#]+)(\/[^?#]*)?(\?[^#]*)?/);
  if (!m) throw new Error('invalid url');
  this.protocol = m[1] + ':';
  this.hostname = m[2].toLowerCase();
  this.pathname = m[3] || '/';
  this.searchParams = new URLSearchParams((m[4] || '').slice(1));
}
"""

FN_EXPORTS = ",".join([
    "classifyContent", "contentMessage", "validatePost", "validateComment", "parseCost", "postCard", "postDetail",
    "commentJson", "deptLabel", "deptEmoji", "regionLabel", "costTypeLabel", "insuranceLabel", "makeExcerpt",
    "normalizeQuery", "likeEscape", "kstDayKey", "kstDayKeyOf", "ipPrefix", "validVoter", "commaDigits",
    "hasHospitalName", "hasAddress", "hasContact", "hasBannedWord", "hasSpamPattern",
    "REGIONS", "REGION_KEYS", "DEPTS", "DEPT_KEYS", "COST_TYPES", "COST_TYPE_KEYS", "INSURANCE", "INSURANCE_KEYS",
    "REPORT_REASONS", "REPORT_REASON_KEYS", "REPORT_BLIND_THRESHOLD", "PAGE_SIZE", "SYMPTOM_MAX", "SYMPTOM_MIN",
    "TREATMENT_MAX", "TREATMENT_MIN", "MEMO_MAX", "COMMENT_MAX", "NICK_MAX", "DEFAULT_NICK", "COST_MIN", "COST_MAX",
    "ADSENSE_SLOTS", "ADSENSE_CLIENT", "ADSENSE_ENABLED", "SITE_URL", "SITE_NAME", "DISCLAIMER", "PRIVACY_NOTICE",
    "HOSPITAL_SUFFIXES", "GENERIC_HOSPITAL_PREFIXES",
])


def main():
    ctx = quickjs.Context()
    ctx.eval(PREAMBLE)
    ctx.eval(app_src)
    ctx.eval(
        "var MED_FN = (function(){\n"
        + fn_src.replace("export ", "")
        + "\nreturn {" + FN_EXPORTS + "};})();"
    )

    def js(expr):
        return json.loads(ctx.eval(f"JSON.stringify({expr})"))

    core = "window.MedNoteCore"

    # ── 노출 확인 ──
    check("MedNoteCore 노출", ctx.eval(f"typeof {core}"), "object")
    check("MED_FN 노출", ctx.eval("typeof MED_FN"), "object")

    # ── 상수 패리티 ──
    check("JS REGIONS = Python", js("MED_FN.REGIONS"), LS.REGIONS)
    check("JS REGION_KEYS = Python", js("MED_FN.REGION_KEYS"), LS.REGION_KEYS)
    check("JS DEPTS = Python", js("MED_FN.DEPTS"), LS.DEPTS)
    check("JS DEPT_KEYS = Python", js("MED_FN.DEPT_KEYS"), LS.DEPT_KEYS)
    check("JS COST_TYPES", js("MED_FN.COST_TYPES"), LS.COST_TYPES)
    check("JS INSURANCE", js("MED_FN.INSURANCE"), LS.INSURANCE)
    check("JS REPORT_REASONS", js("MED_FN.REPORT_REASONS"), LS.REPORT_REASONS)
    check("JS 수치 상수", js("[MED_FN.REPORT_BLIND_THRESHOLD, MED_FN.PAGE_SIZE, MED_FN.SYMPTOM_MAX, MED_FN.SYMPTOM_MIN, MED_FN.TREATMENT_MAX, MED_FN.TREATMENT_MIN, MED_FN.MEMO_MAX, MED_FN.COMMENT_MAX, MED_FN.NICK_MAX, MED_FN.COST_MIN, MED_FN.COST_MAX]"),
          [LS.REPORT_BLIND_THRESHOLD, LS.PAGE_SIZE, LS.SYMPTOM_MAX, LS.SYMPTOM_MIN, LS.TREATMENT_MAX, LS.TREATMENT_MIN, LS.MEMO_MAX, LS.COMMENT_MAX, LS.NICK_MAX, LS.COST_MIN, LS.COST_MAX])
    check("JS DEFAULT_NICK", js("MED_FN.DEFAULT_NICK"), LS.DEFAULT_NICK)
    check("JS ADSENSE_SLOTS = Python", js("MED_FN.ADSENSE_SLOTS"), LS.ADSENSE_SLOTS)
    check("JS ADSENSE_ENABLED = Python", js("MED_FN.ADSENSE_ENABLED"), LS.ADSENSE_ENABLED)
    check("JS ADSENSE_CLIENT", js("MED_FN.ADSENSE_CLIENT"), LS.ADSENSE_CLIENT)
    check("JS SITE_URL", js("MED_FN.SITE_URL"), LS.SITE_URL)
    check("JS SITE_NAME", js("MED_FN.SITE_NAME"), LS.SITE_NAME)
    check("JS DISCLAIMER", js("MED_FN.DISCLAIMER"), LS.DISCLAIMER)
    check("JS PRIVACY_NOTICE", js("MED_FN.PRIVACY_NOTICE"), LS.PRIVACY_NOTICE)
    check("JS HOSPITAL_SUFFIXES = Python", js("MED_FN.HOSPITAL_SUFFIXES"), LS.HOSPITAL_SUFFIXES)
    check("JS GENERIC_HOSPITAL_PREFIXES = Python", js("MED_FN.GENERIC_HOSPITAL_PREFIXES"), LS.GENERIC_HOSPITAL_PREFIXES)
    check("폴백 adsense 슬롯 = Python", js(f"{core}.FALLBACK_CONFIG.adsense.slots"), LS.ADSENSE_SLOTS)

    # ── index.html 필수 문구·구조 ──
    check_true("애드센스 메타", 'name="google-adsense-account" content="ca-pub-3132562341790872"' in index_html)
    check_true("애드센스 스크립트", "pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3132562341790872" in index_html)
    check_true("병원 특정 금지 안내 문구", LS.PRIVACY_NOTICE in index_html)
    check_true("의료 면책 문구", LS.DISCLAIMER in index_html)
    check_true("의료 면책 문구 2곳 이상", index_html.count(LS.DISCLAIMER) >= 2, str(index_html.count(LS.DISCLAIMER)))
    check("광고 슬롯 3개(top/mid/bottom)", [index_html.count('data-med-ad="top"'), index_html.count('data-med-ad="mid"'), index_html.count('data-med-ad="bottom"')], [1, 1, 1])
    check("광고 플레이스홀더 3개", index_html.count("data-ad-placeholder="), 3)
    # 입력 폼 내부 광고 0개 확인
    form_start = index_html.index('id="write-form"')
    form_end = index_html.index("</form>", form_start)
    write_form_html = index_html[form_start:form_end]
    check("입력 폼 내부 광고 0개(adsbygoogle)", write_form_html.count("adsbygoogle"), 0)
    check("입력 폼 내부 광고 0개(data-med-ad)", write_form_html.count("data-med-ad"), 0)
    check("입력 폼 내부 광고 0개(ad-slot-placeholder)", write_form_html.count("ad-slot-placeholder"), 0)
    # 병원명·주소·전화 입력 칸 자체가 없다
    for banned in ["병원명\"", "hospital-name", "w-hospital", "w-address", "w-phone", "의사명", "원장명\""]:
        check_true(f"입력 칸 없음: {banned}", banned not in write_form_html)
    check_true("CLS 예약 높이(상단)", ".ad-top .ad-reserve { min-height" in style_css)
    check_true("CLS 예약 높이(중간)", ".ad-mid .ad-reserve { min-height" in style_css)
    check_true("CLS 예약 높이(하단)", ".ad-bottom .ad-reserve { min-height" in style_css)

    # ── escapeHtml / formatNumber / formatWon ──
    check("escapeHtml", js(f"{core}.escapeHtml('<script>\"a\"&\\'b\\'</script>')"), "&lt;script&gt;&quot;a&quot;&amp;&#39;b&#39;&lt;/script&gt;")
    check("escapeHtml null", js(f"{core}.escapeHtml(null)"), "")
    for v, want in [(0, "0"), (999, "999"), (1000, "1,000"), (6800, "6,800"), (1234567, "1,234,567"), (-1234, "-1,234"), (420388, "420,388")]:
        check(f"formatNumber {v}", js(f"{core}.formatNumber({v})"), want)
    check("formatWon", js(f"{core}.formatWon(92000)"), "92,000원")
    check("formatWon 0", js(f"{core}.formatWon(0)"), "0원")
    check("formatWon NaN", js(f"{core}.formatWon(NaN)"), "0원")
    check("JS commaDigits = Python", js("MED_FN.commaDigits(1234567)"), LS.comma_digits(1234567))

    # ── 날짜 (KST) ──
    check("fmtDateTime KST 변환", js(f"{core}.fmtDateTime('2026-12-22T00:10:00.000Z')"), "2026.12.22 09:10")
    check("fmtDateTime 자정 직전", js(f"{core}.fmtDateTime('2026-12-21T14:59:00.000Z')"), "2026.12.21 23:59")
    check("fmtDateTime 자정 직후", js(f"{core}.fmtDateTime('2026-12-21T15:00:00.000Z')"), "2026.12.22 00:00")
    check("fmtDate 깨진 값", js(f"{core}.fmtDate('not-a-date')"), "")
    check("fmtDateTime 빈 값", js(f"{core}.fmtDateTime('')"), "")
    check("JS kstDayKey = Python", js("MED_FN.kstDayKey(1797834600000)"), LS.kst_day_key(1797834600000))
    check("JS kstDayKey 경계 = Python", js("MED_FN.kstDayKey(1797865200000)"), LS.kst_day_key(1797865200000))
    check("JS kstDayKeyOf = Python", js("MED_FN.kstDayKeyOf('2026-12-21T15:00:00.000Z')"), LS.kst_day_key_of("2026-12-21T15:00:00.000Z"))

    # ── 해시 라우팅 ──
    ctx.eval("location.hash = '#/'")
    check("parseHash 루트", js(f"{core}.parseHash().view"), "list")
    ctx.eval("location.hash = '#/?dept=dental&region=seoul&costType=mixed&insurance=claimed&q=%EC%8A%A4%EC%BC%80%EC%9D%BC%EB%A7%81&sort=cost_high&page=2'")
    check("parseHash 목록 파라미터", js(f"(function(){{var r=window.MedNoteCore.parseHash(); return [r.view, r.qs.get('dept'), r.qs.get('region'), r.qs.get('costType'), r.qs.get('insurance'), r.qs.get('q'), r.qs.get('sort'), r.qs.get('page')];}})()"),
          ["list", "dental", "seoul", "mixed", "claimed", "스케일링", "cost_high", "2"])
    ctx.eval("location.hash = '#/p/12'")
    check("parseHash 상세", js(f"[{core}.parseHash().view, {core}.parseHash().id]"), ["detail", 12])
    ctx.eval("location.hash = '#/p/abc'")
    check("parseHash 잘못된 id → 목록", js(f"{core}.parseHash().view"), "list")
    ctx.eval("location.hash = '#/write'")
    check("parseHash 쓰기", js(f"{core}.parseHash().view"), "write")

    ctx.eval("location.hash = '#/'")
    check("buildListHash 기본", js(f"{core}.buildListHash({{page:2}})"), "#/?page=2")
    check("buildListHash 정렬", js(f"{core}.buildListHash({{sort:'cost_high', dept:'dental'}})"), "#/?dept=dental&sort=cost_high")
    check("buildListHash 해제", js(f"{core}.buildListHash({{dept:'',region:'',costType:'',insurance:'',q:'',sort:'recent',page:1}})"), "#/")

    # ── postCard / postDetail / commentJson (JS) ↔ Python ──
    row = {
        "id": 7, "region": "seoul", "dept": "dental", "symptom": "스케일링 + 충치 1개", "treatment": "가" * 100,
        "cost": 92000, "cost_type": "mixed", "insurance": "claimed", "memo": "레진이 7만원", "author_nick": "치과공포증",
        "ip_prefix": "118.235", "ip_hash": "abc", "views": 254, "helpful_count": 11, "comment_count": 1,
        "is_hidden": 0, "is_seed": 1, "created_at": "2026-12-25T05:10:00.000Z",
    }
    card = js(f"MED_FN.postCard({json.dumps(row)})")
    py_card = LS.post_card(row)
    check("postCard JS = Python", card, json.loads(json.dumps(py_card, ensure_ascii=False)))
    check("postCard costText", card["costText"], "92,000원")
    check("postCard excerpt 말줄임", card["excerpt"] if "excerpt" in card else card["treatmentExcerpt"].endswith("…"), True)
    check("postCard isSeed", card["isSeed"], True)
    detail = js(f"MED_FN.postDetail({json.dumps(row)})")
    check("postDetail JS = Python", detail, json.loads(json.dumps(LS.post_detail(row), ensure_ascii=False)))
    check("postDetail memo 포함", detail["memo"], "레진이 7만원")

    crow = {"id": 3, "post_id": 7, "body": "댓글 본문", "author_nick": "익명", "ip_prefix": "121.134", "is_hidden": 0, "created_at": "2026-12-26T01:00:00.000Z"}
    check("commentJson JS = Python", js(f"MED_FN.commentJson({json.dumps(crow)})"), json.loads(json.dumps(LS.comment_json(crow), ensure_ascii=False)))
    crow_h = {**crow, "is_hidden": 1}
    cjh = js(f"MED_FN.commentJson({json.dumps(crow_h)})")
    check("commentJson 숨김 body 비움", cjh["body"], "")
    check("commentJson 숨김 authorNick 비움", cjh["authorNick"], "")
    check("commentJson 숨김 isHidden", cjh["isHidden"], True)

    # ── 분류 패리티 (Python ↔ Functions JS ↔ app.js 코어) ──
    grid_texts = [
        "OO병원 다녀왔어요", "동네병원 갔다 왔어요", "서울대학교병원", "연세치과", "우리동네치과", "치과에서 스케일링 받았어요",
        "OO한의원", "한의원에서 추나요법", "한의원 추나요법", "OO성형외과", "성형외과 상담", "OO약국", "동네 약국",
        "강남피부과", "피부과 진료", "가정의학과", "가정의학과에서 검진", "내과의원", "내과 진료 받았어요", "치과의원",
        "응급실 갔다 왔어요", "OO응급의료센터", "OO클리닉", "대학병원에서 검사", "종합병원 갔어요", "병원비 5만원",
        "김 원장님 친절해요", "김철수 원장님께 받았어요", "박지민 선생님", "친절한 원장님이었어요", "한 원장님", "의사가 친절했어요",
        "Seoul Hospital", "Happy dental Clinic", "OO medical center",
        "010-1234-5678", "01012345678", "02-123-4567", "031 123 4567", "1588-1234", "abc@naver.com",
        "https://blog.naver.com/abc", "www.example.com", "naver.com 에서 봤어요", "900101-1234567",
        "15000000원 나왔어요", "3,000원", "2026-12-26에 갔어요", "MRI 1.5T", "10,000원",
        "테헤란로 123", "강남대로 45-6", "역삼동 123-45", "서초동 12번지", "종로 12", "앞으로 10분 걸려요",
        "집으로 30분", "무료로 3회", "비급여로 200만원 나왔어요", "운동 30-40분 했어요", "그대로 3일", "따로 5,000원 냈어요",
        "바카라 사이트 추천", "무직자대출 상담", "t.me/joinchat", "카톡 문의 주세요", "ㅋ" * 20,
        "스케일링 받고 레진 때웠어요. 9만 2천원 나왔어요.", "OO병원 010-1234-5678", "",
    ]
    for text in grid_texts:
        py = LS.classify_content(text)
        fn = js(f"MED_FN.classifyContent({json.dumps(text)})")
        app = js(f"{core}.classifyContent({json.dumps(text)})")
        check(f"classify 패리티 {text[:16]!r}", (fn, app), (py, py))
    for code in ["hospital_id", "address", "contact", "banned_word", "spam"]:
        check(f"contentMessage 패리티 {code}", js(f"MED_FN.contentMessage('{code}')"), LS.content_message(code))
        check(f"app contentMessage 패리티 {code}", js(f"{core}.contentMessage('{code}')"), LS.content_message(code))
    check("hasHospitalName/hasAddress/hasContact 패리티",
          [js("MED_FN.hasHospitalName('OO병원')"), js("MED_FN.hasAddress('테헤란로 123')"), js("MED_FN.hasContact('010-1234-5678')")],
          [True, True, True])

    # ── parseCost 패리티 ──
    for raw in ["15,000", "15000원", "0", "100000000", "100000001", "-1", "abc", "12.5", "", "5만원"]:
        check(f"parseCost 문자열 패리티 {raw!r}", js(f"MED_FN.parseCost({json.dumps(raw)})"), LS.parse_cost(raw))
    for raw in [15000, 0, 100000000, 100000001, -1, 1000.5, None, True]:
        check(f"parseCost 값 패리티 {raw!r}", js(f"MED_FN.parseCost({json.dumps(raw)})"), LS.parse_cost(raw))
    for raw in ["15,000", "15000", "0", "100000001", "abc", "", "100000000"]:
        check(f"parseCostClient 패리티 {raw!r}", js(f"{core}.parseCostClient({json.dumps(raw)})"), LS.parse_cost(raw))

    # ── validatePost 패리티 (Functions JS ↔ Python) ──
    base = {"region": "seoul", "dept": "dental", "symptom": "스케일링", "treatment": "스케일링 받고 왔어요",
            "cost": "20000", "costType": "covered", "insurance": "claimed", "memo": "", "nickname": "", "password": "1234"}
    variants = [
        base,
        {**base, "region": ""}, {**base, "region": "xx"}, {**base, "dept": ""}, {**base, "dept": "cosmetic"},
        {**base, "symptom": "가"}, {**base, "symptom": "가" * 51}, {**base, "treatment": "짧음"}, {**base, "treatment": "가" * 301},
        {**base, "cost": "-1"}, {**base, "cost": "100000001"}, {**base, "cost": "abc"}, {**base, "cost": "12.5"},
        {**base, "cost": 100000000}, {**base, "cost": 0}, {**base, "cost": 1000.5}, {**base, "cost": None}, {**base, "cost": True},
        {**base, "costType": "xx"}, {**base, "insurance": "xx"}, {**base, "memo": "가" * 401},
        {**base, "nickname": "병원비노트"}, {**base, "nickname": "Admin"}, {**base, "nickname": "가" * 13}, {**base, "nickname": "  "},
        {**base, "password": "12a4"}, {**base, "password": "12345"},
        {**base, "treatment": "OO병원에서 스케일링 받았어요"}, {**base, "treatment": "김철수 원장님께 받았어요"},
        {**base, "memo": "010-1234-5678로 예약했어요"}, {**base, "memo": "테헤란로 123에서 받았어요"},
        {**base, "memo": "바카라 사이트"}, {**base, "nickname": "OO치과"},
        {**base, "symptom": "  스케일링   받음 "}, {**base, "memo": "  줄  바꿈\n\n\n\n두번째  "},
    ]
    for v in variants:
        j = js(f"MED_FN.validatePost({json.dumps(v)})")
        p = LS.validate_post(v)
        label = f"{str(v.get('symptom'))[:8]!r}/{v.get('cost')!r}/{v.get('nickname')!r}"
        check(f"validatePost code 패리티 {label}", j["code"], p["code"])
        if p["code"] == "ok":
            jd, pd = j["data"], p["data"]
            check("validatePost data 패리티", [jd["region"], jd["dept"], jd["symptom"], jd["treatment"], jd["cost"], jd["costType"], jd["insurance"], jd["memo"], jd["nickname"]],
                  [pd["region"], pd["dept"], pd["symptom"], pd["treatment"], pd["cost"], pd["costType"], pd["insurance"], pd["memo"], pd["nickname"]])
        else:
            check("validatePost field 패리티", j.get("field"), p.get("field"))
            check("validatePost message 패리티", j.get("message"), p.get("message"))

    # ── validateDraft (app.js 클라이언트) ↔ validate_post 패리티 ──
    for v in variants:
        draft = {**v}
        j = js(f"{core}.validateDraft({json.dumps(draft)})")
        p = LS.validate_post({**v, "cost": v.get("cost")})
        # 클라이언트는 숫자형 cost를 받지 않는다(입력칸은 문자열). 문자열/숫자 모두 String()으로 비교
        want_ok = p["code"] == "ok"
        check(f"validateDraft ok 패리티 {str(v.get('symptom'))[:8]!r}/{v.get('cost')!r}", bool(j.get("ok")), want_ok)
        if not want_ok:
            check(f"validateDraft field 패리티 {str(v.get('symptom'))[:8]!r}/{v.get('cost')!r}", j.get("field"), p.get("field"))
            check(f"validateDraft message 패리티 {str(v.get('symptom'))[:8]!r}/{v.get('cost')!r}", j.get("message"), p.get("message"))

    # ── validateComment 패리티 ──
    cbase = {"body": "저도 비슷하게 나왔어요", "nickname": "", "password": "0000"}
    cvariants = [cbase, {**cbase, "body": ""}, {**cbase, "body": "가" * 301}, {**cbase, "body": "바카라"},
                 {**cbase, "body": "OO병원 다녀왔어요"}, {**cbase, "body": "010-1234-5678"}, {**cbase, "password": "abcd"},
                 {**cbase, "nickname": "관리자"}, {**cbase, "nickname": "가" * 13}, {**cbase, "body": "  좋은   정보 감사합니다  "}]
    for v in cvariants:
        j = js(f"MED_FN.validateComment({json.dumps(v)})")
        p = LS.validate_comment(v)
        check(f"validateComment code 패리티 {str(v['body'])[:8]!r}", j["code"], p["code"])
        if p["code"] == "ok":
            check("validateComment data 패리티", [j["data"]["body"], j["data"]["nickname"]], [p["data"]["body"], p["data"]["nickname"]])
        else:
            check("validateComment field 패리티", j.get("field"), p.get("field"))
            check("validateComment message 패리티", j.get("message"), p.get("message"))

    # ── 라벨·유틸 패리티 ──
    for key in LS.DEPT_KEYS:
        check(f"deptLabel 패리티 {key}", js(f"MED_FN.deptLabel('{key}')"), LS.dept_label(key))
        check(f"app deptLabel 패리티 {key}", js(f"{core}.deptLabel('{key}')"), LS.dept_label(key))
    for key in LS.REGION_KEYS:
        check(f"regionLabel 패리티 {key}", js(f"MED_FN.regionLabel('{key}')"), LS.region_label(key))
    for key, val in LS.COST_TYPES.items():
        check(f"costTypeLabel 패리티 {key}", js(f"MED_FN.costTypeLabel('{key}')"), val)
    for key, val in LS.INSURANCE.items():
        check(f"insuranceLabel 패리티 {key}", js(f"MED_FN.insuranceLabel('{key}')"), val)
    for val in ["121.134.55.66", "10.20.30.40", "2001:db8:85a3::8a2e:370:7334", ""]:
        check(f"ipPrefix 패리티 {val!r}", js(f"MED_FN.ipPrefix({json.dumps(val)})"), LS.ip_prefix(val))
    for val in ["  배달  수수료  ", "가" * 50, "a\nb"]:
        check(f"normalizeQuery 패리티 {val[:8]!r}", js(f"MED_FN.normalizeQuery({json.dumps(val)})"), LS.normalize_query(val))
    for val in ["voter-aaaa1111", "short", "has space inside", "A" * 65, None]:
        check(f"validVoter 패리티 {str(val)[:12]!r}", js(f"MED_FN.validVoter({json.dumps(val)})"), LS.valid_voter(val))
    for val in ["100% 매출_상승", "a\\b", "normal"]:
        check(f"likeEscape 패리티 {val!r}", js(f"MED_FN.likeEscape({json.dumps(val)})"), LS.like_escape(val))
    for val in ["가나다라마바사아자차카타파하" * 6, "짧은 본문", "  줄  바꿈 \n 텍스트  "]:
        check(f"makeExcerpt 패리티 {val[:8]!r}", js(f"MED_FN.makeExcerpt({json.dumps(val)}, 70)"), LS.make_excerpt(val, 70))

    print(f"\ntest_functions_js: {passes} PASS / {len(fails)} FAIL")
    if fails:
        print("FAILED:", fails)
        sys.exit(1)


if __name__ == "__main__":
    main()
