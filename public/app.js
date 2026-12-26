/* 🏥 병원비노트 — 익명 병원비·치료 정보 공유 프론트엔드 (바닐라 JS, 의존성 0) */
(function () {
  'use strict';

  const FALLBACK_CONFIG = {
    siteUrl: 'https://med.1yeol.com',
    siteName: '병원비노트',
    tagline: '병원 갔다 와서 얼마 나왔는지, 익명으로 나눠요',
    disclaimer: '이곳의 기록은 참고용 비용·치료 경험 공유이며 의학적 진단이나 처방을 대신하지 않습니다.',
    privacyNotice: '병원명·원장명·정확한 위치는 쓰지 말아 주세요. 단순 비용·치료 정보만 나눠요.',
    adsense: { client: 'ca-pub-3132562341790872', enabled: true, slots: { top: '9499928838', mid: '3639071371', bottom: '4056030467' } },
    regions: [
      { key: 'seoul', label: '서울' }, { key: 'gyeonggi', label: '경기' }, { key: 'incheon', label: '인천' },
      { key: 'busan', label: '부산' }, { key: 'daegu', label: '대구' }, { key: 'gwangju', label: '광주' },
      { key: 'daejeon', label: '대전' }, { key: 'ulsan', label: '울산' }, { key: 'sejong', label: '세종' },
      { key: 'gangwon', label: '강원' }, { key: 'chungbuk', label: '충북' }, { key: 'chungnam', label: '충남' },
      { key: 'jeonbuk', label: '전북' }, { key: 'jeonnam', label: '전남' }, { key: 'gyeongbuk', label: '경북' },
      { key: 'gyeongnam', label: '경남' }, { key: 'jeju', label: '제주' },
    ],
    depts: [
      { key: 'internal', emoji: '🩺', label: '내과' }, { key: 'ent', emoji: '👂', label: '이비인후과' },
      { key: 'ortho', emoji: '🦴', label: '정형외과' }, { key: 'dental', emoji: '🦷', label: '치과' },
      { key: 'derma', emoji: '🧴', label: '피부과' }, { key: 'ophth', emoji: '👁️', label: '안과' },
      { key: 'obgyn', emoji: '🤰', label: '산부인과' }, { key: 'uro', emoji: '💧', label: '비뇨의학과' },
      { key: 'hanui', emoji: '🌿', label: '한의원' }, { key: 'er', emoji: '🚑', label: '응급실' },
      { key: 'other', emoji: '🏥', label: '기타' },
    ],
    costTypes: [{ key: 'covered', label: '급여' }, { key: 'noncovered', label: '비급여' }, { key: 'mixed', label: '혼합' }],
    insuranceOptions: [{ key: 'claimed', label: '실손 청구함' }, { key: 'not_claimed', label: '실손 미청구' }, { key: 'none', label: '실손 미가입' }],
    reportReasons: [
      { key: 'hospital_info', label: '병원·의사 특정' }, { key: 'false_info', label: '허위·과장 비용' },
      { key: 'abuse', label: '욕설·비방' }, { key: 'spam', label: '광고·스팸' }, { key: 'other', label: '기타' },
    ],
    limits: {
      symptomMax: 50, symptomMin: 2, treatmentMax: 300, treatmentMin: 5, memoMax: 400, commentMax: 300,
      nickMax: 12, pageSize: 20, costMin: 0, costMax: 100000000, reportBlindThreshold: 3,
    },
    stats: { posts: 0, comments: 0, helpful: 0, avgCost: null, minCost: null, maxCost: null, todayPosts: 0 },
  };

  const state = {
    config: FALLBACK_CONFIG,
    list: { dept: '', region: '', costType: '', insurance: '', q: '', sort: 'recent', page: 1, data: null, loading: false },
    detail: { postId: null, data: null },
    voter: '',
    helpful: {},
    modal: { onConfirm: null },
    statsLoaded: false,
  };

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  // ───────────────────────────── 유틸 ─────────────────────────────

  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function formatNumber(n) {
    const num = Number(n);
    if (!Number.isFinite(num)) return '0';
    const neg = num < 0;
    const parts = String(Math.abs(Math.trunc(num))).split('');
    let out = '';
    for (let i = 0; i < parts.length; i += 1) {
      if (i > 0 && (parts.length - i) % 3 === 0) out += ',';
      out += parts[i];
    }
    return (neg ? '-' : '') + out;
  }

  function formatWon(n) {
    const num = Number(n);
    if (!Number.isFinite(num)) return '0원';
    return formatNumber(num) + '원';
  }

  function pad2(n) { return String(n).padStart(2, '0'); }

  function kstParts(iso) {
    const ms = Date.parse(iso);
    if (!Number.isFinite(ms)) return null;
    const d = new Date(ms + 9 * 3600 * 1000);
    return { y: d.getUTCFullYear(), m: d.getUTCMonth() + 1, d: d.getUTCDate(), hh: d.getUTCHours(), mm: d.getUTCMinutes() };
  }

  function fmtDate(iso) {
    const p = kstParts(iso);
    if (!p) return '';
    const now = kstParts(new Date().toISOString());
    if (now && now.y === p.y && now.m === p.m && now.d === p.d) return `${pad2(p.hh)}:${pad2(p.mm)}`;
    return `${p.m}.${p.d}`;
  }

  function fmtDateTime(iso) {
    const p = kstParts(iso);
    if (!p) return '';
    return `${p.y}.${pad2(p.m)}.${pad2(p.d)} ${pad2(p.hh)}:${pad2(p.mm)}`;
  }

  function timeAgo(iso) {
    const ms = Date.parse(iso);
    if (!Number.isFinite(ms)) return '';
    const diff = Date.now() - ms;
    if (diff < 0) return fmtDate(iso);
    const min = Math.floor(diff / 60000);
    if (min < 1) return '방금 전';
    if (min < 60) return `${min}분 전`;
    const hr = Math.floor(min / 60);
    if (hr < 24) return `${hr}시간 전`;
    const day = Math.floor(hr / 24);
    if (day < 7) return `${day}일 전`;
    return fmtDate(iso);
  }

  function getVoterId() {
    try {
      const saved = localStorage.getItem('med_voter');
      if (saved && /^[A-Za-z0-9_-]{8,64}$/.test(saved)) return saved;
      const bytes = new Uint8Array(12);
      (window.crypto || window.msCrypto).getRandomValues(bytes);
      const id = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
      localStorage.setItem('med_voter', id);
      return id;
    } catch (err) {
      return 'anon-' + Math.random().toString(36).slice(2, 12);
    }
  }

  function loadHelpful() {
    try {
      const raw = localStorage.getItem('med_helpful');
      const arr = raw ? JSON.parse(raw) : [];
      const map = {};
      if (Array.isArray(arr)) arr.forEach((id) => { map[String(id)] = true; });
      return map;
    } catch (err) { return {}; }
  }

  function saveHelpful() {
    try { localStorage.setItem('med_helpful', JSON.stringify(Object.keys(state.helpful))); } catch (err) { /* ignore */ }
  }

  function toast(message, ms) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = message;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, ms || 2600);
  }

  async function api(path, opts) {
    const options = Object.assign({ method: 'GET', headers: {} }, opts || {});
    if (options.body !== undefined && typeof options.body !== 'string') {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(options.body);
    }
    let res;
    try {
      res = await fetch(path, options);
    } catch (err) {
      const e = new Error('네트워크 연결을 확인해 주세요.'); e.code = 'network'; throw e;
    }
    let data = null;
    try { data = await res.json(); } catch (err) { data = null; }
    if (!res.ok || !data || data.ok === false) {
      const e = new Error((data && data.message) || '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.');
      e.code = (data && data.error) || 'http_error';
      e.status = res.status;
      e.fields = (data && data.fields) || null;
      throw e;
    }
    return data;
  }

  // ───────────────────────────── 금지 패턴 (서버 Functions와 동일) ─────────────────────────────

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
  const BAD_WORDS = [
    '무직자대출', '신용불량자대출', '당일대출', '선불수수료', '무담보대출', '소액결제현금화',
    '휴대폰소액결제', '상품권현금화', '리볼빙현금화', '저신용대출', '일수대출',
    '토토사이트', '토토', '바카라', '카지노', '먹튀', '스포츠토토', '온라인카지노', '슬롯머신',
    '성인광고', '출장안마', '키스방', '룸싸롱', '조건만남', '비아그라', '오피사이트', '오피가이드',
    '텔레그램', '카톡문의', '카카오톡문의', '오픈채팅', '수익보장', '재택알바',
    '시발', '씨발', '병신', '개새끼',
  ];
  const BAD_PATTERNS = [
    /t\.me\//i, /telegram\.me\//i, /open\.kakao\.com/i, /kakaoopen/i,
    /bit\.ly\/|tinyurl\.com|goo\.gl\/|cutt\.ly\/|linktr\.ee\//i,
    /(카톡|카카오톡|텔레그램|오픈채팅|위챗|라인)\s*(문의|주소|아이디|추가|입장)/i,
    /(\S)\1{14,}/,
  ];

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
    return DOCTOR_RE.test(text);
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

  function hasContact(text) { return CONTACT_PATTERNS.some((re) => re.test(text)); }
  function hasBannedWord(text) {
    const lower = text.toLowerCase();
    return BAD_WORDS.some((word) => lower.includes(word.toLowerCase()));
  }
  function hasSpamPattern(text) {
    if (BAD_PATTERNS.some((re) => re.test(text))) return true;
    const links = text.match(/https?:\/\/[^\s]+/g) || [];
    return links.length >= 2;
  }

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

  function parseCostClient(value) {
    const raw = String(value === null || value === undefined ? '' : value).replace(/[,\s원₩]/g, '').trim();
    if (!/^\d{1,9}$/.test(raw)) return null;
    const n = parseInt(raw, 10);
    if (!Number.isFinite(n) || n < 0 || n > 100000000) return null;
    return n;
  }

  const RESERVED_NICKS = ['병원비노트', '병원비노트지기', '관리자', '운영자', 'admin'];

  function validateDraft(draft) {
    const limits = state.config.limits || FALLBACK_CONFIG.limits;
    const region = draft.region || '';
    const dept = draft.dept || '';
    const symptom = String(draft.symptom || '').replace(/\s+/g, ' ').trim();
    const treatment = String(draft.treatment || '').trim();
    const memo = String(draft.memo || '').trim();
    const nickname = String(draft.nickname || '').trim();
    const password = String(draft.password || '').trim();
    if (!state.config.regions.some((r) => r.key === region)) return { ok: false, field: 'region', message: '지역(시·도)을 골라 주세요.' };
    if (!state.config.depts.some((x) => x.key === dept)) return { ok: false, field: 'dept', message: '진료과를 골라 주세요.' };
    if (symptom.length < limits.symptomMin || symptom.length > limits.symptomMax) {
      return { ok: false, field: 'symptom', message: `증상·진료명은 ${limits.symptomMin}~${limits.symptomMax}자로 적어 주세요.` };
    }
    if (treatment.length < limits.treatmentMin || treatment.length > limits.treatmentMax) {
      return { ok: false, field: 'treatment', message: `치료·처치 요약은 ${limits.treatmentMin}~${limits.treatmentMax}자로 적어 주세요.` };
    }
    const cost = parseCostClient(draft.cost);
    if (cost === null) return { ok: false, field: 'cost', message: '본인부담금은 0~100,000,000원 사이의 숫자로 적어 주세요.' };
    if (!['covered', 'noncovered', 'mixed'].includes(draft.costType || '')) return { ok: false, field: 'costType', message: '급여/비급여/혼합 중에서 골라 주세요.' };
    if (!['claimed', 'not_claimed', 'none'].includes(draft.insurance || '')) return { ok: false, field: 'insurance', message: '실손보험 여부를 골라 주세요.' };
    if (memo.length > limits.memoMax) return { ok: false, field: 'memo', message: `한줄 메모는 ${limits.memoMax}자 이하로 적어 주세요.` };
    if (nickname.length > limits.nickMax) return { ok: false, field: 'nickname', message: `닉네임은 1~${limits.nickMax}자로 적어 주세요.` };
    if (RESERVED_NICKS.includes(nickname.toLowerCase())) return { ok: false, field: 'nickname', message: '사용할 수 없는 닉네임이에요.' };
    if (!/^\d{4}$/.test(password)) return { ok: false, field: 'password', message: '숫자 4자리 비밀번호를 입력해 주세요.' };
    const blocked = classifyContent(symptom, treatment, memo, nickname);
    if (blocked) return { ok: false, field: 'treatment', message: contentMessage(blocked), code: blocked };
    return { ok: true, cost };
  }

  // ───────────────────────────── 설정 ─────────────────────────────

  function normalizeConfig(raw) {
    const c = Object.assign({}, FALLBACK_CONFIG, raw || {});
    c.adsense = Object.assign({}, FALLBACK_CONFIG.adsense, (raw && raw.adsense) || {});
    c.adsense.slots = Object.assign({}, FALLBACK_CONFIG.adsense.slots, (raw && raw.adsense && raw.adsense.slots) || {});
    c.limits = Object.assign({}, FALLBACK_CONFIG.limits, (raw && raw.limits) || {});
    c.stats = Object.assign({}, FALLBACK_CONFIG.stats, (raw && raw.stats) || {});
    return c;
  }

  function deptLabel(key) {
    const d = state.config.depts.find((x) => x.key === key);
    return d ? `${d.emoji} ${d.label}` : key;
  }

  function regionLabel(key) {
    const r = state.config.regions.find((x) => x.key === key);
    return r ? r.label : key;
  }

  // ───────────────────────────── 라우팅 ─────────────────────────────

  function parseHash() {
    const raw = (typeof location !== 'undefined' && location.hash) ? location.hash : '#/';
    const hash = raw.replace(/^#/, '') || '/';
    const qIndex = hash.indexOf('?');
    const pathPart = qIndex >= 0 ? hash.slice(0, qIndex) : hash;
    const queryPart = qIndex >= 0 ? hash.slice(qIndex + 1) : '';
    const qs = new URLSearchParams(queryPart);
    const parts = pathPart.split('/').filter((p) => p !== '');
    if (parts.length === 0) return { view: 'list', qs };
    if (parts[0] === 'p' && parts[1] && /^\d+$/.test(parts[1])) return { view: 'detail', id: Number(parts[1]), qs };
    if (parts[0] === 'write') return { view: 'write', qs };
    return { view: 'list', qs };
  }

  function buildListHash(patch) {
    const merged = Object.assign({
      dept: state.list.dept, region: state.list.region, costType: state.list.costType,
      insurance: state.list.insurance, q: state.list.q, sort: state.list.sort, page: state.list.page,
    }, patch || {});
    const qs = new URLSearchParams();
    if (merged.dept) qs.set('dept', merged.dept);
    if (merged.region) qs.set('region', merged.region);
    if (merged.costType) qs.set('costType', merged.costType);
    if (merged.insurance) qs.set('insurance', merged.insurance);
    if (merged.q) qs.set('q', merged.q);
    if (merged.sort && merged.sort !== 'recent') qs.set('sort', merged.sort);
    if (merged.page && Number(merged.page) > 1) qs.set('page', String(merged.page));
    const s = qs.toString();
    return s ? `#/?${s}` : '#/';
  }

  function showView(name) {
    ['list', 'detail', 'write'].forEach((v) => {
      const el = document.getElementById(`view-${v}`);
      if (el) el.hidden = v !== name;
    });
    const navHome = $('#nav-home');
    if (navHome) navHome.classList.toggle('is-active', name === 'list');
    // 상세 화면의 중간 인아티클 광고는 화면이 보이는 상태에서만 ins를 만들고 push한다.
    if (name === 'detail') renderAdSlots();
    window.scrollTo({ top: 0, behavior: 'instant' in window ? 'instant' : 'auto' });
  }

  async function route() {
    const r = parseHash();
    if (r.view === 'detail') {
      showView('detail');
      await loadDetail(r.id);
      return;
    }
    if (r.view === 'write') {
      showView('write');
      fillWriteOptions();
      return;
    }
    showView('list');
    const qs = r.qs;
    state.list.dept = qs.get('dept') || '';
    state.list.region = qs.get('region') || '';
    state.list.costType = qs.get('costType') || '';
    state.list.insurance = qs.get('insurance') || '';
    state.list.q = qs.get('q') || '';
    state.list.sort = qs.get('sort') || 'recent';
    state.list.page = Math.max(1, parseInt(qs.get('page') || '1', 10) || 1);
    syncFilterUI();
    if (!state.statsLoaded) await loadStats();
    await loadList();
  }

  // ───────────────────────────── 통계/요약 카드 ─────────────────────────────

  function renderStats(stats) {
    const totals = stats.totals || {};
    const heroEl = $('#hero-stats');
    if (heroEl) {
      heroEl.innerHTML = `지금까지 <strong>${formatNumber(totals.posts || 0)}건</strong>의 병원비가 모였어요 · 평균 본인부담금 <strong>${formatWon(totals.avgCost || 0)}</strong> · 오늘 <strong>${formatNumber(totals.todayPosts || 0)}건</strong>`;
    }
    const boardEl = $('#board-stats');
    if (boardEl) boardEl.textContent = `기록 ${formatNumber(totals.posts || 0)}건 · 댓글 ${formatNumber(totals.comments || 0)}개`;

    const wrap = $('#dept-cards');
    if (!wrap) return;
    const depts = (stats.byDept || []).filter((d) => d.count > 0);
    if (depts.length === 0) {
      wrap.innerHTML = '<div class="empty" style="grid-column:1/-1;">아직 기록이 없어요. 첫 병원비를 남겨 주세요!</div>';
      return;
    }
    wrap.innerHTML = depts.map((d) => `
      <button type="button" class="dept-card${state.list.dept === d.key ? ' is-active' : ''}" data-dept-card="${escapeHtml(d.key)}" aria-label="${escapeHtml(d.label)} 기록 보기">
        <span class="dept-card-top"><span class="dept-card-emoji" aria-hidden="true">${escapeHtml(d.emoji)}</span>${escapeHtml(d.label)}</span>
        <span class="dept-card-avg">${formatWon(d.avg)}<small>평균</small></span>
        <span class="dept-card-range">최저 ${formatWon(d.min)} · 최고 ${formatWon(d.max)}</span>
        <span class="dept-card-count">기록 ${formatNumber(d.count)}건</span>
      </button>`).join('');
  }

  async function loadStats() {
    try {
      const stats = await api('/api/stats');
      state.statsLoaded = true;
      renderStats(stats);
    } catch (err) {
      const heroEl = $('#hero-stats');
      if (heroEl) heroEl.textContent = '통계를 불러오지 못했어요.';
    }
  }

  // ───────────────────────────── 목록 ─────────────────────────────

  function syncFilterUI() {
    const deptWrap = $('#dept-chips');
    if (deptWrap) {
      const items = [{ key: '', label: '전체 진료과' }].concat(state.config.depts.map((d) => ({ key: d.key, label: `${d.emoji} ${d.label}` })));
      deptWrap.innerHTML = items.map((d) => `<button type="button" class="chip${state.list.dept === d.key ? ' is-active' : ''}" data-filter="dept" data-value="${escapeHtml(d.key)}">${escapeHtml(d.label)}</button>`).join('');
    }
    const regionSel = $('#filter-region');
    if (regionSel) {
      regionSel.innerHTML = '<option value="">전국</option>' + state.config.regions.map((r) => `<option value="${escapeHtml(r.key)}">${escapeHtml(r.label)}</option>`).join('');
      regionSel.value = state.list.region;
    }
    const typeSel = $('#filter-costtype');
    if (typeSel) {
      typeSel.innerHTML = '<option value="">급여 구분 전체</option>' + state.config.costTypes.map((t) => `<option value="${escapeHtml(t.key)}">${escapeHtml(t.label)}</option>`).join('');
      typeSel.value = state.list.costType;
    }
    const insSel = $('#filter-insurance');
    if (insSel) {
      insSel.innerHTML = '<option value="">실손 전체</option>' + state.config.insuranceOptions.map((t) => `<option value="${escapeHtml(t.key)}">${escapeHtml(t.label)}</option>`).join('');
      insSel.value = state.list.insurance;
    }
    const sortSel = $('#filter-sort');
    if (sortSel) sortSel.value = state.list.sort;
    const searchInput = $('#search-input');
    if (searchInput && document.activeElement !== searchInput) searchInput.value = state.list.q;
    $$('#dept-cards .dept-card').forEach((el) => {
      el.classList.toggle('is-active', el.getAttribute('data-dept-card') === state.list.dept);
    });
  }

  function postItemHtml(p) {
    return `
      <li>
        <article class="post-card">
          <button type="button" class="post-hit" data-post-id="${p.id}" aria-label="${escapeHtml(p.symptom)} 상세 보기">
            <div class="post-top">
              <span class="badge badge-dept">${escapeHtml(p.deptEmoji)} ${escapeHtml(p.deptLabel.replace(/^\S+\s/, ''))}</span>
              <span class="badge">${escapeHtml(p.regionLabel)}</span>
              <span class="badge badge-cost-${escapeHtml(p.costType)}">${escapeHtml(p.costTypeLabel)}</span>
              <span class="badge">${escapeHtml(p.insuranceLabel)}</span>
            </div>
            <div class="post-main">
              <h3 class="post-symptom">${escapeHtml(p.symptom)}</h3>
              <span class="post-cost">${escapeHtml(p.costText)}<small>본인부담금</small></span>
            </div>
            <p class="post-treatment">${escapeHtml(p.treatmentExcerpt)}</p>
            <div class="post-foot">
              <span class="foot-helpful">👍 도움됐어요 ${formatNumber(p.helpfulCount)}</span>
              <span>💬 댓글 ${formatNumber(p.commentCount)}</span>
              <span>조회 ${formatNumber(p.views)}</span>
              <span>${escapeHtml(timeAgo(p.createdAt))}</span>
            </div>
          </button>
        </article>
      </li>`;
  }

  function renderPagination(data) {
    const nav = $('#pagination');
    if (!nav) return;
    if (!data || data.totalPages <= 1) { nav.innerHTML = ''; return; }
    const cur = data.page;
    const total = data.totalPages;
    const out = [];
    if (cur > 1) out.push(`<button type="button" class="btn btn-sm" data-page="${cur - 1}">← 이전</button>`);
    for (let p = 1; p <= total; p += 1) {
      if (total > 7 && p !== 1 && p !== total && Math.abs(p - cur) > 1) {
        if (out[out.length - 1] !== 'ellipsis') out.push('ellipsis');
        continue;
      }
      out.push(`<button type="button" class="btn btn-sm${p === cur ? ' is-current' : ''}" data-page="${p}"${p === cur ? ' aria-current="page"' : ''}>${p}</button>`);
    }
    if (cur < total) out.push(`<button type="button" class="btn btn-sm" data-page="${cur + 1}">다음 →</button>`);
    nav.innerHTML = out.map((x) => (x === 'ellipsis' ? '<span class="btn btn-sm" aria-hidden="true">…</span>' : x)).join('');
  }

  function renderList(data) {
    const listEl = $('#post-list');
    const emptyEl = $('#list-empty');
    const errEl = $('#list-error');
    if (errEl) errEl.hidden = true;
    if (!listEl) return;
    if (!data.posts || data.posts.length === 0) {
      listEl.innerHTML = '';
      if (emptyEl) emptyEl.hidden = false;
    } else {
      if (emptyEl) emptyEl.hidden = true;
      listEl.innerHTML = data.posts.map(postItemHtml).join('');
    }
    renderPagination(data);
  }

  async function loadList() {
    const errEl = $('#list-error');
    const listEl = $('#post-list');
    if (state.list.loading) return;
    state.list.loading = true;
    if (listEl && !state.list.data) listEl.innerHTML = '<li class="skeleton" style="height:88px;"></li><li class="skeleton" style="height:88px;"></li><li class="skeleton" style="height:88px;"></li>';
    const params = new URLSearchParams();
    if (state.list.dept) params.set('dept', state.list.dept);
    if (state.list.region) params.set('region', state.list.region);
    if (state.list.costType) params.set('costType', state.list.costType);
    if (state.list.insurance) params.set('insurance', state.list.insurance);
    if (state.list.q) params.set('q', state.list.q);
    if (state.list.sort) params.set('sort', state.list.sort);
    params.set('page', String(state.list.page));
    try {
      const data = await api(`/api/posts?${params.toString()}`);
      state.list.data = data;
      renderList(data);
    } catch (err) {
      if (listEl) listEl.innerHTML = '';
      if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
    } finally {
      state.list.loading = false;
    }
  }

  // ───────────────────────────── 상세 ─────────────────────────────

  function renderDetail() {
    const d = state.detail.data;
    const article = $('#post-article');
    const errEl = $('#detail-error');
    if (!article) return;
    if (errEl) errEl.hidden = true;
    if (!d) { article.innerHTML = ''; return; }
    const p = d.post;
    const isHelpful = Boolean(state.helpful[String(p.id)]);
    const helpfulCount = p.helpfulCount + (isHelpful && !p._countedHelpful ? 0 : 0);
    article.innerHTML = `
      <div class="detail-head">
        <h2 class="detail-symptom">${escapeHtml(p.symptom)}</h2>
        <div class="detail-cost">${escapeHtml(p.costText)}<small>본인부담금</small></div>
      </div>
      <div class="detail-tags">
        <span class="badge badge-dept">${escapeHtml(p.deptEmoji)} ${escapeHtml(p.deptLabel.replace(/^\S+\s/, ''))}</span>
        <span class="badge">📍 ${escapeHtml(p.regionLabel)}</span>
        <span class="badge badge-cost-${escapeHtml(p.costType)}">${escapeHtml(p.costTypeLabel)}</span>
        <span class="badge">${escapeHtml(p.insuranceLabel)}</span>
      </div>
      <div class="detail-meta-grid">
        <div class="detail-meta">진료과<strong>${escapeHtml(p.deptLabel)}</strong></div>
        <div class="detail-meta">지역<strong>${escapeHtml(p.regionLabel)}</strong></div>
        <div class="detail-meta">급여 구분<strong>${escapeHtml(p.costTypeLabel)}</strong></div>
        <div class="detail-meta">실손보험<strong>${escapeHtml(p.insuranceLabel)}</strong></div>
      </div>
      <div class="detail-block">
        <h3>치료·처치 요약</h3>
        <p>${escapeHtml(p.treatment)}</p>
      </div>
      ${p.memo ? `<div class="detail-block"><h3>한줄 메모</h3><p class="detail-memo">${escapeHtml(p.memo)}</p></div>` : ''}
      <div class="detail-actions">
        <button type="button" class="helpful-btn${isHelpful ? ' is-on' : ''}" id="btn-helpful" data-post-id="${p.id}" aria-pressed="${isHelpful ? 'true' : 'false'}">
          👍 도움됐어요 <span id="helpful-count">${formatNumber(helpfulCount)}</span>
        </button>
        <div class="detail-sub-actions">
          <button type="button" class="btn btn-sm btn-ghost" id="btn-report-post">🚩 신고</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btn-delete-post">🗑️ 삭제</button>
        </div>
      </div>
      <div class="detail-foot">
        <span>작성자 ${escapeHtml(p.authorNick)}</span>
        <span>${escapeHtml(fmtDateTime(p.createdAt))}</span>
        <span>조회 ${formatNumber(p.views)}</span>
      </div>`;

    const comments = (d.comments || []).slice().sort((a, b) => (a.createdAt < b.createdAt ? -1 : a.createdAt > b.createdAt ? 1 : a.id - b.id));
    const listEl = $('#comment-list');
    const countEl = $('#comment-count');
    const emptyEl = $('#comment-empty');
    if (countEl) countEl.textContent = String(comments.length);
    if (listEl) {
      listEl.innerHTML = comments.map((c) => `
        <li class="comment" data-comment-id="${c.id}">
          <div class="comment-head">
            <span><span class="comment-nick">${escapeHtml(c.authorNick || '익명')}</span> · ${escapeHtml(timeAgo(c.createdAt))}</span>
            <span class="comment-actions">
              <button type="button" data-comment-delete="${c.id}">삭제</button>
              <button type="button" data-comment-report="${c.id}">신고</button>
            </span>
          </div>
          <p class="comment-body">${escapeHtml(c.body)}</p>
        </li>`).join('');
    }
    if (emptyEl) emptyEl.hidden = comments.length > 0;
  }

  async function loadDetail(id) {
    state.detail.postId = id;
    state.detail.data = null;
    const article = $('#post-article');
    const errEl = $('#detail-error');
    if (article) article.innerHTML = '<div class="skeleton" style="height:220px;"></div>';
    if (errEl) errEl.hidden = true;
    try {
      const data = await api(`/api/posts/${id}`);
      state.detail.data = data;
      renderDetail();
    } catch (err) {
      if (article) article.innerHTML = '';
      if (errEl) { errEl.textContent = err.message; errEl.hidden = false; }
    }
  }

  // ───────────────────────────── 모달 ─────────────────────────────

  function openModal(opts) {
    const modal = $('#modal');
    if (!modal) return;
    $('#modal-title').textContent = opts.title || '';
    $('#modal-body').innerHTML = opts.bodyHtml || '';
    $('#modal-error').textContent = '';
    const confirmBtn = $('#modal-confirm');
    confirmBtn.textContent = opts.confirmLabel || '확인';
    confirmBtn.className = 'btn ' + (opts.danger ? 'btn-danger' : 'btn-primary');
    confirmBtn.disabled = false;
    state.modal.onConfirm = opts.onConfirm || null;
    modal.hidden = false;
    const focusEl = modal.querySelector('input, textarea, select');
    if (focusEl) setTimeout(() => focusEl.focus(), 30);
  }

  function closeModal() {
    const modal = $('#modal');
    if (modal) modal.hidden = true;
    state.modal.onConfirm = null;
  }

  function openReportModal(targetType, id) {
    const reasons = state.config.reportReasons.map((r) => `<option value="${escapeHtml(r.key)}">${escapeHtml(r.label)}</option>`).join('');
    openModal({
      title: '🚩 신고하기',
      bodyHtml: `
        <p style="margin:0 0 8px;">신고가 <strong>3회</strong> 누적되면 자동으로 가려져요. 병원을 특정하거나 개인정보가 담긴 내용을 알려 주세요.</p>
        <div class="field"><label for="m-reason">신고 사유</label><select id="m-reason">${reasons}</select></div>
        <div class="field"><label for="m-detail">설명 (선택)</label><textarea id="m-detail" rows="2" maxlength="200" placeholder="예) 병원 이름이 적혀 있어요"></textarea></div>`,
      confirmLabel: '신고 접수',
      danger: true,
      onConfirm: async () => {
        const reason = $('#m-reason').value;
        const detail = $('#m-detail').value;
        const data = await api('/api/report', {
          method: 'POST',
          body: { targetType, targetId: id, reason, detail, voter: state.voter },
        });
        toast(data.message || '신고가 접수됐어요.');
        return true;
      },
    });
  }

  function openDeletePostModal(id) {
    openModal({
      title: '🗑️ 기록 삭제',
      bodyHtml: `
        <p style="margin:0 0 8px;">작성할 때 정한 <strong>숫자 4자리 비밀번호</strong>를 입력하면 기록과 댓글이 모두 삭제돼요.</p>
        <div class="field"><label for="m-password">삭제 비밀번호</label><input id="m-password" type="password" inputmode="numeric" maxlength="4" placeholder="0000"></div>`,
      confirmLabel: '삭제',
      danger: true,
      onConfirm: async () => {
        const password = ($('#m-password').value || '').trim();
        const data = await api(`/api/posts/${id}/delete`, { method: 'POST', body: { password } });
        toast(data.message || '기록을 삭제했어요.');
        location.hash = buildListHash({});
        return true;
      },
    });
  }

  function openDeleteCommentModal(id) {
    openModal({
      title: '🗑️ 댓글 삭제',
      bodyHtml: `
        <p style="margin:0 0 8px;">댓글을 쓸 때 정한 <strong>숫자 4자리 비밀번호</strong>를 입력해 주세요.</p>
        <div class="field"><label for="m-password">삭제 비밀번호</label><input id="m-password" type="password" inputmode="numeric" maxlength="4" placeholder="0000"></div>`,
      confirmLabel: '삭제',
      danger: true,
      onConfirm: async () => {
        const password = ($('#m-password').value || '').trim();
        const data = await api(`/api/comments/${id}/delete`, { method: 'POST', body: { password } });
        toast(data.message || '댓글을 삭제했어요.');
        await loadDetail(state.detail.postId);
        return true;
      },
    });
  }

  // ───────────────────────────── 글쓰기 ─────────────────────────────

  function fillWriteOptions() {
    const regionSel = $('#w-region');
    if (regionSel && regionSel.options.length === 0) {
      regionSel.innerHTML = '<option value="">지역 선택</option>' + state.config.regions.map((r) => `<option value="${escapeHtml(r.key)}">${escapeHtml(r.label)}</option>`).join('');
    }
    const deptSel = $('#w-dept');
    if (deptSel && deptSel.options.length === 0) {
      deptSel.innerHTML = '<option value="">진료과 선택</option>' + state.config.depts.map((d) => `<option value="${escapeHtml(d.key)}">${escapeHtml(d.emoji + ' ' + d.label)}</option>`).join('');
    }
  }

  function readWriteDraft() {
    const costType = ($('input[name="costType"]:checked') || {}).value || '';
    const insurance = ($('input[name="insurance"]:checked') || {}).value || '';
    return {
      region: ($('#w-region') || {}).value || '',
      dept: ($('#w-dept') || {}).value || '',
      symptom: ($('#w-symptom') || {}).value || '',
      treatment: ($('#w-treatment') || {}).value || '',
      cost: ($('#w-cost') || {}).value || '',
      costType,
      insurance,
      memo: ($('#w-memo') || {}).value || '',
      nickname: ($('#w-nickname') || {}).value || '',
      password: ($('#w-password') || {}).value || '',
      website: ($('#w-website') || {}).value || '',
    };
  }

  function liveFilterCheck() {
    const warn = $('#write-filter-warn');
    if (!warn) return null;
    const draft = readWriteDraft();
    const code = classifyContent(draft.symptom, draft.treatment, draft.memo, draft.nickname);
    if (code) {
      warn.textContent = '🚫 ' + contentMessage(code);
      warn.hidden = false;
      return code;
    }
    warn.hidden = true;
    return null;
  }

  function updateCostPreview() {
    const input = $('#w-cost');
    const preview = $('#cost-preview');
    if (!input || !preview) return;
    const digits = String(input.value || '').replace(/[^\d]/g, '').slice(0, 9);
    input.value = digits;
    const cost = parseCostClient(digits);
    preview.textContent = cost === null ? '' : `= ${formatWon(cost)} (본인부담금)`;
  }

  async function submitWrite(ev) {
    ev.preventDefault();
    const errEl = $('#write-error');
    if (errEl) errEl.textContent = '';
    const draft = readWriteDraft();
    const checked = validateDraft(draft);
    if (!checked.ok) {
      if (errEl) errEl.textContent = checked.message;
      const fieldId = { region: '#w-region', dept: '#w-dept', symptom: '#w-symptom', treatment: '#w-treatment', cost: '#w-cost', costType: '#w-costtype', insurance: '#w-insurance', memo: '#w-memo', nickname: '#w-nickname', password: '#w-password' }[checked.field];
      const fieldEl = fieldId ? $(fieldId) : null;
      if (fieldEl) {
        fieldEl.setAttribute('aria-invalid', 'true');
        if (fieldEl.focus) fieldEl.focus();
      }
      liveFilterCheck();
      return;
    }
    const btn = $('#btn-submit-post');
    if (btn) btn.disabled = true;
    try {
      const data = await api('/api/posts', {
        method: 'POST',
        body: {
          region: draft.region, dept: draft.dept, symptom: draft.symptom, treatment: draft.treatment,
          cost: checked.cost, costType: draft.costType, insurance: draft.insurance, memo: draft.memo,
          nickname: draft.nickname, password: draft.password, website: draft.website, voter: state.voter,
        },
      });
      toast(data.message || '기록을 남겼어요.');
      const form = $('#write-form');
      if (form) form.reset();
      $$('.field input, .field textarea, .field select').forEach((el) => el.removeAttribute('aria-invalid'));
      updateCostPreview();
      liveFilterCheck();
      state.statsLoaded = false;
      location.hash = `#/p/${data.post.id}`;
    } catch (err) {
      if (errEl) errEl.textContent = err.message;
      if (err.fields) {
        Object.keys(err.fields).forEach((f) => {
          const fieldId = { region: '#w-region', dept: '#w-dept', symptom: '#w-symptom', treatment: '#w-treatment', cost: '#w-cost', memo: '#w-memo', nickname: '#w-nickname', password: '#w-password' }[f];
          if (fieldId && $(fieldId)) $(fieldId).setAttribute('aria-invalid', 'true');
        });
      }
      liveFilterCheck();
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // ───────────────────────────── 광고 슬롯 ─────────────────────────────

  function renderAdSlots() {
    const ads = (state.config && state.config.adsense) || {};
    const detailView = document.getElementById('view-detail');
    $$('[data-med-ad]').forEach((wrap) => {
      const key = wrap.getAttribute('data-med-ad');
      const slot = ads.slots && ads.slots[key] ? String(ads.slots[key]) : '';
      const placeholder = wrap.querySelector('[data-ad-placeholder]');
      // 중간 인아티클은 상세 화면이 보이기 전에 push하면 크기 0으로 처리돼 광고가 뜨지 않으므로,
      // 상세 화면이 열렸을 때(showView('detail')) 다시 불려 생성·push된다.
      if (key === 'mid' && detailView && detailView.hidden) return;
      if (ads.enabled && slot) {
        if (placeholder) placeholder.hidden = true;
        if (!wrap.querySelector('ins.adsbygoogle')) {
          const ins = document.createElement('ins');
          ins.className = 'adsbygoogle';
          ins.style.display = 'block';
          ins.setAttribute('data-ad-client', ads.client);
          ins.setAttribute('data-ad-slot', slot);
          if (key === 'mid') {
            ins.setAttribute('data-ad-layout', 'in-article');
            ins.setAttribute('data-ad-format', 'fluid');
          } else {
            // 상단·하단 모두 반응형 디스플레이 단위(data-ad-format=auto)
            ins.setAttribute('data-ad-format', 'auto');
            ins.setAttribute('data-full-width-responsive', 'true');
          }
          wrap.appendChild(ins);
          try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (err) { /* ignore */ }
        }
      } else if (placeholder) {
        placeholder.hidden = false;
      }
    });
  }

  // ───────────────────────────── 이벤트 ─────────────────────────────

  function bindEvents() {
    const btnWrite = $('#btn-write');
    if (btnWrite) btnWrite.addEventListener('click', () => { location.hash = '#/write'; });
    const btnWriteHero = $('#btn-write-hero');
    if (btnWriteHero) btnWriteHero.addEventListener('click', () => { location.hash = '#/write'; });
    const btnBack = $('#btn-back');
    if (btnBack) btnBack.addEventListener('click', () => { location.hash = buildListHash({}); });
    const btnWriteCancel = $('#btn-write-cancel');
    if (btnWriteCancel) btnWriteCancel.addEventListener('click', () => { location.hash = buildListHash({}); });

    const deptWrap = $('#dept-chips');
    if (deptWrap) {
      deptWrap.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-filter]');
        if (!btn) return;
        location.hash = buildListHash({ dept: btn.getAttribute('data-value') || '', page: 1 });
      });
    }
    const deptCards = $('#dept-cards');
    if (deptCards) {
      deptCards.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-dept-card]');
        if (!btn) return;
        const key = btn.getAttribute('data-dept-card') || '';
        location.hash = buildListHash({ dept: state.list.dept === key ? '' : key, page: 1 });
      });
    }
    const bindSelect = (sel, key) => {
      const el = $(sel);
      if (el) el.addEventListener('change', () => { location.hash = buildListHash({ [key]: el.value, page: 1 }); });
    };
    bindSelect('#filter-region', 'region');
    bindSelect('#filter-costtype', 'costType');
    bindSelect('#filter-insurance', 'insurance');
    bindSelect('#filter-sort', 'sort');

    const searchForm = $('#search-form');
    if (searchForm) {
      searchForm.addEventListener('submit', (ev) => {
        ev.preventDefault();
        const q = ($('#search-input').value || '').replace(/\s+/g, ' ').trim().slice(0, 40);
        location.hash = buildListHash({ q, page: 1 });
      });
    }
    const pagination = $('#pagination');
    if (pagination) {
      pagination.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-page]');
        if (!btn) return;
        location.hash = buildListHash({ page: Number(btn.getAttribute('data-page')) });
      });
    }
    const postList = $('#post-list');
    if (postList) {
      postList.addEventListener('click', (ev) => {
        const hit = ev.target.closest('[data-post-id]');
        if (!hit) return;
        location.hash = `#/p/${hit.getAttribute('data-post-id')}`;
      });
    }

    const article = $('#post-article');
    if (article) {
      article.addEventListener('click', async (ev) => {
        const helpfulBtn = ev.target.closest('#btn-helpful');
        if (helpfulBtn) {
          const id = helpfulBtn.getAttribute('data-post-id');
          helpfulBtn.disabled = true;
          try {
            const data = await api(`/api/posts/${id}/helpful`, { method: 'POST', body: { voter: state.voter } });
            if (data.myHelpful) state.helpful[String(id)] = true; else delete state.helpful[String(id)];
            saveHelpful();
            const countEl = $('#helpful-count');
            if (countEl) countEl.textContent = formatNumber(data.helpfulCount);
            helpfulBtn.classList.toggle('is-on', Boolean(data.myHelpful));
            helpfulBtn.setAttribute('aria-pressed', data.myHelpful ? 'true' : 'false');
            if (state.detail.data && state.detail.data.post) state.detail.data.post.helpfulCount = data.helpfulCount;
            toast(data.message || '도움됐어요!');
          } catch (err) { toast(err.message); }
          finally { helpfulBtn.disabled = false; }
          return;
        }
        if (ev.target.closest('#btn-report-post')) { openReportModal('post', state.detail.postId); return; }
        if (ev.target.closest('#btn-delete-post')) { openDeletePostModal(state.detail.postId); }
      });
    }

    const commentList = $('#comment-list');
    if (commentList) {
      commentList.addEventListener('click', (ev) => {
        const del = ev.target.closest('[data-comment-delete]');
        if (del) { openDeleteCommentModal(Number(del.getAttribute('data-comment-delete'))); return; }
        const rep = ev.target.closest('[data-comment-report]');
        if (rep) openReportModal('comment', Number(rep.getAttribute('data-comment-report')));
      });
    }

    const commentForm = $('#comment-form');
    if (commentForm) {
      commentForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const errEl = $('#comment-error');
        if (errEl) errEl.textContent = '';
        const body = ($('#c-body').value || '').trim();
        const nickname = ($('#c-nickname').value || '').trim();
        const password = ($('#c-password').value || '').trim();
        if (!body) { if (errEl) errEl.textContent = '댓글 내용을 적어 주세요.'; return; }
        const blocked = classifyContent(body, nickname);
        if (blocked) { if (errEl) errEl.textContent = contentMessage(blocked); return; }
        if (!/^\d{4}$/.test(password)) { if (errEl) errEl.textContent = '숫자 4자리 비밀번호를 입력해 주세요.'; return; }
        const btn = $('#btn-submit-comment');
        if (btn) btn.disabled = true;
        try {
          await api(`/api/posts/${state.detail.postId}/comments`, {
            method: 'POST',
            body: { body, nickname, password, website: ($('#c-website') || {}).value || '', voter: state.voter },
          });
          toast('댓글을 등록했어요.');
          $('#c-body').value = '';
          await loadDetail(state.detail.postId);
        } catch (err) {
          if (errEl) errEl.textContent = err.message;
        } finally {
          if (btn) btn.disabled = false;
        }
      });
    }

    const writeForm = $('#write-form');
    if (writeForm) {
      writeForm.addEventListener('submit', submitWrite);
      writeForm.addEventListener('input', (ev) => {
        if (ev.target && ev.target.setAttribute) ev.target.removeAttribute('aria-invalid');
        if (ev.target && ev.target.id === 'w-cost') updateCostPreview();
        liveFilterCheck();
      });
      writeForm.addEventListener('change', liveFilterCheck);
      const quick = $$('.cost-quick button');
      quick.forEach((b) => b.addEventListener('click', () => {
        const input = $('#w-cost');
        if (input) { input.value = b.getAttribute('data-cost') || ''; updateCostPreview(); }
      }));
    }

    const modal = $('#modal');
    if (modal) {
      modal.addEventListener('click', (ev) => { if (ev.target === modal) closeModal(); });
      const closeBtn = $('#modal-close');
      if (closeBtn) closeBtn.addEventListener('click', closeModal);
      const cancelBtn = $('#modal-cancel');
      if (cancelBtn) cancelBtn.addEventListener('click', closeModal);
      const confirmBtn = $('#modal-confirm');
      if (confirmBtn) {
        confirmBtn.addEventListener('click', async () => {
          if (!state.modal.onConfirm) { closeModal(); return; }
          const errEl = $('#modal-error');
          if (errEl) errEl.textContent = '';
          confirmBtn.disabled = true;
          try {
            const ok = await state.modal.onConfirm();
            if (ok) closeModal();
          } catch (err) {
            if (errEl) errEl.textContent = err.message || '처리하지 못했어요.';
          } finally {
            confirmBtn.disabled = false;
          }
        });
      }
    }
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && modal && !modal.hidden) closeModal();
    });
    window.addEventListener('hashchange', route);
  }

  async function init() {
    state.voter = getVoterId();
    state.helpful = loadHelpful();
    try {
      const cfg = await api('/api/config');
      state.config = normalizeConfig(cfg);
      if (cfg.stats) renderStats({ totals: cfg.stats, byDept: [] });
    } catch (err) {
      state.config = FALLBACK_CONFIG;
    }
    renderAdSlots();
    bindEvents();
    await route();
  }

  // Core 노출 (QuickJS/단위 테스트용)
  window.MedNoteCore = {
    FALLBACK_CONFIG, escapeHtml, formatNumber, formatWon, fmtDate, fmtDateTime, timeAgo,
    classifyContent, contentMessage, validateDraft, parseCostClient,
    parseHash, buildListHash, normalizeConfig, deptLabel, regionLabel,
    hasHospitalName, hasAddress, hasContact, hasSpamPattern, hasBannedWord,
    HOSPITAL_SUFFIXES, GENERIC_HOSPITAL_PREFIXES,
  };

  if (typeof document !== 'undefined' && document.addEventListener) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
  }
})();
