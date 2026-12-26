// 🏥 병원비노트 — 익명 병원비·치료 정보 공유 · Cloudflare Pages Functions API (D1)
// 라우트: /api/*  (functions/api/[[path]].js)
// 로컬 검증은 local_server.py(SQLite)의 동일 계약 구현으로 수행한다.
//
// D1은 계정 슬롯(10개)이 가득 차 있어 kw-analyzer-db 안에 med_ 프리픽스 테이블로 저장한다.
// 비밀 값: env.MED_ADMIN_PASSWORD (관리자 비밀번호)
// 원칙: 병원명·원장명·주소·전화번호·링크는 서버와 클라이언트 양쪽에서 차단하고, 저장·표시하지 않는다.

const SITE_URL = 'https://med.1yeol.com';
const SITE_NAME = '병원비노트';
const ADSENSE_CLIENT = 'ca-pub-3132562341790872';
// 애드센스 슬롯 — med.1yeol.com 전용 3개 (2026-12-26 발급: 상단 디스플레이 · 중간 인아티클 · 하단 디스플레이)
const ADSENSE_SLOTS = { top: '9499928838', mid: '3639071371', bottom: '4056030467' };
const ADSENSE_ENABLED = true;

const REGIONS = {
  seoul: '서울', gyeonggi: '경기', incheon: '인천', busan: '부산', daegu: '대구', gwangju: '광주',
  daejeon: '대전', ulsan: '울산', sejong: '세종', gangwon: '강원', chungbuk: '충북', chungnam: '충남',
  jeonbuk: '전북', jeonnam: '전남', gyeongbuk: '경북', gyeongnam: '경남', jeju: '제주',
};
const REGION_KEYS = Object.keys(REGIONS);

const DEPTS = {
  internal: { emoji: '🩺', label: '내과' },
  ent: { emoji: '👂', label: '이비인후과' },
  ortho: { emoji: '🦴', label: '정형외과' },
  dental: { emoji: '🦷', label: '치과' },
  derma: { emoji: '🧴', label: '피부과' },
  ophth: { emoji: '👁️', label: '안과' },
  obgyn: { emoji: '🤰', label: '산부인과' },
  uro: { emoji: '💧', label: '비뇨의학과' },
  hanui: { emoji: '🌿', label: '한의원' },
  er: { emoji: '🚑', label: '응급실' },
  other: { emoji: '🏥', label: '기타' },
};
const DEPT_KEYS = Object.keys(DEPTS);

const COST_TYPES = { covered: '급여', noncovered: '비급여', mixed: '혼합' };
const COST_TYPE_KEYS = Object.keys(COST_TYPES);
const INSURANCE = { claimed: '실손 청구함', not_claimed: '실손 미청구', none: '실손 미가입' };
const INSURANCE_KEYS = Object.keys(INSURANCE);
const REPORT_REASONS = {
  hospital_info: '병원·의사 특정',
  false_info: '허위·과장 비용',
  abuse: '욕설·비방',
  spam: '광고·스팸',
  other: '기타',
};
const REPORT_REASON_KEYS = Object.keys(REPORT_REASONS);

const REPORT_BLIND_THRESHOLD = 3;
const PAGE_SIZE = 20;
const SEARCH_MAX_LEN = 40;
const SYMPTOM_MAX = 50;
const SYMPTOM_MIN = 2;
const TREATMENT_MAX = 300;
const TREATMENT_MIN = 5;
const MEMO_MAX = 400;
const COMMENT_MAX = 300;
const NICK_MAX = 12;
const DEFAULT_NICK = '익명';
const RESERVED_NICKS = ['병원비노트', '병원비노트지기', '관리자', '운영자', 'admin'];
const COST_MIN = 0;
const COST_MAX = 100000000;
const PASSWORD_RE = /^\d{4}$/;
const VOTER_RE = /^[A-Za-z0-9_-]{8,64}$/;
const ADMIN_COOKIE = 'med_admin';
const ADMIN_SESSION_TTL = 60 * 60 * 12; // 12시간

const DISCLAIMER = '이곳의 기록은 참고용 비용·치료 경험 공유이며 의학적 진단이나 처방을 대신하지 않습니다.';
const PRIVACY_NOTICE = '병원명·원장명·정확한 위치는 쓰지 말아 주세요. 단순 비용·치료 정보만 나눠요.';

// ───────────────────────────── 금지 패턴 (병원 특정·개인정보) ─────────────────────────────

const HANGUL = '\\uAC00-\\uD7A3';
const HOSPITAL_SUFFIXES = [
  '정신건강의학과', '마취통증의학과', '응급의료센터', '요양병원', '성형외과', '가정의학과', '재활의학과',
  '이비인후과', '산부인과', '비뇨의학과', '비뇨기과', '신경외과', '흉부외과', '영상의학과', '한의원', '의료원',
  '클리닉', '피부과', '정형외과', '소아과', '병원', '의원', '약국', '치과', '안과', '내과',
].sort((a, b) => b.length - a.length);
const HOSPITAL_RE = new RegExp('([A-Za-z0-9' + HANGUL + ']+?)(' + HOSPITAL_SUFFIXES.join('|') + ')', 'g');
const GENERIC_HOSPITAL_PREFIXES = [
  '우리동네', '우리', '동네', '집앞', '집근처', '근처', '인근', '주변', '회사근처', '회사', '아파트',
  '유명한', '유명', '일반', '종합', '상급종합', '대학', '대학교', '개인', '단골', '공공', '지역', '야간',
  '주말', '시내', '가까운', '아무', '어떤', '그', '이', '저', '한', '첫', '집', '1차', '2차', '3차',
];
const HOSPITAL_EN_RE = /(hospital|clinic|medical\s+cent(?:er|re))/i;

const SURNAMES = '김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용';
const DOCTOR_RE = new RegExp('(?:^|[^' + HANGUL + '])[' + SURNAMES + '][' + HANGUL + ']{0,2}\\s?(?:원장|원장님|선생님|교수|교수님)', 'g');

const ROAD_RE = new RegExp('([' + HANGUL + ']{1,10}(?:대로|로|길))\\s?(\\d{1,4})(?:-(\\d{1,4}))?', 'g');
const ROAD_STOP = ['무료로', '유료로', '따로', '서로', '바로', '제대로', '그대로', '새로', '대로', '혼자로', '먼길'];
const ROAD_UNIT_RE = /^\s*(?:만|천|백|십)?\s*(?:원|회|분|시간|초|일|주|개월|년|명|개|층|km|m|ml|mg|%|프로|쪽|장|바늘|군데|정도|가량|대)/;
const JIBEON_HYPHEN_RE = new RegExp('([' + HANGUL + ']{1,6}(?:동|읍|면))\\s?(\\d{1,4}-\\d{1,4})', 'g');
const JIBEON_BUNJI_RE = new RegExp('([' + HANGUL + ']{1,6}(?:동|읍|면))\\s?(\\d{1,4})\\s?번지', 'g');
const JIBEON_STOP = ['운동', '행동', '활동', '변동', '이동', '감동', '노동', '공동', '자동', '수동', '진동', '유동', '제동', '부동', '합동'];

const CONTACT_PATTERNS = [
  /(01[016789]|02|0[3-6]\d|070|080)[-.\s]?\d{3,4}[-.\s]?\d{4}/,
  /\b0\d{8,10}\b/,
  /\b1[5-8]\d{2}[-.\s]\d{4}\b/,
  /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/,
  /https?:\/\//i,
  /www\./i,
  /\b[a-z0-9-]{2,}\.(com|net|org|co\.kr|kr|io|me|app|link|shop|site|biz|info|xyz)(\/|\b)/i,
  /\b\d{6}[- ]?\d{7}\b/,
];

// 금칙어 — 불법 사금융 · 도박 · 성인 · 스팸 유도 · 욕설
const BAD_WORDS = [
  '무직자대출', '신용불량자대출', '당일대출', '선불수수료', '무담보대출', '소액결제현금화',
  '휴대폰소액결제', '상품권현금화', '리볼빙현금화', '저신용대출', '일수대출',
  '토토사이트', '토토', '바카라', '카지노', '먹튀', '스포츠토토', '온라인카지노', '슬롯머신',
  '성인광고', '출장안마', '키스방', '룸싸롱', '조건만남', '비아그라', '오피사이트', '오피가이드',
  '텔레그램', '카톡문의', '카카오톡문의', '오픈채팅', '수익보장', '재택알바',
  '시발', '씨발', '병신', '개새끼',
];
const BAD_PATTERNS = [
  /t\.me\//i,
  /telegram\.me\//i,
  /open\.kakao\.com/i,
  /kakaoopen/i,
  /bit\.ly\/|tinyurl\.com|goo\.gl\/|cutt\.ly\/|linktr\.ee\//i,
  /(카톡|카카오톡|텔레그램|오픈채팅|위챗|라인)\s*(문의|주소|아이디|추가|입장)/i,
  /(\S)\1{14,}/,
];

const JSON_HEADERS = {
  'Content-Type': 'application/json; charset=utf-8',
  'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
};

const POST_AGG = `
SELECT p.*,
  (SELECT COUNT(*) FROM med_reactions r WHERE r.post_id = p.id) AS helpful_count,
  (SELECT COUNT(*) FROM med_comments c WHERE c.post_id = p.id AND c.is_hidden = 0) AS comment_count
FROM med_posts p
`;

// ───────────────────────────── 기본 유틸 ─────────────────────────────

function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });
}

function jsonError(status, code, message, extra = {}) {
  return json({ ok: false, error: code, message, ...extra }, status);
}

function utcNow() {
  return new Date().toISOString();
}

function utcIsoBefore(seconds) {
  return new Date(Date.now() - seconds * 1000).toISOString();
}

function kstDayKey(tsMs = Date.now()) {
  return new Date(tsMs + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

function kstDayKeyOf(iso) {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return '';
  return kstDayKey(ms);
}

function commaDigits(n) {
  const num = Math.trunc(Number(n) || 0);
  const neg = num < 0;
  const parts = String(Math.abs(num)).split('');
  let out = '';
  for (let i = 0; i < parts.length; i += 1) {
    if (i > 0 && (parts.length - i) % 3 === 0) out += ',';
    out += parts[i];
  }
  return (neg ? '-' : '') + out;
}

function normalizeQuery(value) {
  if (typeof value !== 'string') return '';
  return value.replace(/\s+/g, ' ').trim().slice(0, SEARCH_MAX_LEN);
}

function likeEscape(text) {
  return text.replace(/[\\%_]/g, '\\$&');
}

function regionLabel(key) {
  return REGIONS[key] || key;
}

function deptLabel(key) {
  return DEPTS[key] ? `${DEPTS[key].emoji} ${DEPTS[key].label}` : key;
}

function deptEmoji(key) {
  return DEPTS[key] ? DEPTS[key].emoji : '🏥';
}

function costTypeLabel(key) {
  return COST_TYPES[key] || key;
}

function insuranceLabel(key) {
  return INSURANCE[key] || key;
}

function makeExcerpt(text, maxLen = 70) {
  const flat = String(text || '').replace(/\s+/g, ' ').trim();
  if (flat.length <= maxLen) return flat;
  return flat.slice(0, maxLen).trimEnd() + '…';
}

function cleanLine(value, maxLen, minLen = 0) {
  if (typeof value !== 'string') return null;
  const text = value.replace(/\s+/g, ' ').trim();
  if (text.length < minLen || text.length > maxLen) return null;
  return text;
}

function cleanMemo(value, maxLen, minLen = 0) {
  if (typeof value !== 'string') return null;
  let text = value.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  text = text.split('\n').map((line) => line.replace(/[ \t]+/g, ' ').trim()).join('\n');
  text = text.replace(/\n{3,}/g, '\n\n').trim();
  if (text.length < minLen || text.length > maxLen) return null;
  return text;
}

function stripDeptSuffix(prefix) {
  let p = prefix;
  let changed = true;
  while (changed && p) {
    changed = false;
    for (const suffix of HOSPITAL_SUFFIXES) {
      if (p.length >= suffix.length && p.endsWith(suffix)) {
        p = p.slice(0, p.length - suffix.length);
        changed = true;
        break;
      }
    }
  }
  return p;
}

function hasHospitalName(text) {
  HOSPITAL_RE.lastIndex = 0;
  let m;
  while ((m = HOSPITAL_RE.exec(text)) !== null) {
    const prefix = stripDeptSuffix(m[1]);
    if (!prefix) continue;
    if (GENERIC_HOSPITAL_PREFIXES.includes(prefix)) continue;
    return true;
  }
  if (HOSPITAL_EN_RE.test(text)) return true;
  DOCTOR_RE.lastIndex = 0;
  if (DOCTOR_RE.test(text)) return true;
  return false;
}

function hasAddress(text) {
  ROAD_RE.lastIndex = 0;
  let m;
  while ((m = ROAD_RE.exec(text)) !== null) {
    const token = m[1];
    if (token.endsWith('으로') || token.endsWith('여로')) continue;
    if (ROAD_STOP.includes(token)) continue;
    const hasHyphen = m[3] !== undefined && m[3] !== '';
    if (!hasHyphen && ROAD_UNIT_RE.test(text.slice(m.index + m[0].length))) continue;
    return true;
  }
  JIBEON_HYPHEN_RE.lastIndex = 0;
  while ((m = JIBEON_HYPHEN_RE.exec(text)) !== null) {
    if (JIBEON_STOP.includes(m[1])) continue;
    return true;
  }
  JIBEON_BUNJI_RE.lastIndex = 0;
  while ((m = JIBEON_BUNJI_RE.exec(text)) !== null) {
    if (JIBEON_STOP.includes(m[1])) continue;
    return true;
  }
  return false;
}

function hasContact(text) {
  return CONTACT_PATTERNS.some((re) => re.test(text));
}

function hasBannedWord(text) {
  const lower = text.toLowerCase();
  return BAD_WORDS.some((word) => lower.includes(word.toLowerCase()));
}

function hasSpamPattern(text) {
  if (BAD_PATTERNS.some((re) => re.test(text))) return true;
  const links = text.match(/https?:\/\/[^\s]+/g) || [];
  return links.length >= 2;
}

// 분류: null(통과) | 'hospital_id' | 'address' | 'contact' | 'banned_word' | 'spam'
function classifyContent(...values) {
  const joined = values.filter((v) => typeof v === 'string' && v).join('\n');
  if (!joined) return null;
  if (hasHospitalName(joined)) return 'hospital_id';
  if (hasAddress(joined)) return 'address';
  if (hasContact(joined)) return 'contact';
  if (hasBannedWord(joined)) return 'banned_word';
  if (hasSpamPattern(joined)) return 'spam';
  return null;
}

function contentMessage(code) {
  if (code === 'hospital_id') return '병원명·원장명·약국명처럼 특정 병원을 알 수 있는 표현은 쓸 수 없어요. 진료과·지역·비용만 남겨 주세요.';
  if (code === 'address') return '상세 주소(도로명·번지·동 호수)는 쓸 수 없어요. 시·도까지만 골라 주세요.';
  if (code === 'contact') return '전화번호·이메일·링크·주민등록번호 같은 연락처는 쓸 수 없어요.';
  if (code === 'banned_word') return '광고·불법 금융·도박·성인·욕설 표현은 등록할 수 없어요.';
  return '도배·스팸(반복 문자·연락처·단축 링크)으로 보여 등록할 수 없어요.';
}

function parseCost(value) {
  if (typeof value === 'number') {
    if (!Number.isFinite(value) || !Number.isInteger(value)) return null;
    if (value < COST_MIN || value > COST_MAX) return null;
    return value;
  }
  if (typeof value !== 'string') return null;
  const cleaned = value.replace(/[,\s원₩]/g, '').trim();
  if (!/^\d{1,9}$/.test(cleaned)) return null;
  const n = parseInt(cleaned, 10);
  if (!Number.isFinite(n) || n < COST_MIN || n > COST_MAX) return null;
  return n;
}

function validVoter(value) {
  if (typeof value === 'string' && VOTER_RE.test(value.trim())) return value.trim();
  return null;
}

function clientIp(request) {
  const cf = request.headers.get('CF-Connecting-IP');
  if (cf && cf.trim()) return cf.trim();
  const xff = request.headers.get('X-Forwarded-For');
  if (xff && xff.trim()) return xff.split(',')[0].trim();
  return '127.0.0.1';
}

function ipPrefix(ip) {
  if (!ip) return '';
  if (ip.includes(':')) {
    const parts = ip.split(':').filter((p) => p !== '');
    return parts.slice(0, 2).join(':').toLowerCase();
  }
  const parts = ip.split('.');
  return parts.length >= 2 ? `${parts[0]}.${parts[1]}` : ip;
}

// ───────────────────────────── DB 헬퍼 ─────────────────────────────

async function dbAll(env, sql, params = []) {
  const stmt = env.DB.prepare(sql);
  const bound = params.length ? stmt.bind(...params) : stmt;
  const result = await bound.all();
  return result.results || [];
}

async function dbFirst(env, sql, params = []) {
  const stmt = env.DB.prepare(sql);
  const bound = params.length ? stmt.bind(...params) : stmt;
  return await bound.first();
}

async function dbRun(env, sql, params = []) {
  const stmt = env.DB.prepare(sql);
  const bound = params.length ? stmt.bind(...params) : stmt;
  return await bound.run();
}

function hexFromBytes(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

async function sha256Hex(text) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return hexFromBytes(new Uint8Array(digest));
}

async function hashPassword(password, salt) {
  return await sha256Hex(`${salt}:${password}`);
}

function randomSalt() {
  const bytes = crypto.getRandomValues(new Uint8Array(8));
  return hexFromBytes(bytes);
}

async function ipHash(ip) {
  return (await sha256Hex(`med-1yeol:${ip}`)).slice(0, 32);
}

async function actorKey(request, voter) {
  const ip = clientIp(request);
  const raw = `${ip}|${voter || '-'}`;
  return (await sha256Hex(raw)).slice(0, 32);
}

async function checkRate(env, key, action, limit, windowSec) {
  const row = await dbFirst(
    env,
    'SELECT COUNT(*) AS n FROM med_rate_events WHERE client_key = ? AND action = ? AND created_at >= ?',
    [key, action, utcIsoBefore(windowSec)],
  );
  return Number(row ? row.n : 0) < limit;
}

async function recordRate(env, key, action) {
  await dbRun(env, 'INSERT INTO med_rate_events (client_key, action, created_at) VALUES (?, ?, ?)', [key, action, utcNow()]);
  await dbRun(env, 'DELETE FROM med_rate_events WHERE created_at < ?', [utcIsoBefore(24 * 3600)]);
}

async function readBody(request) {
  try {
    const text = await request.text();
    if (!text) return { ok: true, data: {} };
    if (text.length > 30000) return { ok: false, response: jsonError(413, 'too_large', '요청이 너무 커요.') };
    const data = JSON.parse(text);
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      return { ok: false, response: jsonError(400, 'invalid_json', '요청 형식이 올바르지 않아요.') };
    }
    return { ok: true, data };
  } catch (err) {
    return { ok: false, response: jsonError(400, 'invalid_json', '요청 형식이 올바르지 않아요.') };
  }
}

// ───────────────────────────── 직렬화 ─────────────────────────────

function postCard(row) {
  const cost = Number(row.cost || 0);
  return {
    id: Number(row.id),
    region: row.region,
    regionLabel: regionLabel(row.region),
    dept: row.dept,
    deptLabel: deptLabel(row.dept),
    deptEmoji: deptEmoji(row.dept),
    symptom: row.symptom,
    treatmentExcerpt: makeExcerpt(row.treatment, 80),
    cost,
    costText: `${commaDigits(cost)}원`,
    costType: row.cost_type,
    costTypeLabel: costTypeLabel(row.cost_type),
    insurance: row.insurance,
    insuranceLabel: insuranceLabel(row.insurance),
    authorNick: row.author_nick || DEFAULT_NICK,
    views: Number(row.views || 0),
    helpfulCount: Number(row.helpful_count || 0),
    commentCount: Number(row.comment_count || 0),
    isSeed: Number(row.is_seed) === 1,
    createdAt: row.created_at,
  };
}

function postDetail(row) {
  return { ...postCard(row), treatment: row.treatment, memo: row.memo || '' };
}

function commentJson(row) {
  const hidden = Number(row.is_hidden) === 1;
  return {
    id: Number(row.id),
    postId: Number(row.post_id),
    body: hidden ? '' : row.body,
    authorNick: hidden ? '' : (row.author_nick || DEFAULT_NICK),
    isHidden: hidden,
    createdAt: row.created_at,
  };
}

// ───────────────────────────── 입력 검증 ─────────────────────────────

function validatePost(body) {
  const region = typeof body.region === 'string' ? body.region.trim() : '';
  if (!REGION_KEYS.includes(region)) return { code: 'validation', field: 'region', message: '지역(시·도)을 골라 주세요.' };
  const dept = typeof body.dept === 'string' ? body.dept.trim() : '';
  if (!DEPT_KEYS.includes(dept)) return { code: 'validation', field: 'dept', message: '진료과를 골라 주세요.' };
  const symptom = cleanLine(body.symptom, SYMPTOM_MAX, SYMPTOM_MIN);
  if (symptom === null) return { code: 'validation', field: 'symptom', message: `증상·진료명은 ${SYMPTOM_MIN}~${SYMPTOM_MAX}자로 적어 주세요.` };
  const treatment = cleanMemo(body.treatment, TREATMENT_MAX, TREATMENT_MIN);
  if (treatment === null) return { code: 'validation', field: 'treatment', message: `치료·처치 요약은 ${TREATMENT_MIN}~${TREATMENT_MAX}자로 적어 주세요.` };
  const cost = parseCost(body.cost);
  if (cost === null) return { code: 'validation', field: 'cost', message: `본인부담금은 ${commaDigits(COST_MIN)}~${commaDigits(COST_MAX)}원 사이의 숫자로 적어 주세요.` };
  const costType = typeof body.costType === 'string' ? body.costType.trim() : '';
  if (!COST_TYPE_KEYS.includes(costType)) return { code: 'validation', field: 'costType', message: '급여/비급여/혼합 중에서 골라 주세요.' };
  const insurance = typeof body.insurance === 'string' ? body.insurance.trim() : '';
  if (!INSURANCE_KEYS.includes(insurance)) return { code: 'validation', field: 'insurance', message: '실손보험 여부를 골라 주세요.' };
  let memo = '';
  if (body.memo !== undefined && body.memo !== null && String(body.memo).trim() !== '') {
    const cleanedMemo = cleanMemo(body.memo, MEMO_MAX, 1);
    if (cleanedMemo === null) return { code: 'validation', field: 'memo', message: `한줄 메모는 ${MEMO_MAX}자 이하로 적어 주세요.` };
    memo = cleanedMemo;
  }
  const rawNick = body.nickname === undefined || body.nickname === null ? '' : String(body.nickname).trim();
  let nickname = rawNick === '' ? DEFAULT_NICK : cleanLine(rawNick, NICK_MAX, 1);
  if (nickname === null) return { code: 'validation', field: 'nickname', message: `닉네임은 1~${NICK_MAX}자로 적어 주세요.` };
  if (RESERVED_NICKS.includes(nickname.toLowerCase()) || RESERVED_NICKS.includes(nickname)) {
    return { code: 'validation', field: 'nickname', message: '사용할 수 없는 닉네임이에요.' };
  }
  const password = typeof body.password === 'string' ? body.password.trim() : '';
  if (!PASSWORD_RE.test(password)) return { code: 'validation', field: 'password', message: '숫자 4자리 비밀번호를 입력해 주세요.' };
  const blocked = classifyContent(symptom, treatment, memo, rawNick);
  if (blocked) return { code: blocked, field: 'treatment', message: contentMessage(blocked) };
  return { code: 'ok', data: { region, dept, symptom, treatment, cost, costType, insurance, memo, nickname, password } };
}

function validateComment(body) {
  const text = cleanMemo(body.body, COMMENT_MAX, 1);
  if (text === null) return { code: 'validation', field: 'body', message: `댓글은 1~${COMMENT_MAX}자로 적어 주세요.` };
  const rawNick = body.nickname === undefined || body.nickname === null ? '' : String(body.nickname).trim();
  const nick = rawNick === '' ? DEFAULT_NICK : cleanLine(rawNick, NICK_MAX, 1);
  if (nick === null) return { code: 'validation', field: 'nickname', message: `닉네임은 1~${NICK_MAX}자로 적어 주세요.` };
  if (RESERVED_NICKS.includes(nick.toLowerCase()) || RESERVED_NICKS.includes(nick)) {
    return { code: 'validation', field: 'nickname', message: '사용할 수 없는 닉네임이에요.' };
  }
  const password = typeof body.password === 'string' ? body.password.trim() : '';
  if (!PASSWORD_RE.test(password)) return { code: 'validation', field: 'password', message: '숫자 4자리 비밀번호를 입력해 주세요.' };
  const blocked = classifyContent(text, rawNick);
  if (blocked) return { code: blocked, field: 'body', message: contentMessage(blocked) };
  return { code: 'ok', data: { body: text, nickname: nick, password } };
}

async function passwordMatches(row, password) {
  if (typeof password !== 'string' || !PASSWORD_RE.test(password)) return false;
  if (!row || row.password_hash === 'seed-account-disabled') return false;
  const hash = await hashPassword(password, row.password_salt);
  return hash === row.password_hash;
}

// ───────────────────────────── 통계 집계 ─────────────────────────────

async function computeStats(env) {
  const one = async (sql, params = []) => {
    const row = await dbFirst(env, sql, params);
    return row ? row : {};
  };
  const totalsRow = await one(
    `SELECT COUNT(*) AS posts,
       CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost, MIN(cost) AS min_cost, MAX(cost) AS max_cost,
       (SELECT COUNT(*) FROM med_comments c WHERE c.is_hidden = 0) AS comments,
       (SELECT COUNT(*) FROM med_reactions r) AS helpful
     FROM med_posts WHERE is_hidden = 0`,
  );
  const todayStartIso = new Date(`${kstDayKey()}T00:00:00+09:00`).toISOString();
  const todayRow = await one('SELECT COUNT(*) AS n FROM med_posts WHERE is_hidden = 0 AND created_at >= ?', [todayStartIso]);

  const deptRows = await dbAll(
    env,
    `SELECT dept, COUNT(*) AS n, CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost, MIN(cost) AS min_cost, MAX(cost) AS max_cost
     FROM med_posts WHERE is_hidden = 0 GROUP BY dept`,
  );
  const deptMap = {};
  deptRows.forEach((r) => { deptMap[r.dept] = r; });
  const byDept = DEPT_KEYS.map((key) => {
    const r = deptMap[key];
    const count = r ? Number(r.n) : 0;
    return {
      key, label: DEPTS[key].label, emoji: DEPTS[key].emoji, count,
      avg: count ? Number(r.avg_cost) : null,
      min: count ? Number(r.min_cost) : null,
      max: count ? Number(r.max_cost) : null,
    };
  }).sort((a, b) => b.count - a.count || DEPT_KEYS.indexOf(a.key) - DEPT_KEYS.indexOf(b.key));

  const regionRows = await dbAll(
    env,
    `SELECT region, COUNT(*) AS n, CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost
     FROM med_posts WHERE is_hidden = 0 GROUP BY region`,
  );
  const regionMap = {};
  regionRows.forEach((r) => { regionMap[r.region] = r; });
  const byRegion = REGION_KEYS.map((key) => ({
    key, label: REGIONS[key], count: regionMap[key] ? Number(regionMap[key].n) : 0,
    avg: regionMap[key] ? Number(regionMap[key].avg_cost) : null,
  })).filter((r) => r.count > 0).sort((a, b) => b.count - a.count || REGION_KEYS.indexOf(a.key) - REGION_KEYS.indexOf(b.key));

  const typeRows = await dbAll(
    env,
    `SELECT cost_type, COUNT(*) AS n, CAST(ROUND(AVG(cost)) AS INTEGER) AS avg_cost
     FROM med_posts WHERE is_hidden = 0 GROUP BY cost_type`,
  );
  const typeMap = {};
  typeRows.forEach((r) => { typeMap[r.cost_type] = r; });
  const byCostType = COST_TYPE_KEYS.map((key) => ({
    key, label: COST_TYPES[key], count: typeMap[key] ? Number(typeMap[key].n) : 0,
    avg: typeMap[key] ? Number(typeMap[key].avg_cost) : null,
  }));

  const posts = Number(totalsRow.posts || 0);
  return {
    totals: {
      posts,
      comments: Number(totalsRow.comments || 0),
      helpful: Number(totalsRow.helpful || 0),
      avgCost: posts ? Number(totalsRow.avg_cost) : null,
      minCost: posts ? Number(totalsRow.min_cost) : null,
      maxCost: posts ? Number(totalsRow.max_cost) : null,
      todayPosts: Number(todayRow.n || 0),
    },
    byDept,
    byRegion,
    byCostType,
  };
}

// ───────────────────────────── 글 목록/상세 ─────────────────────────────

function buildListWhere(url) {
  const dept = url.searchParams.get('dept') || '';
  const region = url.searchParams.get('region') || '';
  const costType = url.searchParams.get('costType') || '';
  const insurance = url.searchParams.get('insurance') || '';
  const q = normalizeQuery(url.searchParams.get('q') || '');
  const where = ['p.is_hidden = 0'];
  const params = [];
  if (dept && DEPT_KEYS.includes(dept)) { where.push('p.dept = ?'); params.push(dept); }
  if (region && REGION_KEYS.includes(region)) { where.push('p.region = ?'); params.push(region); }
  if (costType && COST_TYPE_KEYS.includes(costType)) { where.push('p.cost_type = ?'); params.push(costType); }
  if (insurance && INSURANCE_KEYS.includes(insurance)) { where.push('p.insurance = ?'); params.push(insurance); }
  if (q) {
    const like = `%${likeEscape(q)}%`;
    where.push("(p.symptom LIKE ? ESCAPE '\\' OR p.treatment LIKE ? ESCAPE '\\' OR p.memo LIKE ? ESCAPE '\\')");
    params.push(like, like, like);
  }
  return { whereSql: ` WHERE ${where.join(' AND ')}`, params, dept, region, costType, insurance, q };
}

async function listPosts(env, url) {
  const sortRaw = (url.searchParams.get('sort') || 'recent').trim();
  const sort = ['recent', 'cost_high', 'cost_low', 'helpful'].includes(sortRaw) ? sortRaw : 'recent';
  const pageRaw = parseInt(url.searchParams.get('page') || '1', 10);
  const page = Number.isFinite(pageRaw) && pageRaw > 0 ? pageRaw : 1;
  const { whereSql, params } = buildListWhere(url);
  const offset = (page - 1) * PAGE_SIZE;

  const countRow = await dbFirst(env, `SELECT COUNT(*) AS n FROM med_posts p${whereSql}`, params);
  const total = Number(countRow ? countRow.n : 0);

  let orderSql = 'p.created_at DESC, p.id DESC';
  if (sort === 'cost_high') orderSql = 'p.cost DESC, p.created_at DESC, p.id DESC';
  else if (sort === 'cost_low') orderSql = 'p.cost ASC, p.created_at DESC, p.id DESC';
  else if (sort === 'helpful') orderSql = 'helpful_count DESC, p.created_at DESC, p.id DESC';

  const rows = await dbAll(
    env,
    `${POST_AGG}${whereSql} ORDER BY ${orderSql} LIMIT ? OFFSET ?`,
    [...params, PAGE_SIZE, offset],
  );
  return json({
    ok: true, sort, page, pageSize: PAGE_SIZE, total,
    totalPages: Math.max(1, Math.ceil(total / PAGE_SIZE)),
    posts: rows.map(postCard),
  });
}

async function getPostDetail(env, id) {
  const row = await dbFirst(env, `${POST_AGG} WHERE p.id = ?`, [id]);
  if (!row) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  if (Number(row.is_hidden) === 1) return jsonError(404, 'hidden', '신고가 누적되어 가려진 기록이에요.');
  await dbRun(env, 'UPDATE med_posts SET views = views + 1 WHERE id = ?', [id]);
  const day = kstDayKey();
  await dbRun(
    env,
    'INSERT INTO med_views_daily (day, views) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET views = views + 1',
    [day],
  );
  row.views = Number(row.views || 0) + 1;
  const comments = await dbAll(
    env,
    'SELECT * FROM med_comments WHERE post_id = ? AND is_hidden = 0 ORDER BY created_at ASC, id ASC LIMIT 500',
    [id],
  );
  return json({ ok: true, post: postDetail(row), comments: comments.map(commentJson) });
}

// ───────────────────────────── 글 작성/삭제/공감/신고 ─────────────────────────────

async function createPost(request, env) {
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  const body = parsed.data;
  if (typeof body.website === 'string' && body.website.trim()) {
    return jsonError(400, 'spam', contentMessage('spam'));
  }
  const validated = validatePost(body);
  if (validated.code !== 'ok') {
    return jsonError(400, validated.code, validated.message, { fields: { [validated.field || 'treatment']: validated.message } });
  }
  const ip = clientIp(request);
  const hash = await ipHash(ip);
  const blocked = await dbFirst(env, 'SELECT ip_hash FROM med_blocks WHERE ip_hash = ?', [hash]);
  if (blocked) return jsonError(403, 'blocked', '이 네트워크에서는 기록을 남길 수 없어요.');

  const ckey = await actorKey(request, null);
  if (!(await checkRate(env, ckey, 'post', 5, 600))) {
    return jsonError(429, 'rate_limited', '기록은 10분에 5건까지 남길 수 있어요. 잠시 후 다시 시도해 주세요.');
  }
  const dup = await dbFirst(
    env,
    'SELECT id FROM med_posts WHERE ip_hash = ? AND symptom = ? AND treatment = ? AND cost = ? AND created_at >= ?',
    [hash, validated.data.symptom, validated.data.treatment, validated.data.cost, utcIsoBefore(300)],
  );
  if (dup) return jsonError(429, 'duplicate', '같은 기록을 짧게 반복 등록할 수 없어요.');

  const salt = randomSalt();
  const pwHash = await hashPassword(validated.data.password, salt);
  const now = utcNow();
  const d = validated.data;
  const result = await dbRun(
    env,
    'INSERT INTO med_posts (region, dept, symptom, treatment, cost, cost_type, insurance, memo, author_nick, ip_prefix, ip_hash, password_hash, password_salt, views, is_hidden, is_seed, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?)',
    [d.region, d.dept, d.symptom, d.treatment, d.cost, d.costType, d.insurance, d.memo, d.nickname, ipPrefix(ip), hash, pwHash, salt, now, now],
  );
  const pid = Number(result.meta && result.meta.last_row_id ? result.meta.last_row_id : result.last_row_id);
  await recordRate(env, ckey, 'post');
  const inserted = await dbFirst(env, `${POST_AGG} WHERE p.id = ?`, [pid]);
  return json({ ok: true, post: postDetail(inserted), message: '기록을 남겼어요. 고맙습니다!' }, 201);
}

async function verifyPostPassword(request, env, id) {
  const row = await dbFirst(env, 'SELECT * FROM med_posts WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  if (!(await passwordMatches(row, parsed.data.password))) return jsonError(403, 'invalid_password', '비밀번호가 일치하지 않아요.');
  return json({ ok: true, verified: true });
}

async function deleteRowsForPost(env, id) {
  await dbRun(env, "DELETE FROM med_reports WHERE target_type = 'comment' AND target_id IN (SELECT id FROM med_comments WHERE post_id = ?)", [id]);
  await dbRun(env, "DELETE FROM med_reports WHERE target_type = 'post' AND target_id = ?", [id]);
  await dbRun(env, 'DELETE FROM med_reactions WHERE post_id = ?', [id]);
  await dbRun(env, 'DELETE FROM med_comments WHERE post_id = ?', [id]);
  await dbRun(env, 'DELETE FROM med_posts WHERE id = ?', [id]);
}

async function deleteOwnPost(request, env, id) {
  const row = await dbFirst(env, 'SELECT * FROM med_posts WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  if (!(await passwordMatches(row, parsed.data.password))) return jsonError(403, 'invalid_password', '비밀번호가 일치하지 않아요.');
  await deleteRowsForPost(env, id);
  return json({ ok: true, id, deleted: true, message: '기록을 삭제했어요.' });
}

async function helpfulPost(request, env, postId) {
  const row = await dbFirst(env, 'SELECT id, is_hidden FROM med_posts WHERE id = ?', [postId]);
  if (!row) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  if (Number(row.is_hidden) === 1) return jsonError(404, 'hidden', '가려진 기록에는 공감할 수 없어요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  const voter = validVoter(parsed.data.voter);
  const ckey = await actorKey(request, voter);
  if (!(await checkRate(env, ckey, 'helpful', 60, 600))) return jsonError(429, 'rate_limited', '잠시 후 다시 시도해 주세요.');
  const existing = await dbFirst(env, 'SELECT id FROM med_reactions WHERE post_id = ? AND reactor_key = ?', [postId, ckey]);
  let myHelpful = false;
  if (existing) {
    await dbRun(env, 'DELETE FROM med_reactions WHERE id = ?', [existing.id]);
    myHelpful = false;
  } else {
    await dbRun(env, 'INSERT INTO med_reactions (post_id, reactor_key, created_at) VALUES (?, ?, ?)', [postId, ckey, utcNow()]);
    myHelpful = true;
  }
  await recordRate(env, ckey, 'helpful');
  const cnt = await dbFirst(env, 'SELECT COUNT(*) AS n FROM med_reactions WHERE post_id = ?', [postId]);
  return json({ ok: true, postId, helpfulCount: Number(cnt ? cnt.n : 0), myHelpful, message: myHelpful ? '도움됐어요를 눌렀어요.' : '도움됐어요를 취소했어요.' });
}

async function reportTarget(request, env, targetType, id) {
  const table = targetType === 'post' ? 'med_posts' : 'med_comments';
  const row = await dbFirst(env, `SELECT * FROM ${table} WHERE id = ?`, [id]);
  if (!row) return jsonError(404, 'not_found', targetType === 'post' ? '기록을 찾을 수 없어요.' : '댓글을 찾을 수 없어요.');
  if (Number(row.is_hidden) === 1) return jsonError(409, 'already_hidden', '이미 가려진 기록·댓글이에요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  const body = parsed.data;
  const reason = typeof body.reason === 'string' ? body.reason.trim() : '';
  if (!REPORT_REASON_KEYS.includes(reason)) return jsonError(400, 'validation', '신고 사유를 골라 주세요.');
  const detailRaw = body.detail === undefined || body.detail === null || body.detail === '' ? '' : cleanLine(body.detail, 200, 0);
  if (detailRaw === null) return jsonError(400, 'validation', '신고 설명은 200자 이하로 적어 주세요.');
  if (detailRaw) {
    const blocked = classifyContent(detailRaw);
    if (blocked) return jsonError(400, blocked, contentMessage(blocked));
  }
  const voter = validVoter(body.voter);
  const ckey = await actorKey(request, voter);
  if (!(await checkRate(env, ckey, 'report', 5, 600))) return jsonError(429, 'rate_limited', '신고는 10분에 5건까지 할 수 있어요.');
  const dup = await dbFirst(env, 'SELECT id FROM med_reports WHERE target_type = ? AND target_id = ? AND reporter_key = ?', [targetType, id, ckey]);
  if (dup) return jsonError(409, 'already_reported', '이미 신고한 기록이에요.');
  await dbRun(
    env,
    "INSERT INTO med_reports (target_type, target_id, reporter_key, reason, detail, status, created_at) VALUES (?, ?, ?, ?, ?, 'open', ?)",
    [targetType, id, ckey, reason, detailRaw, utcNow()],
  );
  await recordRate(env, ckey, 'report');
  const countRow = await dbFirst(env, "SELECT COUNT(*) AS n FROM med_reports WHERE target_type = ? AND target_id = ? AND status = 'open'", [targetType, id]);
  const reportCount = Number(countRow ? countRow.n : 0);
  let autoBlinded = false;
  if (reportCount >= REPORT_BLIND_THRESHOLD) {
    await dbRun(env, `UPDATE ${table} SET is_hidden = 1, updated_at = ? WHERE id = ?`, [utcNow(), id]);
    autoBlinded = true;
  }
  return json({
    ok: true, targetType, targetId: id, reportCount, autoBlinded,
    message: autoBlinded ? '신고가 3회 누적되어 자동으로 가려졌어요.' : '신고가 접수됐어요. 검토 후 조치할게요.',
  }, 201);
}

// ───────────────────────────── 댓글 ─────────────────────────────

async function createComment(request, env, postId, preParsed) {
  const post = await dbFirst(env, 'SELECT * FROM med_posts WHERE id = ?', [postId]);
  if (!post) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  if (Number(post.is_hidden) === 1) return jsonError(404, 'hidden', '가려진 기록에는 댓글을 달 수 없어요.');
  let parsed = preParsed;
  if (!parsed) {
    parsed = await readBody(request);
    if (!parsed.ok) return parsed.response;
  }
  const body = parsed.data;
  if (typeof body.website === 'string' && body.website.trim()) return jsonError(400, 'spam', contentMessage('spam'));
  const validated = validateComment(body);
  if (validated.code !== 'ok') {
    return jsonError(400, validated.code, validated.message, { fields: { [validated.field || 'body']: validated.message } });
  }
  const ip = clientIp(request);
  const hash = await ipHash(ip);
  const blocked = await dbFirst(env, 'SELECT ip_hash FROM med_blocks WHERE ip_hash = ?', [hash]);
  if (blocked) return jsonError(403, 'blocked', '이 네트워크에서는 댓글을 쓸 수 없어요.');

  const voter = validVoter(body.voter);
  const ckey = await actorKey(request, voter);
  if (!(await checkRate(env, ckey, 'comment', 10, 600))) {
    return jsonError(429, 'rate_limited', '댓글은 10분에 10개까지 쓸 수 있어요. 잠시 후 다시 시도해 주세요.');
  }
  const dup = await dbFirst(env, 'SELECT id FROM med_comments WHERE ip_hash = ? AND body = ? AND created_at >= ?', [hash, validated.data.body, utcIsoBefore(300)]);
  if (dup) return jsonError(429, 'duplicate', '같은 댓글을 짧게 반복 등록할 수 없어요.');

  const salt = randomSalt();
  const pwHash = await hashPassword(validated.data.password, salt);
  const now = utcNow();
  const result = await dbRun(
    env,
    'INSERT INTO med_comments (post_id, body, author_nick, ip_prefix, ip_hash, password_hash, password_salt, is_hidden, is_seed, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)',
    [postId, validated.data.body, validated.data.nickname, ipPrefix(ip), hash, pwHash, salt, now, now],
  );
  const cid = Number(result.meta && result.meta.last_row_id ? result.meta.last_row_id : result.last_row_id);
  await recordRate(env, ckey, 'comment');
  const inserted = await dbFirst(env, 'SELECT * FROM med_comments WHERE id = ?', [cid]);
  return json({ ok: true, comment: commentJson(inserted), message: '댓글을 등록했어요.' }, 201);
}

async function verifyCommentPassword(request, env, id) {
  const row = await dbFirst(env, 'SELECT * FROM med_comments WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '댓글을 찾을 수 없어요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  if (!(await passwordMatches(row, parsed.data.password))) return jsonError(403, 'invalid_password', '비밀번호가 일치하지 않아요.');
  return json({ ok: true, verified: true });
}

async function deleteOwnComment(request, env, id) {
  const row = await dbFirst(env, 'SELECT * FROM med_comments WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '댓글을 찾을 수 없어요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  if (!(await passwordMatches(row, parsed.data.password))) return jsonError(403, 'invalid_password', '비밀번호가 일치하지 않아요.');
  await dbRun(env, "DELETE FROM med_reports WHERE target_type = 'comment' AND target_id = ?", [id]);
  await dbRun(env, 'DELETE FROM med_comments WHERE id = ?', [id]);
  return json({ ok: true, id, deleted: true, message: '댓글을 삭제했어요.' });
}

// ───────────────────────────── 관리자 인증 ─────────────────────────────

function b64urlEncodeBytes(bytes) {
  let binary = '';
  bytes.forEach((b) => { binary += String.fromCharCode(b); });
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '');
}

function b64urlDecodeBytes(text) {
  const pad = text.length % 4 ? '='.repeat(4 - (text.length % 4)) : '';
  const binary = atob(text.replace(/-/g, '+').replace(/_/g, '/') + pad);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

function constantTimeEqual(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a[i] ^ b[i];
  return diff === 0;
}

async function adminSessionKey(env) {
  const raw = new TextEncoder().encode(`${env.MED_ADMIN_PASSWORD}|med-admin-session-v1`);
  return crypto.subtle.importKey('raw', raw, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
}

async function createAdminToken(env) {
  const now = Math.floor(Date.now() / 1000);
  const payload = b64urlEncodeBytes(new TextEncoder().encode(JSON.stringify({ v: 1, sub: 'admin', iat: now, exp: now + ADMIN_SESSION_TTL })));
  const sig = await crypto.subtle.sign('HMAC', await adminSessionKey(env), new TextEncoder().encode(payload));
  return `${payload}.${b64urlEncodeBytes(new Uint8Array(sig))}`;
}

async function verifyAdminToken(env, token) {
  if (typeof token !== 'string' || !token) return null;
  const parts = token.split('.');
  if (parts.length !== 2) return null;
  const [payload, sig] = parts;
  let given;
  try {
    given = b64urlDecodeBytes(sig);
  } catch (err) {
    return null;
  }
  const expected = new Uint8Array(await crypto.subtle.sign('HMAC', await adminSessionKey(env), new TextEncoder().encode(payload)));
  if (!constantTimeEqual(expected, given)) return null;
  try {
    const data = JSON.parse(new TextDecoder().decode(b64urlDecodeBytes(payload)));
    if (!data || data.sub !== 'admin') return null;
    if (!Number.isFinite(data.exp) || data.exp * 1000 <= Date.now()) return null;
    return data;
  } catch (err) {
    return null;
  }
}

function adminConfigured(env) {
  return typeof env.MED_ADMIN_PASSWORD === 'string' && env.MED_ADMIN_PASSWORD.length >= 8;
}

async function adminPasswordMatches(env, password) {
  if (!adminConfigured(env) || typeof password !== 'string' || !password) return false;
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest('SHA-256', enc.encode(`admin-pass:${password}`)),
    crypto.subtle.digest('SHA-256', enc.encode(`admin-pass:${env.MED_ADMIN_PASSWORD}`)),
  ]);
  return constantTimeEqual(new Uint8Array(a), new Uint8Array(b));
}

function parseCookies(header) {
  const out = {};
  if (!header) return out;
  header.split(';').forEach((part) => {
    const idx = part.indexOf('=');
    if (idx < 0) return;
    const key = part.slice(0, idx).trim();
    if (!key || key in out) return;
    out[key] = part.slice(idx + 1).trim();
  });
  return out;
}

function adminSetCookie(request, token, maxAge) {
  const url = new URL(request.url);
  const secure = url.protocol === 'https:' || request.headers.get('X-Forwarded-Proto') === 'https';
  const parts = [`${ADMIN_COOKIE}=${token}`, 'Path=/', 'HttpOnly', 'SameSite=Strict', `Max-Age=${maxAge}`];
  if (secure) parts.push('Secure');
  return parts.join('; ');
}

async function adminSession(request, env) {
  const token = parseCookies(request.headers.get('Cookie'))[ADMIN_COOKIE];
  return await verifyAdminToken(env, token);
}

async function adminLogin(request, env) {
  if (!adminConfigured(env)) return jsonError(503, 'admin_not_configured', '관리자 비밀번호가 아직 설정되지 않았어요.');
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  if (!(await adminPasswordMatches(env, parsed.data.password))) return jsonError(401, 'invalid_credentials', '비밀번호가 올바르지 않아요.');
  const token = await createAdminToken(env);
  return new Response(JSON.stringify({ ok: true, authenticated: true, expiresIn: ADMIN_SESSION_TTL }), {
    status: 200,
    headers: { ...JSON_HEADERS, 'Set-Cookie': adminSetCookie(request, token, ADMIN_SESSION_TTL) },
  });
}

function adminLogout(request) {
  return new Response(JSON.stringify({ ok: true, message: '로그아웃했어요.' }), {
    status: 200,
    headers: { ...JSON_HEADERS, 'Set-Cookie': adminSetCookie(request, '', 0) },
  });
}

// ───────────────────────────── 관리자 데이터 ─────────────────────────────

async function adminOverview(env) {
  const one = async (sql, params = []) => Number(((await dbFirst(env, sql, params)) || {}).n || 0);
  const totals = {
    posts: await one('SELECT COUNT(*) AS n FROM med_posts WHERE is_hidden = 0'),
    comments: await one('SELECT COUNT(*) AS n FROM med_comments WHERE is_hidden = 0'),
    views: await one('SELECT COALESCE(SUM(views), 0) AS n FROM med_posts'),
    helpful: await one('SELECT COUNT(*) AS n FROM med_reactions'),
    hiddenPosts: await one('SELECT COUNT(*) AS n FROM med_posts WHERE is_hidden = 1'),
    hiddenComments: await one('SELECT COUNT(*) AS n FROM med_comments WHERE is_hidden = 1'),
    openReports: await one("SELECT COUNT(*) AS n FROM med_reports WHERE status = 'open'"),
    blockedIps: await one('SELECT COUNT(*) AS n FROM med_blocks'),
  };
  const days = [];
  const baseMs = Date.now();
  for (let i = 13; i >= 0; i -= 1) days.push(kstDayKey(baseMs - i * 86400 * 1000));
  const sinceIso = new Date(baseMs - 14 * 86400 * 1000).toISOString();
  const dailyMap = {};
  days.forEach((d) => { dailyMap[d] = { day: d, posts: 0, comments: 0, views: 0 }; });

  const postRows = await dbAll(env, 'SELECT created_at FROM med_posts WHERE created_at >= ? AND is_seed = 0', [sinceIso]);
  postRows.forEach((r) => { const d = kstDayKeyOf(r.created_at); if (dailyMap[d]) dailyMap[d].posts += 1; });
  const commentRows = await dbAll(env, 'SELECT created_at FROM med_comments WHERE created_at >= ? AND is_seed = 0', [sinceIso]);
  commentRows.forEach((r) => { const d = kstDayKeyOf(r.created_at); if (dailyMap[d]) dailyMap[d].comments += 1; });
  const viewRows = await dbAll(env, 'SELECT day, views FROM med_views_daily WHERE day >= ?', [days[0]]);
  viewRows.forEach((r) => { if (dailyMap[r.day]) dailyMap[r.day].views = Number(r.views || 0); });

  const topRows = await dbAll(env, `${POST_AGG} WHERE p.is_hidden = 0 ORDER BY p.views DESC, p.id DESC LIMIT 5`);
  const stats = await computeStats(env);
  return {
    totals,
    daily: days.map((d) => dailyMap[d]),
    topPosts: topRows.map((r) => ({
      id: Number(r.id), symptom: r.symptom, dept: r.dept, cost: Number(r.cost || 0), views: Number(r.views || 0),
      helpfulCount: Number(r.helpful_count || 0), commentCount: Number(r.comment_count || 0),
    })),
    byDept: stats.byDept,
  };
}

function adminPostJson(row) {
  return {
    id: Number(row.id),
    region: row.region, regionLabel: regionLabel(row.region),
    dept: row.dept, deptLabel: deptLabel(row.dept),
    symptom: row.symptom,
    treatment: row.treatment,
    cost: Number(row.cost || 0),
    costType: row.cost_type, costTypeLabel: costTypeLabel(row.cost_type),
    insurance: row.insurance, insuranceLabel: insuranceLabel(row.insurance),
    memo: row.memo || '',
    authorNick: row.author_nick || DEFAULT_NICK,
    ipPrefix: row.ip_prefix || '',
    ipHash: row.ip_hash || '',
    views: Number(row.views || 0),
    helpfulCount: Number(row.helpful_count || 0),
    commentCount: Number(row.comment_count || 0),
    reportCount: Number(row.open_report_count || 0),
    isHidden: Number(row.is_hidden) === 1,
    isSeed: Number(row.is_seed) === 1,
    createdAt: row.created_at,
  };
}

async function adminPosts(env, url) {
  const status = (url.searchParams.get('status') || 'all').trim();
  const q = normalizeQuery(url.searchParams.get('q') || '');
  const where = [];
  const params = [];
  if (status === 'hidden') where.push('p.is_hidden = 1');
  else if (status === 'seed') where.push('p.is_seed = 1');
  else if (status === 'reported') where.push('(SELECT COUNT(*) FROM med_reports r WHERE r.target_type = \'post\' AND r.target_id = p.id AND r.status = \'open\') > 0');
  if (q) {
    const like = `%${likeEscape(q)}%`;
    where.push("(p.symptom LIKE ? ESCAPE '\\' OR p.treatment LIKE ? ESCAPE '\\' OR p.memo LIKE ? ESCAPE '\\')");
    params.push(like, like, like);
  }
  const whereSql = where.length ? ` WHERE ${where.join(' AND ')}` : '';
  const rows = await dbAll(
    env,
    `SELECT p.*,
       (SELECT COUNT(*) FROM med_reactions r WHERE r.post_id = p.id) AS helpful_count,
       (SELECT COUNT(*) FROM med_comments c WHERE c.post_id = p.id AND c.is_hidden = 0) AS comment_count,
       (SELECT COUNT(*) FROM med_reports r WHERE r.target_type = 'post' AND r.target_id = p.id AND r.status = 'open') AS open_report_count
     FROM med_posts p${whereSql} ORDER BY p.created_at DESC, p.id DESC LIMIT 120`,
    params,
  );
  return json({ ok: true, posts: rows.map(adminPostJson) });
}

async function adminComments(env, url) {
  const status = (url.searchParams.get('status') || 'all').trim();
  const where = status === 'hidden' ? ' WHERE c.is_hidden = 1' : '';
  const rows = await dbAll(
    env,
    `SELECT c.*, p.symptom AS post_symptom,
       (SELECT COUNT(*) FROM med_reports r WHERE r.target_type = 'comment' AND r.target_id = c.id AND r.status = 'open') AS open_report_count
     FROM med_comments c LEFT JOIN med_posts p ON p.id = c.post_id${where} ORDER BY c.created_at DESC, c.id DESC LIMIT 120`,
  );
  return json({
    ok: true,
    comments: rows.map((row) => ({
      id: Number(row.id),
      postId: Number(row.post_id),
      postSymptom: row.post_symptom || '',
      body: row.body,
      authorNick: row.author_nick || DEFAULT_NICK,
      ipPrefix: row.ip_prefix || '',
      ipHash: row.ip_hash || '',
      reportCount: Number(row.open_report_count || 0),
      isHidden: Number(row.is_hidden) === 1,
      isSeed: Number(row.is_seed) === 1,
      createdAt: row.created_at,
    })),
  });
}

async function adminReports(env, url) {
  const status = (url.searchParams.get('status') || 'open').trim();
  const where = status === 'all' ? '' : " WHERE r.status = 'open'";
  const rows = await dbAll(env, `SELECT r.* FROM med_reports r${where} ORDER BY r.created_at DESC, r.id DESC LIMIT 120`);
  const out = [];
  for (const r of rows) {
    let preview = '';
    let targetHidden = false;
    let authorNick = '';
    let ipPrefix = '';
    let ipHash = '';
    if (r.target_type === 'post') {
      const t = await dbFirst(env, 'SELECT symptom, is_hidden, author_nick, ip_prefix, ip_hash FROM med_posts WHERE id = ?', [r.target_id]);
      if (t) { preview = t.symptom; targetHidden = Number(t.is_hidden) === 1; authorNick = t.author_nick || ''; ipPrefix = t.ip_prefix || ''; ipHash = t.ip_hash || ''; }
    } else {
      const t = await dbFirst(env, 'SELECT body, is_hidden, author_nick, ip_prefix, ip_hash FROM med_comments WHERE id = ?', [r.target_id]);
      if (t) { preview = makeExcerpt(t.body, 60); targetHidden = Number(t.is_hidden) === 1; authorNick = t.author_nick || ''; ipPrefix = t.ip_prefix || ''; ipHash = t.ip_hash || ''; }
    }
    const cnt = await dbFirst(env, "SELECT COUNT(*) AS n FROM med_reports WHERE target_type = ? AND target_id = ? AND status = 'open'", [r.target_type, r.target_id]);
    out.push({
      id: Number(r.id), targetType: r.target_type, targetId: Number(r.target_id), reason: r.reason,
      reasonLabel: REPORT_REASONS[r.reason] || r.reason, detail: r.detail || '', status: r.status,
      createdAt: r.created_at, preview, targetHidden, authorNick, ipPrefix, ipHash,
      targetReportCount: Number(cnt ? cnt.n : 0),
    });
  }
  return json({ ok: true, reports: out });
}

async function adminBlocks(env) {
  const rows = await dbAll(env, 'SELECT * FROM med_blocks ORDER BY created_at DESC LIMIT 200');
  return json({ ok: true, blocks: rows.map((r) => ({ ipHash: r.ip_hash, ipPrefix: r.ip_prefix || '', reason: r.reason || '', createdAt: r.created_at })) });
}

async function setPostFlag(env, id, action) {
  const row = await dbFirst(env, 'SELECT id FROM med_posts WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  const now = utcNow();
  if (action === 'hide') {
    await dbRun(env, 'UPDATE med_posts SET is_hidden = 1, updated_at = ? WHERE id = ?', [now, id]);
    return json({ ok: true, id, isHidden: true, message: '기록을 가렸어요.' });
  }
  if (action === 'restore') {
    await dbRun(env, 'UPDATE med_posts SET is_hidden = 0, updated_at = ? WHERE id = ?', [now, id]);
    await dbRun(env, "UPDATE med_reports SET status = 'resolved' WHERE target_type = 'post' AND target_id = ? AND status = 'open'", [id]);
    return json({ ok: true, id, isHidden: false, message: '기록을 다시 공개했어요.' });
  }
  return jsonError(400, 'invalid_action', '알 수 없는 동작이에요.');
}

async function deleteAdminPost(env, id) {
  const row = await dbFirst(env, 'SELECT id FROM med_posts WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
  await deleteRowsForPost(env, id);
  return json({ ok: true, id, deleted: true, message: '기록을 삭제했어요.' });
}

async function setCommentHidden(env, id, hidden) {
  const row = await dbFirst(env, 'SELECT id FROM med_comments WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '댓글을 찾을 수 없어요.');
  await dbRun(env, 'UPDATE med_comments SET is_hidden = ?, updated_at = ? WHERE id = ?', [hidden ? 1 : 0, utcNow(), id]);
  if (!hidden) await dbRun(env, "UPDATE med_reports SET status = 'resolved' WHERE target_type = 'comment' AND target_id = ? AND status = 'open'", [id]);
  return json({ ok: true, id, isHidden: hidden, message: hidden ? '댓글을 가렸어요.' : '댓글을 다시 공개했어요.' });
}

async function deleteAdminComment(env, id) {
  const row = await dbFirst(env, 'SELECT id FROM med_comments WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '댓글을 찾을 수 없어요.');
  await dbRun(env, "DELETE FROM med_reports WHERE target_type = 'comment' AND target_id = ?", [id]);
  await dbRun(env, 'DELETE FROM med_comments WHERE id = ?', [id]);
  return json({ ok: true, id, deleted: true, message: '댓글을 삭제했어요.' });
}

async function resolveReport(env, id, mode) {
  const row = await dbFirst(env, 'SELECT * FROM med_reports WHERE id = ?', [id]);
  if (!row) return jsonError(404, 'not_found', '신고를 찾을 수 없어요.');
  const now = utcNow();
  await dbRun(env, "UPDATE med_reports SET status = 'resolved' WHERE id = ?", [id]);
  if (mode === 'dismiss') {
    const remain = await dbFirst(env, "SELECT COUNT(*) AS n FROM med_reports WHERE target_type = ? AND target_id = ? AND status = 'open'", [row.target_type, row.target_id]);
    if (Number(remain ? remain.n : 0) === 0) {
      const table = row.target_type === 'post' ? 'med_posts' : 'med_comments';
      await dbRun(env, `UPDATE ${table} SET is_hidden = 0, updated_at = ? WHERE id = ?`, [now, row.target_id]);
    }
    return json({ ok: true, id, status: 'resolved', dismissed: true, message: '신고를 기각했어요.' });
  }
  return json({ ok: true, id, status: 'resolved', dismissed: false, message: '신고를 처리 완료했어요.' });
}

async function addBlock(request, env) {
  const parsed = await readBody(request);
  if (!parsed.ok) return parsed.response;
  const body = parsed.data;
  let targetHash = typeof body.ipHash === 'string' ? body.ipHash.trim().toLowerCase() : '';
  let prefix = typeof body.ipPrefix === 'string' ? body.ipPrefix.trim().slice(0, 32) : '';
  if (!targetHash && (body.postId || body.commentId)) {
    const row = body.postId
      ? await dbFirst(env, 'SELECT ip_hash, ip_prefix FROM med_posts WHERE id = ?', [Number(body.postId)])
      : await dbFirst(env, 'SELECT ip_hash, ip_prefix FROM med_comments WHERE id = ?', [Number(body.commentId)]);
    if (row) { targetHash = (row.ip_hash || '').toLowerCase(); prefix = row.ip_prefix || prefix; }
  }
  if (!/^[a-f0-9]{6,64}$/.test(targetHash)) return jsonError(400, 'validation', '차단할 IP 해시가 필요해요.');
  const reason = typeof body.reason === 'string' ? body.reason.trim().slice(0, 120) : '';
  await dbRun(env, 'INSERT INTO med_blocks (ip_hash, ip_prefix, reason, created_at) VALUES (?, ?, ?, ?) ON CONFLICT(ip_hash) DO UPDATE SET reason = excluded.reason',
    [targetHash, prefix, reason, utcNow()]);
  return json({ ok: true, ipHash: targetHash, message: 'IP 해시를 차단했어요.' }, 201);
}

async function removeBlock(env, hash) {
  const h = String(hash || '').toLowerCase();
  if (!/^[a-f0-9]{6,64}$/.test(h)) return jsonError(400, 'validation', '올바른 IP 해시가 아니에요.');
  await dbRun(env, 'DELETE FROM med_blocks WHERE ip_hash = ?', [h]);
  return json({ ok: true, ipHash: h, message: '차단을 해제했어요.' });
}

async function handleAdmin(request, env, url, path, method) {
  if (method === 'POST' && path === '/api/admin/login') return await adminLogin(request, env);
  if (method === 'POST' && path === '/api/admin/logout') return adminLogout(request);

  if (!adminConfigured(env)) return jsonError(503, 'admin_not_configured', '관리자 비밀번호가 아직 설정되지 않았어요.');
  if (method === 'GET' && path === '/api/admin/me') {
    const me = await adminSession(request, env);
    return json({ ok: true, authenticated: Boolean(me), expiresAt: me ? new Date(me.exp * 1000).toISOString() : null });
  }
  const session = await adminSession(request, env);
  if (!session) return jsonError(401, 'unauthorized', '관리자 로그인이 필요해요.');

  if (method === 'GET' && path === '/api/admin/overview') return json({ ok: true, stats: await adminOverview(env) });
  if (method === 'GET' && path === '/api/admin/posts') return await adminPosts(env, url);
  if (method === 'GET' && path === '/api/admin/comments') return await adminComments(env, url);
  if (method === 'GET' && path === '/api/admin/reports') return await adminReports(env, url);
  if (method === 'GET' && path === '/api/admin/blocks') return await adminBlocks(env);
  if (method === 'POST' && path === '/api/admin/blocks') return await addBlock(request, env);

  let m = path.match(/^\/api\/admin\/blocks\/([a-f0-9]{6,64})$/i);
  if (m && method === 'DELETE') return await removeBlock(env, m[1]);

  m = path.match(/^\/api\/admin\/posts\/(\d+)\/(hide|restore)$/);
  if (m && method === 'POST') return await setPostFlag(env, Number(m[1]), m[2]);
  m = path.match(/^\/api\/admin\/posts\/(\d+)$/);
  if (m && method === 'DELETE') return await deleteAdminPost(env, Number(m[1]));

  m = path.match(/^\/api\/admin\/comments\/(\d+)\/(hide|restore)$/);
  if (m && method === 'POST') return await setCommentHidden(env, Number(m[1]), m[2] === 'hide');
  m = path.match(/^\/api\/admin\/comments\/(\d+)$/);
  if (m && method === 'DELETE') return await deleteAdminComment(env, Number(m[1]));

  m = path.match(/^\/api\/admin\/reports\/(\d+)\/(resolve|dismiss)$/);
  if (m && method === 'POST') return await resolveReport(env, Number(m[1]), m[2]);

  return jsonError(404, 'not_found', '없는 관리자 API 주소예요.');
}

// ───────────────────────────── 공개 GET 라우터 ─────────────────────────────

async function handleGet(request, env, url, path) {
  if (path === '/api/health') {
    const row = await dbFirst(env, 'SELECT COUNT(*) AS n FROM med_posts');
    return json({ ok: true, db: row ? 'ok' : 'error', runtime: 'cloudflare-pages-functions' });
  }
  if (path === '/api/config') {
    const stats = await computeStats(env);
    return json({
      ok: true,
      siteUrl: SITE_URL,
      siteName: SITE_NAME,
      tagline: '병원 갔다 와서 얼마 나왔는지, 익명으로 나눠요',
      disclaimer: DISCLAIMER,
      privacyNotice: PRIVACY_NOTICE,
      adsense: { client: ADSENSE_CLIENT, enabled: ADSENSE_ENABLED, slots: ADSENSE_SLOTS },
      regions: REGION_KEYS.map((key) => ({ key, label: REGIONS[key] })),
      depts: DEPT_KEYS.map((key) => ({ key, emoji: DEPTS[key].emoji, label: DEPTS[key].label })),
      costTypes: COST_TYPE_KEYS.map((key) => ({ key, label: COST_TYPES[key] })),
      insuranceOptions: INSURANCE_KEYS.map((key) => ({ key, label: INSURANCE[key] })),
      reportReasons: REPORT_REASON_KEYS.map((key) => ({ key, label: REPORT_REASONS[key] })),
      limits: {
        symptomMax: SYMPTOM_MAX, symptomMin: SYMPTOM_MIN, treatmentMax: TREATMENT_MAX, treatmentMin: TREATMENT_MIN,
        memoMax: MEMO_MAX, commentMax: COMMENT_MAX, nickMax: NICK_MAX, pageSize: PAGE_SIZE,
        costMin: COST_MIN, costMax: COST_MAX, reportBlindThreshold: REPORT_BLIND_THRESHOLD,
      },
      stats: stats.totals,
    });
  }
  if (path === '/api/stats') {
    const stats = await computeStats(env);
    return json({ ok: true, ...stats });
  }
  if (path === '/api/posts') return await listPosts(env, url);
  if (path === '/api/comments') {
    const pid = Number(url.searchParams.get('postId') || '0');
    if (!Number.isInteger(pid) || pid <= 0) return jsonError(400, 'validation', 'postId가 필요해요.');
    const post = await dbFirst(env, 'SELECT id, is_hidden FROM med_posts WHERE id = ?', [pid]);
    if (!post || Number(post.is_hidden) === 1) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
    const rows = await dbAll(env, 'SELECT * FROM med_comments WHERE post_id = ? AND is_hidden = 0 ORDER BY created_at ASC, id ASC LIMIT 500', [pid]);
    return json({ ok: true, postId: pid, comments: rows.map(commentJson) });
  }

  let m = path.match(/^\/api\/posts\/(\d+)\/comments$/);
  if (m) {
    const postId = Number(m[1]);
    const post = await dbFirst(env, 'SELECT id, is_hidden FROM med_posts WHERE id = ?', [postId]);
    if (!post || Number(post.is_hidden) === 1) return jsonError(404, 'not_found', '기록을 찾을 수 없어요.');
    const rows = await dbAll(env, 'SELECT * FROM med_comments WHERE post_id = ? AND is_hidden = 0 ORDER BY created_at ASC, id ASC LIMIT 500', [postId]);
    return json({ ok: true, postId, comments: rows.map(commentJson) });
  }
  m = path.match(/^\/api\/posts\/(\d+)$/);
  if (m) return await getPostDetail(env, Number(m[1]));

  return jsonError(404, 'not_found', '없는 API 주소예요.');
}

// ───────────────────────────── 엔트리 ─────────────────────────────

export async function onRequest(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const rawPath = url.pathname.replace(/\/+$/, '') || '/';
  const path = rawPath;
  const method = request.method.toUpperCase();

  if (!env.DB) return jsonError(500, 'db_not_configured', 'D1 데이터베이스 연결이 아직 설정되지 않았어요.');
  try {
    if (method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: { 'Access-Control-Allow-Methods': 'GET,POST,DELETE,OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type,X-Voter-Id' } });
    }
    if (path === '/api/admin' || path.startsWith('/api/admin/')) return await handleAdmin(request, env, url, path, method);
    if (method === 'GET') return await handleGet(request, env, url, path);

    if (method === 'POST' && path === '/api/posts') return await createPost(request, env);
    if (method === 'POST' && path === '/api/helpful') {
      const parsed = await readBody(request);
      if (!parsed.ok) return parsed.response;
      const pid = Number(parsed.data.postId);
      if (!Number.isInteger(pid) || pid <= 0) return jsonError(400, 'validation', 'postId가 필요해요.');
      return await helpfulPost(request, env, pid);
    }
    if (method === 'POST' && path === '/api/report') {
      const parsed = await readBody(request);
      if (!parsed.ok) return parsed.response;
      const targetType = parsed.data.targetType === 'comment' ? 'comment' : parsed.data.targetType === 'post' ? 'post' : '';
      const tid = Number(parsed.data.targetId);
      if (!targetType || !Number.isInteger(tid) || tid <= 0) return jsonError(400, 'validation', '신고 대상이 올바르지 않아요.');
      return await reportTarget(request, env, targetType, tid);
    }
    if (method === 'POST' && path === '/api/comments') {
      const parsed = await readBody(request);
      if (!parsed.ok) return parsed.response;
      const pid = Number(parsed.data.postId);
      if (!Number.isInteger(pid) || pid <= 0) return jsonError(400, 'validation', 'postId가 필요해요.');
      // 본문을 이미 소비했으므로 같은 데이터로 댓글을 만든다.
      return await createComment(request, env, pid, parsed);
    }

    let m = path.match(/^\/api\/posts\/(\d+)\/comments$/);
    if (m && method === 'POST') return await createComment(request, env, Number(m[1]));

    m = path.match(/^\/api\/posts\/(\d+)\/(verify|delete|helpful|report)$/);
    if (m && method === 'POST') {
      const id = Number(m[1]);
      if (m[2] === 'verify') return await verifyPostPassword(request, env, id);
      if (m[2] === 'delete') return await deleteOwnPost(request, env, id);
      if (m[2] === 'helpful') return await helpfulPost(request, env, id);
      return await reportTarget(request, env, 'post', id);
    }

    m = path.match(/^\/api\/comments\/(\d+)\/(verify|delete|report)$/);
    if (m && method === 'POST') {
      const id = Number(m[1]);
      if (m[2] === 'verify') return await verifyCommentPassword(request, env, id);
      if (m[2] === 'delete') return await deleteOwnComment(request, env, id);
      return await reportTarget(request, env, 'comment', id);
    }

    return jsonError(404, 'not_found', '없는 API 주소예요.');
  } catch (err) {
    console.error('med-1yeol api error', err && err.stack ? err.stack : err);
    return jsonError(500, 'server_error', '서버에서 문제가 생겼어요. 잠시 후 다시 시도해 주세요.');
  }
}
