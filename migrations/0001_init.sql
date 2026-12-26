-- 🏥 병원비노트 (med.1yeol.com) — Cloudflare D1 / SQLite schema
-- 계정의 D1 무료 슬롯(10개)이 가득 차 있어 kw-analyzer-db 안에 med_ 프리픽스로 공용 저장한다.
-- 적용: wrangler d1 execute kw-analyzer-db --remote --file=migrations/0001_init.sql  (또는 work/med-1yeol-deploy/cf.py)
-- 기존 sj_(사장톡)·wf_·tr_ 테이블과 충돌 없음.

CREATE TABLE IF NOT EXISTS med_posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  region TEXT NOT NULL CHECK (region IN ('seoul','gyeonggi','incheon','busan','daegu','gwangju','daejeon','ulsan','sejong','gangwon','chungbuk','chungnam','jeonbuk','jeonnam','gyeongbuk','gyeongnam','jeju')),
  dept TEXT NOT NULL CHECK (dept IN ('internal','ent','ortho','dental','derma','ophth','obgyn','uro','hanui','er','other')),
  symptom TEXT NOT NULL,
  treatment TEXT NOT NULL,
  cost INTEGER NOT NULL CHECK (cost >= 0 AND cost <= 100000000),
  cost_type TEXT NOT NULL DEFAULT 'covered' CHECK (cost_type IN ('covered','noncovered','mixed')),
  insurance TEXT NOT NULL DEFAULT 'none' CHECK (insurance IN ('claimed','not_claimed','none')),
  memo TEXT NOT NULL DEFAULT '',
  author_nick TEXT NOT NULL DEFAULT '익명',
  ip_prefix TEXT NOT NULL DEFAULT '',
  ip_hash TEXT NOT NULL DEFAULT '',
  password_hash TEXT NOT NULL DEFAULT 'seed-account-disabled',
  password_salt TEXT NOT NULL DEFAULT '',
  views INTEGER NOT NULL DEFAULT 0,
  is_hidden INTEGER NOT NULL DEFAULT 0,
  is_seed INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS med_idx_posts_feed ON med_posts (is_hidden, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS med_idx_posts_dept ON med_posts (dept, is_hidden, created_at DESC);
CREATE INDEX IF NOT EXISTS med_idx_posts_region ON med_posts (region, is_hidden, created_at DESC);
CREATE INDEX IF NOT EXISTS med_idx_posts_ip ON med_posts (ip_hash, created_at DESC);

CREATE TABLE IF NOT EXISTS med_comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL,
  body TEXT NOT NULL,
  author_nick TEXT NOT NULL DEFAULT '익명',
  ip_prefix TEXT NOT NULL DEFAULT '',
  ip_hash TEXT NOT NULL DEFAULT '',
  password_hash TEXT NOT NULL DEFAULT 'seed-account-disabled',
  password_salt TEXT NOT NULL DEFAULT '',
  is_hidden INTEGER NOT NULL DEFAULT 0,
  is_seed INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS med_idx_comments_post ON med_comments (post_id, is_hidden, created_at ASC, id ASC);
CREATE INDEX IF NOT EXISTS med_idx_comments_ip ON med_comments (ip_hash, created_at DESC);

CREATE TABLE IF NOT EXISTS med_reactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL,
  reactor_key TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (post_id, reactor_key)
);
CREATE INDEX IF NOT EXISTS med_idx_reactions_post ON med_reactions (post_id);

CREATE TABLE IF NOT EXISTS med_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  target_type TEXT NOT NULL CHECK (target_type IN ('post', 'comment')),
  target_id INTEGER NOT NULL,
  reporter_key TEXT NOT NULL,
  reason TEXT NOT NULL CHECK (reason IN ('hospital_info', 'false_info', 'abuse', 'spam', 'other')),
  detail TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
  created_at TEXT NOT NULL,
  UNIQUE (target_type, target_id, reporter_key)
);
CREATE INDEX IF NOT EXISTS med_idx_reports_target ON med_reports (target_type, target_id, status);
CREATE INDEX IF NOT EXISTS med_idx_reports_status ON med_reports (status, created_at DESC);

CREATE TABLE IF NOT EXISTS med_rate_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  client_key TEXT NOT NULL,
  action TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS med_idx_rate_events ON med_rate_events (client_key, action, created_at);

CREATE TABLE IF NOT EXISTS med_views_daily (
  day TEXT PRIMARY KEY,
  views INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS med_blocks (
  ip_hash TEXT PRIMARY KEY,
  ip_prefix TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
