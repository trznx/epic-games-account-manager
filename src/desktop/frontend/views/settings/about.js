(function(){
  function updateState(){
    return state.app?.update||{};
  }

  function updateStatusText(status){
    return t(`update_status_${status||"idle"}`);
  }

  function renderReleaseNotes(notes){
    if(typeof renderReleaseNotesMarkdown==="function"){
      return renderReleaseNotesMarkdown(notes,{containerClass:"about-release-notes",emptyClass:"about-empty-notes"});
    }
    const text=String(notes||"").trim();
    if(!text)return `<div class="about-empty-notes release-notes-empty-state"><div class="release-notes-empty-icon">${icons.package}</div><div class="release-notes-empty-title">${esc(t("empty_release_notes_title"))}</div><p class="release-notes-empty-body">${esc(t("empty_release_notes_body"))}</p></div>`;
    return `<div class="about-release-notes"><div class="release-notes-markdown"><p>${esc(text)}</p></div></div>`;
  }

  function versionValue(value){
    return value?formatAppVersionDisplay(value):"-";
  }

  function hasAboutUpdate(update){
    if(typeof hasAvailableUpdate==="function")return hasAvailableUpdate(update);
    const latest=String(update?.latest_version||"").trim();
    const current=String(update?.current_version||state.app?.version||"").trim();
    return Boolean(latest)&&latest!==current;
  }

  function canStartAboutUpdate(update){
    if(typeof canStartUpdate==="function")return canStartUpdate(update);
    return hasAboutUpdate(update);
  }

  const aboutIcons = {
    currentVersion: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M11 7h2v2h-2zm0 4h2v6h-2zm1-9C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8z"/></svg>',
    latestVersion: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M23 12l-2.44-2.78.34-3.68-3.61-.82-1.89-3.18L12 3 8.6 1.54 6.71 4.72l-3.61.81.34 3.68L1 12l2.44 2.78-.34 3.69 3.61.82 1.89 3.18L12 21l3.4 1.46 1.89-3.18 3.61-.82-.34-3.68L23 12zm-10 5h-2v-2h2v2zm0-4h-2V7h2v6z"/></svg>',
    releaseDate: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M19 4h-1V2h-2v2H8V2H6v2H5c-1.11 0-1.99.9-1.99 2L3 20a2 2 0 0 0 2 2h14c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 16H5V10h14v10zm0-12H5V6h14v2z"/></svg>',
    updateStatus: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M12 11c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm6 2c0-3.31-2.69-6-6-6s-6 2.69-6 6c0 2.22 1.21 4.15 3 5.19l1-1.74c-1.19-.7-2-1.97-2-3.45 0-2.21 1.79-4 4-4s4 1.79 4 4c0 1.48-.81 2.75-2 3.45l1 1.74c1.79-1.04 3-2.97 3-5.19zM12 3C6.48 3 2 7.48 2 13c0 3.7 2.01 6.92 4.99 8.65l1-1.73C5.61 18.53 4 15.96 4 13c0-4.42 3.58-8 8-8s8 3.58 8 8c0 2.96-1.61 5.53-4 6.92l1 1.73c2.99-1.73 5-4.95 5-8.65 0-5.52-4.48-10-10-10z"/></svg>',
    checkUpdates: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M7 9H2V7h5v2zm0 3H2v2h5v-2zm13.59 7l-3.83-3.83c-.8.52-1.74.83-2.76.83-2.76 0-5-2.24-5-5s2.24-5 5-5 5 2.24 5 5c0 1.02-.31 1.96-.83 2.76L22 17.59 20.59 19zM17 11c0-1.65-1.35-3-3-3s-3 1.35-3 3 1.35 3 3 3 3-1.35 3-3zM2 19h10v-2H2v2z"/></svg>',
    github: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M19 19H5V5h7V3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z"/></svg>',
    updateNow: '<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM17 13l-5 5-5-5h3V9h4v4h3z"/></svg>'
  };

  function renderSettingsAbout(){
    const update=updateState();
    const hasUpdateDifference=hasAboutUpdate(update);
    const canUpdate=canStartAboutUpdate(update);
    const releaseDate=update.published_at?formatRelativeDateTime(update.published_at):"-";
    const releaseDateTitle=update.published_at?formatDateTime(update.published_at):"";
    
    const updateBadge = hasUpdateDifference ? `
      <div class="about-update-badge">
        <span class="about-update-badge-dot"></span>
        ${esc(t("label_update_ready")||"Güncelleme yüklenmeye hazır!")}
      </div>
    ` : "";

    return `
      ${updateBadge}
      
      <div class="about-card">
        <div class="about-card-header">
          <div class="about-version-grid">
            <div class="about-version-col">
              <span class="about-version-label">${esc(t("label_current_version")||"Mevcut Sürüm")}</span>
              <span class="about-version-value">${esc(versionValue(update.current_version||state.app?.version))}</span>
            </div>
            
            <div class="about-version-col">
              <span class="about-version-label">${esc(t("label_latest_version")||"Yeni Sürüm")}</span>
              <div class="about-version-value ${hasUpdateDifference?"highlight":""}">
                ${esc(versionValue(update.latest_version))}
                ${hasUpdateDifference ? `<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor"><path d="M12 1L3 5v6c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V5l-9-4zm-2 16l-4-4 1.41-1.41L10 14.17l6.59-6.59L18 9l-8 8z"/></svg>` : ""}
              </div>
            </div>
            
            <div class="about-version-col">
              <span class="about-version-label">${esc(t("label_release_date")||"Yayın Tarihi")}</span>
              <span class="about-version-value" ${releaseDateTitle?`title="${esc(releaseDateTitle)}"`:""} style="font-size: 14px;">${esc(releaseDateTitle || releaseDate)}</span>
              <span class="about-version-sub">${esc(releaseDate)}</span>
            </div>
          </div>
        </div>
        
        <div class="about-card-body">
          <h3 class="about-card-title">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor"><path d="M13 3c-4.97 0-9 4.03-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42C8.27 19.99 10.51 21 13 21c4.97 0 9-4.03 9-9s-4.03-9-9-9zm-1 5v5l4.25 2.52.75-1.23-3.5-2.06V8h-1.5z"/></svg>
            ${esc(t("label_release_notes")||"Sürüm Notları")}
          </h3>
          <div class="about-notes-box">
            ${renderReleaseNotes(update.release_notes)}
          </div>
        </div>
        
        <div class="about-card-footer">
          <div class="about-btn-group">
            <button class="about-btn-secondary" id="check-updates-btn">
              ${esc(t("action_check_updates")||"Güncellemeleri Denetle")}
            </button>
            <button class="about-btn-secondary" id="open-update-github-btn">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M19 19H5V5h7V3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z"/></svg>
              GitHub
            </button>
          </div>
          ${canUpdate?`
          <button class="about-btn-primary" id="start-update-btn">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z"/></svg>
            ${esc(t("action_update_now")||"Şimdi Güncelle")}
          </button>
          `:""}
        </div>
      </div>
    `;
  }

  function bindSettingsAbout(){}

  window.renderSettingsAbout=renderSettingsAbout;
  window.bindSettingsAbout=bindSettingsAbout;
})();
