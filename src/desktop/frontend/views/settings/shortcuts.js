(function(){
  function renderShortcutCombo(combo){
    return combo.map(part=>part==="+"?`<span class="shortcut-plus">+</span>`:`<span class="shortcut-key">${esc(part)}</span>`).join("");
  }

  function renderShortcutLabel(item){
    const label=typeof getKeyboardShortcutLabel==="function"?getKeyboardShortcutLabel(item):t(item.labelKey);
    const iconSvg=item&&item.icon&&icons[item.icon]?icons[item.icon]:icons.bolt;
    return renderSettingTitle(iconSvg,label);
  }

  function renderKeyboardShortcutsSection(settings){
    const enabled=settings.keyboard_shortcuts_enabled!==false;
    const items=typeof getKeyboardShortcutDefinitions==="function"?getKeyboardShortcutDefinitions():[];
    return `<div class="settings-list-row settings-list-row-col">
      <div class="settings-list-header-row">
        <div class="settings-list-info">
          <h3>${esc(t("section_shortcuts_title")||"Klavye Kısayolları")}</h3>
          <p>${esc(state.locale["desc_shortcuts"]||"Hızlı erişim tuş kombinasyonları.")}</p>
        </div>
        <div class="settings-list-control">
          <label class="modern-toggle">
            <input type="checkbox" id="keyboard-shortcuts-toggle" ${enabled?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
      </div>
      <div class="modern-shortcuts-list ${enabled?"":"is-disabled"}">
        ${items.map(item=>{
          const iconSvg=item&&item.icon&&icons[item.icon]?icons[item.icon]:icons.bolt;
          return `<div class="modern-shortcut-item">
            <div class="modern-shortcut-label">
              <span class="modern-shortcut-icon">${iconSvg}</span>
              <span>${esc(typeof getKeyboardShortcutLabel==="function"?getKeyboardShortcutLabel(item):t(item.labelKey))}</span>
            </div>
            <div class="modern-shortcut-keys">${(item.combo||[]).map(part=>part==="+"?`<span class="modern-shortcut-plus">+</span>`:`<kbd class="modern-shortcut-kbd">${esc(part)}</kbd>`).join("")}</div>
          </div>`;
        }).join("")}
      </div>
    </div>`;
  }

  function bindKeyboardShortcutSettings(){}

  window.renderKeyboardShortcutsSection=renderKeyboardShortcutsSection;
  window.bindKeyboardShortcutSettings=bindKeyboardShortcutSettings;
})();
