#!/usr/bin/env python3
"""🏥 병원비노트 (med.1yeol.com) — 로컬 D1(SQLite) 에뮬레이션 + API 서버.

Cloudflare Pages Functions(`functions/api/[[path]].js`)와 같은 엔드포인트·응답 계약을
로컬 SQLite에서 그대로 구현한다. 테스트는 이 서버를 띄워 HTTP로 검증한다.

실행:
    python3 local_server.py --port 8796 --fresh
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import mimetypes
import pathlib
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
MIGRATIONS = ROOT / "migrations"
DEFAULT_DB = ROOT / "local.db"
SCHEMA_SQL = (MIGRATIONS / "0001_init.sql").read_text(encoding="utf-8")
SEED_SQL = (ROOT / "seed.sql").read_text(encoding="utf-8") if (ROOT / "seed.sql").exists() else ""

SITE_URL = "https://med.1yeol.com"
SITE_NAME = "병원비노트"
ADSENSE_CLIENT = "ca-pub-3132562341790872"
# 애드센스 슬롯 — med.1yeol.com 전용 3개 (2026-12-26 발급: 상단 디스플레이 · 중간 인아티클 · 하단 디스플레이)
ADSENSE_SLOTS = {"top": "9499928838", "mid": "3639071371", "bottom": "4056030467"}
ADSENSE_ENABLED = True

REGIONS = {
    "seoul": "서울", "gyeonggi": "경기", "incheon": "인천", "busan": "부산", "daegu": "대구", "gwangju": "광주",
    "daejeon": "대전", "ulsan": "울산", "sejong": "세종", "gangwon": "강원", "chungbuk": "충북", "chungnam": "충남",
    "jeonbuk": "전북", "jeonnam": "전남", "gyeongbuk": "경북", "gyeongnam": "경남", "jeju": "제주",
}
REGION_KEYS = list(REGIONS.keys())

DEPTS = {
    "internal": {"emoji": "🩺", "label": "내과"},
    "ent": {"emoji": "👂", "label": "이비인후과"},
    "ortho": {"emoji": "🦴", "label": "정형외과"},
    "dental": {"emoji": "🦷", "label": "치과"},
    "derma": {"emoji": "🧴", "label": "피부과"},
    "ophth": {"emoji": "👁️", "label": "안과"},
    "obgyn": {"emoji": "🤰", "label": "산부인과"},
    "uro": {"emoji": "💧", "label": "비뇨의학과"},
    "hanui": {"emoji": "🌿", "label": "한의원"},
    "er": {"emoji": "🚑", "label": "응급실"},
    "other": {"emoji": "🏥", "label": "기타"},
}
DEPT_KEYS = list(DEPTS.keys())

COST_TYPES = {"covered": "급여", "noncovered": "비급여", "mixed": "혼합"}
COST_TYPE_KEYS = list(COST_TYPES.keys())
INSURANCE = {"claimed": "실손 청구함", "not_claimed": "실손 미청구", "none": "실손 미가입"}
INSURANCE_KEYS = list(INSURANCE.keys())
REPORT_REASONS = {
    "hospital_info": "병원·의사 특정", "false_info": "허위·과장 비용", "abuse": "욕설·비방",
    "spam": "광고·스팸", "other": "기타",
}
REPORT_REASON_KEYS = list(REPORT_REASONS.keys())

REPORT_BLIND_THRESHOLD = 3
PAGE_SIZE = 20
SEARCH_MAX_LEN = 40
SYMPTOM_MAX, SYMPTOM_MIN = 50, 2
TREATMENT_MAX, TREATMENT_MIN = 300, 5
MEMO_MAX = 400
COMMENT_MAX = 300
NICK_MAX = 12
DEFAULT_NICK = "익명"
RESERVED_NICKS = ["병원비노트", "병원비노트지기", "관리자", "운영자", "admin"]
COST_MIN, COST_MAX = 0, 100000000
PASSWORD_RE = re.compile(r"^\d{4}$")
VOTER_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
ADMIN_COOKIE = "med_admin"
ADMIN_SESSION_TTL = 60 * 60 * 12
KST = timezone(timedelta(hours=9))

DISCLAIMER = "이곳의 기록은 참고용 비용·치료 경험 공유이며 의학적 진단이나 처방을 대신하지 않습니다."
PRIVACY_NOTICE = "병원명·원장명·정확한 위치는 쓰지 말아 주세요. 단순 비용·치료 정보만 나눠요."

# ───────────────────────────── 금지 패턴 (JS와 동일) ─────────────────────────────

HANGUL = "\uAC00-\uD7A3"
HOSPITAL_SUFFIXES = sorted([
    "정신건강의학과", "마취통증의학과", "응급의료센터", "요양병원", "성형외과", "가정의학과", "재활의학과",
    "이비인후과", "산부인과", "비뇨의학과", "비뇨기과", "신경외과", "흉부외과", "영상의학과", "한의원", "의료원",
    "클리닉", "피부과", "정형외과", "소아과", "병원", "의원", "약국", "치과", "안과", "내과",
], key=len, reverse=True)
HOSPITAL_RE = re.compile(r"([A-Za-z0-9" + HANGUL + r"]+?)(" + "|".join(HOSPITAL_SUFFIXES) + ")")
GENERIC_HOSPITAL_PREFIXES = [
    "우리동네", "우리", "동네", "집앞", "집근처", "근처", "인근", "주변", "회사근처", "회사", "아파트",
    "유명한", "유명", "일반", "종합", "상급종합", "대학", "대학교", "개인", "단골", "공공", "지역", "야간",
    "주말", "시내", "가까운", "아무", "어떤", "그", "이", "저", "한", "첫", "집", "1차", "2차", "3차",
]
HOSPITAL_EN_RE = re.compile(r"(hospital|clinic|medical\s+cent(?:er|re))", re.I)

SURNAMES = "김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용"
DOCTOR_RE = re.compile(r"(?:^|[^" + HANGUL + r"])[" + SURNAMES + r"][" + HANGUL + r"]{0,2}\s?(?:원장|원장님|선생님|교수|교수님)")

ROAD_RE = re.compile(r"([" + HANGUL + r"]{1,10}(?:대로|로|길))\s?(\d{1,4})(?:-(\d{1,4}))?")
ROAD_STOP = ["무료로", "유료로", "따로", "서로", "바로", "제대로", "그대로", "새로", "대로", "혼자로", "먼길"]
ROAD_UNIT_RE = re.compile(r"^\s*(?:만|천|백|십)?\s*(?:원|회|분|시간|초|일|주|개월|년|명|개|층|km|m|ml|mg|%|프로|쪽|장|바늘|군데|정도|가량|대)")
JIBEON_HYPHEN_RE = re.compile(r"([" + HANGUL + r"]{1,6}(?:동|읍|면))\s?(\d{1,4}-\d{1,4})")
JIBEON_BUNJI_RE = re.compile(r"([" + HANGUL + r"]{1,6}(?:동|읍|면))\s?(\d{1,4})\s?번지")
JIBEON_STOP = ["운동", "행동", "활동", "변동", "이동", "감동", "노동", "공동", "자동", "수동", "진동", "유동", "제동", "부동", "합동"]

CONTACT_PATTERNS = [
    re.compile(r"(01[016789]|02|0[3-6]\d|070|080)[-.\s]?\d{3,4}[-.\s]?\d{4}"),
    re.compile(r"\b0\d{8,10}\b"),
    re.compile(r"\b1[5-8]\d{2}[-.\s]\d{4}\b"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"https?://", re.I),
    re.compile(r"www\.", re.I),
    re.compile(r"\b[a-z0-9-]{2,}\.(com|net|org|co\.kr|kr|io|me|app|link|shop|site|biz|info|xyz)(/|\b)", re.I),
    re.compile(r"\b\d{6}[- ]?\d{7}\b"),
]

BAD_WORDS = [
    "무직자대출", "신용불량자대출", "당일대출", "선불수수료", "무담보대출", "소액결제현금화",
    "휴대폰소액결제", "상품권현금화", "리볼빙현금화", "저신용대출", "일수대출",
    "토토사이트", "토토", "바카라", "카지노", "먹튀", "스포츠토토", "온라인카지노", "슬롯머신",
    "성인광고", "출장안마", "키스방", "룸싸롱", "조건만남", "비아그라", "오피사이트", "오피가이드",
    "텔레그램", "카톡문의", "카카오톡문의", "오픈채팅", "수익보장", "재택알바",
    "시발", "씨발", "병신", "개새끼",
]
BAD_PATTERNS = [
    re.compile(r"t\.me/", re.I),
    re.compile(r"telegram\.me/", re.I),
    re.compile(r"open\.kakao\.com", re.I),
    re.compile(r"kakaoopen", re.I),
    re.compile(r"bit\.ly/|tinyurl\.com|goo\.gl/|cutt\.ly/|linktr\.ee/", re.I),
    re.compile(r"(카톡|카카오톡|텔레그램|오픈채팅|위챗|라인)\s*(문의|주소|아이디|추가|입장)", re.I),
    re.compile(r"(\S)\1{14,}"),
]

POST_AGG = """
SELECT p.*,
  (SELECT COUNT(*) FROM med_reactions r WHERE r.post_id = p.id) AS helpful_count,
  (SELECT COUNT(*) FROM med_comments c WHERE c.post_id = p.id AND c.is_hidden = 0) AS comment_count
FROM med_posts p
"""


# ───────────────────────────── 순수 함수 (JS와 동일 계약) ─────────────────────────────

def kst_day_key(ms: int | None = None) -> str:
    if ms is None:
        ms = int(time.time() * 1000)
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone(KST).strftime("%Y-%m-%d")


def kst_day_key_of(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except Exception:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(KST).strftime("%Y-%m-%d")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


def utc_iso(ms: int) -> str:
    dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def utc_iso_before(seconds: int) -> str:
    return utc_iso(int(time.time() * 1000) - seconds * 1000)


def comma_digits(n) -> str:
    try:
        num = int(float(n))
    except Exception:
        num = 0
    return f"{num:,}"


def normalize_query(value) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:SEARCH_MAX_LEN]


def like_escape(text: str) -> str:
    return re.sub(r"([\\%_])", r"\\\1", text)


def region_label(key: str) -> str:
    return REGIONS.get(key, key)


def dept_emoji(key: str) -> str:
    return DEPTS[key]["emoji"] if key in DEPTS else "🏥"


def dept_label(key: str) -> str:
    return f"{DEPTS[key]['emoji']} {DEPTS[key]['label']}" if key in DEPTS else key


def cost_type_label(key: str) -> str:
    return COST_TYPES.get(key, key)


def insurance_label(key: str) -> str:
    return INSURANCE.get(key, key)


def make_excerpt(text, max_len: int = 70) -> str:
    flat = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(flat) <= max_len:
        return flat
    return flat[:max_len].rstrip() + "…"


def clean_line(value, max_len: int, min_len: int = 0):
    if not isinstance(value, str):
        return None
    text = re.sub(r"\s+", " ", value).strip()
    if len(text) < min_len or len(text) > max_len:
        return None
    return text


def clean_memo(value, max_len: int, min_len: int = 0):
    if not isinstance(value, str):
        return None
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < min_len or len(text) > max_len:
        return None
    return text


def _strip_dept_suffix(prefix: str) -> str:
    p = prefix
    changed = True
    while changed and p:
        changed = False
        for suffix in HOSPITAL_SUFFIXES:
            if len(p) >= len(suffix) and p.endswith(suffix):
                p = p[: len(p) - len(suffix)]
                changed = True
                break
    return p


def has_hospital_name(text: str) -> bool:
    for m in HOSPITAL_RE.finditer(text):
        prefix = _strip_dept_suffix(m.group(1))
        if not prefix:
            continue
        if prefix in GENERIC_HOSPITAL_PREFIXES:
            continue
        return True
    if HOSPITAL_EN_RE.search(text):
        return True
    return bool(DOCTOR_RE.search(text))


def has_address(text: str) -> bool:
    for m in ROAD_RE.finditer(text):
        token = m.group(1)
        if token.endswith("으로") or token.endswith("여로"):
            continue
        if token in ROAD_STOP:
            continue
        has_hyphen = m.group(3) is not None
        if not has_hyphen and ROAD_UNIT_RE.match(text[m.end():]):
            continue
        return True
    for m in JIBEON_HYPHEN_RE.finditer(text):
        if m.group(1) in JIBEON_STOP:
            continue
        return True
    for m in JIBEON_BUNJI_RE.finditer(text):
        if m.group(1) in JIBEON_STOP:
            continue
        return True
    return False


def has_contact(text: str) -> bool:
    return any(p.search(text) for p in CONTACT_PATTERNS)


def has_banned_word(text: str) -> bool:
    lower = text.lower()
    return any(w.lower() in lower for w in BAD_WORDS)


def has_spam_pattern(text: str) -> bool:
    if any(p.search(text) for p in BAD_PATTERNS):
        return True
    links = re.findall(r"https?://[^\s]+", text)
    return len(links) >= 2


def classify_content(*values) -> str | None:
    joined = "\n".join(v for v in values if isinstance(v, str) and v)
    if not joined:
        return None
    if has_hospital_name(joined):
        return "hospital_id"
    if has_address(joined):
        return "address"
    if has_contact(joined):
        return "contact"
    if has_banned_word(joined):
        return "banned_word"
    if has_spam_pattern(joined):
        return "spam"
    return None


def content_message(code: str) -> str:
    if code == "hospital_id":
        return "병원명·원장명·약국명처럼 특정 병원을 알 수 있는 표현은 쓸 수 없어요. 진료과·지역·비용만 남겨 주세요."
    if code == "address":
        return "상세 주소(도로명·번지·동 호수)는 쓸 수 없어요. 시·도까지만 골라 주세요."
    if code == "contact":
        return "전화번호·이메일·링크·주민등록번호 같은 연락처는 쓸 수 없어요."
    if code == "banned_word":
        return "광고·불법 금융·도박·성인·욕설 표현은 등록할 수 없어요."
    return "도배·스팸(반복 문자·연락처·단축 링크)으로 보여 등록할 수 없어요."


def parse_cost(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not value.is_integer():
            return None
        n = int(value)
        if n < COST_MIN or n > COST_MAX:
            return None
        return n
    if not isinstance(value, str):
        return None
    cleaned = re.sub(r"[,\s원₩]", "", value).strip()
    if not re.fullmatch(r"\d{1,9}", cleaned):
        return None
    n = int(cleaned)
    if n < COST_MIN or n > COST_MAX:
        return None
    return n


def valid_voter(value):
    if isinstance(value, str) and VOTER_RE.match(value.strip()):
        return value.strip()
    return None


def ip_prefix(ip: str) -> str:
    if not ip:
        return ""
    if ":" in ip:
        parts = [p for p in ip.split(":") if p]
        return ":".join(parts[:2]).lower()
    parts = ip.split(".")
    return f"{parts[0]}.{parts[1]}" if len(parts) >= 2 else ip


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ip_hash(ip: str) -> str:
    return sha256_hex(f"med-1yeol:{ip}")[:32]


def actor_key(ip: str, voter) -> str:
    return sha256_hex(f"{ip}|{voter or '-'}")[:32]


def hash_password(password: str, salt: str) -> str:
    return sha256_hex(f"{salt}:{password}")


def validate_post(body: dict) -> dict:
    region = body.get("region").strip() if isinstance(body.get("region"), str) else ""
    if region not in REGION_KEYS:
        return {"code": "validation", "field": "region", "message": "지역(시·도)을 골라 주세요."}
    dept = body.get("dept").strip() if isinstance(body.get("dept"), str) else ""
    if dept not in DEPT_KEYS:
        return {"code": "validation", "field": "dept", "message": "진료과를 골라 주세요."}
    symptom = clean_line(body.get("symptom"), SYMPTOM_MAX, SYMPTOM_MIN)
    if symptom is None:
        return {"code": "validation", "field": "symptom", "message": f"증상·진료명은 {SYMPTOM_MIN}~{SYMPTOM_MAX}자로 적어 주세요."}
    treatment = clean_memo(body.get("treatment"), TREATMENT_MAX, TREATMENT_MIN)
    if treatment is None:
        return {"code": "validation", "field": "treatment", "message": f"치료·처치 요약은 {TREATMENT_MIN}~{TREATMENT_MAX}자로 적어 주세요."}
    cost = parse_cost(body.get("cost"))
    if cost is None:
        return {"code": "validation", "field": "cost", "message": f"본인부담금은 {comma_digits(COST_MIN)}~{comma_digits(COST_MAX)}원 사이의 숫자로 적어 주세요."}
    cost_type = body.get("costType").strip() if isinstance(body.get("costType"), str) else ""
    if cost_type not in COST_TYPE_KEYS:
        return {"code": "validation", "field": "costType", "message": "급여/비급여/혼합 중에서 골라 주세요."}
    insurance = body.get("insurance").strip() if isinstance(body.get("insurance"), str) else ""
    if insurance not in INSURANCE_KEYS:
        return {"code": "validation", "field": "insurance", "message": "실손보험 여부를 골라 주세요."}
    memo = ""
    raw_memo = body.get("memo")
    if raw_memo is not None and str(raw_memo).strip() != "":
        cleaned_memo = clean_memo(raw_memo, MEMO_MAX, 1)
        if cleaned_memo is None:
            return {"code": "validation", "field": "memo", "message": f"한줄 메모는 {MEMO_MAX}자 이하로 적어 주세요."}
        memo = cleaned_memo
    raw_nick = "" if body.get("nickname") is None else str(body.get("nickname")).strip()
    nickname = DEFAULT_NICK if raw_nick == "" else clean_line(raw_nick, NICK_MAX, 1)
    if nickname is None:
        return {"code": "validation", "field": "nickname", "message": f"닉네임은 1~{NICK_MAX}자로 적어 주세요."}
    if nickname.lower() in [n.lower() for n in RESERVED_NICKS]:
        return {"code": "validation", "field": "nickname", "message": "사용할 수 없는 닉네임이에요."}
    password = body.get("password").strip() if isinstance(body.get("password"), str) else ""
    if not PASSWORD_RE.match(password):
        return {"code": "validation", "field": "password", "message": "숫자 4자리 비밀번호를 입력해 주세요."}
    blocked = classify_content(symptom, treatment, memo, raw_nick)
    if blocked:
        return {"code": blocked, "field": "treatment", "message": content_message(blocked)}
    return {"code": "ok", "data": {
        "region": region, "dept": dept, "symptom": symptom, "treatment": treatment, "cost": cost,
        "costType": cost_type, "insurance": insurance, "memo": memo, "nickname": nickname, "password": password,
    }}


def validate_comment(body: dict) -> dict:
    text = clean_memo(body.get("body"), COMMENT_MAX, 1)
    if text is None:
        return {"code": "validation", "field": "body", "message": f"댓글은 1~{COMMENT_MAX}자로 적어 주세요."}
    raw_nick = "" if body.get("nickname") is None else str(body.get("nickname")).strip()
    nick = DEFAULT_NICK if raw_nick == "" else clean_line(raw_nick, NICK_MAX, 1)
    if nick is None:
        return {"code": "validation", "field": "nickname", "message": f"닉네임은 1~{NICK_MAX}자로 적어 주세요."}
    if nick.lower() in [n.lower() for n in RESERVED_NICKS]:
        return {"code": "validation", "field": "nickname", "message": "사용할 수 없는 닉네임이에요."}
    password = body.get("password").strip() if isinstance(body.get("password"), str) else ""
    if not PASSWORD_RE.match(password):
        return {"code": "validation", "field": "password", "message": "숫자 4자리 비밀번호를 입력해 주세요."}
    blocked = classify_content(text, raw_nick)
    if blocked:
        return {"code": blocked, "field": "body", "message": content_message(blocked)}
    return {"code": "ok", "data": {"body": text, "nickname": nick, "password": password}}


def password_matches(row, password) -> bool:
    if not isinstance(password, str) or not PASSWORD_RE.match(password):
        return False
    if row is None or row["password_hash"] == "seed-account-disabled":
        return False
    return hash_password(password, row["password_salt"]) == row["password_hash"]


# ───────────────────────────── 직렬화 ─────────────────────────────

def _get(row, key, default=None):
    try:
        return row[key]
    except Exception:
        return default


def post_card(row) -> dict:
    cost = int(_get(row, "cost", 0) or 0)
    return {
        "id": int(_get(row, "id")),
        "region": _get(row, "region"),
        "regionLabel": region_label(_get(row, "region")),
        "dept": _get(row, "dept"),
        "deptLabel": dept_label(_get(row, "dept")),
        "deptEmoji": dept_emoji(_get(row, "dept")),
        "symptom": _get(row, "symptom"),
        "treatmentExcerpt": make_excerpt(_get(row, "treatment"), 80),
        "cost": cost,
        "costText": f"{comma_digits(cost)}원",
        "costType": _get(row, "cost_type"),
        "costTypeLabel": cost_type_label(_get(row, "cost_type")),
        "insurance": _get(row, "insurance"),
        "insuranceLabel": insurance_label(_get(row, "insurance")),
        "authorNick": _get(row, "author_nick") or DEFAULT_NICK,
        "views": int(_get(row, "views", 0) or 0),
        "helpfulCount": int(_get(row, "helpful_count", 0) or 0),
        "commentCount": int(_get(row, "comment_count", 0) or 0),
        "isSeed": int(_get(row, "is_seed", 0) or 0) == 1,
        "createdAt": _get(row, "created_at"),
    }


def post_detail(row) -> dict:
    d = post_card(row)
    d["treatment"] = _get(row, "treatment")
    d["memo"] = _get(row, "memo") or ""
    return d


def comment_json(row) -> dict:
    hidden = int(_get(row, "is_hidden", 0) or 0) == 1
    return {
        "id": int(_get(row, "id")),
        "postId": int(_get(row, "post_id")),
        "body": "" if hidden else _get(row, "body"),
        "authorNick": "" if hidden else (_get(row, "author_nick") or DEFAULT_NICK),
        "isHidden": hidden,
        "createdAt": _get(row, "created_at"),
    }


# ───────────────────────────── DB ─────────────────────────────

def init_db(conn: sqlite3.Connection, with_seed: bool = True) -> None:
    conn.executescript(SCHEMA_SQL)
    if with_seed and SEED_SQL:
        conn.executescript(SEED_SQL)
    conn.commit()


def compute_stats(conn: sqlite3.Connection) -> dict:
    totals_row = conn.execute(
        """SELECT COUNT(*) AS posts,
             CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost, MIN(cost) AS min_cost, MAX(cost) AS max_cost,
             (SELECT COUNT(*) FROM med_comments c WHERE c.is_hidden = 0) AS comments,
             (SELECT COUNT(*) FROM med_reactions r) AS helpful
           FROM med_posts WHERE is_hidden = 0"""
    ).fetchone()
    today_start = datetime.fromisoformat(kst_day_key() + "T00:00:00+09:00").astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    today_row = conn.execute("SELECT COUNT(*) AS n FROM med_posts WHERE is_hidden = 0 AND created_at >= ?", (today_start,)).fetchone()

    dept_rows = conn.execute(
        """SELECT dept, COUNT(*) AS n, CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost, MIN(cost) AS min_cost, MAX(cost) AS max_cost
           FROM med_posts WHERE is_hidden = 0 GROUP BY dept"""
    ).fetchall()
    dept_map = {r["dept"]: r for r in dept_rows}
    by_dept = []
    for key in DEPT_KEYS:
        r = dept_map.get(key)
        count = int(r["n"]) if r else 0
        by_dept.append({
            "key": key, "label": DEPTS[key]["label"], "emoji": DEPTS[key]["emoji"], "count": count,
            "avg": int(r["avg_cost"]) if count else None,
            "min": int(r["min_cost"]) if count else None,
            "max": int(r["max_cost"]) if count else None,
        })
    by_dept.sort(key=lambda d: (-d["count"], DEPT_KEYS.index(d["key"])))

    region_rows = conn.execute(
        "SELECT region, COUNT(*) AS n, CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost FROM med_posts WHERE is_hidden = 0 GROUP BY region"
    ).fetchall()
    region_map = {r["region"]: r for r in region_rows}
    by_region = [
        {"key": key, "label": REGIONS[key], "count": int(region_map[key]["n"]), "avg": int(region_map[key]["avg_cost"])}
        for key in REGION_KEYS if key in region_map
    ]
    by_region.sort(key=lambda r: (-r["count"], REGION_KEYS.index(r["key"])))

    type_rows = conn.execute(
        "SELECT cost_type, COUNT(*) AS n, CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost FROM med_posts WHERE is_hidden = 0 GROUP BY cost_type"
    ).fetchall()
    type_map = {r["cost_type"]: r for r in type_rows}
    by_cost_type = [
        {"key": key, "label": COST_TYPES[key], "count": int(type_map[key]["n"]) if key in type_map else 0,
         "avg": int(type_map[key]["avg_cost"]) if key in type_map else None}
        for key in COST_TYPE_KEYS
    ]

    posts = int(totals_row["posts"] or 0)
    return {
        "totals": {
            "posts": posts,
            "comments": int(totals_row["comments"] or 0),
            "helpful": int(totals_row["helpful"] or 0),
            "avgCost": int(totals_row["avg_cost"]) if posts else None,
            "minCost": int(totals_row["min_cost"]) if posts else None,
            "maxCost": int(totals_row["max_cost"]) if posts else None,
            "todayPosts": int(today_row["n"] or 0),
        },
        "byDept": by_dept,
        "byRegion": by_region,
        "byCostType": by_cost_type,
    }


# ───────────────────────────── 관리자 세션 ─────────────────────────────

def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text + pad)


def admin_configured(admin_password) -> bool:
    return isinstance(admin_password, str) and len(admin_password) >= 8


def create_admin_token(admin_password: str, now_ms: int | None = None) -> str:
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    now = now_ms // 1000
    payload = b64url_encode(json.dumps({"v": 1, "sub": "admin", "iat": now, "exp": now + ADMIN_SESSION_TTL}, separators=(",", ":")).encode())
    sig = hmac.new(f"{admin_password}|med-admin-session-v1".encode(), payload.encode(), hashlib.sha256).digest()
    return f"{payload}.{b64url_encode(sig)}"


def verify_admin_token(admin_password: str, token: str, now_ms: int | None = None):
    if not isinstance(token, str) or not token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload, sig = parts
    expected = hmac.new(f"{admin_password}|med-admin-session-v1".encode(), payload.encode(), hashlib.sha256).digest()
    try:
        given = b64url_decode(sig)
    except Exception:
        return None
    if not hmac.compare_digest(expected, given):
        return None
    try:
        data = json.loads(b64url_decode(payload).decode())
    except Exception:
        return None
    if data.get("sub") != "admin":
        return None
    if now_ms is None:
        now_ms = int(time.time() * 1000)
    if int(data.get("exp", 0)) * 1000 <= now_ms:
        return None
    return data


# ───────────────────────────── 서버 ─────────────────────────────

class MedNoteServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, handler, db_path: pathlib.Path, admin_password: str, with_seed: bool = True, fresh: bool = True):
        super().__init__(addr, handler)
        self.db_path = pathlib.Path(db_path)
        if fresh and self.db_path.exists():
            self.db_path.unlink()
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        init_db(self.conn, with_seed=with_seed)
        self.admin_password = admin_password
        self.base_url = f"http://127.0.0.1:{self.server_address[1]}"


class Handler(BaseHTTPRequestHandler):
    server_version = "MedNoteLocal/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 조용히
        pass

    # ── 공통 ──
    def _client_ip(self) -> str:
        cf = self.headers.get("CF-Connecting-IP")
        if cf and cf.strip():
            return cf.strip()
        xff = self.headers.get("X-Forwarded-For")
        if xff and xff.strip():
            return xff.split(",")[0].strip()
        return self.client_address[0]

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw:
            return {}
        if len(raw) > 30000:
            return None
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        return data

    def _send_json(self, status: int, payload: dict, extra_headers: dict | None = None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, code: str, message: str, extra: dict | None = None):
        payload = {"ok": False, "error": code, "message": message}
        if extra:
            payload.update(extra)
        self._send_json(status, payload)

    def _cookies(self) -> dict:
        out = {}
        header = self.headers.get("Cookie") or ""
        for part in header.split(";"):
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip()
            if k and k not in out:
                out[k] = v.strip()
        return out

    def _admin_authed(self) -> bool:
        srv: MedNoteServer = self.server  # type: ignore
        token = self._cookies().get(ADMIN_COOKIE)
        return verify_admin_token(srv.admin_password, token) is not None

    # ── HTTP 메서드 ──
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type,X-Voter-Id")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path.startswith("/api/"):
            self._handle_api("GET", path, parsed.query)
            return
        self._serve_static(parsed.path)

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        self._handle_api("POST", path, parsed.query)

    def do_DELETE(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        self._handle_api("DELETE", path, parsed.query)

    # ── 정적 파일 ──
    def _serve_static(self, raw_path: str):
        p = urllib.parse.unquote(raw_path)
        if p in ("", "/"):
            p = "/index.html"
        elif p in ("/admin", "/admin/"):
            p = "/admin.html"
        elif p in ("/privacy", "/privacy/"):
            p = "/privacy.html"
        target = (PUBLIC / p.lstrip("/")).resolve()
        try:
            target.relative_to(PUBLIC.resolve())
        except ValueError:
            self._send_text(403, "forbidden")
            return
        if not target.is_file():
            notfound = PUBLIC / "404.html"
            body = notfound.read_bytes() if notfound.exists() else b"404"
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif target.suffix in (".css", ".js", ".svg", ".txt", ".xml"):
            ctype = ctype + "; charset=utf-8"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status: int, text: str):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ── API 라우터 ──
    def _handle_api(self, method: str, path: str, query: str):
        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        srv: MedNoteServer = self.server  # type: ignore
        try:
            with srv.lock:
                if path == "/api/admin" or path.startswith("/api/admin/"):
                    self._handle_admin(method, path, qs)
                elif method == "GET":
                    self._handle_get(path, qs)
                elif method == "POST":
                    self._handle_post(path)
                else:
                    self._error(404, "not_found", "없는 API 주소예요.")
        except Exception as exc:  # pragma: no cover
            self._error(500, "server_error", f"서버에서 문제가 생겼어요. 잠시 후 다시 시도해 주세요. ({type(exc).__name__})")

    # ── 공개 GET ──
    def _handle_get(self, path: str, qs: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        q = (qs.get("q") or [""])[0]
        if path == "/api/health":
            row = conn.execute("SELECT COUNT(*) AS n FROM med_posts").fetchone()
            self._send_json(200, {"ok": True, "db": "ok" if row else "error", "runtime": "local-python-sqlite"})
            return
        if path == "/api/config":
            stats = compute_stats(conn)
            self._send_json(200, {
                "ok": True, "siteUrl": SITE_URL, "siteName": SITE_NAME,
                "tagline": "병원 갔다 와서 얼마 나왔는지, 익명으로 나눠요",
                "disclaimer": DISCLAIMER, "privacyNotice": PRIVACY_NOTICE,
                "adsense": {"client": ADSENSE_CLIENT, "enabled": ADSENSE_ENABLED, "slots": ADSENSE_SLOTS},
                "regions": [{"key": k, "label": REGIONS[k]} for k in REGION_KEYS],
                "depts": [{"key": k, "emoji": DEPTS[k]["emoji"], "label": DEPTS[k]["label"]} for k in DEPT_KEYS],
                "costTypes": [{"key": k, "label": COST_TYPES[k]} for k in COST_TYPE_KEYS],
                "insuranceOptions": [{"key": k, "label": INSURANCE[k]} for k in INSURANCE_KEYS],
                "reportReasons": [{"key": k, "label": REPORT_REASONS[k]} for k in REPORT_REASON_KEYS],
                "limits": {
                    "symptomMax": SYMPTOM_MAX, "symptomMin": SYMPTOM_MIN, "treatmentMax": TREATMENT_MAX, "treatmentMin": TREATMENT_MIN,
                    "memoMax": MEMO_MAX, "commentMax": COMMENT_MAX, "nickMax": NICK_MAX, "pageSize": PAGE_SIZE,
                    "costMin": COST_MIN, "costMax": COST_MAX, "reportBlindThreshold": REPORT_BLIND_THRESHOLD,
                },
                "stats": stats["totals"],
            })
            return
        if path == "/api/stats":
            stats = compute_stats(conn)
            self._send_json(200, {"ok": True, **stats})
            return
        if path == "/api/posts":
            self._list_posts(qs)
            return
        if path == "/api/comments":
            pid_raw = (qs.get("postId") or ["0"])[0]
            try:
                pid = int(pid_raw)
            except Exception:
                pid = 0
            if pid <= 0:
                self._error(400, "validation", "postId가 필요해요.")
                return
            post = conn.execute("SELECT id, is_hidden FROM med_posts WHERE id = ?", (pid,)).fetchone()
            if not post or int(post["is_hidden"]) == 1:
                self._error(404, "not_found", "기록을 찾을 수 없어요.")
                return
            rows = conn.execute("SELECT * FROM med_comments WHERE post_id = ? AND is_hidden = 0 ORDER BY created_at ASC, id ASC LIMIT 500", (pid,)).fetchall()
            self._send_json(200, {"ok": True, "postId": pid, "comments": [comment_json(r) for r in rows]})
            return
        m = re.fullmatch(r"/api/posts/(\d+)/comments", path)
        if m:
            pid = int(m.group(1))
            post = conn.execute("SELECT id, is_hidden FROM med_posts WHERE id = ?", (pid,)).fetchone()
            if not post or int(post["is_hidden"]) == 1:
                self._error(404, "not_found", "기록을 찾을 수 없어요.")
                return
            rows = conn.execute("SELECT * FROM med_comments WHERE post_id = ? AND is_hidden = 0 ORDER BY created_at ASC, id ASC LIMIT 500", (pid,)).fetchall()
            self._send_json(200, {"ok": True, "postId": pid, "comments": [comment_json(r) for r in rows]})
            return
        m = re.fullmatch(r"/api/posts/(\d+)", path)
        if m:
            self._get_post_detail(int(m.group(1)))
            return
        self._error(404, "not_found", "없는 API 주소예요.")

    def _list_posts(self, qs: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        sort = (qs.get("sort") or ["recent"])[0].strip()
        if sort not in ("recent", "cost_high", "cost_low", "helpful"):
            sort = "recent"
        try:
            page = int((qs.get("page") or ["1"])[0])
        except Exception:
            page = 1
        if page < 1:
            page = 1
        dept = (qs.get("dept") or [""])[0]
        region = (qs.get("region") or [""])[0]
        cost_type = (qs.get("costType") or [""])[0]
        insurance = (qs.get("insurance") or [""])[0]
        q = normalize_query((qs.get("q") or [""])[0])
        where = ["p.is_hidden = 0"]
        params: list = []
        if dept in DEPT_KEYS:
            where.append("p.dept = ?"); params.append(dept)
        if region in REGION_KEYS:
            where.append("p.region = ?"); params.append(region)
        if cost_type in COST_TYPE_KEYS:
            where.append("p.cost_type = ?"); params.append(cost_type)
        if insurance in INSURANCE_KEYS:
            where.append("p.insurance = ?"); params.append(insurance)
        if q:
            like = f"%{like_escape(q)}%"
            where.append("(p.symptom LIKE ? ESCAPE '\\' OR p.treatment LIKE ? ESCAPE '\\' OR p.memo LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])
        where_sql = " WHERE " + " AND ".join(where)
        total = int(conn.execute(f"SELECT COUNT(*) AS n FROM med_posts p{where_sql}", params).fetchone()["n"])
        order_sql = {"recent": "p.created_at DESC, p.id DESC",
                     "cost_high": "p.cost DESC, p.created_at DESC, p.id DESC",
                     "cost_low": "p.cost ASC, p.created_at DESC, p.id DESC",
                     "helpful": "helpful_count DESC, p.created_at DESC, p.id DESC"}[sort]
        offset = (page - 1) * PAGE_SIZE
        rows = conn.execute(f"{POST_AGG}{where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?", params + [PAGE_SIZE, offset]).fetchall()
        self._send_json(200, {
            "ok": True, "sort": sort, "page": page, "pageSize": PAGE_SIZE, "total": total,
            "totalPages": max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE),
            "posts": [post_card(r) for r in rows],
        })

    def _get_post_detail(self, pid: int):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        row = conn.execute(f"{POST_AGG} WHERE p.id = ?", (pid,)).fetchone()
        if not row:
            self._error(404, "not_found", "기록을 찾을 수 없어요.")
            return
        if int(row["is_hidden"]) == 1:
            self._error(404, "hidden", "신고가 누적되어 가려진 기록이에요.")
            return
        conn.execute("UPDATE med_posts SET views = views + 1 WHERE id = ?", (pid,))
        conn.execute(
            "INSERT INTO med_views_daily (day, views) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET views = views + 1",
            (kst_day_key(),),
        )
        conn.commit()
        row = conn.execute(f"{POST_AGG} WHERE p.id = ?", (pid,)).fetchone()
        comments = conn.execute(
            "SELECT * FROM med_comments WHERE post_id = ? AND is_hidden = 0 ORDER BY created_at ASC, id ASC LIMIT 500", (pid,)
        ).fetchall()
        self._send_json(200, {"ok": True, "post": post_detail(row), "comments": [comment_json(c) for c in comments]})

    # ── 공개 POST ──
    def _handle_post(self, path: str):
        if path == "/api/posts":
            self._create_post()
            return
        if path == "/api/helpful":
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            try:
                pid = int(body.get("postId"))
            except Exception:
                pid = 0
            if pid <= 0:
                self._error(400, "validation", "postId가 필요해요."); return
            self._helpful_post(pid, body)
            return
        if path == "/api/report":
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            target_type = body.get("targetType") if body.get("targetType") in ("post", "comment") else ""
            try:
                tid = int(body.get("targetId"))
            except Exception:
                tid = 0
            if not target_type or tid <= 0:
                self._error(400, "validation", "신고 대상이 올바르지 않아요."); return
            self._report_target(target_type, tid, body)
            return
        if path == "/api/comments":
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            try:
                pid = int(body.get("postId"))
            except Exception:
                pid = 0
            if pid <= 0:
                self._error(400, "validation", "postId가 필요해요."); return
            self._create_comment(pid, body)
            return
        m = re.fullmatch(r"/api/posts/(\d+)/comments", path)
        if m:
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            self._create_comment(int(m.group(1)), body)
            return
        m = re.fullmatch(r"/api/posts/(\d+)/(verify|delete|helpful|report)", path)
        if m:
            pid = int(m.group(1))
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            action = m.group(2)
            if action == "verify":
                self._verify_password("post", pid, body)
            elif action == "delete":
                self._delete_own_post(pid, body)
            elif action == "helpful":
                self._helpful_post(pid, body)
            else:
                self._report_target("post", pid, body)
            return
        m = re.fullmatch(r"/api/comments/(\d+)/(verify|delete|report)", path)
        if m:
            cid = int(m.group(1))
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            action = m.group(2)
            if action == "verify":
                self._verify_password("comment", cid, body)
            elif action == "delete":
                self._delete_own_comment(cid, body)
            else:
                self._report_target("comment", cid, body)
            return
        self._error(404, "not_found", "없는 API 주소예요.")

    def _check_rate(self, ckey: str, action: str, limit: int, window_sec: int) -> bool:
        srv: MedNoteServer = self.server  # type: ignore
        n = srv.conn.execute(
            "SELECT COUNT(*) AS n FROM med_rate_events WHERE client_key = ? AND action = ? AND created_at >= ?",
            (ckey, action, utc_iso_before(window_sec)),
        ).fetchone()["n"]
        return int(n) < limit

    def _record_rate(self, ckey: str, action: str):
        srv: MedNoteServer = self.server  # type: ignore
        srv.conn.execute("INSERT INTO med_rate_events (client_key, action, created_at) VALUES (?, ?, ?)", (ckey, action, utc_now()))
        srv.conn.execute("DELETE FROM med_rate_events WHERE created_at < ?", (utc_iso_before(24 * 3600),))
        srv.conn.commit()

    def _create_post(self):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        body = self._read_json()
        if body is None:
            self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
        if isinstance(body.get("website"), str) and body.get("website").strip():
            self._error(400, "spam", content_message("spam")); return
        validated = validate_post(body)
        if validated["code"] != "ok":
            self._error(400, validated["code"], validated["message"], {"fields": {validated.get("field", "treatment"): validated["message"]}})
            return
        d = validated["data"]
        ip = self._client_ip()
        h = ip_hash(ip)
        if conn.execute("SELECT ip_hash FROM med_blocks WHERE ip_hash = ?", (h,)).fetchone():
            self._error(403, "blocked", "이 네트워크에서는 기록을 남길 수 없어요."); return
        ckey = actor_key(ip, None)
        if not self._check_rate(ckey, "post", 5, 600):
            self._error(429, "rate_limited", "기록은 10분에 5건까지 남길 수 있어요. 잠시 후 다시 시도해 주세요."); return
        dup = conn.execute(
            "SELECT id FROM med_posts WHERE ip_hash = ? AND symptom = ? AND treatment = ? AND cost = ? AND created_at >= ?",
            (h, d["symptom"], d["treatment"], d["cost"], utc_iso_before(300)),
        ).fetchone()
        if dup:
            self._error(429, "duplicate", "같은 기록을 짧게 반복 등록할 수 없어요."); return
        salt = secrets.token_hex(8)
        pw_hash = hash_password(d["password"], salt)
        now = utc_now()
        cur = conn.execute(
            """INSERT INTO med_posts (region, dept, symptom, treatment, cost, cost_type, insurance, memo, author_nick,
                 ip_prefix, ip_hash, password_hash, password_salt, views, is_hidden, is_seed, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?)""",
            (d["region"], d["dept"], d["symptom"], d["treatment"], d["cost"], d["costType"], d["insurance"], d["memo"],
             d["nickname"], ip_prefix(ip), h, pw_hash, salt, now, now),
        )
        pid = cur.lastrowid
        conn.commit()
        self._record_rate(ckey, "post")
        row = conn.execute(f"{POST_AGG} WHERE p.id = ?", (pid,)).fetchone()
        self._send_json(201, {"ok": True, "post": post_detail(row), "message": "기록을 남겼어요. 고맙습니다!"})

    def _verify_password(self, target: str, tid: int, body: dict):
        srv: MedNoteServer = self.server  # type: ignore
        table = "med_posts" if target == "post" else "med_comments"
        row = srv.conn.execute(f"SELECT * FROM {table} WHERE id = ?", (tid,)).fetchone()
        if not row:
            self._error(404, "not_found", "기록을 찾을 수 없어요." if target == "post" else "댓글을 찾을 수 없어요."); return
        if not password_matches(row, body.get("password")):
            self._error(403, "invalid_password", "비밀번호가 일치하지 않아요."); return
        self._send_json(200, {"ok": True, "verified": True})

    def _delete_own_post(self, pid: int, body: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        row = conn.execute("SELECT * FROM med_posts WHERE id = ?", (pid,)).fetchone()
        if not row:
            self._error(404, "not_found", "기록을 찾을 수 없어요."); return
        if not password_matches(row, body.get("password")):
            self._error(403, "invalid_password", "비밀번호가 일치하지 않아요."); return
        conn.execute("DELETE FROM med_reports WHERE target_type = 'comment' AND target_id IN (SELECT id FROM med_comments WHERE post_id = ?)", (pid,))
        conn.execute("DELETE FROM med_reports WHERE target_type = 'post' AND target_id = ?", (pid,))
        conn.execute("DELETE FROM med_reactions WHERE post_id = ?", (pid,))
        conn.execute("DELETE FROM med_comments WHERE post_id = ?", (pid,))
        conn.execute("DELETE FROM med_posts WHERE id = ?", (pid,))
        conn.commit()
        self._send_json(200, {"ok": True, "id": pid, "deleted": True, "message": "기록을 삭제했어요."})

    def _helpful_post(self, pid: int, body: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        row = conn.execute("SELECT id, is_hidden FROM med_posts WHERE id = ?", (pid,)).fetchone()
        if not row:
            self._error(404, "not_found", "기록을 찾을 수 없어요."); return
        if int(row["is_hidden"]) == 1:
            self._error(404, "hidden", "가려진 기록에는 공감할 수 없어요."); return
        ip = self._client_ip()
        voter = valid_voter(body.get("voter"))
        ckey = actor_key(ip, voter)
        if not self._check_rate(ckey, "helpful", 60, 600):
            self._error(429, "rate_limited", "잠시 후 다시 시도해 주세요."); return
        existing = conn.execute("SELECT id FROM med_reactions WHERE post_id = ? AND reactor_key = ?", (pid, ckey)).fetchone()
        if existing:
            conn.execute("DELETE FROM med_reactions WHERE id = ?", (existing["id"],))
            my_helpful = False
        else:
            conn.execute("INSERT INTO med_reactions (post_id, reactor_key, created_at) VALUES (?, ?, ?)", (pid, ckey, utc_now()))
            my_helpful = True
        conn.commit()
        self._record_rate(ckey, "helpful")
        count = int(conn.execute("SELECT COUNT(*) AS n FROM med_reactions WHERE post_id = ?", (pid,)).fetchone()["n"])
        self._send_json(200, {
            "ok": True, "postId": pid, "helpfulCount": count, "myHelpful": my_helpful,
            "message": "도움됐어요를 눌렀어요." if my_helpful else "도움됐어요를 취소했어요.",
        })

    def _report_target(self, target_type: str, tid: int, body: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        table = "med_posts" if target_type == "post" else "med_comments"
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (tid,)).fetchone()
        if not row:
            self._error(404, "not_found", "기록을 찾을 수 없어요." if target_type == "post" else "댓글을 찾을 수 없어요."); return
        if int(row["is_hidden"]) == 1:
            self._error(409, "already_hidden", "이미 가려진 기록·댓글이에요."); return
        reason = body.get("reason").strip() if isinstance(body.get("reason"), str) else ""
        if reason not in REPORT_REASON_KEYS:
            self._error(400, "validation", "신고 사유를 골라 주세요."); return
        detail_raw = "" if body.get("detail") in (None, "") else clean_line(body.get("detail"), 200, 0)
        if detail_raw is None:
            self._error(400, "validation", "신고 설명은 200자 이하로 적어 주세요."); return
        if detail_raw:
            blocked = classify_content(detail_raw)
            if blocked:
                self._error(400, blocked, content_message(blocked)); return
        ip = self._client_ip()
        voter = valid_voter(body.get("voter"))
        ckey = actor_key(ip, voter)
        if not self._check_rate(ckey, "report", 5, 600):
            self._error(429, "rate_limited", "신고는 10분에 5건까지 할 수 있어요."); return
        dup = conn.execute(
            "SELECT id FROM med_reports WHERE target_type = ? AND target_id = ? AND reporter_key = ?",
            (target_type, tid, ckey),
        ).fetchone()
        if dup:
            self._error(409, "already_reported", "이미 신고한 기록이에요."); return
        conn.execute(
            "INSERT INTO med_reports (target_type, target_id, reporter_key, reason, detail, status, created_at) VALUES (?, ?, ?, ?, ?, 'open', ?)",
            (target_type, tid, ckey, reason, detail_raw, utc_now()),
        )
        conn.commit()
        self._record_rate(ckey, "report")
        report_count = int(conn.execute(
            "SELECT COUNT(*) AS n FROM med_reports WHERE target_type = ? AND target_id = ? AND status = 'open'", (target_type, tid)
        ).fetchone()["n"])
        auto_blinded = False
        if report_count >= REPORT_BLIND_THRESHOLD:
            conn.execute(f"UPDATE {table} SET is_hidden = 1, updated_at = ? WHERE id = ?", (utc_now(), tid))
            conn.commit()
            auto_blinded = True
        self._send_json(201, {
            "ok": True, "targetType": target_type, "targetId": tid, "reportCount": report_count, "autoBlinded": auto_blinded,
            "message": "신고가 3회 누적되어 자동으로 가려졌어요." if auto_blinded else "신고가 접수됐어요. 검토 후 조치할게요.",
        })

    def _create_comment(self, pid: int, body: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        post = conn.execute("SELECT * FROM med_posts WHERE id = ?", (pid,)).fetchone()
        if not post:
            self._error(404, "not_found", "기록을 찾을 수 없어요."); return
        if int(post["is_hidden"]) == 1:
            self._error(404, "hidden", "가려진 기록에는 댓글을 달 수 없어요."); return
        if isinstance(body.get("website"), str) and body.get("website").strip():
            self._error(400, "spam", content_message("spam")); return
        validated = validate_comment(body)
        if validated["code"] != "ok":
            self._error(400, validated["code"], validated["message"], {"fields": {validated.get("field", "body"): validated["message"]}})
            return
        d = validated["data"]
        ip = self._client_ip()
        h = ip_hash(ip)
        if conn.execute("SELECT ip_hash FROM med_blocks WHERE ip_hash = ?", (h,)).fetchone():
            self._error(403, "blocked", "이 네트워크에서는 댓글을 쓸 수 없어요."); return
        voter = valid_voter(body.get("voter"))
        ckey = actor_key(ip, voter)
        if not self._check_rate(ckey, "comment", 10, 600):
            self._error(429, "rate_limited", "댓글은 10분에 10개까지 쓸 수 있어요. 잠시 후 다시 시도해 주세요."); return
        dup = conn.execute(
            "SELECT id FROM med_comments WHERE ip_hash = ? AND body = ? AND created_at >= ?", (h, d["body"], utc_iso_before(300))
        ).fetchone()
        if dup:
            self._error(429, "duplicate", "같은 댓글을 짧게 반복 등록할 수 없어요."); return
        salt = secrets.token_hex(8)
        now = utc_now()
        cur = conn.execute(
            """INSERT INTO med_comments (post_id, body, author_nick, ip_prefix, ip_hash, password_hash, password_salt, is_hidden, is_seed, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)""",
            (pid, d["body"], d["nickname"], ip_prefix(ip), h, hash_password(d["password"], salt), salt, now, now),
        )
        cid = cur.lastrowid
        conn.commit()
        self._record_rate(ckey, "comment")
        row = conn.execute("SELECT * FROM med_comments WHERE id = ?", (cid,)).fetchone()
        self._send_json(201, {"ok": True, "comment": comment_json(row), "message": "댓글을 등록했어요."})

    def _delete_own_comment(self, cid: int, body: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        row = conn.execute("SELECT * FROM med_comments WHERE id = ?", (cid,)).fetchone()
        if not row:
            self._error(404, "not_found", "댓글을 찾을 수 없어요."); return
        if not password_matches(row, body.get("password")):
            self._error(403, "invalid_password", "비밀번호가 일치하지 않아요."); return
        conn.execute("DELETE FROM med_reports WHERE target_type = 'comment' AND target_id = ?", (cid,))
        conn.execute("DELETE FROM med_comments WHERE id = ?", (cid,))
        conn.commit()
        self._send_json(200, {"ok": True, "id": cid, "deleted": True, "message": "댓글을 삭제했어요."})

    # ── 관리자 ──
    def _handle_admin(self, method: str, path: str, qs: dict):
        srv: MedNoteServer = self.server  # type: ignore
        if method == "POST" and path == "/api/admin/login":
            if not admin_configured(srv.admin_password):
                self._error(503, "admin_not_configured", "관리자 비밀번호가 아직 설정되지 않았어요."); return
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            pw = body.get("password") if isinstance(body.get("password"), str) else ""
            if not pw or not hmac.compare_digest(hashlib.sha256(("admin-pass:" + pw).encode()).digest(), hashlib.sha256(("admin-pass:" + srv.admin_password).encode()).digest()):
                self._error(401, "invalid_credentials", "비밀번호가 올바르지 않아요."); return
            token = create_admin_token(srv.admin_password)
            self._send_json(200, {"ok": True, "authenticated": True, "expiresIn": ADMIN_SESSION_TTL},
                            {"Set-Cookie": f"{ADMIN_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={ADMIN_SESSION_TTL}"})
            return
        if method == "POST" and path == "/api/admin/logout":
            self._send_json(200, {"ok": True, "message": "로그아웃했어요."},
                            {"Set-Cookie": f"{ADMIN_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})
            return
        if not admin_configured(srv.admin_password):
            self._error(503, "admin_not_configured", "관리자 비밀번호가 아직 설정되지 않았어요."); return
        if method == "GET" and path == "/api/admin/me":
            self._send_json(200, {"ok": True, "authenticated": self._admin_authed()})
            return
        if not self._admin_authed():
            self._error(401, "unauthorized", "관리자 로그인이 필요해요."); return
        conn = srv.conn
        if method == "GET" and path == "/api/admin/overview":
            self._admin_overview(); return
        if method == "GET" and path == "/api/admin/posts":
            self._admin_posts(qs); return
        if method == "GET" and path == "/api/admin/comments":
            self._admin_comments(qs); return
        if method == "GET" and path == "/api/admin/reports":
            self._admin_reports(qs); return
        if method == "GET" and path == "/api/admin/blocks":
            rows = conn.execute("SELECT * FROM med_blocks ORDER BY created_at DESC LIMIT 200").fetchall()
            self._send_json(200, {"ok": True, "blocks": [{"ipHash": r["ip_hash"], "ipPrefix": r["ip_prefix"] or "", "reason": r["reason"] or "", "createdAt": r["created_at"]} for r in rows]})
            return
        if method == "POST" and path == "/api/admin/blocks":
            body = self._read_json()
            if body is None:
                self._error(400, "invalid_json", "요청 형식이 올바르지 않아요."); return
            target_hash = body.get("ipHash").strip().lower() if isinstance(body.get("ipHash"), str) else ""
            prefix = body.get("ipPrefix").strip()[:32] if isinstance(body.get("ipPrefix"), str) else ""
            if not target_hash and (body.get("postId") or body.get("commentId")):
                if body.get("postId"):
                    r = conn.execute("SELECT ip_hash, ip_prefix FROM med_posts WHERE id = ?", (int(body["postId"]),)).fetchone()
                else:
                    r = conn.execute("SELECT ip_hash, ip_prefix FROM med_comments WHERE id = ?", (int(body["commentId"]),)).fetchone()
                if r:
                    target_hash = (r["ip_hash"] or "").lower(); prefix = r["ip_prefix"] or prefix
            if not re.fullmatch(r"[a-f0-9]{6,64}", target_hash):
                self._error(400, "validation", "차단할 IP 해시가 필요해요."); return
            reason = body.get("reason").strip()[:120] if isinstance(body.get("reason"), str) else ""
            conn.execute("INSERT INTO med_blocks (ip_hash, ip_prefix, reason, created_at) VALUES (?, ?, ?, ?) ON CONFLICT(ip_hash) DO UPDATE SET reason = excluded.reason",
                         (target_hash, prefix, reason, utc_now()))
            conn.commit()
            self._send_json(201, {"ok": True, "ipHash": target_hash, "message": "IP 해시를 차단했어요."})
            return
        m = re.fullmatch(r"/api/admin/blocks/([a-fA-F0-9]{6,64})", path)
        if m and method == "DELETE":
            h = m.group(1).lower()
            conn.execute("DELETE FROM med_blocks WHERE ip_hash = ?", (h,))
            conn.commit()
            self._send_json(200, {"ok": True, "ipHash": h, "message": "차단을 해제했어요."}); return
        m = re.fullmatch(r"/api/admin/posts/(\d+)/(hide|restore)", path)
        if m and method == "POST":
            pid = int(m.group(1))
            if not conn.execute("SELECT id FROM med_posts WHERE id = ?", (pid,)).fetchone():
                self._error(404, "not_found", "기록을 찾을 수 없어요."); return
            if m.group(2) == "hide":
                conn.execute("UPDATE med_posts SET is_hidden = 1, updated_at = ? WHERE id = ?", (utc_now(), pid))
                conn.commit()
                self._send_json(200, {"ok": True, "id": pid, "isHidden": True, "message": "기록을 가렸어요."}); return
            conn.execute("UPDATE med_posts SET is_hidden = 0, updated_at = ? WHERE id = ?", (utc_now(), pid))
            conn.execute("UPDATE med_reports SET status = 'resolved' WHERE target_type = 'post' AND target_id = ? AND status = 'open'", (pid,))
            conn.commit()
            self._send_json(200, {"ok": True, "id": pid, "isHidden": False, "message": "기록을 다시 공개했어요."}); return
        m = re.fullmatch(r"/api/admin/posts/(\d+)", path)
        if m and method == "DELETE":
            pid = int(m.group(1))
            if not conn.execute("SELECT id FROM med_posts WHERE id = ?", (pid,)).fetchone():
                self._error(404, "not_found", "기록을 찾을 수 없어요."); return
            conn.execute("DELETE FROM med_reports WHERE target_type = 'comment' AND target_id IN (SELECT id FROM med_comments WHERE post_id = ?)", (pid,))
            conn.execute("DELETE FROM med_reports WHERE target_type = 'post' AND target_id = ?", (pid,))
            conn.execute("DELETE FROM med_reactions WHERE post_id = ?", (pid,))
            conn.execute("DELETE FROM med_comments WHERE post_id = ?", (pid,))
            conn.execute("DELETE FROM med_posts WHERE id = ?", (pid,))
            conn.commit()
            self._send_json(200, {"ok": True, "id": pid, "deleted": True, "message": "기록을 삭제했어요."}); return
        m = re.fullmatch(r"/api/admin/comments/(\d+)/(hide|restore)", path)
        if m and method == "POST":
            cid = int(m.group(1))
            if not conn.execute("SELECT id FROM med_comments WHERE id = ?", (cid,)).fetchone():
                self._error(404, "not_found", "댓글을 찾을 수 없어요."); return
            hidden = m.group(2) == "hide"
            conn.execute("UPDATE med_comments SET is_hidden = ?, updated_at = ? WHERE id = ?", (1 if hidden else 0, utc_now(), cid))
            if not hidden:
                conn.execute("UPDATE med_reports SET status = 'resolved' WHERE target_type = 'comment' AND target_id = ? AND status = 'open'", (cid,))
            conn.commit()
            self._send_json(200, {"ok": True, "id": cid, "isHidden": hidden, "message": "댓글을 가렸어요." if hidden else "댓글을 다시 공개했어요."}); return
        m = re.fullmatch(r"/api/admin/comments/(\d+)", path)
        if m and method == "DELETE":
            cid = int(m.group(1))
            if not conn.execute("SELECT id FROM med_comments WHERE id = ?", (cid,)).fetchone():
                self._error(404, "not_found", "댓글을 찾을 수 없어요."); return
            conn.execute("DELETE FROM med_reports WHERE target_type = 'comment' AND target_id = ?", (cid,))
            conn.execute("DELETE FROM med_comments WHERE id = ?", (cid,))
            conn.commit()
            self._send_json(200, {"ok": True, "id": cid, "deleted": True, "message": "댓글을 삭제했어요."}); return
        m = re.fullmatch(r"/api/admin/reports/(\d+)/(resolve|dismiss)", path)
        if m and method == "POST":
            rid = int(m.group(1))
            r = conn.execute("SELECT * FROM med_reports WHERE id = ?", (rid,)).fetchone()
            if not r:
                self._error(404, "not_found", "신고를 찾을 수 없어요."); return
            conn.execute("UPDATE med_reports SET status = 'resolved' WHERE id = ?", (rid,))
            if m.group(2) == "dismiss":
                remain = int(conn.execute(
                    "SELECT COUNT(*) AS n FROM med_reports WHERE target_type = ? AND target_id = ? AND status = 'open'",
                    (r["target_type"], r["target_id"]),
                ).fetchone()["n"])
                if remain == 0:
                    table = "med_posts" if r["target_type"] == "post" else "med_comments"
                    conn.execute(f"UPDATE {table} SET is_hidden = 0, updated_at = ? WHERE id = ?", (utc_now(), r["target_id"]))
                conn.commit()
                self._send_json(200, {"ok": True, "id": rid, "status": "resolved", "dismissed": True, "message": "신고를 기각했어요."}); return
            conn.commit()
            self._send_json(200, {"ok": True, "id": rid, "status": "resolved", "dismissed": False, "message": "신고를 처리 완료했어요."}); return
        self._error(404, "not_found", "없는 관리자 API 주소예요.")

    def _admin_overview(self):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        def one(sql, params=()):
            row = conn.execute(sql, params).fetchone()
            return int(row[0] or 0)
        totals = {
            "posts": one("SELECT COUNT(*) FROM med_posts WHERE is_hidden = 0"),
            "comments": one("SELECT COUNT(*) FROM med_comments WHERE is_hidden = 0"),
            "views": one("SELECT COALESCE(SUM(views), 0) FROM med_posts"),
            "helpful": one("SELECT COUNT(*) FROM med_reactions"),
            "hiddenPosts": one("SELECT COUNT(*) FROM med_posts WHERE is_hidden = 1"),
            "hiddenComments": one("SELECT COUNT(*) FROM med_comments WHERE is_hidden = 1"),
            "openReports": one("SELECT COUNT(*) FROM med_reports WHERE status = 'open'"),
            "blockedIps": one("SELECT COUNT(*) FROM med_blocks"),
        }
        base_ms = int(time.time() * 1000)
        days = [kst_day_key(base_ms - i * 86400 * 1000) for i in range(13, -1, -1)]
        since_iso = utc_iso(base_ms - 14 * 86400 * 1000)
        daily_map = {d: {"day": d, "posts": 0, "comments": 0, "views": 0} for d in days}
        for r in conn.execute("SELECT created_at FROM med_posts WHERE created_at >= ? AND is_seed = 0", (since_iso,)).fetchall():
            d = kst_day_key_of(r["created_at"])
            if d in daily_map:
                daily_map[d]["posts"] += 1
        for r in conn.execute("SELECT created_at FROM med_comments WHERE created_at >= ? AND is_seed = 0", (since_iso,)).fetchall():
            d = kst_day_key_of(r["created_at"])
            if d in daily_map:
                daily_map[d]["comments"] += 1
        for r in conn.execute("SELECT day, views FROM med_views_daily WHERE day >= ?", (days[0],)).fetchall():
            if r["day"] in daily_map:
                daily_map[r["day"]]["views"] = int(r["views"] or 0)
        top_rows = conn.execute(f"{POST_AGG} WHERE p.is_hidden = 0 ORDER BY p.views DESC, p.id DESC LIMIT 5").fetchall()
        stats = compute_stats(conn)
        self._send_json(200, {"ok": True, "stats": {
            "totals": totals,
            "daily": [daily_map[d] for d in days],
            "topPosts": [{"id": int(r["id"]), "symptom": r["symptom"], "dept": r["dept"], "cost": int(r["cost"] or 0),
                          "views": int(r["views"] or 0), "helpfulCount": int(r["helpful_count"] or 0), "commentCount": int(r["comment_count"] or 0)} for r in top_rows],
            "byDept": stats["byDept"],
        }})

    def _admin_posts(self, qs: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        status = (qs.get("status") or ["all"])[0].strip()
        q = normalize_query((qs.get("q") or [""])[0])
        where = []
        params: list = []
        if status == "hidden":
            where.append("p.is_hidden = 1")
        elif status == "seed":
            where.append("p.is_seed = 1")
        elif status == "reported":
            where.append("(SELECT COUNT(*) FROM med_reports r WHERE r.target_type = 'post' AND r.target_id = p.id AND r.status = 'open') > 0")
        if q:
            like = f"%{like_escape(q)}%"
            where.append("(p.symptom LIKE ? ESCAPE '\\' OR p.treatment LIKE ? ESCAPE '\\' OR p.memo LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])
        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        rows = conn.execute(
            f"""SELECT p.*,
                  (SELECT COUNT(*) FROM med_reactions r WHERE r.post_id = p.id) AS helpful_count,
                  (SELECT COUNT(*) FROM med_comments c WHERE c.post_id = p.id AND c.is_hidden = 0) AS comment_count,
                  (SELECT COUNT(*) FROM med_reports r WHERE r.target_type = 'post' AND r.target_id = p.id AND r.status = 'open') AS open_report_count
                FROM med_posts p{where_sql} ORDER BY p.created_at DESC, p.id DESC LIMIT 120""",
            params,
        ).fetchall()
        out = []
        for row in rows:
            out.append({
                "id": int(row["id"]), "region": row["region"], "regionLabel": region_label(row["region"]),
                "dept": row["dept"], "deptLabel": dept_label(row["dept"]), "symptom": row["symptom"], "treatment": row["treatment"],
                "cost": int(row["cost"] or 0), "costType": row["cost_type"], "costTypeLabel": cost_type_label(row["cost_type"]),
                "insurance": row["insurance"], "insuranceLabel": insurance_label(row["insurance"]), "memo": row["memo"] or "",
                "authorNick": row["author_nick"] or DEFAULT_NICK, "ipPrefix": row["ip_prefix"] or "", "ipHash": row["ip_hash"] or "",
                "views": int(row["views"] or 0), "helpfulCount": int(row["helpful_count"] or 0), "commentCount": int(row["comment_count"] or 0),
                "reportCount": int(row["open_report_count"] or 0), "isHidden": int(row["is_hidden"]) == 1, "isSeed": int(row["is_seed"]) == 1,
                "createdAt": row["created_at"],
            })
        self._send_json(200, {"ok": True, "posts": out})

    def _admin_comments(self, qs: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        status = (qs.get("status") or ["all"])[0].strip()
        where = " WHERE c.is_hidden = 1" if status == "hidden" else ""
        rows = conn.execute(
            f"""SELECT c.*, p.symptom AS post_symptom,
                  (SELECT COUNT(*) FROM med_reports r WHERE r.target_type = 'comment' AND r.target_id = c.id AND r.status = 'open') AS open_report_count
                FROM med_comments c LEFT JOIN med_posts p ON p.id = c.post_id{where} ORDER BY c.created_at DESC, c.id DESC LIMIT 120"""
        ).fetchall()
        out = [{
            "id": int(r["id"]), "postId": int(r["post_id"]), "postSymptom": r["post_symptom"] or "", "body": r["body"],
            "authorNick": r["author_nick"] or DEFAULT_NICK, "ipPrefix": r["ip_prefix"] or "", "ipHash": r["ip_hash"] or "",
            "reportCount": int(r["open_report_count"] or 0), "isHidden": int(r["is_hidden"]) == 1, "isSeed": int(r["is_seed"]) == 1,
            "createdAt": r["created_at"],
        } for r in rows]
        self._send_json(200, {"ok": True, "comments": out})

    def _admin_reports(self, qs: dict):
        srv: MedNoteServer = self.server  # type: ignore
        conn = srv.conn
        status = (qs.get("status") or ["open"])[0].strip()
        where = "" if status == "all" else " WHERE r.status = 'open'"
        rows = conn.execute(f"SELECT r.* FROM med_reports r{where} ORDER BY r.created_at DESC, r.id DESC LIMIT 120").fetchall()
        out = []
        for r in rows:
            preview = ""; target_hidden = False; author_nick = ""; prefix = ""; ihash = ""
            if r["target_type"] == "post":
                t = conn.execute("SELECT symptom, is_hidden, author_nick, ip_prefix, ip_hash FROM med_posts WHERE id = ?", (r["target_id"],)).fetchone()
                if t:
                    preview = t["symptom"]; target_hidden = int(t["is_hidden"]) == 1; author_nick = t["author_nick"] or ""; prefix = t["ip_prefix"] or ""; ihash = t["ip_hash"] or ""
            else:
                t = conn.execute("SELECT body, is_hidden, author_nick, ip_prefix, ip_hash FROM med_comments WHERE id = ?", (r["target_id"],)).fetchone()
                if t:
                    preview = make_excerpt(t["body"], 60); target_hidden = int(t["is_hidden"]) == 1; author_nick = t["author_nick"] or ""; prefix = t["ip_prefix"] or ""; ihash = t["ip_hash"] or ""
            cnt = int(conn.execute("SELECT COUNT(*) AS n FROM med_reports WHERE target_type = ? AND target_id = ? AND status = 'open'", (r["target_type"], r["target_id"])).fetchone()["n"])
            out.append({
                "id": int(r["id"]), "targetType": r["target_type"], "targetId": int(r["target_id"]), "reason": r["reason"],
                "reasonLabel": REPORT_REASONS.get(r["reason"], r["reason"]), "detail": r["detail"] or "", "status": r["status"],
                "createdAt": r["created_at"], "preview": preview, "targetHidden": target_hidden, "authorNick": author_nick,
                "ipPrefix": prefix, "ipHash": ihash, "targetReportCount": cnt,
            })
        self._send_json(200, {"ok": True, "reports": out})


def create_server(port: int = 0, db_path: pathlib.Path | str | None = None, admin_password: str = "med-local-admin-password-1",
                  with_seed: bool = True, fresh: bool = True) -> MedNoteServer:
    if db_path is None:
        db_path = DEFAULT_DB
    return MedNoteServer(("127.0.0.1", port), Handler, pathlib.Path(db_path), admin_password, with_seed=with_seed, fresh=fresh)


def main() -> None:
    parser = argparse.ArgumentParser(description="병원비노트 로컬 서버")
    parser.add_argument("--port", type=int, default=8796)
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--admin-password", default="med-local-admin-password-1")
    parser.add_argument("--no-seed", action="store_true")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    srv = create_server(args.port, args.db, args.admin_password, with_seed=not args.no_seed, fresh=not args.keep)
    print(f"🏥 병원비노트 local server: {srv.base_url}  (db={args.db}, admin password={args.admin_password})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
