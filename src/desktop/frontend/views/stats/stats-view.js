(function(){
  let statsData = null;

  async function fetchStatsData() {
    if (!window.pywebview || !window.pywebview.api) return null;
    try {
      const response = await api().get_statistics();
      if (response && response.ok) {
        statsData = response.data;
      }
      return statsData;
    } catch {
      return null;
    }
  }

  function getAvatarClass(p) {
    if (p.is_locked) return 'locked';
    if (p.is_active) return 'active';
    if (p.is_favorite) return 'favorite';
    return 'default';
  }

  function getTitleClass(titleKey) {
    if (titleKey === "stats_companion_legendary") return "legendary";
    if (titleKey === "stats_companion_diamond") return "diamond";
    if (titleKey === "stats_companion_platinum") return "platinum";
    return "";
  }

  function renderStatsPage() {
    if (!statsData) {
      fetchStatsData().then(data => {
        if (data) render({ preserveScroll: true });
      });
      return `
        <div class="section-head">
          <div class="section-title-block">
            <div class="section-title-row">
              <span class="section-title-icon">${icons.stats || icons.activity}</span>
              <h2 class="section-title">${esc(t("stats_title") || "İstatistikler")}</h2>
            </div>
            <p class="section-subtitle">${esc(t("stats_subtitle") || "Hesap kullanım alışkanlıklarınız ve yoldaşlık seviyeleriniz.")}</p>
          </div>
        </div>
        <div class="empty-state" style="padding-top: 100px;">
          <span class="busy-spinner" style="width: 24px; height: 24px; border-width: 3px; margin-bottom: 12px;"></span>
          <p>${esc(t("label_loading") || "Yükleniyor...")}</p>
        </div>
      `;
    }

    const d = statsData;

    // No profiles at all
    if (d.total_profiles === 0) {
      return `
        <div class="section-head">
          ${renderSectionHeading(icons.stats || icons.activity, t("stats_title") || "İstatistikler", t("stats_subtitle") || "Hesap kullanım alışkanlıklarınız ve yoldaşlık seviyeleriniz.")}
        </div>
        <div class="empty-state">
          <div class="empty-icon">${icons.accounts}</div>
          <h3>${esc(t("empty_accounts_title"))}</h3>
          <p>${esc(t("empty_accounts_body"))}</p>
        </div>
      `;
    }

    const totalSwitches = d.total_switches || 0;
    const securityRatio = d.security_ratio !== undefined ? d.security_ratio : 100;
    const mostActiveName = d.most_active ? d.most_active.display_name : "-";
    const mostActiveSub = d.most_active ? d.most_active.duration_display : (t("label_not_available") || "Yok");

    // ─── 1) KPI Summary Cards ───
    const kpiHtml = `
      <div class="stats-kpi-row">
        <div class="stats-kpi-card">
          <div class="stats-kpi-icon accent">
            <svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M7.5 21.5v-2h-4v-2h4V14l-3.25-4.5c-.15-.2-.25-.45-.25-.75V5.5c0-.55.45-1 1-1h9.5c.55 0 1 .45 1 1v3.25c0 .3-.1.55-.25.75L12.5 14v3.5h4v2h-4v2h-5zm1-9l3-4.15V6.5h-7.5v1.85L7 12.5h1.5z"/></svg>
          </div>
          <div class="stats-kpi-text">
            <span class="stats-kpi-value">${totalSwitches}</span>
            <span class="stats-kpi-label">${esc(t("stats_total_switches") || "Toplam Geçiş")}</span>
            <span class="stats-kpi-sub">${esc(d.total_profiles)} ${esc(t("activity_filter_accounts") || "Hesap")}</span>
          </div>
        </div>
        <div class="stats-kpi-card">
          <div class="stats-kpi-icon success">
            <svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M12 1L3 5v6c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V5l-9-4zm-2 16l-4-4 1.41-1.41L10 14.17l6.59-6.59L18 9l-8 8z"/></svg>
          </div>
          <div class="stats-kpi-text">
            <span class="stats-kpi-value">${securityRatio}%</span>
            <span class="stats-kpi-label">${esc(t("stats_vault_security") || "Güvenlik Oranı")}</span>
            <span class="stats-kpi-sub">${esc(t("label_pin_protection") || "PIN Koruması")}</span>
          </div>
        </div>
        <div class="stats-kpi-card">
          <div class="stats-kpi-icon favorite">
            <svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z"/></svg>
          </div>
          <div class="stats-kpi-text">
            <span class="stats-kpi-value" title="${esc(mostActiveName)}">${esc(formatCardDisplayName(mostActiveName))}</span>
            <span class="stats-kpi-label">${esc(t("stats_top_active") || "En Aktif Hesap")}</span>
            <span class="stats-kpi-sub" title="${esc(mostActiveSub)}">${esc(mostActiveSub)}</span>
          </div>
        </div>
      </div>
    `;

    // ─── 2) Hero Level Card (Top ranked account) ───
    const rankings = d.rankings || [];
    let heroHtml = "";
    if (rankings.length > 0) {
      const top = rankings[0];
      const topAvatarClass = getAvatarClass(top);
      const topTitleClass = getTitleClass(top.title_key);
      const nextLevelXp = (top.level ** 2) * 100;
      const remaining = nextLevelXp - top.xp;

      heroHtml = `
        <div class="stats-hero">
          <div class="stats-hero-top">
            <div class="stats-hero-avatar ${topAvatarClass}">
              ${esc(top.display_name.charAt(0).toUpperCase())}
            </div>
            <div class="stats-hero-info">
              <div class="stats-hero-name" title="${esc(top.display_name)}">${esc(top.display_name)}</div>
              <div class="stats-hero-title-row">
                <span class="stats-hero-level-num">${esc(t("stats_level") || "Seviye")} ${top.level}</span>
                <span class="stats-hero-title ${topTitleClass}">${esc(t(top.title_key) || top.title)}</span>
              </div>
            </div>
          </div>
          <div class="stats-hero-progress">
            <div class="stats-hero-progress-header">
              <span class="stats-hero-progress-label">${esc(t("stats_level_progress") || "Seviye İlerlemesi")}</span>
              <span class="stats-hero-progress-value">${top.xp} <span>/ ${nextLevelXp} XP</span></span>
            </div>
            <div class="stats-hero-bar-track">
              <div class="stats-hero-bar-fill" style="width: ${top.level_progress}%;"></div>
            </div>
            <span class="stats-hero-next-hint">${esc(t("stats_remaining_xp") || "Sonraki seviyeye")} ${remaining} XP</span>
          </div>
        </div>
      `;
    }

    // ─── 3) Companion Leaderboard ───
    let leaderboardHtml = "";
    if (rankings.length === 0) {
      leaderboardHtml = `
        <div class="stats-leaderboard">
          <div class="stats-leaderboard-header">
            <div class="stats-leaderboard-header-left">
              ${icons.starFilled}
              <span class="stats-leaderboard-title">${esc(t("stats_companionship_ranking") || "Yoldaşlık Sıralaması")}</span>
            </div>
          </div>
          <div style="padding: 18px;">
            <span class="stats-empty-msg">${esc(t("stats_no_activity") || "İstatistikleri hesaplamak için henüz yeterli hareket kaydı bulunmuyor.")}</span>
          </div>
        </div>
      `;
    } else {
      const rows = rankings.map((p, i) => {
        const avatarClass = getAvatarClass(p);
        const titleClass = getTitleClass(p.title_key);
        const nextLevelXp = (p.level ** 2) * 100;
        const rankNum = i + 1;
        let rankClass = "";
        if (rankNum === 1) rankClass = "top-1";
        else if (rankNum === 2) rankClass = "top-2";
        else if (rankNum === 3) rankClass = "top-3";

        return `
          <div class="stats-lb-row ${p.is_active ? 'highlight' : ''}">
            <span class="stats-lb-rank ${rankClass}">${rankNum}</span>
            <div class="stats-lb-avatar ${avatarClass}">
              ${esc(p.display_name.charAt(0).toUpperCase())}
            </div>
            <div class="stats-lb-info">
              <span class="stats-lb-name" title="${esc(p.display_name)}">${esc(p.display_name)}</span>
              <div class="stats-lb-meta">
                <span class="stats-lb-title-badge ${titleClass}">${esc(t(p.title_key) || p.title)}</span>
              </div>
            </div>
            <div class="stats-lb-right">
              <span class="stats-lb-level">${esc(t("stats_level") || "Sv.")} ${p.level}</span>
              <div class="stats-lb-xp-row">
                <div class="stats-lb-xp-bar">
                  <div class="stats-lb-xp-fill" style="width: ${p.level_progress}%;"></div>
                </div>
                <span class="stats-lb-xp-text">${p.xp}/${nextLevelXp}</span>
              </div>
            </div>
          </div>
        `;
      }).join("");

      leaderboardHtml = `
        <div class="stats-leaderboard">
          <div class="stats-leaderboard-header">
            <div class="stats-leaderboard-header-left">
              ${icons.starFilled}
              <span class="stats-leaderboard-title">${esc(t("stats_companionship_ranking") || "Yoldaşlık Sıralaması")}</span>
            </div>
            <span class="stats-leaderboard-count">${rankings.length} ${esc(t("activity_filter_accounts") || "Hesap")}</span>
          </div>
          <div class="stats-leaderboard-list">
            ${rows}
          </div>
        </div>
      `;
    }

    // ─── 4) Frequency + Tags (Bottom Grid) ───
    const activeProfiles = rankings.filter(p => p.switches > 0).slice(0, 5);

    let freqBody = "";
    if (activeProfiles.length === 0) {
      freqBody = `<span class="stats-empty-msg">${esc(t("stats_no_activity") || "Henüz yeterli veri yok.")}</span>`;
    } else {
      freqBody = `
        <div class="stats-freq-list">
          ${activeProfiles.map(p => {
            const percent = totalSwitches > 0 ? Math.round((p.switches / totalSwitches) * 100) : 0;
            return `
              <div class="stats-freq-item">
                <div class="stats-freq-row">
                  <span class="stats-freq-name" title="${esc(p.display_name)}">${esc(p.display_name)}</span>
                  <span class="stats-freq-value">${percent}% (${p.switches})</span>
                </div>
                <div class="stats-freq-bar">
                  <div class="stats-freq-fill" style="width: ${percent}%;"></div>
                </div>
              </div>
            `;
          }).join("")}
        </div>
      `;
    }

    let tagsBody = "";
    if (!d.tag_distribution || d.tag_distribution.length === 0) {
      tagsBody = `<span class="stats-empty-msg">${esc(t("stats_no_tag_distribution") || "Henüz etiketlenmiş bir hesap bulunmuyor.")}</span>`;
    } else {
      tagsBody = `
        <div class="stats-tag-grid">
          ${d.tag_distribution.map(item => `
            <div class="stats-tag-item">
              <span>#${esc(item.tag)}</span>
              <span class="stats-tag-count">${item.count}</span>
            </div>
          `).join("")}
        </div>
      `;
    }

    const bottomGridHtml = `
      <div class="stats-bottom-grid">
        <div class="stats-bottom-card">
          <div class="stats-bottom-card-header">
            <span style="color: #818cf8; display: flex; align-items: center;">${icons.bolt}</span>
            <span class="stats-bottom-card-title">${esc(t("stats_most_switched") || "En Çok Geçiş Yapılan")}</span>
          </div>
          <div class="stats-bottom-card-body">
            ${freqBody}
          </div>
        </div>
        <div class="stats-bottom-card">
          <div class="stats-bottom-card-header">
            <span style="color: var(--favorite); display: flex; align-items: center;">
              <svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M21.41 11.58l-9-9C12.05 2.22 11.55 2 11 2H4c-1.1 0-2 .9-2 2v7c0 .55.22 1.05.59 1.42l9 9c.36.36.86.58 1.41.58.55 0 1.05-.22 1.41-.59l7-7c.37-.36.59-.86.59-1.41 0-.55-.23-1.06-.59-1.42zM5.5 8.25c-.97 0-1.75-.78-1.75-1.75s.78-1.75 1.75-1.75 1.75.78 1.75 1.75-.78 1.75-1.75 1.75z"/></svg>
            </span>
            <span class="stats-bottom-card-title">${esc(t("stats_tag_distribution") || "Etiket Dağılımı")}</span>
          </div>
          <div class="stats-bottom-card-body">
            ${tagsBody}
          </div>
        </div>
      </div>
    `;

    // ─── Final Assembly ───
    return `
      <div class="section-head">
        ${renderSectionHeading(icons.stats || icons.activity, t("stats_title") || "İstatistikler", t("stats_subtitle") || "Hesap kullanım alışkanlıklarınız ve yoldaşlık seviyeleriniz.")}
      </div>

      <div class="stats-page-wrapper">
        ${kpiHtml}
        ${heroHtml}
        ${leaderboardHtml}
        ${bottomGridHtml}
      </div>
    `;
  }

  function bindStatsPage() {
    // Placeholder for future event bindings.
  }

  function resetStatsCache() {
    statsData = null;
  }

  window.renderStatsPage = renderStatsPage;
  window.bindStatsPage = bindStatsPage;
  window.resetStatsCache = resetStatsCache;
})();
