/* 🏥 병원비노트 — 관리자 페이지 스크립트 */
(function () {
  'use strict';

  const state = { tab: 'overview', postsStatus: 'all', postsQuery: '', commentsStatus: 'all', reportsStatus: 'open' };
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function esc(v) {
    return String(v === null || v === undefined ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function num(n) { const x = Number(n) || 0; return x.toLocaleString('en-US'); }
  function won(n) { return num(n) + '원'; }
  function dt(iso) {
    const ms = Date.parse(iso);
    if (!Number.isFinite(ms)) return '';
    const d = new Date(ms + 9 * 3600 * 1000);
    const p = (n) => String(n).padStart(2, '0');
    return `${d.getUTCFullYear()}.${p(d.getUTCMonth() + 1)}.${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
  }
  function toast(msg, ms) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = msg; el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, ms || 2400);
  }
  function showError(msg) {
    const el = $('#admin-error');
    if (!el) return;
    if (!msg) { el.hidden = true; el.textContent = ''; return; }
    el.textContent = msg; el.hidden = false;
  }

  async function api(path, opts) {
    const options = Object.assign({ method: 'GET', headers: {}, credentials: 'same-origin' }, opts || {});
    if (options.body !== undefined && typeof options.body !== 'string') {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(options.body);
    }
    const res = await fetch(path, options);
    let data = null;
    try { data = await res.json(); } catch (err) { data = null; }
    if (!res.ok || !data || data.ok === false) {
      const e = new Error((data && data.message) || '요청을 처리하지 못했어요.');
      e.status = res.status; e.code = data && data.error;
      throw e;
    }
    return data;
  }

  // ── 인증 ──
  async function checkSession() {
    try {
      const me = await api('/api/admin/me');
      if (me.authenticated) showApp(); else showLogin();
    } catch (err) {
      showLogin();
    }
  }
  function showLogin() {
    $('#login-view').hidden = false;
    $('#app-view').hidden = true;
    $('#btn-logout').hidden = true;
  }
  function showApp() {
    $('#login-view').hidden = true;
    $('#app-view').hidden = false;
    $('#btn-logout').hidden = false;
    switchTab(state.tab);
  }

  function switchTab(tab) {
    state.tab = tab;
    $$('#admin-tabs .chip').forEach((b) => b.classList.toggle('is-active', b.getAttribute('data-tab') === tab));
    ['overview', 'posts', 'comments', 'reports', 'blocks'].forEach((t) => {
      const el = $(`#tab-${t}`);
      if (el) el.hidden = t !== tab;
    });
    showError('');
    if (tab === 'overview') loadOverview();
    else if (tab === 'posts') loadPosts();
    else if (tab === 'comments') loadComments();
    else if (tab === 'reports') loadReports();
    else if (tab === 'blocks') loadBlocks();
  }

  // ── 개요 ──
  async function loadOverview() {
    const panel = $('#tab-overview');
    panel.innerHTML = '<div class="admin-empty">불러오는 중…</div>';
    try {
      const { stats } = await api('/api/admin/overview');
      const t = stats.totals;
      const badge = $('#report-badge');
      if (badge) badge.textContent = t.openReports ? `(${t.openReports})` : '';
      const maxDay = Math.max(1, ...stats.daily.map((d) => Math.max(d.posts, d.comments, d.views)));
      panel.innerHTML = `
        <div class="stat-cards">
          <div class="stat-card"><div class="lab">공개 기록</div><div class="val">${num(t.posts)}</div></div>
          <div class="stat-card"><div class="lab">공개 댓글</div><div class="val">${num(t.comments)}</div></div>
          <div class="stat-card"><div class="lab">도움됐어요</div><div class="val">${num(t.helpful)}</div></div>
          <div class="stat-card"><div class="lab">누적 조회</div><div class="val">${num(t.views)}</div></div>
          <div class="stat-card${t.openReports ? ' is-alert' : ''}"><div class="lab">미처리 신고</div><div class="val">${num(t.openReports)}</div></div>
          <div class="stat-card"><div class="lab">가려진 기록·댓글</div><div class="val">${num(t.hiddenPosts)} · ${num(t.hiddenComments)}</div></div>
          <div class="stat-card"><div class="lab">차단 IP 해시</div><div class="val">${num(t.blockedIps)}</div></div>
          <div class="stat-card"><div class="lab">최근 14일 신규</div><div class="val">${num(stats.daily.reduce((a, d) => a + d.posts, 0))}</div></div>
        </div>
        <h3 class="admin-section-title">진료과별 평균 본인부담금</h3>
        <div class="admin-card-block table-scroll">
          <table class="daily-table">
            <thead><tr><th>진료과</th><th>기록</th><th>평균</th><th>최저</th><th>최고</th></tr></thead>
            <tbody>${stats.byDept.filter((d) => d.count > 0).map((d) => `
              <tr><td>${esc(d.emoji)} ${esc(d.label)}</td><td>${num(d.count)}</td><td>${d.avg === null ? '-' : won(d.avg)}</td><td>${d.min === null ? '-' : won(d.min)}</td><td>${d.max === null ? '-' : won(d.max)}</td></tr>`).join('')}
            </tbody>
          </table>
        </div>
        <h3 class="admin-section-title">최근 14일 (KST · 시드 제외)</h3>
        <div class="table-scroll">
          <table class="daily-table">
            <thead><tr><th>날짜</th><th>새 기록</th><th>새 댓글</th><th>조회</th><th>추이</th></tr></thead>
            <tbody>${stats.daily.slice().reverse().map((d) => `
              <tr><td>${esc(d.day)}</td><td>${num(d.posts)}</td><td>${num(d.comments)}</td><td>${num(d.views)}</td>
              <td style="text-align:left;"><div style="height:8px;width:${Math.round((Math.max(d.posts, d.comments, d.views) / maxDay) * 100)}%;background:var(--accent);border-radius:4px;min-width:2px;"></div></td></tr>`).join('')}
            </tbody>
          </table>
        </div>
        <h3 class="admin-section-title">조회수 TOP 5</h3>
        <div class="admin-list">${stats.topPosts.map((p) => `
          <div class="admin-item">
            <div class="admin-item-title">${esc(p.symptom)} <span class="admin-meta">· ${won(p.cost)}</span></div>
            <div class="admin-meta">#${p.id} · 조회 ${num(p.views)} · 도움됐어요 ${num(p.helpfulCount)} · 댓글 ${num(p.commentCount)}</div>
          </div>`).join('') || '<div class="admin-empty">기록이 없어요.</div>'}</div>`;
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      panel.innerHTML = `<div class="admin-empty">${esc(err.message)}</div>`;
    }
  }

  // ── 기록 ──
  async function loadPosts() {
    const wrap = $('#posts-list');
    wrap.innerHTML = '<div class="admin-empty">불러오는 중…</div>';
    try {
      const params = new URLSearchParams({ status: state.postsStatus });
      if (state.postsQuery) params.set('q', state.postsQuery);
      const { posts } = await api(`/api/admin/posts?${params.toString()}`);
      if (!posts.length) { wrap.innerHTML = '<div class="admin-empty">해당하는 기록이 없어요.</div>'; return; }
      wrap.innerHTML = posts.map((p) => `
        <div class="admin-item${p.isHidden ? ' is-hidden' : ''}" data-post-item="${p.id}">
          <div class="admin-item-head">
            <span class="badge badge-dept">${esc(p.deptLabel)}</span>
            <span class="badge">${esc(p.regionLabel)}</span>
            <span class="badge">${esc(p.costTypeLabel)}</span>
            <span class="badge">${esc(p.insuranceLabel)}</span>
            ${p.isSeed ? '<span class="badge">시드</span>' : ''}
            ${p.isHidden ? '<span class="badge badge-danger">가려짐</span>' : ''}
            ${p.reportCount ? `<span class="badge badge-warn">신고 ${p.reportCount}</span>` : ''}
          </div>
          <div class="admin-item-title">#${p.id} · ${esc(p.symptom)} <span style="color:var(--price);">${won(p.cost)}</span></div>
          <p class="admin-item-body">${esc(p.treatment)}${p.memo ? `\n메모: ${esc(p.memo)}` : ''}</p>
          <div class="admin-meta">작성 ${esc(p.authorNick)} · IP ${esc(p.ipPrefix || '-')} · ${esc(dt(p.createdAt))} · 조회 ${num(p.views)} · 도움 ${num(p.helpfulCount)} · 댓글 ${num(p.commentCount)} · 해시 ${esc((p.ipHash || '').slice(0, 12))}</div>
          <div class="admin-item-actions">
            ${p.isHidden
              ? `<button type="button" class="btn btn-sm" data-action="restore-post" data-id="${p.id}">복원</button>`
              : `<button type="button" class="btn btn-sm" data-action="hide-post" data-id="${p.id}">가리기</button>`}
            <button type="button" class="btn btn-sm btn-danger" data-action="delete-post" data-id="${p.id}">삭제</button>
            <button type="button" class="btn btn-sm" data-action="block-post" data-id="${p.id}">IP 해시 차단</button>
          </div>
        </div>`).join('');
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      wrap.innerHTML = `<div class="admin-empty">${esc(err.message)}</div>`;
    }
  }

  // ── 댓글 ──
  async function loadComments() {
    const wrap = $('#comments-list');
    wrap.innerHTML = '<div class="admin-empty">불러오는 중…</div>';
    try {
      const { comments } = await api(`/api/admin/comments?status=${encodeURIComponent(state.commentsStatus)}`);
      if (!comments.length) { wrap.innerHTML = '<div class="admin-empty">댓글이 없어요.</div>'; return; }
      wrap.innerHTML = comments.map((c) => `
        <div class="admin-item${c.isHidden ? ' is-hidden' : ''}">
          <div class="admin-item-head">
            <span class="badge">기록 #${c.postId}</span>
            <span>${esc(c.postSymptom)}</span>
            ${c.isHidden ? '<span class="badge badge-danger">가려짐</span>' : ''}
            ${c.reportCount ? `<span class="badge badge-warn">신고 ${c.reportCount}</span>` : ''}
            ${c.isSeed ? '<span class="badge">시드</span>' : ''}
          </div>
          <p class="admin-item-body">${esc(c.body)}</p>
          <div class="admin-meta">#${c.id} · ${esc(c.authorNick)} · IP ${esc(c.ipPrefix || '-')} · ${esc(dt(c.createdAt))}</div>
          <div class="admin-item-actions">
            ${c.isHidden
              ? `<button type="button" class="btn btn-sm" data-action="restore-comment" data-id="${c.id}">복원</button>`
              : `<button type="button" class="btn btn-sm" data-action="hide-comment" data-id="${c.id}">가리기</button>`}
            <button type="button" class="btn btn-sm btn-danger" data-action="delete-comment" data-id="${c.id}">삭제</button>
            <button type="button" class="btn btn-sm" data-action="block-comment" data-id="${c.id}">IP 해시 차단</button>
          </div>
        </div>`).join('');
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      wrap.innerHTML = `<div class="admin-empty">${esc(err.message)}</div>`;
    }
  }

  // ── 신고함 ──
  async function loadReports() {
    const wrap = $('#reports-list');
    wrap.innerHTML = '<div class="admin-empty">불러오는 중…</div>';
    try {
      const { reports } = await api(`/api/admin/reports?status=${encodeURIComponent(state.reportsStatus)}`);
      if (!reports.length) { wrap.innerHTML = '<div class="admin-empty">신고가 없어요.</div>'; return; }
      wrap.innerHTML = reports.map((r) => `
        <div class="admin-item">
          <div class="admin-item-head">
            <span class="badge badge-warn">${esc(r.reasonLabel)}</span>
            <span class="badge">${r.targetType === 'post' ? '기록' : '댓글'} #${r.targetId}</span>
            ${r.targetHidden ? '<span class="badge badge-danger">가려짐</span>' : ''}
            <span class="badge">신고 ${r.targetReportCount}회</span>
            <span class="badge${r.status === 'open' ? '' : ' badge-ok'}">${r.status === 'open' ? '미처리' : '처리됨'}</span>
          </div>
          <p class="admin-item-body">${esc(r.preview)}${r.detail ? `\n신고 설명: ${esc(r.detail)}` : ''}</p>
          <div class="admin-meta">신고 #${r.id} · ${esc(r.authorNick || '-')} · IP ${esc(r.ipPrefix || '-')} · ${esc(dt(r.createdAt))}</div>
          ${r.status === 'open' ? `<div class="admin-item-actions">
            <button type="button" class="btn btn-sm btn-primary" data-action="resolve-report" data-id="${r.id}">처리 완료 (가린 채 유지)</button>
            <button type="button" class="btn btn-sm" data-action="dismiss-report" data-id="${r.id}">기각 (다시 공개)</button>
            <button type="button" class="btn btn-sm btn-danger" data-action="delete-report-target" data-target-type="${r.targetType}" data-target-id="${r.targetId}">대상 삭제</button>
          </div>` : ''}
        </div>`).join('');
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      wrap.innerHTML = `<div class="admin-empty">${esc(err.message)}</div>`;
    }
  }

  // ── 차단 목록 ──
  async function loadBlocks() {
    const wrap = $('#blocks-list');
    wrap.innerHTML = '<div class="admin-empty">불러오는 중…</div>';
    try {
      const { blocks } = await api('/api/admin/blocks');
      if (!blocks.length) { wrap.innerHTML = '<div class="admin-empty">차단된 IP 해시가 없어요.</div>'; return; }
      wrap.innerHTML = blocks.map((b) => `
        <div class="admin-item">
          <div class="admin-item-title">${esc(b.ipHash)}</div>
          <div class="admin-meta">IP 앞 ${esc(b.ipPrefix || '-')} · ${esc(b.reason || '사유 없음')} · ${esc(dt(b.createdAt))}</div>
          <div class="admin-item-actions"><button type="button" class="btn btn-sm" data-action="unblock" data-hash="${esc(b.ipHash)}">차단 해제</button></div>
        </div>`).join('');
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      wrap.innerHTML = `<div class="admin-empty">${esc(err.message)}</div>`;
    }
  }

  // ── 동작 ──
  async function handleAction(action, el) {
    const id = Number(el.getAttribute('data-id'));
    try {
      if (action === 'hide-post') { const d = await api(`/api/admin/posts/${id}/hide`, { method: 'POST' }); toast(d.message); loadPosts(); }
      else if (action === 'restore-post') { const d = await api(`/api/admin/posts/${id}/restore`, { method: 'POST' }); toast(d.message); loadPosts(); }
      else if (action === 'delete-post') { if (!confirm(`기록 #${id}을(를) 완전히 삭제할까요? 댓글·반응도 함께 삭제됩니다.`)) return; const d = await api(`/api/admin/posts/${id}`, { method: 'DELETE' }); toast(d.message); loadPosts(); }
      else if (action === 'block-post') { const d = await api('/api/admin/blocks', { method: 'POST', body: { postId: id, reason: '운영자 차단' } }); toast(d.message); }
      else if (action === 'hide-comment') { const d = await api(`/api/admin/comments/${id}/hide`, { method: 'POST' }); toast(d.message); loadComments(); }
      else if (action === 'restore-comment') { const d = await api(`/api/admin/comments/${id}/restore`, { method: 'POST' }); toast(d.message); loadComments(); }
      else if (action === 'delete-comment') { if (!confirm(`댓글 #${id}을(를) 삭제할까요?`)) return; const d = await api(`/api/admin/comments/${id}`, { method: 'DELETE' }); toast(d.message); loadComments(); }
      else if (action === 'block-comment') { const d = await api('/api/admin/blocks', { method: 'POST', body: { commentId: id, reason: '운영자 차단' } }); toast(d.message); }
      else if (action === 'resolve-report') { const d = await api(`/api/admin/reports/${id}/resolve`, { method: 'POST' }); toast(d.message); loadReports(); loadOverviewBadge(); }
      else if (action === 'dismiss-report') { const d = await api(`/api/admin/reports/${id}/dismiss`, { method: 'POST' }); toast(d.message); loadReports(); loadOverviewBadge(); }
      else if (action === 'delete-report-target') {
        const tt = el.getAttribute('data-target-type');
        const tid = Number(el.getAttribute('data-target-id'));
        if (!confirm(`${tt === 'post' ? '기록' : '댓글'} #${tid}을(를) 삭제할까요?`)) return;
        const d = tt === 'post' ? await api(`/api/admin/posts/${tid}`, { method: 'DELETE' }) : await api(`/api/admin/comments/${tid}`, { method: 'DELETE' });
        toast(d.message); loadReports(); loadOverviewBadge();
      } else if (action === 'unblock') { const h = el.getAttribute('data-hash'); const d = await api(`/api/admin/blocks/${h}`, { method: 'DELETE' }); toast(d.message); loadBlocks(); }
    } catch (err) {
      if (err.status === 401) { showLogin(); return; }
      toast(err.message);
    }
  }

  async function loadOverviewBadge() {
    try {
      const { stats } = await api('/api/admin/overview');
      const badge = $('#report-badge');
      if (badge) badge.textContent = stats.totals.openReports ? `(${stats.totals.openReports})` : '';
    } catch (err) { /* ignore */ }
  }

  function bind() {
    $('#login-form').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const errEl = $('#login-error');
      errEl.textContent = '';
      const password = $('#admin-password').value;
      const btn = $('#btn-login');
      btn.disabled = true;
      try {
        await api('/api/admin/login', { method: 'POST', body: { password } });
        $('#admin-password').value = '';
        showApp();
      } catch (err) {
        errEl.textContent = err.message;
      } finally { btn.disabled = false; }
    });
    $('#btn-logout').addEventListener('click', async () => {
      try { await api('/api/admin/logout', { method: 'POST' }); } catch (err) { /* ignore */ }
      showLogin();
    });
    $('#admin-tabs').addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-tab]');
      if (btn) switchTab(btn.getAttribute('data-tab'));
    });
    $('#btn-refresh').addEventListener('click', () => switchTab(state.tab));
    $('#posts-status').addEventListener('change', (ev) => { state.postsStatus = ev.target.value; loadPosts(); });
    $('#comments-status').addEventListener('change', (ev) => { state.commentsStatus = ev.target.value; loadComments(); });
    $('#reports-status').addEventListener('change', (ev) => { state.reportsStatus = ev.target.value; loadReports(); });
    $('#admin-search-form').addEventListener('submit', (ev) => {
      ev.preventDefault();
      state.postsQuery = ($('#admin-search').value || '').trim().slice(0, 40);
      loadPosts();
    });
    document.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-action]');
      if (btn) handleAction(btn.getAttribute('data-action'), btn);
    });
  }

  bind();
  checkSession();
})();
