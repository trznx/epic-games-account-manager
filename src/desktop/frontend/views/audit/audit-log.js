const AUDIT_LOG_PAGE_SIZE = 50;
const ACTIVITY_FILTERS = [
  { value: "all", label: "activity_filter_all" },
  { value: "security", label: "activity_filter_security" },
  { value: "accounts", label: "activity_filter_accounts" },
  { value: "edits", label: "activity_filter_edits" },
];
const ACTIVITY_FILTER_TYPES = {
  security: ["pin_enabled","pin_disabled","pin_changed","pin_remember_enabled","pin_remember_disabled","profile_locked","profile_unlocked","unlock_all_profiles"],
  accounts: ["profile_saved","profile_switched","profile_deleted","profiles_exported","profiles_imported"],
  edits: ["profile_renamed","profile_favorite_changed","profile_tags_updated","profile_about_updated"],
};
const AUDIT_LOG_RANGE_OPTIONS = [
  { value: "day", label: "filter_last_day" },
  { value: "7days", label: "filter_last_7_days" },
  { value: "30days", label: "filter_last_30_days" },
  { value: "all", label: "filter_all_time" },
];

const auditLogExtraIcons = {
  note: '<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M6 2h9l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm8 1.5V8h4.5L14 3.5ZM8 11h8v1.5H8V11Zm0 4h8v1.5H8V15Zm0-8h4v1.5H8V7Z"/></svg>',
  tag: '<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M21.41 11.58 12.42 2.59A2 2 0 0 0 11 2H4a2 2 0 0 0-2 2v7c0 .53.21 1.04.59 1.41l8.99 8.99a2 2 0 0 0 2.83 0l7-7a2 2 0 0 0 0-2.82ZM6.5 8A1.5 1.5 0 1 1 8 6.5 1.5 1.5 0 0 1 6.5 8Z"/></svg>',
  swap: '<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M6.99 11 3 15l3.99 4v-3H14v-2H6.99v-3ZM21 9l-3.99-4v3H10v2h7.01v3L21 9Z"/></svg>',
};

function ensureAuditLogState() {
  if (!state.audit) {
    state.audit = {
      range: "all",
      filter: "all",
      items: [],
      total: 0,
      hasMore: true,
      nextOffset: 0,
      loading: false,
      initialized: false,
      scrollTop: 0,
      generation: 0,
    };
  }
  return state.audit;
}

function resetAuditLogState({ preserveRange = true, preserveScroll = false } = {}) {
  const current = ensureAuditLogState();
  state.audit = {
    range: preserveRange ? current.range : "all",
    filter: current.filter || "all",
    items: [],
    total: 0,
    hasMore: true,
    nextOffset: 0,
    loading: false,
    initialized: false,
    scrollTop: preserveScroll ? Number(current.scrollTop || 0) : 0,
    generation: Number(current.generation || 0) + 1,
  };
  return state.audit;
}

function syncAuditViewportScrollState() {
  const main = document.querySelector(".main");
  if (!main) return;
  ensureAuditLogState().scrollTop = main.scrollTop || 0;
}

function activityIcon(actionType) {
  switch (String(actionType || "")) {
    case "pin_enabled":
    case "pin_disabled":
      return icons.shield;
    case "pin_changed":
      return icons.key;
    case "pin_remember_enabled":
    case "pin_remember_disabled":
      return icons.rememberPin;
    case "unlock_all_profiles":
    case "profile_unlocked":
      return icons.unlock;
    case "profile_saved":
      return icons.save;
    case "profile_switched":
      return auditLogExtraIcons.swap;
    case "profile_locked":
      return icons.lock;
    case "profile_deleted":
      return icons.trash;
    case "profile_favorite_changed":
      return icons.starFilled;
    case "profile_renamed":
      return icons.edit;
    case "profile_tags_updated":
      return auditLogExtraIcons.tag;
    case "profile_about_updated":
      return auditLogExtraIcons.note;
    case "profiles_exported":
    case "profiles_imported":
      return icons.package;
    default:
      return icons.activity;
  }
}

function activityTone(actionType) {
  switch (String(actionType || "")) {
    case "pin_enabled":
    case "pin_disabled":
    case "pin_changed":
    case "pin_remember_enabled":
    case "pin_remember_disabled":
      return "security";
    case "profile_locked":
    case "profile_unlocked":
    case "unlock_all_profiles":
      return "vault";
    case "profile_favorite_changed":
      return "favorite";
    case "profile_deleted":
      return "danger";
    case "profile_saved":
      return "success";
    case "profile_switched":
      return "switch";
    case "profiles_exported":
    case "profiles_imported":
      return "info";
    case "profile_renamed":
    case "profile_tags_updated":
    case "profile_about_updated":
      return "edit";
    default:
      return "neutral";
  }
}

function activityTimeGroup(timestamp) {
  if (!timestamp) return "earlier";
  const date = new Date(timestamp);
  if (isNaN(date.getTime())) return "earlier";
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday.getTime() - 86400000);
  if (date >= startOfToday) return "today";
  if (date >= startOfYesterday) return "yesterday";
  return "earlier";
}

function activityGroupLabel(group) {
  if (group === "today") return t("activity_group_today");
  if (group === "yesterday") return t("activity_group_yesterday");
  return t("activity_group_earlier");
}

function activityHighlightNames(message, names) {
  let html = esc(String(message || ""));
  names.filter(Boolean).forEach(name => {
    const safeName = esc(String(name));
    if (!safeName) return;
    html = html.replace(safeName, `<strong class="activity-strong">${safeName}</strong>`);
  });
  return html;
}

function renderActivityMessage(item) {
  const payload = item && typeof item.payload === "object" ? item.payload : {};
  const message = item && item.message ? item.message : t("label_not_available");
  const actionType = String(item?.action_type || "");
  if (actionType === "profile_switched") {
    return activityHighlightNames(message, [payload.from_name, payload.to_name, payload.profile_name]);
  }
  if ([
    "profile_saved","profile_locked","profile_unlocked","profile_deleted",
    "profile_favorite_changed","profile_renamed","profile_tags_updated","profile_about_updated",
  ].includes(actionType)) {
    return activityHighlightNames(message, [payload.profile_name, payload.new_name]);
  }
  return esc(message);
}

function renderAuditLogPage() {
  const audit = ensureAuditLogState();
  const activeFilter = audit.filter || "all";
  return `
    <div class="section-head">
      ${renderSectionHeading(icons.activity, t("nav_activity"), t("section_activity_subtitle"))}
      <div class="section-actions">
        <select class="sort-select" id="audit-range-select">
          ${AUDIT_LOG_RANGE_OPTIONS.map(opt => `<option value="${opt.value}" ${audit.range === opt.value ? "selected" : ""}>${esc(t(opt.label))}</option>`).join("")}
        </select>
        <button class="btn danger audit-clear-btn" id="audit-clear-btn">${icons.trash}<span>${esc(t("action_clear"))}</span></button>
      </div>
    </div>
    <div class="activity-filters">
      ${ACTIVITY_FILTERS.map(f => `<button class="activity-filter ${activeFilter === f.value ? "active" : ""}" data-activity-filter="${f.value}">${esc(t(f.label))}</button>`).join("")}
    </div>
    <div id="activity-feed-container"></div>
    <div class="empty-state hidden" id="activity-feed-empty"></div>`;
}

function renderAuditLogRows() {
  if (state.view !== "activity") return;
  const audit = ensureAuditLogState();
  const container = document.getElementById("activity-feed-container");
  const emptyEl = document.getElementById("activity-feed-empty");
  if (!container || !emptyEl) return;

  const allItems = Array.isArray(audit.items) ? audit.items : [];
  const filterTypes = ACTIVITY_FILTER_TYPES[audit.filter];
  const items = filterTypes
    ? allItems.filter(item => filterTypes.includes(item.action_type))
    : allItems;

  const hasRows = items.length > 0;
  const emptyMessage = audit.loading && !audit.initialized
    ? `<div class="empty-icon">${icons.activity}</div><h3>${esc(t("label_loading"))}</h3>`
    : `<div class="empty-icon">${icons.activity}</div><h3>${esc(t("empty_activity_title"))}</h3><p>${esc(t("empty_activity_body"))}</p>`;

  emptyEl.innerHTML = emptyMessage;
  emptyEl.classList.toggle("hidden", hasRows);
  container.classList.toggle("hidden", !hasRows);

  if (!hasRows) {
    container.innerHTML = "";
    return;
  }

  let html = "";
  let lastGroup = "";
  items.forEach(item => {
    const ts = item.timestamp || item.updated_at || item.created_at || "";
    const group = activityTimeGroup(ts);
    if (group !== lastGroup) {
      html += `<div class="activity-group-header">${esc(activityGroupLabel(group))}</div>`;
      lastGroup = group;
    }
    html += renderActivityRow(item);
  });
  container.innerHTML = html;
}

function renderActivityRow(item) {
  const timestamp = item.timestamp || item.updated_at || item.created_at || "";
  const tone = activityTone(item.action_type);
  return `<div class="activity-item is-${esc(tone)}">
    <div class="activity-icon">${activityIcon(item.action_type)}</div>
    <div class="activity-content">
      <span class="activity-message">${renderActivityMessage(item)}</span>
    </div>
    <span class="activity-time" title="${esc(formatDateTime(timestamp))}">${esc(formatRelativeDateTime(timestamp))}</span>
  </div>`;
}

async function loadAuditLogPage({ reset = false } = {}) {
  const audit = reset ? resetAuditLogState({ preserveRange: true, preserveScroll: true }) : ensureAuditLogState();
  if (audit.loading) return;
  if (!reset && !audit.hasMore) return;

  const generation = audit.generation;
  audit.loading = true;
  renderAuditLogRows();

  try {
    const response = await api().get_audit_logs(audit.range, reset ? 0 : audit.nextOffset, AUDIT_LOG_PAGE_SIZE);
    if (ensureAuditLogState().generation !== generation) return;
    if (response && response.state) {
      applyState(response.state);
    }
    if (!response || !response.ok || !response.data) {
      audit.initialized = true;
      return;
    }
    const data = response.data || {};
    const nextItems = Array.isArray(data.items) ? data.items : [];
    audit.items = reset ? nextItems : [...audit.items, ...nextItems];
    audit.total = Number(data.total || 0);
    audit.hasMore = Boolean(data.has_more);
    audit.nextOffset = Number(data.next_offset || audit.items.length);
    audit.range = String(data.range_key || audit.range || "all");
    audit.initialized = true;
  } catch {
    audit.initialized = true;
  } finally {
    if (ensureAuditLogState().generation === generation) {
      audit.loading = false;
      if (state.view === "activity") {
        renderAuditLogRows();
        maybeLoadMoreAuditLogs();
      }
    }
  }
}

function maybeLoadMoreAuditLogs() {
  const audit = ensureAuditLogState();
  if (!audit.initialized || audit.loading || !audit.hasMore) return;
  const main = document.querySelector(".main");
  if (!main) return;
  const remaining = main.scrollHeight - (main.scrollTop + main.clientHeight);
  if (remaining <= 200) {
    void loadAuditLogPage();
  }
}

function openAuditLogClearPinModal() {
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_audit_clear_pin_title"))}</h2>
    <p>${esc(t("dialog_verify_pin_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("audit-clear-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_go_back"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_verify"))}</button>
    </div>
  </div></div>`);
  bindPinInput("audit-clear-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  document.getElementById("modal-confirm").addEventListener("click", async () => {
    if (isPinEntryDisabled()) return;
    const pin = document.getElementById("audit-clear-pin-input").value.trim();
    if (!isValidPin(pin)) {
      showToast(t("error_pin_format"), "error");
      return;
    }
    const response = await api().verify_audit_log_clear_pin(pin);
    if (response && response.state) {
      applyState(response.state);
    }
    if (!response || !response.ok) {
      syncPinEntryDisabledUi();
      if (response && response.message) {
        showToast(response.message_html || response.message, "error", Boolean(response.message_html));
      }
      render();
      return;
    }
    closeModal();
    openAuditLogClearConfirmModal();
  });
  if (!isPinEntryDisabled()) focusInput(document.getElementById("audit-clear-pin-input"));
}

function openAuditLogClearConfirmModal() {
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_audit_clear_confirm_title"))}</h2>
    <p>${esc(t("dialog_audit_clear_confirm_body"))}</p>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_go_back"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_clear"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  document.getElementById("modal-confirm").addEventListener("click", async () => {
    const response = await api().clear_audit_logs();
    if (response && response.state) {
      applyState(response.state);
    }
    if (response && response.ok) {
      resetAuditLogState({ preserveRange: true });
      closeModal();
      render({ preserveScroll: false });
      void loadAuditLogPage({ reset: true });
      return;
    }
    render();
  });
}

function openAuditLogClearFlow() {
  const hasSecurity = Boolean(state.security && state.security.enabled);
  if (hasSecurity && !state.security.is_pin_remembered) {
    openAuditLogClearPinModal();
    return;
  }
  openAuditLogClearConfirmModal();
}

function syncAuditLogPageView() {
  if (state.view !== "activity") return;
  const audit = ensureAuditLogState();
  if (!audit.initialized && !audit.loading) {
    void loadAuditLogPage({ reset: true });
    return;
  }

  renderAuditLogRows();
  maybeLoadMoreAuditLogs();
}

function bindAuditLogPage() {
  syncAuditLogPageView();
}
