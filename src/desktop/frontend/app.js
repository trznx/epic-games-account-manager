const state={view:"accounts",app:null,settings:null,profiles:[],locale:{},languages:[],search:"",sorts:{accounts:"custom",favorites:"custom"},busy:false,busyMessage:"",openMenuId:null,openMenuMode:"anchored",openMenuX:0,openMenuY:0,modal:null,security:{enabled:false,is_pin_remembered:false,locked_profile_count:0,failed_pin_attempts:0,pin_lockout_remaining_seconds:0,pin_lockout_message:"",pin_entry_disabled:false,pin_recovery_required:false,pin_remember_duration_key:"session",pin_remember_has_expiration:false,pin_remember_remaining_seconds:0},favorites:[],audit:null,settingsTab:"general"};
const MAX_VISIBLE_TOASTS=3;
const PROFILE_NAME_MIN_LENGTH=3;
const PROFILE_NAME_MAX_LENGTH=32;
const CARD_NAME_MAX_LENGTH=10;
const TAG_MAX_COUNT=2;
const DETAIL_ABOUT_MAX_LENGTH=120;
const TRAY_MODE_LIMIT=5;
const PROFILE_NAME_ALLOWED_REGEX=/^[\p{Script=Latin}0-9 @/&*.,-]*$/u;
const PIN_ALLOWED_REGEX=/^\d{4}(\d{2})?$/;
const TAG_ALLOWED_CHARACTER_REGEX=/^[\p{Script=Latin}\p{Number}]$/u;
const PIN_REMEMBER_OPTIONS=["15m","30m","45m","1h","2h","session"];
let rememberPinRefreshTimer=null;
let silentStateRefreshInFlight=false;
let silentStateRefreshIntervalId=null;
let legacyFavoriteMigrationDone=false;
let legacyFavoriteMigrationInFlight=false;
let lastLockedSessionConflictToastId=null;
let ignoreUnsavedSessionWarning=false;
let previousFocusedElement=null;
let modalOptions={disableEscapeClose:false,disableBackdropClose:false,backdropAction:"cancel",escapeAction:"cancel"};
let draggedProfileId=null;
let dragTargetProfileId=null;
let reorderRequestInFlight=false;
let lastRenderedBackendStateSignature="";
let rootEventDelegationBound=false;
let shellRendered=false;
let auditScrollFramePending=false;
const silentPendingState={
  settingsKeys:new Set(),
  favoriteProfileIds:new Set(),
  trayProfileIds:new Set(),
  rememberPinPending:false,
};
const icons={
  accounts:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M16 11c1.66 0 2.99-1.57 2.99-3.5S17.66 4 16 4s-3 1.57-3 3.5S14.34 11 16 11Zm-8 0c1.66 0 2.99-1.57 2.99-3.5S9.66 4 8 4 5 5.57 5 7.5 6.34 11 8 11Zm0 2c-2.33 0-7 1.17-7 3.5V20h14v-3.5C15 14.17 10.33 13 8 13Zm8 0c-.29 0-.62.02-.97.05 1.16.84 1.97 1.93 1.97 3.45V20h6v-3.5c0-2.33-4.67-3.5-7-3.5Z"/></svg>',
  manageAccount:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M10.5 12A4.5 4.5 0 1 0 6 7.5a4.5 4.5 0 0 0 4.5 4.5Zm0 2c-3 0-9 1.5-9 4.5V21h10.24a6 6 0 0 1 7.97-8.06A10.62 10.62 0 0 0 10.5 14Zm7.83-.15.95.55-.38 1.06c.18.3.31.62.41.96l1.09.2v1.1l-1.09.2c-.1.34-.23.66-.41.96l.38 1.06-.95.55-.8-.79c-.31.15-.64.28-.99.36L16 22h-1.1l-.2-1.1c-.35-.08-.68-.21-.99-.36l-.8.79-.95-.55.38-1.06a4.8 4.8 0 0 1-.41-.96l-1.09-.2v-1.1l1.09-.2c.1-.34.23-.66.41-.96l-.38-1.06.95-.55.8.79c.31-.15.64-.28.99-.36l.2-1.1H16l.2 1.1c.35.08.68.21.99.36l.8-.79ZM15.45 18.5a1.55 1.55 0 1 0 0-3.1 1.55 1.55 0 0 0 0 3.1Z"/></svg>',
  activity:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M13 3a9 9 0 1 0 8.95 10h-2.02A7 7 0 1 1 13 5v4l5-5-5-5v4Zm-1 5h2v5.2l3.4 2.03-1 1.64L12 14V8Z"/></svg>',
  settings:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="m19.14 12.94.04-.94-.04-.94 2.03-1.58a.49.49 0 0 0 .12-.61l-1.92-3.32a.5.5 0 0 0-.6-.22l-2.39.96a7.28 7.28 0 0 0-1.63-.94l-.36-2.54A.49.49 0 0 0 13.9 2h-3.8a.49.49 0 0 0-.49.42l-.37 2.54c-.58.23-1.12.54-1.62.94l-2.39-.96a.5.5 0 0 0-.6.22L2.71 8.48a.49.49 0 0 0 .12.61l2.03 1.58-.04.94.04.94-2.03 1.58a.49.49 0 0 0-.12.61l1.92 3.32c.13.22.39.31.6.22l2.39-.96c.5.4 1.04.72 1.62.94l.37 2.54c.04.24.25.42.49.42h3.8c.24 0 .45-.18.49-.42l.36-2.54c.59-.23 1.13-.54 1.63-.94l2.39.96c.22.09.47 0 .6-.22l1.92-3.32a.49.49 0 0 0-.12-.61l-2.03-1.58ZM12 15.5A3.5 3.5 0 1 1 12 8a3.5 3.5 0 0 1 0 7.5Z"/></svg>',
  gamepad:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M7 7h10a4 4 0 0 1 3.98 4.39l-.58 5A4 4 0 0 1 16.43 20a3.98 3.98 0 0 1-2.82-1.17L12 17.2l-1.61 1.63A4 4 0 0 1 7.57 20 4 4 0 0 1 3.6 16.39l-.58-5A4 4 0 0 1 7 7Zm-.5 4.5v1h2v2h1v-2h2v-1h-2v-2h-1v2h-2Zm8.75 1.25a1.25 1.25 0 1 0 0-2.5 1.25 1.25 0 0 0 0 2.5Zm2.5 2.75A1.25 1.25 0 1 0 17.75 13a1.25 1.25 0 0 0 0 2.5Z"/></svg>',
  refresh:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M17.65 6.35A7.95 7.95 0 0 0 12 4V1L7 6l5 5V7a5 5 0 1 1-5 5H5a7 7 0 1 0 12.65-5.65Z"/></svg>',
  more:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm0 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm0 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z"/></svg>',
  bolt:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M13 2 4 14h6l-1 8 9-12h-6l1-8Z"/></svg>',
  playFilled:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M8 5.14v13.72A1 1 0 0 0 9.5 19.7l9.56-6.86a1 1 0 0 0 0-1.68L9.5 4.3A1 1 0 0 0 8 5.14Z"/></svg>',
  login:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M11 7 9.6 8.4l2.6 2.6H2v2h10.2l-2.6 2.6L11 17l5-5-5-5Zm9 12h-8v2h8c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2h-8v2h8v14Z"/></svg>',
  save:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M17 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14c1.1 0 2-.9 2-2V7l-4-4Zm-5 16c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3Zm3-10H5V5h10v4Z"/></svg>',
  edit:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25ZM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83Z"/></svg>',
  sync:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 4V1L8 5l4 4V6c3.31 0 6 2.69 6 6 0 1.01-.25 1.97-.7 2.8l1.46 1.46A7.93 7.93 0 0 0 20 12c0-4.42-3.58-8-8-8Zm0 14c-3.31 0-6-2.69-6-6 0-1.01.25-1.97.7-2.8L5.24 7.74A7.93 7.93 0 0 0 4 12c0 4.42 3.58 8 8 8v3l4-4-4-4v3Z"/></svg>',
  switchArrows:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M13.17 5 11.76 6.41 16.34 11H4v2h12.34l-4.58 4.59L13.17 19 20 12l-6.83-7Z"/></svg>',
  trash:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12ZM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4Z"/></svg>',
  moon:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12.74 2a9.77 9.77 0 0 0 0 19.54 10 10 0 0 0 8.93-5.5 1 1 0 0 0-1.08-1.43A8 8 0 0 1 9.39 3.41 1 1 0 0 0 7.96 2.33 10 10 0 0 0 12.74 2Z"/></svg>',
  globe:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm6.93 9h-3.02a15.6 15.6 0 0 0-1.3-5.01A8.03 8.03 0 0 1 18.93 11ZM12 4.07c.83 1.2 1.8 3.4 1.96 6.93h-3.92C10.2 7.47 11.17 5.27 12 4.07ZM9.39 5.99A15.6 15.6 0 0 0 8.09 11H5.07a8.03 8.03 0 0 1 4.32-5.01ZM5.07 13h3.02a15.6 15.6 0 0 0 1.3 5.01A8.03 8.03 0 0 1 5.07 13ZM12 19.93c-.83-1.2-1.8-3.4-1.96-6.93h3.92c-.16 3.53-1.13 5.73-1.96 6.93Zm2.61-1.92A15.6 15.6 0 0 0 15.91 13h3.02a8.03 8.03 0 0 1-4.32 5.01Z"/></svg>',
  tray:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M5 4h14a2 2 0 0 1 2 2v8h-6.48L12 17.5 9.48 14H3V6a2 2 0 0 1 2-2Zm0 2v6h5.52L12 14.5 13.48 12H19V6H5Zm-2 10h6.93l2.07 3.11L14.07 16H21v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2Z"/></svg>',
  trayFilled:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v8h-6l-2 3-2-3H3V5Zm0 10h6.93l2.07 3.11L14.07 15H21v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2Z"/></svg>',
  window:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm0 4v10h16V8H4Zm0-2v1h16V6H4Z"/></svg>',
  package:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="m12 2 8 4v12l-8 4-8-4V6l8-4Zm0 2.24L6.47 7 12 9.76 17.53 7 12 4.24ZM5 8.62v8.76l6 3v-8.76l-6-3Zm8 11.76 6-3V8.62l-6 3v8.76Z"/></svg>',
  folderAdd:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M10 4 12 6h7a2 2 0 0 1 2 2v3h-2V8H11.17l-2-2H5v10h5v2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h5Zm8 9v3h3v2h-3v3h-2v-3h-3v-2h3v-3h2Z"/></svg>',
  starEmpty:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M22 9.24l-7.19-.62L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21 12 17.27 18.18 21l-1.63-7.03L22 9.24zM12 15.4l-3.76 2.27 1-4.28-3.32-2.88 4.38-.38L12 6.1l1.71 4.04 4.38.38-3.32 2.88 1 4.28L12 15.4z"/></svg>',
  starFilled:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z"/></svg>',
  warn:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"/></svg>',
  lock:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 1a5 5 0 0 0-5 5v3H6a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-9a2 2 0 0 0-2-2h-1V6a5 5 0 0 0-5-5Zm-3 8V6a3 3 0 1 1 6 0v3H9Z"/></svg>',
  unlock:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M17 8h-1V6a4 4 0 1 0-8 0h2a2 2 0 1 1 4 0v2H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h11a3 3 0 0 0 3-3v-8a3 3 0 0 0-3-3Z"/></svg>',
  shield:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="m12 2 7 3v6c0 5-3.4 9.7-7 11-3.6-1.3-7-6-7-11V5l7-3Z"/></svg>',
  shieldOff:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 2l7 3v6c0 5-3.4 9.7-7 11-3.6-1.3-7-6-7-11V5l7-3Zm0 2.18L7 6.32v4.52c0 3.78 2.31 7.21 5 8.42 2.69-1.21 5-4.64 5-8.42V6.32l-5-2.14Zm-3 6.82h6v2H9v-2Z"/></svg>',
  closeX:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M18.3 5.71 12 12l6.3 6.29-1.41 1.41L10.59 13.4 4.29 19.7 2.88 18.29 9.17 12 2.88 5.71 4.29 4.29l6.3 6.3 6.29-6.3z"/></svg>',
  key:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M7 14a5 5 0 1 1 4.9-6H22v4h-2v2h-2v2h-3.1A5 5 0 0 1 7 14Zm0-2a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z"/></svg>',
  rememberPin:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M12 2a7 7 0 0 0-7 7v2H4a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2v-7a2 2 0 0 0-2-2H7V9a5 5 0 1 1 10 0v1h2V9a7 7 0 0 0-7-7Zm6.5 10.25a3.25 3.25 0 1 0 0 6.5 3.25 3.25 0 0 0 0-6.5Zm.75 1.5v1.86l1.31.79-.56.93-1.75-1.05v-2.53h1Z"/></svg>',
  pin:'<svg viewBox="0 0 24 24" width="12" height="12"><path fill="currentColor" d="M16 12V4h1V2H7v2h1v8l-2 2v2h5.2v6h1.6v-6H18v-2l-2-2z"/></svg>',
  eye:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M12 5c5.05 0 9.27 3.11 11 7-1.73 3.89-5.95 7-11 7S2.73 15.89 1 12c1.73-3.89 5.95-7 11-7Zm0 2c-3.87 0-7.15 2.19-8.82 5 1.67 2.81 4.95 5 8.82 5s7.15-2.19 8.82-5C19.15 9.19 15.87 7 12 7Zm0 2.5A2.5 2.5 0 1 1 12 14.5 2.5 2.5 0 0 1 12 9.5Z"/></svg>',
  eyeOff:'<svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="m2.81 2.81 18.38 18.38-1.41 1.41-2.92-2.92A12.88 12.88 0 0 1 12 21C6.95 21 2.73 17.89 1 14c.88-1.99 2.31-3.73 4.1-5.03L1.4 5.22l1.41-1.41ZM12 7c3.87 0 7.15 2.19 8.82 5-.52.88-1.14 1.69-1.86 2.4l-1.43-1.43A5 5 0 0 0 12 7Zm-.29 3.12 3.17 3.17A2.5 2.5 0 0 0 11.71 10.12ZM7.53 9.95A10.44 10.44 0 0 0 3.18 14c1.67 2.81 4.95 5 8.82 5 1.18 0 2.31-.2 3.35-.57l-1.9-1.9c-.45.15-.94.24-1.45.24A5 5 0 0 1 7 12c0-.51.09-1 .24-1.45L5.83 9.14c.54-.33 1.1-.61 1.7-.84Z"/></svg>',
  copy:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M16 1H4a2 2 0 0 0-2 2v12h2V3h12V1Zm3 4H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2Zm0 16H8V7h11v14Z"/></svg>',
  calendar:'<svg viewBox="0 0 24 24" width="12" height="12"><path fill="currentColor" d="M7 2h2v2h6V2h2v2h3a2 2 0 0 1 2 2v13a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3V6a2 2 0 0 1 2-2h3V2Zm13 8H4v9a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-9ZM5 6a1 1 0 0 0-1 1v1h16V7a1 1 0 0 0-1-1H5Z"/></svg>',
  clockSmall:'<svg viewBox="0 0 24 24" width="12" height="12"><path fill="currentColor" d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2Zm1 5h-2v6l5 3 .9-1.45-3.9-2.3Z"/></svg>',
  note:'<svg viewBox="0 0 24 24" width="12" height="12"><path fill="currentColor" d="M6 2h9l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2Zm8 1.5V8h4.5L14 3.5ZM8 11h8v1.5H8V11Zm0 4h8v1.5H8V15Z"/></svg>',
  tagSmall:'<svg viewBox="0 0 24 24" width="12" height="12"><path fill="currentColor" d="m21 10.59-9.59 9.58a2 2 0 0 1-2.82 0L2 13.59V3h10.59L21 10.59ZM6.5 7A1.5 1.5 0 1 0 8 8.5 1.5 1.5 0 0 0 6.5 7Z"/></svg>',
  search:'<svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M15.5 14h-.79l-.28-.27A6.471 6.471 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"/></svg>',
};
function isFav(id){return state.favorites.includes(id);}
async function toggleFav(id){
  await runSilentRenderAction(silentPendingState.favoriteProfileIds,String(id||""),()=>api().toggle_profile_favorite(id));
}
async function toggleTrayMode(id){
  await runSilentRenderAction(silentPendingState.trayProfileIds,String(id||""),()=>api().toggle_profile_tray_mode(id));
}
function t(k,params){
  const template=(state.locale&&state.locale[k])||k;
  if(!params)return template;
  return String(template).replace(/\{(\w+)\}/g,(match,name)=>Object.prototype.hasOwnProperty.call(params,name)?String(params[name]):match);
}
function esc(v){return String(v||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");}
function formatAppVersionDisplay(value){const text=String(value||"").trim();if(!text)return"v0.0.0";return text.toLowerCase().startsWith("v")?text:`v${text}`;}
function api(){return window.pywebview.api;}
function currentLanguageCode(){
  const code=String(state.settings?.language||"EN").trim().toLowerCase();
  return code==="tr"?"tr":"en";
}
function normalizeInspectShortcutKey(value){
  const key=String(value||"");
  if(["i","I","İ","ı"].includes(key))return "i";
  if(["j","J"].includes(key))return "j";
  if(["c","C"].includes(key))return "c";
  return key;
}
function isBlockedInspectShortcut(event){
  const key=String(event.key||"");
  if(key==="F12"||key==="ContextMenu")return true;
  if(event.shiftKey&&key==="F10")return true;
  if(!event.ctrlKey||!event.shiftKey||event.altKey||event.metaKey)return false;
  return ["i","j","c"].includes(normalizeInspectShortcutKey(key));
}
function syncStaticLocaleUi(){
  document.title=t("app_title");
  document.documentElement.lang=currentLanguageCode();
  const busyMessage=document.getElementById("busy-message");
  if(busyMessage)busyMessage.textContent=state.busy&&state.busyMessage?state.busyMessage:t("label_working");
}
function syncBlockedInteractionState(){
  const appRoot=document.getElementById("app");
  const modalRoot=document.getElementById("modal-root");
  const busyOverlay=document.getElementById("busy-overlay");
  const hasModal=Boolean(state.modal);
  const isBusy=Boolean(state.busy);
  if(appRoot){
    const blockApp=hasModal||isBusy;
    appRoot.inert=blockApp;
    if(blockApp)appRoot.setAttribute("aria-hidden","true");else appRoot.removeAttribute("aria-hidden");
  }
  if(modalRoot){
    modalRoot.inert=isBusy;
    if(isBusy)modalRoot.setAttribute("aria-hidden","true");else modalRoot.removeAttribute("aria-hidden");
  }
  if(busyOverlay){
    busyOverlay.setAttribute("aria-hidden",isBusy?"false":"true");
    if(isBusy)busyOverlay.setAttribute("tabindex","-1");else busyOverlay.removeAttribute("tabindex");
  }
}
function setBusy(v,m){
  state.busy=v;
  state.busyMessage=m||t("toast_operation_started");
  const o=document.getElementById("busy-overlay"),l=document.getElementById("busy-message");
  if(!o||!l)return;
  l.textContent=state.busyMessage;
  o.classList.toggle("hidden",!v);
  syncBlockedInteractionState();
  if(v)window.requestAnimationFrame(()=>{try{o.focus();}catch{}});
}
function removeToast(toast){if(!toast)return;if(toast._timeout)clearTimeout(toast._timeout);if(toast.isConnected)toast.remove();}
function showToast(msg,tone="success",allowHtml=false){const h=document.getElementById("toast-host");if(!h||!msg)return;while(h.children.length>=MAX_VISIBLE_TOASTS)removeToast(h.firstElementChild);const d=document.createElement("div");d.className="toast "+tone;if(allowHtml)d.innerHTML=msg;else d.textContent=msg;h.appendChild(d);d._timeout=setTimeout(()=>removeToast(d),3000);}
function getModalFocusableElements(modal){return Array.from(modal.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])')).filter(el=>!el.hasAttribute("disabled")&&!el.getAttribute("aria-hidden"));}
function closeModal(){state.modal=null;modalOptions={disableEscapeClose:false,disableBackdropClose:false,backdropAction:"cancel",escapeAction:"cancel"};document.getElementById("modal-root").innerHTML="";syncBlockedInteractionState();if(previousFocusedElement&&typeof previousFocusedElement.focus==="function"&&previousFocusedElement.isConnected){try{previousFocusedElement.focus();}catch{}}previousFocusedElement=null;}
function bindModalKeyboardShortcuts(){
  const modal=document.querySelector("#modal-root .modal");
  if(!modal)return;
  modal.addEventListener("keydown",e=>{
    if(e.key==="Escape"){
      if(modalOptions.disableEscapeClose)return;
      e.preventDefault();
      const targetButton=modalOptions.escapeAction==="confirm"
        ?document.getElementById("modal-confirm")
        :document.getElementById("modal-cancel");
      if(targetButton&&!targetButton.disabled)targetButton.click();else closeModal();
      return;
    }
    if(e.key==="Tab"){
      const focusable=getModalFocusableElements(modal);
      if(!focusable.length){e.preventDefault();modal.focus();return;}
      const first=focusable[0];
      const last=focusable[focusable.length-1];
      const active=document.activeElement;
      if(e.shiftKey){
        if(active===first||!modal.contains(active)){e.preventDefault();last.focus();}
      }else if(active===last||!modal.contains(active)){e.preventDefault();first.focus();}
      return;
    }
    if(e.key!=="Enter"||e.shiftKey||e.ctrlKey||e.altKey||e.metaKey||e.isComposing)return;
    const target=e.target;
    if(target instanceof HTMLElement){
      const tag=target.tagName;
      if(target.id==="detail-tag-input")return;
      if(tag==="TEXTAREA"||tag==="BUTTON"||tag==="SELECT")return;
    }
    const confirmButton=document.getElementById("modal-confirm");
    if(!confirmButton||confirmButton.disabled)return;
    e.preventDefault();
    confirmButton.click();
  });
}
function openModal(html,options={}){
  modalOptions={
    disableEscapeClose:Boolean(options.disableEscapeClose),
    disableBackdropClose:Boolean(options.disableBackdropClose),
    backdropAction:options.backdropAction==="confirm"?"confirm":"cancel",
    escapeAction:options.escapeAction==="confirm"?"confirm":"cancel",
  };
  state.modal=html;
  const r=document.getElementById("modal-root");
  r.innerHTML=html;
  previousFocusedElement=document.activeElement instanceof HTMLElement?document.activeElement:null;
  syncBlockedInteractionState();
  const b=r.querySelector(".modal-backdrop");
  if(b){
    let pressedOnBackdrop=false;
    b.addEventListener("mousedown",e=>{pressedOnBackdrop=e.target===b;});
    b.addEventListener("mouseup",e=>{
      const shouldClose=pressedOnBackdrop&&e.target===b;
      pressedOnBackdrop=false;
      if(!shouldClose)return;
      if(modalOptions.disableBackdropClose)return;
      const targetButton=modalOptions.backdropAction==="confirm"
        ?document.getElementById("modal-confirm")
        :document.getElementById("modal-cancel");
      if(targetButton&&!targetButton.disabled)targetButton.click();else closeModal();
    });
    b.addEventListener("mouseleave",()=>{pressedOnBackdrop=false;});
  }
  bindModalKeyboardShortcuts();
  const modal=r.querySelector(".modal");
  if(modal){
    modal.setAttribute("tabindex","-1");
    modal.addEventListener("mousedown",event=>{
      const target=event.target instanceof HTMLElement?event.target:null;
      if(!target)return;
      const interactiveTarget=target.closest("button,input,select,textarea,a,[tabindex]");
      if(interactiveTarget&&interactiveTarget!==modal)return;
      window.requestAnimationFrame(()=>{try{modal.focus();}catch{}});
    });
    const focusable=getModalFocusableElements(modal);
    window.requestAnimationFrame(()=>{const target=focusable[0]||modal;if(target&&typeof target.focus==="function")target.focus();});
  }
}
function isValidProfileNameCharacters(value){return PROFILE_NAME_ALLOWED_REGEX.test(value);}
function sanitizeProfileNameValue(value){return Array.from(String(value||"")).filter(char=>isValidProfileNameCharacters(char)).join("");}
function getProfileNameValidationError(value){const trimmed=String(value||"").trim();if(!trimmed)return"error_name_empty";if(!isValidProfileNameCharacters(trimmed))return"error_name_invalid_characters";if(trimmed.length<PROFILE_NAME_MIN_LENGTH||trimmed.length>PROFILE_NAME_MAX_LENGTH)return"error_name_length";return null;}
function bindProfileNameInputElement(input){if(!(input instanceof HTMLInputElement))return;let lastWarningAt=0;const warn=()=>{const now=Date.now();if(now-lastWarningAt<800)return;lastWarningAt=now;showToast(t("error_name_invalid_characters"),"error");};const buildNextValue=text=>{const start=input.selectionStart??input.value.length;const end=input.selectionEnd??start;return input.value.slice(0,start)+text+input.value.slice(end);};input.addEventListener("beforeinput",e=>{if((e.inputType||"").startsWith("delete")||e.data==null)return;if(!isValidProfileNameCharacters(buildNextValue(e.data))){e.preventDefault();warn();}});input.addEventListener("paste",e=>{const text=e.clipboardData?.getData("text")||"";if(!text)return;if(isValidProfileNameCharacters(buildNextValue(text)))return;e.preventDefault();const sanitized=sanitizeProfileNameValue(text);const start=input.selectionStart??input.value.length;const end=input.selectionEnd??start;input.setRangeText(sanitized,start,end,"end");warn();});input.addEventListener("input",()=>{const sanitized=sanitizeProfileNameValue(input.value);if(sanitized===input.value)return;input.value=sanitized;warn();});}
function bindProfileNameInput(inputId){const input=document.getElementById(inputId);if(!input)return;bindProfileNameInputElement(input);}
function sanitizePinValue(value){return String(value||"").replace(/\D/g,"").slice(0,6);}
function isValidPin(value){return PIN_ALLOWED_REGEX.test(String(value||"").trim());}
function isPinEntryDisabled(){return Boolean(state.security?.pin_entry_disabled);}
function pinEntryDisabledMessage(){return state.security?.pin_lockout_message||t("error_pin_entry_disabled");}
function renderPinEntryDisabledWarning(){
  return `<div class="warning-box ${isPinEntryDisabled()?"":"hidden"}" data-pin-lock-warning>${icons.warn}<span>${esc(pinEntryDisabledMessage())}</span></div>`;
}
function renderSecurePinInput(inputId,placeholder="1234"){
  return `<div class="input-with-action"><input class="modal-input modal-input-with-action" id="${inputId}" type="password" maxlength="6" inputmode="numeric" autocomplete="off" placeholder="${esc(placeholder)}"><button type="button" class="input-action-btn" id="${inputId}-toggle" aria-label="${esc(t("action_show_pin"))}" title="${esc(t("action_show_pin"))}">${icons.eye}</button></div>`;
}
function renderSecretInput(inputId,placeholder=""){
  const label=t("action_show_password");
  return `<div class="input-with-action"><input class="modal-input modal-input-with-action" id="${inputId}" type="password" autocomplete="off" placeholder="${esc(placeholder)}"><button type="button" class="input-action-btn" id="${inputId}-toggle" aria-label="${esc(label)}" title="${esc(label)}">${icons.eye}</button></div>`;
}
function bindVisibilityToggleInput(inputId,{showKey,hideKey,autocomplete="off",sanitize=null}={}){
  const input=document.getElementById(inputId);
  if(!input)return;
  const toggle=document.getElementById(`${inputId}-toggle`);
  const syncToggle=()=>{
    if(!toggle)return;
    const visible=input.type==="text";
    const label=t(visible?hideKey:showKey);
    toggle.setAttribute("aria-label",label);
    toggle.setAttribute("title",label);
    toggle.innerHTML=visible?icons.eyeOff:icons.eye;
  };
  input.type="password";
  input.setAttribute("autocomplete",autocomplete);
  if(typeof sanitize==="function"){
    input.addEventListener("input",()=>{
      const sanitized=sanitize(input.value);
      if(sanitized!==input.value)input.value=sanitized;
    });
  }
  if(toggle)toggle.addEventListener("click",()=>{
    if(toggle.disabled)return;
    const selectionStart=input.selectionStart;
    const selectionEnd=input.selectionEnd;
    input.type=input.type==="password"?"text":"password";
    syncToggle();
    input.focus();
    if(typeof selectionStart==="number"&&typeof selectionEnd==="number"&&typeof input.setSelectionRange==="function"){
      try{input.setSelectionRange(selectionStart,selectionEnd);}catch{}
    }
  });
  syncToggle();
}
function bindPinInput(inputId){
  bindVisibilityToggleInput(inputId,{showKey:"action_show_pin",hideKey:"action_hide_pin",autocomplete:"off",sanitize:sanitizePinValue});
}
function bindSecretInput(inputId){
  bindVisibilityToggleInput(inputId,{showKey:"action_show_password",hideKey:"action_hide_password",autocomplete:"new-password"});
}
function isStrongExportPassword(value){
  const password=String(value||"");
  return password.length>=8&&/[a-z]/.test(password)&&/[A-Z]/.test(password)&&/[^A-Za-z0-9\s]/.test(password);
}
function rememberPinOptionLabel(value){
  return t(`option_pin_remember_${value}`);
}
function formatDateTime(value){
  if(!value)return t("label_not_available");
  const date=new Date(value);
  if(Number.isNaN(date.getTime()))return String(value);
  return `${date.toLocaleDateString()} - ${date.toLocaleTimeString([], {hour:"2-digit", minute:"2-digit"})}`;
}
function formatRelativeDateTime(value){
  if(!value)return t("label_not_available");
  const date=new Date(value);
  if(Number.isNaN(date.getTime()))return String(value);
  const now=new Date();
  const diffMs=Math.max(0,now.getTime()-date.getTime());
  if(diffMs<60000)return t("time_just_now");
  const minutes=Math.floor(diffMs/60000);
  if(minutes<60)return t("time_minutes_ago",{count:minutes});
  const hours=Math.floor(diffMs/3600000);
  if(hours<24)return t("time_hours_ago",{count:hours});
  const startOfToday=new Date(now.getFullYear(),now.getMonth(),now.getDate());
  const startOfDate=new Date(date.getFullYear(),date.getMonth(),date.getDate());
  const dayDiff=Math.floor((startOfToday.getTime()-startOfDate.getTime())/86400000);
  if(dayDiff===1)return t("time_yesterday");
  if(dayDiff<30)return t("time_days_ago",{count:Math.max(1,dayDiff)});
  return t("time_months_ago",{count:Math.max(1,Math.floor(dayDiff/30))});
}
function isProtectedProfile(profile){return Boolean(profile&&profile.is_locked)||isAccountDetailProtectionEnabled();}
function normalizeTagLower(value){
  return String(value||"").replace(/I/g,"ı").replace(/İ/g,"i").toLocaleLowerCase("tr-TR");
}
function isSupportedTagCharacter(char){
  return TAG_ALLOWED_CHARACTER_REGEX.test(char);
}
function normalizeDetailTagValue(value){
  const filtered=Array.from(String(value||"")).filter(isSupportedTagCharacter).join("");
  return normalizeTagLower(filtered).slice(0,8).trim();
}
function sanitizeDetailTagValue(value){return normalizeDetailTagValue(String(value||"").replace(/#/g,""));}
function deriveFavoriteIds(profiles){
  return [...profiles]
    .filter(profile=>profile.is_favorite)
    .sort((a,b)=>{
      const aTime=new Date(a.favorite_marked_at||0).getTime();
      const bTime=new Date(b.favorite_marked_at||0).getTime();
      return aTime-bTime;
    })
    .map(profile=>profile.id);
}
function sanitizeRecoveryKeyValue(value){const compact=String(value||"").toUpperCase().replace(/[^A-Z0-9]/g,"").slice(0,16);return compact.replace(/(.{4})/g,"$1-").replace(/-$/,"");}
function isValidRecoveryKey(value){return String(value||"").toUpperCase().replace(/[^A-Z0-9]/g,"").length===16;}
function countAlphaNumericBeforeCaret(value,caretIndex){
  return String(value||"").slice(0,Math.max(0,Number(caretIndex)||0)).replace(/[^A-Z0-9]/gi,"").length;
}
function caretIndexFromAlphaNumericCount(value,count){
  const text=String(value||"");
  if(count<=0)return 0;
  let seen=0;
  for(let index=0;index<text.length;index+=1){
    if(/[A-Z0-9]/i.test(text.charAt(index))){
      seen+=1;
      if(seen===count)return index+1;
    }
  }
  return text.length;
}
function bindRecoveryKeyInput(inputId){
  const input=document.getElementById(inputId);
  if(!input)return;
  input.addEventListener("input",()=>{
    const selectionStart=input.selectionStart??input.value.length;
    const selectionEnd=input.selectionEnd??selectionStart;
    const leftCount=countAlphaNumericBeforeCaret(input.value,selectionStart);
    const rightCount=countAlphaNumericBeforeCaret(input.value,selectionEnd);
    const sanitized=sanitizeRecoveryKeyValue(input.value);
    if(sanitized!==input.value)input.value=sanitized;
    if(typeof input.setSelectionRange==="function"){
      const nextStart=caretIndexFromAlphaNumericCount(input.value,leftCount);
      const nextEnd=caretIndexFromAlphaNumericCount(input.value,rightCount);
      try{input.setSelectionRange(nextStart,nextEnd);}catch{}
    }
  });
}
function setPinInputToggleDisabled(inputId,disabled){
  const toggle=document.getElementById(`${inputId}-toggle`);
  if(toggle)toggle.disabled=disabled;
}
function setPinEntryInputDisabled(inputId,disabled){
  const input=document.getElementById(inputId);
  if(!input)return;
  input.disabled=disabled;
  if(disabled)input.value="";
  setPinInputToggleDisabled(inputId,disabled);
}
function syncPinEntryDisabledUi({confirmCanProceedWithoutPin=false,focusRecoveryInputId=""}={}){
  const locked=isPinEntryDisabled();
  const modalRoot=document.getElementById("modal-root");
  if(!modalRoot)return locked;
  modalRoot.querySelectorAll(".modal-input-with-action").forEach(input=>{
    if(!(input instanceof HTMLInputElement)||!input.id)return;
    setPinEntryInputDisabled(input.id,locked);
  });
  const warning=modalRoot.querySelector("[data-pin-lock-warning]");
  if(warning){
    warning.classList.toggle("hidden",!locked);
    const textNode=warning.querySelector("span");
    if(textNode)textNode.textContent=pinEntryDisabledMessage();
  }
  const confirmButton=document.getElementById("modal-confirm");
  if(confirmButton)confirmButton.disabled=locked&&!confirmCanProceedWithoutPin;
  if(locked){
    if(focusRecoveryInputId){
      focusInput(document.getElementById(focusRecoveryInputId));
    }else{
      focusInput(document.getElementById("modal-cancel")||confirmButton);
    }
  }
  return locked;
}
function restoreInputFocusById(inputId,selectionStart,selectionEnd){const input=document.getElementById(inputId);if(!input)return;input.focus();if(typeof selectionStart==="number"&&typeof input.setSelectionRange==="function")input.setSelectionRange(selectionStart,typeof selectionEnd==="number"?selectionEnd:selectionStart);}
function restoreSearchFocus(selectionStart,selectionEnd){restoreInputFocusById("search-input",selectionStart,selectionEnd);}
function focusInput(input,{placeCursorAtEnd=false}={}){if(!input)return;window.requestAnimationFrame(()=>{try{input.focus();if(placeCursorAtEnd&&typeof input.setSelectionRange==="function"){const end=String(input.value||"").length;input.setSelectionRange(end,end);}}catch{}});}
function flashInvalidInput(input){
  if(!input)return;
  input.classList.remove("input-invalid-flash");
  void input.offsetWidth;
  input.classList.add("input-invalid-flash");
  if(input._invalidFlashTimer)clearTimeout(input._invalidFlashTimer);
  input._invalidFlashTimer=setTimeout(()=>{
    input.classList.remove("input-invalid-flash");
    input._invalidFlashTimer=null;
  },380);
}
function closeOpenMenu(){state.openMenuId=null;state.openMenuMode="anchored";state.openMenuX=0;state.openMenuY=0;}
function openAnchoredMenu(profileId){state.openMenuId=profileId;state.openMenuMode="anchored";state.openMenuX=0;state.openMenuY=0;}
async function ensureCurrentSessionIsSavedOrAcknowledged(onIgnoreContinue){
  if(ignoreUnsavedSessionWarning||!window.pywebview||!window.pywebview.api)return true;
  try{
    const response=await api().check_unsaved_current_session();
    if(!response||!response.ok)return true;
    if(!response.data||!response.data.has_unsaved_session)return true;
    openUnsavedSessionWarningModal(onIgnoreContinue);
    return false;
  }catch{
    return true;
  }
}
function openUnsavedSessionWarningModal(onIgnoreContinue){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_unsaved_session_title"))}</h2>
    <p>${esc(t("dialog_unsaved_session_body"))}</p>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_ok"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_ignore"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    ignoreUnsavedSessionWarning=true;
    closeModal();
    if(typeof onIgnoreContinue==="function")await onIgnoreContinue();
  });
}
async function runModalAction(action,{closeOnSuccess=true,confirmCanProceedWithoutPin=false,focusRecoveryInputId=""}={}){const response=await action();if(response&&response.state){applyState(response.state);render();}if(response&&!response.ok){syncPinEntryDisabledUi({confirmCanProceedWithoutPin,focusRecoveryInputId});return response;}if(response&&response.ok&&closeOnSuccess)closeModal();return response;}
function syncDisabledStateForPending(elements,pending){
  elements.forEach(element=>{
    if(!(element instanceof HTMLButtonElement||element instanceof HTMLInputElement||element instanceof HTMLSelectElement||element instanceof HTMLTextAreaElement))return;
    if(!Object.prototype.hasOwnProperty.call(element.dataset,"pendingBaseDisabled")){
      element.dataset.pendingBaseDisabled=element.disabled?"true":"false";
    }
    const baseDisabled=element.dataset.pendingBaseDisabled==="true";
    element.disabled=baseDisabled||pending;
    if(element.disabled)element.setAttribute("aria-disabled","true");else element.removeAttribute("aria-disabled");
  });
}
function hasSilentPendingSetting(key){return silentPendingState.settingsKeys.has(String(key||"").trim());}
function hasSilentPendingFavorite(profileId){return silentPendingState.favoriteProfileIds.has(String(profileId||"").trim());}
function hasSilentPendingTray(profileId){return silentPendingState.trayProfileIds.has(String(profileId||"").trim());}
function syncSilentPendingUi(){
  syncDisabledStateForPending(Array.from(document.querySelectorAll("#theme-selector .segmented-btn")),hasSilentPendingSetting("theme"));
  syncDisabledStateForPending([document.getElementById("language-select")],hasSilentPendingSetting("language"));
  syncDisabledStateForPending([document.getElementById("tray-toggle")],hasSilentPendingSetting("minimize_to_tray"));
  syncDisabledStateForPending([document.getElementById("startup-toggle")],hasSilentPendingSetting("start_with_windows"));
  syncDisabledStateForPending([document.getElementById("pin-active-account-toggle")],hasSilentPendingSetting("pin_active_account"));
  syncDisabledStateForPending([document.getElementById("switch-guard-toggle")],hasSilentPendingSetting("switch_guard"));
  syncDisabledStateForPending([document.getElementById("keyboard-shortcuts-toggle")],hasSilentPendingSetting("keyboard_shortcuts_enabled"));
  document.querySelectorAll('[data-action="togglefav"][data-pid]').forEach(element=>{
    syncDisabledStateForPending([element],hasSilentPendingFavorite(element.getAttribute("data-pid")));
  });
  document.querySelectorAll('[data-action="toggletray"][data-pid]').forEach(element=>{
    syncDisabledStateForPending([element],hasSilentPendingTray(element.getAttribute("data-pid")));
  });
}
async function runSilentRenderAction(pendingSet,pendingKey,action){
  const key=String(pendingKey||"").trim();
  if(!key)return await action();
  if(pendingSet.has(key))return null;
  pendingSet.add(key);
  render();
  try{
    const response=await action();
    if(response&&response.state)applyState(response.state);
    return response;
  }finally{
    pendingSet.delete(key);
    render();
  }
}
function captureMainScrollTop(){const main=document.querySelector(".main");return main?main.scrollTop:0;}
function restoreMainScrollTop(scrollTop){window.requestAnimationFrame(()=>{const main=document.querySelector(".main");if(main)main.scrollTop=scrollTop;});}
async function copyTextToClipboard(text){
  try{
    if(navigator.clipboard&&navigator.clipboard.writeText){await navigator.clipboard.writeText(text);return true;}
  }catch{}
  try{
    const area=document.createElement("textarea");
    area.value=text;
    area.setAttribute("readonly","");
    area.style.position="fixed";
    area.style.opacity="0";
    document.body.appendChild(area);
    area.select();
    const copied=document.execCommand("copy");
    area.remove();
    return copied;
  }catch{return false;}
}
function getProfileById(profileId){return state.profiles.find(profile=>profile.id===profileId)||null;}
function getSortValue(view){return(state.sorts&&state.sorts[view])||"custom";}
function favoriteSortRank(profileId){const index=state.favorites.indexOf(profileId);return index===-1?-1:index;}
function manualOrderValue(profile){
  const value=Number(profile&&profile.manual_order);
  return Number.isFinite(value)&&value>=0?value:Number.MAX_SAFE_INTEGER;
}
function compareProfilesByCustomOrder(a,b){
  const orderDiff=manualOrderValue(a)-manualOrderValue(b);
  if(orderDiff!==0)return orderDiff;
  return a.display_name.localeCompare(b.display_name);
}
function getProfilesInCustomOrder(){
  return [...state.profiles].sort(compareProfilesByCustomOrder);
}
function profileCreatedTimestamp(profile){return new Date(profile.created_at||0).getTime();}
function profileSwitchedTimestamp(profile){return new Date(profile.last_switched_at||0).getTime();}
function formatTimeAgo(isoString){
  if(!isoString)return "";
  const diff=Date.now()-new Date(isoString).getTime();
  if(diff<0||isNaN(diff))return "";
  const mins=Math.floor(diff/60000);
  if(mins<1)return t("time_ago_just_now")||"Az önce";
  if(mins<60)return (t("time_ago_minutes")||"{{m}} dk önce").replace("{{m}}",mins);
  const hours=Math.floor(mins/60);
  if(hours<24)return (t("time_ago_hours")||"{{h}} saat önce").replace("{{h}}",hours);
  const days=Math.floor(hours/24);
  if(days<30)return (t("time_ago_days")||"{{d}} gün önce").replace("{{d}}",days);
  const months=Math.floor(days/30);
  return (t("time_ago_months")||"{{n}} ay önce").replace("{{n}}",months);
}
function formatCardDisplayName(name){
  const text=String(name||"").trim();
  if(text.length<=CARD_NAME_MAX_LENGTH)return text;
  return `${text.slice(0,CARD_NAME_MAX_LENGTH)}..`;
}
function formatCardSwitchText(isoString){
  if(!isoString)return "";
  const diff=Date.now()-new Date(isoString).getTime();
  if(diff<0||isNaN(diff))return "";
  const mins=Math.floor(diff/60000);
  if(mins<1)return t("card_switch_just_now")||"Az önce geçildi";
  if(mins<60)return t("card_switch_minutes",{m:mins})||`${mins} dakika önce geçildi`;
  const hours=Math.floor(mins/60);
  if(hours<24)return t("card_switch_hours",{h:hours})||`${hours} saat önce geçildi`;
  const days=Math.floor(hours/24);
  if(days<30)return t("card_switch_days",{d:days})||`${days} gün önce geçildi`;
  const months=Math.floor(days/30);
  return t("card_switch_months",{n:months})||`${months} ay önce geçildi`;
}
function isActiveAccountPinned(){return state.settings?.pin_active_account!==false;}
function compareProfiles(a,b,view){
  const sortValue=getSortValue(view);
  if(sortValue==="custom")return compareProfilesByCustomOrder(a,b);
  if(sortValue==="reverseAlphabetical")return b.display_name.localeCompare(a.display_name);
  if(sortValue==="newestAdded"){
    if(view==="favorites"){
      const rankDiff=favoriteSortRank(b.id)-favoriteSortRank(a.id);
      if(rankDiff!==0)return rankDiff;
    }
    return profileCreatedTimestamp(b)-profileCreatedTimestamp(a);
  }
  if(sortValue==="recent")return profileSwitchedTimestamp(b)-profileSwitchedTimestamp(a);
  return a.display_name.localeCompare(b.display_name);
}
function buildVisibleProfiles(view){
  const source=view==="favorites"?state.profiles.filter(profile=>isFav(profile.id)):state.profiles;
  const rawQuery=state.search.trim();
  const isTagSearch=rawQuery.startsWith("#");
  const query=rawQuery.toLocaleLowerCase("tr-TR");
  const normalizedTagQuery=isTagSearch?sanitizeDetailTagValue(rawQuery.slice(1)):"";
  const sortValue=getSortValue(view);
  const matchesQuery=profile=>{
    if(!query)return true;
    if(isTagSearch){
      if(!normalizedTagQuery)return false;
      if(isProtectedProfile(profile))return false;
      return (profile.tags||[]).some(tag=>normalizeDetailTagValue(tag).includes(normalizedTagQuery));
    }
    return profile.display_name.toLocaleLowerCase("tr-TR").includes(query);
  };
  const matchesSelectedFilter=profile=>{
    if(sortValue==="lockedOnly")return Boolean(profile.is_locked);
    if(sortValue==="unlockedOnly")return !profile.is_locked;
    return true;
  };
  const activePinnedCandidate=isActiveAccountPinned()?source.find(profile=>profile.is_active)||null:null;
  const canPinActiveProfile=profile=>Boolean(profile)&&matchesSelectedFilter(profile)&&matchesQuery(profile)&&!(isTagSearch&&isProtectedProfile(profile));
  const pinnedActiveProfile=canPinActiveProfile(activePinnedCandidate)?activePinnedCandidate:null;
  const workingSource=pinnedActiveProfile?source.filter(profile=>profile.id!==pinnedActiveProfile.id):source;
  const filteredProfiles=workingSource.filter(profile=>matchesSelectedFilter(profile)&&matchesQuery(profile));
  filteredProfiles.sort((a,b)=>compareProfiles(a,b,view));
  return pinnedActiveProfile?[pinnedActiveProfile,...filteredProfiles]:filteredProfiles;
}
function canReorderProfilesInView(view){
  return (view==="accounts"||view==="favorites")&&getSortValue(view)==="custom"&&!reorderRequestInFlight;
}
function clearDragReorderState(){
  draggedProfileId=null;
  dragTargetProfileId=null;
  document.querySelectorAll(".account-card.is-drag-source,.account-card.is-drag-target").forEach(card=>{
    card.classList.remove("is-drag-source","is-drag-target");
  });
}
function syncDragReorderClasses(){
  document.querySelectorAll(".account-card[data-reorderable='true']").forEach(card=>{
    const profileId=card.dataset.profileId;
    card.classList.toggle("is-drag-source",profileId===draggedProfileId);
    card.classList.toggle("is-drag-target",profileId===dragTargetProfileId);
  });
}
function buildReorderedProfileIds(view,sourceId,targetId){
  if(!sourceId||!targetId||sourceId===targetId)return null;
  const visibleProfiles=buildVisibleProfiles(view);
  const pinnedActiveProfile=isActiveAccountPinned()&&visibleProfiles[0]&&visibleProfiles[0].is_active?visibleProfiles[0]:null;
  const visibleReorderableIds=visibleProfiles.filter(profile=>(!pinnedActiveProfile||profile.id!==pinnedActiveProfile.id)&&!profile.is_locked).map(profile=>profile.id);
  if(!visibleReorderableIds.includes(sourceId)||!visibleReorderableIds.includes(targetId))return null;
  const nextVisibleIds=[...visibleReorderableIds];
  const sourceIndex=nextVisibleIds.indexOf(sourceId);
  const targetIndex=nextVisibleIds.indexOf(targetId);
  if(sourceIndex===-1||targetIndex===-1)return null;
  [nextVisibleIds[sourceIndex],nextVisibleIds[targetIndex]]=[nextVisibleIds[targetIndex],nextVisibleIds[sourceIndex]];
  const fullOrderedIds=getProfilesInCustomOrder().map(profile=>profile.id);
  const visibleIdSet=new Set(visibleReorderableIds);
  let nextVisibleIndex=0;
  return fullOrderedIds.map(profileId=>visibleIdSet.has(profileId)?nextVisibleIds[nextVisibleIndex++]:profileId);
}
async function persistProfileReorder(orderedProfileIds){
  if(reorderRequestInFlight||!window.pywebview||!window.pywebview.api)return;
  reorderRequestInFlight=true;
  try{
    const response=await api().reorder_profiles(orderedProfileIds);
    reorderRequestInFlight=false;
    clearDragReorderState();
    if(response&&response.state){
      applyState(response.state);
      render();
    }
    if(!response||!response.ok){
      showToast(response&&response.message?response.message:t("error_profile_order_invalid"),"error");
    }
  }catch{
    reorderRequestInFlight=false;
    clearDragReorderState();
    showToast(t("error_profile_order_invalid"),"error");
  }
}
function bindCardReordering(){}
function clearRememberPinRefreshTimer(){if(rememberPinRefreshTimer){clearTimeout(rememberPinRefreshTimer);rememberPinRefreshTimer=null;}}
function scheduleRememberPinRefresh(){
  clearRememberPinRefreshTimer();
  const security=state.security||{};
  if(!security.is_pin_remembered||!security.pin_remember_has_expiration)return;
  const remainingMs=Math.max(1000,Math.ceil(Number(security.pin_remember_remaining_seconds||0)*1000)+250);
  rememberPinRefreshTimer=setTimeout(()=>refreshStateSilently({showExpireToast:true}),remainingMs);
}
async function refreshStateSilently({showExpireToast=false}={}){
  if(silentStateRefreshInFlight||state.busy||!window.pywebview||!window.pywebview.api)return;
  silentStateRefreshInFlight=true;
  if(state.view==="activity"&&typeof syncAuditViewportScrollState==="function")syncAuditViewportScrollState();
  const wasRemembered=Boolean(state.security&&state.security.is_pin_remembered);
  const previousActiveProfileId=(state.app&&((state.app.verified_active_profile_id)||state.app.active_profile_id))||null;
  const previousLockedSessionConflictProfileId=(state.security&&state.security.locked_session_conflict_profile_id)||null;
  const previousEpicRunning=Boolean(state.app&&state.app.epic_running);
  try{
    const payload=await api().get_app_state();
    applyBackendStatePayload(payload);
    if(showExpireToast&&wasRemembered&&!state.security.is_pin_remembered){
      showToast(t("toast_pin_remember_expired"));
    }
    const currentActiveProfileId=(state.app&&((state.app.verified_active_profile_id)||state.app.active_profile_id))||null;
    if(previousActiveProfileId&&!currentActiveProfileId&&previousEpicRunning&&state.app&&state.app.epic_running){
      showToast(t("toast_active_session_unverified"),"error");
    }
    maybeShowLockedSessionConflictToast(previousLockedSessionConflictProfileId);
  }catch{}
  finally{silentStateRefreshInFlight=false;}
}
function ensureSilentStateRefreshInterval(){
  if(silentStateRefreshIntervalId!==null)return;
  silentStateRefreshIntervalId=window.setInterval(()=>{
    if(document.hidden)return;
    refreshStateSilently();
  },10000);
}
async function migrateLegacyFavoritesIfNeeded(){
  if(legacyFavoriteMigrationDone||legacyFavoriteMigrationInFlight||!window.pywebview||!window.pywebview.api)return;
  const raw=JSON.parse(localStorage.getItem("egs_favorites")||"[]");
  if(!Array.isArray(raw)||!raw.length){legacyFavoriteMigrationDone=true;return;}
  if(state.profiles.some(profile=>profile.is_favorite)){localStorage.removeItem("egs_favorites");legacyFavoriteMigrationDone=true;return;}
  const knownIds=raw.filter(id=>state.profiles.some(profile=>profile.id===id));
  if(!knownIds.length){localStorage.removeItem("egs_favorites");legacyFavoriteMigrationDone=true;return;}
  legacyFavoriteMigrationInFlight=true;
  try{
    const response=await api().migrate_legacy_favorites(knownIds);
    if(response&&response.state){
      applyState(response.state);
      render();
    }
    localStorage.removeItem("egs_favorites");
    legacyFavoriteMigrationDone=true;
  }catch{}
  finally{legacyFavoriteMigrationInFlight=false;}
}
function buildRenderRelevantStateSnapshot(source){
  const snapshot=source||{};
  return {
    app:snapshot.app||null,
    settings:snapshot.settings||null,
    profiles:Array.isArray(snapshot.profiles)?snapshot.profiles:[],
    security:snapshot.security||null,
    locale:snapshot.locale||{},
    languages:Array.isArray(snapshot.languages)?snapshot.languages:[],
  };
}
function buildRenderRelevantStateSignature(source){
  try{
    return JSON.stringify(buildRenderRelevantStateSnapshot(source));
  }catch{
    return "";
  }
}
function applyBackendStatePayload(payload,{forceRender=false,renderOptions={}}={}){
  if(!payload)return false;
  const nextSignature=buildRenderRelevantStateSignature(payload);
  applyState(payload);
  if(forceRender||nextSignature!==lastRenderedBackendStateSignature){
    render(renderOptions);
    return true;
  }
  lastRenderedBackendStateSignature=nextSignature;
  return false;
}
function applyState(s){state.app=s.app;state.settings=s.settings;state.profiles=s.profiles||[];state.locale=s.locale||{};state.languages=s.languages||[];state.security=s.security||{enabled:false,is_pin_remembered:false,locked_profile_count:0,failed_pin_attempts:0,pin_lockout_remaining_seconds:0,pin_lockout_message:"",pin_entry_disabled:false,pin_recovery_required:false,pin_remember_duration_key:"session",pin_remember_has_expiration:false,pin_remember_remaining_seconds:0};state.favorites=deriveFavoriteIds(state.profiles);const theme=(state.settings.theme||"Dark").toLowerCase();let resolvedTheme=theme;if(theme==="system"){resolvedTheme=window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";}document.body.dataset.theme=resolvedTheme;document.body.classList.toggle("theme-light",resolvedTheme==="light");syncStaticLocaleUi();scheduleRememberPinRefresh();}

function maybeShowLockedSessionConflictToast(previousConflictId=null){
  const currentConflictId=(state.security&&state.security.locked_session_conflict_profile_id)||null;
  if(!currentConflictId){
    lastLockedSessionConflictToastId=null;
    return;
  }
  if(currentConflictId===previousConflictId||currentConflictId===lastLockedSessionConflictToastId)return;
  showToast(t("toast_locked_session_conflict"),"warning");
  lastLockedSessionConflictToastId=currentConflictId;
}

function renderShell(){
  const root=document.getElementById("app");
  if(!root||shellRendered)return;
  root.innerHTML=`
    <div class="shell">
      <aside class="sidebar">
        <div class="brand">
          <div class="brand-logo">${icons.shield}</div>
          <div>
            <div class="brand-text" id="shell-brand-text"></div>
            <div class="brand-ver" id="shell-brand-version"></div>
          </div>
        </div>
        <div class="nav-label" id="shell-nav-label"></div>
        <nav class="nav">
          <button class="nav-btn" data-view="accounts" data-nav-view="accounts">${icons.accounts}<span data-nav-text="accounts"></span></button>
          <button class="nav-btn" data-view="favorites" data-nav-view="favorites">${icons.starFilled}<span data-nav-text="favorites"></span></button>
          <button class="nav-btn" data-view="games" data-nav-view="games">${icons.gamepad}<span data-nav-text="games"></span></button>
        </nav>
        <div class="sidebar-spacer"></div>
        <nav class="nav">
          <button class="nav-btn" data-view="activity" data-nav-view="activity">${icons.activity}<span data-nav-text="activity"></span></button>
          <button class="nav-btn" data-view="settings" data-nav-view="settings">${icons.settings}<span data-nav-text="settings"></span></button>
        </nav>
        <div class="sidebar-footer">
          <div class="status-row">
            <span class="dot" id="shell-status-dot"></span>
            <span id="shell-status-text"></span>
          </div>
        </div>
      </aside>
      <main class="main" id="app-main"></main>
    </div>`;
  shellRendered=true;
}

function syncShellState(){
  const root=document.getElementById("app");
  if(!root||!shellRendered||!state.app)return;
  const running=Boolean(state.app.epic_running);
  const brandText=root.querySelector("#shell-brand-text");
  if(brandText)brandText.textContent="EGAM";
  const brandVersion=root.querySelector("#shell-brand-version");
  if(brandVersion)brandVersion.textContent=state.app.version_display||formatAppVersionDisplay(state.app.version);
  const navLabel=root.querySelector("#shell-nav-label");
  if(navLabel)navLabel.textContent=t("nav_menu");
  root.querySelectorAll("[data-nav-view]").forEach(button=>{
    if(!(button instanceof HTMLElement))return;
    button.classList.toggle("active",button.dataset.navView===state.view);
    button.classList.toggle("favorite-active",button.dataset.navView==="favorites"&&state.view==="favorites");
    button.classList.toggle("games-active",button.dataset.navView==="games"&&state.view==="games");
  });
  root.querySelectorAll("[data-nav-text]").forEach(node=>{
    if(!(node instanceof HTMLElement))return;
    const suffix=node.dataset.navText||"";
    node.textContent=t(`nav_${suffix}`);
  });
  const statusDot=root.querySelector("#shell-status-dot");
  if(statusDot){
    statusDot.classList.toggle("on",running);
    statusDot.classList.toggle("off",!running);
  }
  const statusText=root.querySelector("#shell-status-text");
  if(statusText)statusText.textContent=running?t("status_running"):t("status_stopped");
}

function renderMainView(options={}){
  const main=document.getElementById("app-main");
  if(!main||!state.app)return;
  const preserveScroll=options.preserveScroll!==false;
  const previousScrollTop=preserveScroll?captureMainScrollTop():0;
  const viewContent=state.view==="accounts"
    ?renderAccounts()
    :state.view==="favorites"
      ?renderFavorites()
      :state.view==="games"&&typeof renderGamesView==="function"
        ?renderGamesView()
      :state.view==="activity"&&typeof renderAuditLogPage==="function"
        ?renderAuditLogPage()
        :renderSettings();
  main.innerHTML=viewContent;
  if(state.view==="activity"&&typeof syncAuditLogPageView==="function")syncAuditLogPageView();
  if(preserveScroll)restoreMainScrollTop(previousScrollTop);
  if(options.focusSearch)restoreSearchFocus(options.selectionStart,options.selectionEnd);
  if(options.focusInputId)restoreInputFocusById(options.focusInputId,options.selectionStart,options.selectionEnd);
  syncSilentPendingUi();
}

function render(options={}){
  if(!state.app)return;
  renderShell();
  ensureRootEventDelegation();
  syncShellState();
  renderMainView(options);
  lastRenderedBackendStateSignature=buildRenderRelevantStateSignature(state);
}
window.requestAppRender=options=>render(options||{});

function renderSectionHeading(icon,title,subtitle=""){
  return `<div class="section-title-block">
    <div class="section-title-row">
      <span class="section-title-icon">${icon}</span>
      <h2 class="section-title">${esc(title)}</h2>
    </div>
    ${subtitle?`<p class="section-subtitle">${esc(subtitle)}</p>`:""}
  </div>`;
}

function renderSettingTitle(icon,label){
  return `<span class="label-with-icon">${icon}<span>${esc(label)}</span></span>`;
}

function renderSettingTitleWithState(icon,label,{success=false,countText=""}={}){
  return `<div class="setting-title-inline">
    <span class="label-with-icon ${success?"is-success":""}">${icon}<span>${esc(label)}</span></span>
    ${countText?`<span class="setting-inline-count">${esc(countText)}</span>`:""}
  </div>`;
}

function withDelayedTooltip(content,text,className="delayed-tooltip-inline"){
  if(!text)return content;
  return `<span class="${className} has-delayed-tooltip">${content}<span class="delayed-tooltip-bubble" role="tooltip">${esc(text)}</span></span>`;
}

function renderSearchField(){
  return `<div class="search-field">
      <span class="search-icon-wrapper">${icons.search}</span>
      <input class="search-box" id="search-input" maxlength="${PROFILE_NAME_MAX_LENGTH}" placeholder="${esc(t("placeholder_search"))}" value="${esc(state.search)}">
      ${state.search?`<button class="search-clear-btn" id="search-clear-btn" type="button" title="${esc(t("action_close"))}" aria-label="${esc(t("action_close"))}"><svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12Z"/></svg></button>`:""}
    </div>`;
}
function hasActiveSearchQuery(){
  return Boolean(state.search.trim());
}
function getSearchQueryLabel(){
  const rawQuery=state.search.trim();
  if(rawQuery.startsWith("#")){
    return sanitizeDetailTagValue(rawQuery.slice(1))||rawQuery.slice(1).trim();
  }
  return rawQuery;
}
function renderSearchEmptyState(view){
  const icon=view==="favorites"?icons.starEmpty:icons.accounts;
  const queryLabel=getSearchQueryLabel();
  const bodyKey=state.search.trim().startsWith("#")?"empty_search_tag_results_body":"empty_search_results_body";
  return `<div class="empty-state">
    <div class="empty-icon">${icon}</div>
    <h3>${esc(t("empty_search_results_title"))}</h3>
    <p>${esc(t(bodyKey,{query:queryLabel}))}</p>
  </div>`;
}
function currentTrayProfileCount(){
  return state.profiles.filter(profile=>Boolean(profile.is_tray_mode)).length;
}
async function clearProtectedDataGrantSafely(){
  if(!window.pywebview||!window.pywebview.api||typeof api().clear_protected_data_grant!=="function")return;
  try{
    const response=await api().clear_protected_data_grant();
    if(response&&response.state)applyState(response.state);
  }catch{}
}
function renderSortOptions(view){
  const currentSortValue=getSortValue(view);
  return `
        <option value="custom" ${currentSortValue==="custom"?"selected":""}>${esc(t("sort_custom"))}</option>
        <option value="alphabetical" ${currentSortValue==="alphabetical"?"selected":""}>${esc(t("sort_alphabetical"))}</option>
        <option value="reverseAlphabetical" ${currentSortValue==="reverseAlphabetical"?"selected":""}>${esc(t("sort_reverse_alphabetical"))}</option>
        <option value="newestAdded" ${currentSortValue==="newestAdded"?"selected":""}>${esc(t("sort_newest_added"))}</option>
        <option value="recent" ${currentSortValue==="recent"?"selected":""}>${esc(t("sort_recent"))}</option>
        <option value="lockedOnly" ${currentSortValue==="lockedOnly"?"selected":""}>${esc(t("sort_locked_only"))}</option>
        <option value="unlockedOnly" ${currentSortValue==="unlockedOnly"?"selected":""}>${esc(t("sort_unlocked_only"))}</option>`;
}

function renderAccounts(){
  const source=state.profiles;
  const list=buildVisibleProfiles("accounts");
  const cards=list.length
    ?`<div class="account-list account-list--accounts">${list.map(renderCard).join("")}</div>`
    :source.length
      ?hasActiveSearchQuery()
        ?renderSearchEmptyState("accounts")
        :`<div class="empty-state"><div class="empty-icon">${icons.accounts}</div><h3>${esc(t("empty_accounts_title"))}</h3><p>${esc(t("empty_accounts_body"))}</p></div>`
      :`<div class="empty-state"><div class="empty-icon">${icons.accounts}</div><h3>${esc(t("empty_accounts_title"))}</h3><p>${esc(t("empty_accounts_body"))}</p></div>`;
  return `
    <div class="section-head">
      ${renderSectionHeading(icons.accounts,t("nav_accounts"),t("section_accounts_subtitle"))}
    </div>
    <div class="toolbar">
      ${renderSearchField()}
      <select class="sort-select" id="sort-select" data-sort-view="accounts">
        ${renderSortOptions("accounts")}
      </select>
    </div>
    ${cards}
    <div class="fab-container">
      <button class="fab-btn fab-primary" id="login-btn" title="${esc(t("action_login"))}">${icons.login}</button>
      <button class="fab-btn fab-secondary" id="save-btn" title="${esc(t("action_save"))}">${icons.save}</button>
    </div>`;
}

function accountCardPreview(profile){
  if(profile.is_locked||isAccountDetailProtectionEnabled())return "";
  const description=String(profile.custom_description||"").replace(/\s+/g," ").trim();
  if(!description)return "";
  return description.length>30?`${description.slice(0,30)}...`:description;
}
function accountCardTooltipContent(profile,tags){
  if(profile.is_locked||isAccountDetailProtectionEnabled())return "";
  const description=String(profile.custom_description||"").replace(/\s+/g," ").trim();
  const parts=[];
  if(tags.length){
    parts.push(`<div class="account-card-tooltip-tags">${tags.map(tag=>`<span class="account-card-tooltip-chip">${esc(`#${tag}`)}</span>`).join("")}</div>`);
  }
  if(description){
    parts.push(`<div class="account-card-tooltip-text">${esc(description)}</div>`);
  }
  return parts.join("");
}

function renderCard(p){
  const fav=isFav(p.id);
  const isTrayMode=Boolean(p.is_tray_mode);
  const isLocked=Boolean(p.is_locked);
  const isSessionBound=Boolean(p.is_session_bound);
  const displayName=formatCardDisplayName(p.display_name);
  const menuOpen=state.openMenuId===p.id;
  const disableWhileLocked=isLocked?'disabled aria-disabled="true" tabindex="-1"':"";
  const trayLimitReached=!isTrayMode&&currentTrayProfileCount()>=TRAY_MODE_LIMIT;
  const favLabel=fav?t("action_unfavorite"):t("action_favorite");
  const favIcon=fav?icons.starFilled:icons.starEmpty;
  const avatarClass=isLocked?"locked":p.is_active?"active":fav?"favorite":"default";
  const isPinnedActiveCard=Boolean(p.is_active&&isActiveAccountPinned());
  const isCardReorderable=canReorderProfilesInView(state.view)&&!isPinnedActiveCard&&!isLocked;
  const cardClass=["account-card",menuOpen?"menu-open":"",p.is_active?"is-active":"",isLocked?"is-locked":"",isCardReorderable?"is-draggable":""].filter(Boolean).join(" ");
  const lastSwitchText=(!p.is_active&&p.last_switched_at)?formatCardSwitchText(p.last_switched_at):"";
  const statusText=p.is_active
    ?t("card_active_now")
    :lastSwitchText||(isLocked?(t("label_locked")||"Kilitli"):(t("label_ready")||"Hazır"));
  const statusClass=p.is_active?"active":isLocked?"locked":"muted";
  const trayIcon=isTrayMode?icons.trayFilled:icons.tray;
  const favoriteQuickAction=`<button class="card-icon-action is-favorite ${fav?"is-active":""}" ${disableWhileLocked} data-action="togglefav" data-pid="${p.id}" title="${esc(favLabel)}" aria-label="${esc(favLabel)}">${favIcon}</button>`;
  const trayQuickActionButton=`<button class="card-icon-action is-tray ${isTrayMode?"is-active":""}" ${isLocked||trayLimitReached?'disabled aria-disabled="true" tabindex="-1"':""} ${isLocked||trayLimitReached?"":`data-action="toggletray" data-pid="${p.id}"`} title="${esc(isTrayMode?t("action_disable_tray_mode"):t("action_enable_tray_mode"))}" aria-label="${esc(isTrayMode?t("action_disable_tray_mode"):t("action_enable_tray_mode"))}">${trayIcon}</button>`;
  const trayQuickAction=trayLimitReached&&!isLocked
    ?withDelayedTooltip(trayQuickActionButton,t("tooltip_tray_mode_limit"),"delayed-tooltip-inline delayed-tooltip-button delayed-tooltip-card")
    :trayQuickActionButton;
  const lockButton=isSessionBound
    ?withDelayedTooltip(
      `<button class="menu-item-lock" disabled aria-disabled="true" tabindex="-1" data-disabled-lock="true">${icons.lock}<span>${esc(t("action_lock"))}</span></button>`,
      t("tooltip_active_session_cannot_lock"),
      "delayed-tooltip-inline delayed-tooltip-button delayed-tooltip-menu"
    )
    :`<button class="menu-item-lock" data-action="lock" data-pid="${p.id}" data-pname="${esc(p.display_name)}">${icons.lock}<span>${esc(t("action_lock"))}</span></button>`;
  const lockAction=state.security.enabled?(
    isLocked
      ?`<button class="menu-item-unlock" data-action="unlock" data-pid="${p.id}" data-pname="${esc(p.display_name)}">${icons.unlock}<span>${esc(t("action_unlock"))}</span></button>`
      :lockButton
  ):"";
  const trayActionButton=`<button class="menu-item-tray" ${isLocked||trayLimitReached?'disabled aria-disabled="true" tabindex="-1"':""} ${isLocked||trayLimitReached?"":`data-action="toggletray" data-pid="${p.id}"`}>${trayIcon}<span>${esc(isTrayMode?t("action_disable_tray_mode"):t("action_enable_tray_mode"))}</span></button>`;
  const trayAction=trayLimitReached&&!isLocked
    ?withDelayedTooltip(trayActionButton,t("tooltip_tray_mode_limit"),"delayed-tooltip-inline delayed-tooltip-button delayed-tooltip-menu")
    :trayActionButton;
  const menu=menuOpen?`
    <div class="menu" data-menu="${p.id}">
      <button ${disableWhileLocked} data-action="detail" data-pid="${p.id}">${icons.manageAccount}<span>${esc(t("action_account_detail"))}</span></button>
      <button class="menu-item-fav" ${disableWhileLocked} data-action="togglefav" data-pid="${p.id}">${favIcon}<span>${esc(favLabel)}</span></button>
      ${trayAction}
      ${lockAction?`${lockAction}<div class="menu-divider"></div>`:""}
      <button class="danger-item" ${disableWhileLocked} data-action="delete" data-pid="${p.id}">${icons.trash}<span>${esc(t("action_delete"))}</span></button>
    </div>`:"";
  const switchBtn=(()=>{
    if(isLocked)return `<button class="btn card-switch-btn card-btn-locked" disabled>${icons.lock}<span>${esc(t("label_locked")||"Kilitli")}</span></button>`;
    if(p.is_active)return `<button class="btn card-switch-btn card-btn-active" data-action="detail" data-pid="${p.id}">${icons.manageAccount}<span>${esc(t("action_manage"))}</span></button>`;
    return `<button class="btn card-switch-btn card-btn-switch" data-action="switch" data-pid="${p.id}">${icons.switchArrows}<span>${esc(t("action_switch"))}</span></button>`;
  })();
  return `<article class="${cardClass}" data-profile-id="${p.id}" data-reorderable="${isCardReorderable?"true":"false"}" draggable="${isCardReorderable?"true":"false"}">
    <div class="card-main">
      <div class="card-main-top">
        <div class="card-quick-actions">
          ${favoriteQuickAction}
          ${trayQuickAction}
        </div>
      </div>
      <div class="card-avatar-wrap">
        <div class="account-avatar ${avatarClass}">${esc(p.display_name.charAt(0).toUpperCase())}</div>
      </div>
      <div class="card-identity">
        <div class="card-name" title="${esc(p.display_name)}">${esc(displayName)}</div>
        <div class="card-status-line is-${statusClass}">${esc(statusText)}</div>
      </div>
    </div>
    <div class="card-footer">
      ${switchBtn}
      <button class="card-menu-surface-btn" data-action="menu" data-pid="${p.id}" title="${esc(t("label_more"))}" aria-label="${esc(t("label_more"))}">${icons.more}</button>
    </div>
    ${menu}
  </article>`;
}

function renderFavorites(){
  const source=state.profiles.filter(profile=>isFav(profile.id));
  const list=buildVisibleProfiles("favorites");
  const cards=list.length
    ?`<div class="account-list account-list--accounts">${list.map(renderCard).join("")}</div>`
    :source.length
      ?hasActiveSearchQuery()
        ?renderSearchEmptyState("favorites")
        :`<div class="empty-state"><div class="empty-icon">${icons.starEmpty}</div><h3>${esc(t("empty_favorites_title"))}</h3><p>${esc(t("empty_favorites_body"))}</p></div>`
      :`<div class="empty-state"><div class="empty-icon">${icons.starEmpty}</div><h3>${esc(t("empty_favorites_title"))}</h3><p>${esc(t("empty_favorites_body"))}</p></div>`;
  return `
    <div class="section-head">
      ${renderSectionHeading(icons.starFilled,t("nav_favorites"),t("section_favorites_subtitle"))}
    </div>
    <div class="toolbar">
      ${renderSearchField()}
      <select class="sort-select" id="sort-select" data-sort-view="favorites">
        ${renderSortOptions("favorites")}
      </select>
    </div>
    ${cards}
    <div class="fab-container">
      <button class="fab-btn fab-primary" id="login-btn" title="${esc(t("action_login"))}">${icons.login}</button>
      <button class="fab-btn fab-secondary" id="save-btn" title="${esc(t("action_save"))}">${icons.save}</button>
    </div>`;
}

function renderSettings(){
  const s=state.settings;
  const tab=state.settingsTab||"general";
  const isDark=s.theme==="Dark";
  const security=state.security||{enabled:false,is_pin_remembered:false,locked_profile_count:0};
  const tabContent=tab==="general"?renderSettingsGeneral(s,isDark)
    :tab==="behavior"?renderSettingsBehavior(s)
    :tab==="security"?renderSettingsSecurity(s,security)
    :tab==="data"?renderSettingsData()
    :(typeof renderSettingsAbout==="function"?renderSettingsAbout():renderSettingsData());
  return `
    <div class="section-head">${renderSectionHeading(icons.settings,t("nav_settings"))}</div>
    <div class="settings-tabs">
      <button class="settings-tab ${tab==="general"?"active":""}" data-settings-tab="general">${esc(t("settings_tab_general"))}</button>
      <button class="settings-tab ${tab==="behavior"?"active":""}" data-settings-tab="behavior">${esc(t("settings_tab_behavior"))}</button>
      <button class="settings-tab ${tab==="security"?"active":""}" data-settings-tab="security">${esc(t("settings_tab_security"))}</button>
      <button class="settings-tab ${tab==="data"?"active":""}" data-settings-tab="data">${esc(t("settings_tab_data"))}</button>
      <button class="settings-tab ${tab==="about"?"active":""}" data-settings-tab="about">${esc(t("settings_tab_about"))}</button>
    </div>
    <div class="settings-tab-content">${tabContent}</div>`;
}

function renderSettingsGeneral(s,isDark){
  const shortcutsSection=typeof renderKeyboardShortcutsSection==="function"?renderKeyboardShortcutsSection(s):"";
  return `
    <div style="font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 600; color: #bcbcbc; margin-bottom: 8px; margin-left: 2px;">${esc(t("section_preferences")||"Tercihler")}</div>
    <div class="settings-list-card">
      <div class="settings-list-row">
        <div class="settings-list-info">
          <h3>${esc(t("label_dark_mode")||"Tema Seçimi")}</h3>
          <p>${esc(state.locale["desc_dark_mode"]||"Koyu veya açık tema tercihiniz.")}</p>
        </div>
        <div class="settings-list-control">
          <div class="segmented-control" id="theme-selector">
            <button class="segmented-btn ${s.theme==="System"?"active":""}" data-theme-val="System">${esc(t("theme_system")||"Sistem")}</button>
            <button class="segmented-btn ${s.theme==="Dark"?"active":""}" data-theme-val="Dark">${esc(t("theme_dark")||"Karanlık")}</button>
            <button class="segmented-btn ${s.theme==="Light"?"active":""}" data-theme-val="Light">${esc(t("theme_light")||"Beyaz")}</button>
          </div>
        </div>
      </div>
      <div class="settings-list-row">
        <div class="settings-list-info">
          <h3>${esc(t("label_language")||"Dil Seçimi")}</h3>
          <p>${esc(state.locale["desc_language"]||"Uygulama varsayılan dili.")}</p>
        </div>
        <div class="settings-list-control modern-select-wrapper">
          <select class="modern-select" id="language-select">
            ${state.languages.map(l=>`<option value="${l.code}" ${s.language===l.code?"selected":""}>${esc(l.label)}</option>`).join("")}
          </select>
          <div class="modern-select-icon">
            <svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M7 10l5 5 5-5z"/></svg>
          </div>
        </div>
      </div>
    </div>
    
    ${shortcutsSection ? `
    <div style="font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 600; color: #bcbcbc; margin-bottom: 8px; margin-left: 2px; margin-top: 16px;">${esc(t("section_shortcuts_header")||"Kısayollar")}</div>
    <div class="settings-list-card">
      ${shortcutsSection}
    </div>
    ` : ""}
  `;
}

function renderSettingsBehavior(s){
  return `
    <div style="font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 600; color: #bcbcbc; margin-bottom: 8px; margin-left: 2px;">${esc(t("section_behavior_header")||"Davranış Ayarları")}</div>
    <div class="settings-list-card">
      <div class="settings-list-row">
        <div class="settings-list-info">
          <h3>${esc(t("label_tray"))}</h3>
          <p>${esc(t("tooltip_tray"))}</p>
        </div>
        <div class="settings-list-control">
          <label class="modern-toggle">
            <input type="checkbox" id="tray-toggle" ${s.minimize_to_tray?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
      </div>

      <div class="settings-list-row">
        <div class="settings-list-info">
          <h3>${esc(t("label_startup"))}</h3>
          <p>${esc(t("tooltip_startup"))}</p>
        </div>
        <div class="settings-list-control">
          <label class="modern-toggle">
            <input type="checkbox" id="startup-toggle" ${s.start_with_windows?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
      </div>
      
      <div class="settings-list-row">
        <div class="settings-list-info">
          <h3>${esc(t("label_pin_active_account"))}</h3>
          <p>${esc(t("tooltip_pin_active_account"))}</p>
        </div>
        <div class="settings-list-control">
          <label class="modern-toggle">
            <input type="checkbox" id="pin-active-account-toggle" ${s.pin_active_account!==false?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
      </div>
      
      <div class="settings-list-row">
        <div class="settings-list-info">
          <h3>${esc(t("label_switch_guard"))}</h3>
          <p>${esc(t("tooltip_switch_guard"))}</p>
        </div>
        <div class="settings-list-control">
          <label class="modern-toggle">
            <input type="checkbox" id="switch-guard-toggle" ${s.switch_guard?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
      </div>
    </div>`;
}

function renderSettingsSecurity(s,security){
  const isEnabled = security.enabled;
  return `
    <div style="font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 600; color: #bcbcbc; margin-bottom: 8px; margin-left: 2px;">${esc(t("section_security_pin_actions")||"PIN İşlemleri")}</div>
    <div class="security-card">
      <div class="security-card-body">
        <div class="security-row">
          <div class="security-info">
            <h3>${esc(t("label_pin_protection")||"PIN Koruması")} 
              ${isEnabled ? 
                `<span class="security-badge-active"><span class="security-ping-dot"></span>${esc(t("label_active")||"Aktif")}</span>` : 
                `<span class="security-badge-active" style="color:var(--text-secondary);background:var(--surface-hover);border-color:var(--surface-border);">${esc(t("label_inactive")||"Pasif")}</span>`
              }
            </h3>
            <p>${esc(t("tooltip_pin_protection")||"Uygulama erişimi için güvenlik katmanı")}</p>
          </div>
          <div>
            ${isEnabled ? 
              `<button class="security-btn-primary" id="change-pin-btn">${esc(t("action_change_pin")||"PIN Değiştir")}</button>` : 
              `<button class="security-btn-primary" id="setup-pin-btn">${esc(t("action_setup_pin")||"PIN Oluştur")}</button>`
            }
          </div>
        </div>
        
        ${isEnabled ? `
        <div class="security-row">
          <div class="security-info">
            <h3>${esc(t("label_remember_pin")||"PIN Hatırla")}</h3>
            <p>${esc(t("tooltip_remember_pin")||"Belirlenen süre boyunca PIN sorulmaz")}</p>
          </div>
          <label class="modern-toggle" id="remember-pin-btn">
            <input type="checkbox" ${security.is_pin_remembered?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
        
        <div class="security-row">
          <div class="security-info">
            <h3>${esc(t("label_protect_account_detail")||"Hesap Detaylarını PIN ile Koru")}</h3>
            <p>${esc(t("tooltip_protect_account_detail")||"Hesap detaylarına girebilmek için PIN sorulur")}</p>
          </div>
          <label class="modern-toggle" id="protect-account-detail-btn">
            <input type="checkbox" id="protect-account-detail-toggle" ${s.protect_account_detail?"checked":""}>
            <div class="modern-toggle-track"></div>
          </label>
        </div>
        
        <div class="security-row danger-zone">
          <div class="security-info danger-text">
            <h3>${esc(t("label_remove_pin_protection")||"PIN Korumasını Kaldır")}</h3>
            <p>${esc(t("tooltip_remove_pin_protection")||"Bu işlem cihazınızdaki güvenlik katmanını devre dışı bırakır.")}</p>
          </div>
          <button class="security-btn-danger" id="remove-pin-btn">${esc(t("action_remove")||"Kaldır")}</button>
        </div>
        ` : ''}
      </div>
    </div>
    
    ${isEnabled ? `
    <div style="font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 600; color: #bcbcbc; margin-bottom: 8px; margin-left: 2px; margin-top: 16px;">${esc(t("section_account_recovery")||"Hesap Kurtarma")}</div>
    <div class="security-card">
      <div class="security-card-body">
        <div class="security-row">
          <div class="security-info">
            <h3>${esc(t("label_recovery_key")||"Kurtarma Anahtarı")}</h3>
            <p>${esc(t("tooltip_recovery_key")||"16 haneli kurtarma anahtarını yeniler")}</p>
          </div>
          <button class="security-btn-secondary" id="rotate-recovery-key-btn">${esc(t("action_rotate")||"Yenile")}</button>
        </div>
        <div class="security-row">
          <div class="security-info">
            <h3>${esc(t("label_clear_pin_wait")||"Bekleme Süresini Sıfırla")}</h3>
            <p>${esc(t("tooltip_clear_pin_wait")||"Hatalı denemelerden dolayı oluşan bekleme süresini kaldırır")}</p>
          </div>
          <button class="security-btn-secondary" id="clear-pin-wait-btn">${esc(t("action_clear")||"Sıfırla")}</button>
        </div>
      </div>
    </div>
    ` : ''}
  `;
}

function renderSettingsData(){
  return `
    <div style="font-family: 'Segoe UI', system-ui, sans-serif; font-size: 13px; font-weight: 600; color: #bcbcbc; margin-bottom: 8px; margin-left: 2px;">${esc(t("section_data_header")||"Veri Yönetimi")}</div>
    <div class="data-card">
      <div class="data-card-info">
        <div class="data-card-header">
          <div class="data-card-icon">
            <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
              <path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.36 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z"/>
            </svg>
          </div>
          <h3 class="data-card-title">${esc(t("section_data_transfer")||"Veri Aktarımı")}</h3>
        </div>
        <p class="data-card-desc">${esc(t("tooltip_data_transfer")||"Verilerinizi yedeklemek veya başka bir cihaza taşımak için içe veya dışa aktarabilirsiniz.")}</p>
        <div class="data-card-badge-container">
          <div class="data-card-badge">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor"><path d="M18 8h-1V6c0-2.76-2.24-5-5-5S7 3.24 7 6v2H6c-1.1 0-2 .9-2 2v10c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V10c0-1.1-.9-2-2-2zM9 6c0-1.66 1.34-3 3-3s3 1.34 3 3v2H9V6zm9 14H6V10h12v10zm-6-3c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2z"/></svg>
            <span>${esc(t("label_data_password_hint")||"Şifre yalnızca aktarım sırasında kullanılır.")}</span>
          </div>
        </div>
      </div>
      <div class="data-card-actions">
        <button class="data-btn-import" id="open-import">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z"/></svg>
          ${esc(t("action_import")||"İçe Aktar")}
        </button>
        <button class="data-btn-export" id="open-export">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M9 16h6v-6h4l-7-7-7 7h4zm-4 2h14v2H5z"/></svg>
          ${esc(t("action_export")||"Dışa Aktar")}
        </button>
      </div>
    </div>`;
}

function renderSearchWithPreservedFocus(input){
  render({
    focusSearch:true,
    selectionStart:input.selectionStart??0,
    selectionEnd:input.selectionEnd??0,
  });
}
function closeOpenMenuWithRender(){
  if(state.openMenuId===null)return;
  closeOpenMenu();
  render();
}
async function updateSettingsAndRender(patch){
  const pendingKey=Object.keys(patch||{})[0]||"";
  await runSilentRenderAction(silentPendingState.settingsKeys,pendingKey,()=>api().update_settings(patch));
}
function ensureRootEventDelegation(){
  const root=document.getElementById("app");
  if(!root||rootEventDelegationBound)return;
  rootEventDelegationBound=true;
  root.addEventListener("click",event=>{void handleRootClick(event);});
  root.addEventListener("change",event=>{void handleRootChange(event);});
  root.addEventListener("input",handleRootInput);
  root.addEventListener("keydown",handleRootKeydown);
  root.addEventListener("dblclick",event=>{void handleRootDoubleClick(event);});
  root.addEventListener("dragstart",handleRootDragStart);
  root.addEventListener("dragover",handleRootDragOver);
  root.addEventListener("dragleave",handleRootDragLeave);
  root.addEventListener("drop",handleRootDrop);
  root.addEventListener("dragend",handleRootDragEnd);
}
async function handleRootClick(event){
  const target=event.target instanceof Element?event.target:null;
  if(!target)return;
  const viewButton=target.closest("[data-view]");
  if(viewButton){
    const nextView=viewButton.dataset.view;
    if(nextView==="activity"&&typeof resetAuditLogState==="function"){
      resetAuditLogState({preserveRange:true,preserveScroll:false});
    }
    if(nextView==="settings")state.settingsTab="general";
    state.view=nextView;
    closeOpenMenu();
    state.search="";
    render({preserveScroll:false});
    if(nextView==="games"&&typeof ensureGamesViewLoaded==="function")void ensureGamesViewLoaded(false);
    return;
  }
  const settingsTabButton=target.closest("[data-settings-tab]");
  if(settingsTabButton){
    state.settingsTab=settingsTabButton.dataset.settingsTab;
    render();
    return;
  }
  const themeBtn=target.closest(".segmented-btn[data-theme-val]");
  if(themeBtn){
    await updateSettingsAndRender({theme:themeBtn.getAttribute("data-theme-val")});
    return;
  }
  const searchClearButton=target.closest("#search-clear-btn");
  if(searchClearButton){
    state.search="";
    render({focusSearch:true,selectionStart:0,selectionEnd:0});
    return;
  }
  if(typeof handleGamesRootClick==="function"){
    const handled=await handleGamesRootClick(event,target);
    if(handled)return;
  }
  const loginButton=target.closest("#login-btn");
  if(loginButton){
    const shouldContinue=await ensureCurrentSessionIsSavedOrAcknowledged(()=>openLoginConfirmModal());
    if(!shouldContinue)return;
    openLoginConfirmModal();
    return;
  }
  const saveButton=target.closest("#save-btn");
  if(saveButton){
    openSaveModal();
    return;
  }
  const protectToggleLabel=target.closest("#protect-account-detail-btn");
  if(protectToggleLabel){
    event.preventDefault();
    const nextEnabled=!Boolean(state.settings?.protect_account_detail);
    if(state.security.is_pin_remembered){
      void runModalAction(()=>api().set_account_detail_protection(nextEnabled,""));
      return;
    }
    openProtectAccountDetailModal(nextEnabled);
    return;
  }
  const actionButton=target.closest("[data-action]");
  if(actionButton){
    const action=actionButton.dataset.action;
    const profileId=actionButton.dataset.pid;
    const profileName=actionButton.dataset.pname;
    const isMenuAction=Boolean(target.closest(".menu"));
    if(action==="menu"){
      event.stopPropagation();
      if(state.openMenuId===profileId)closeOpenMenu();else openAnchoredMenu(profileId);
      render();
      return;
    }
    if(isMenuAction)closeOpenMenuWithRender();
    switch(action){
      case "togglefav":
        event.stopPropagation();
        await toggleFav(profileId);
        return;
      case "toggletray":
        event.stopPropagation();
        await toggleTrayMode(profileId);
        return;
      case "switch":{
        const shouldContinue=await ensureCurrentSessionIsSavedOrAcknowledged(()=>handleSwitchIntent(profileId));
        if(!shouldContinue)return;
        await handleSwitchIntent(profileId);
        return;
      }
      case "detail":
        await openProtectedProfileDetailModal(profileId);
        return;
      case "rename":
        openRenameModal(profileId,profileName);
        return;
      case "lock":
        if(state.security.is_pin_remembered){
          const response=await api().lock_profile(profileId,"");
          applyState(response.state);
          render();
          return;
        }
        openLockModal(profileId,profileName);
        return;
      case "unlock":
        if(state.security.is_pin_remembered){
          const response=await api().unlock_profile(profileId,"");
          applyState(response.state);
          render();
          return;
        }
        openUnlockModal(profileId,profileName);
        return;
      case "delete":
        openDeleteModal(profileId);
        return;
      default:
        return;
    }
  }
  const exportButton=target.closest("#open-export");
  if(exportButton){
    openProtectedDataModal("export",openExportModal);
    return;
  }
  const importButton=target.closest("#open-import");
  if(importButton){
    openProtectedDataModal("import",openImportModal);
    return;
  }
  const setupPinButton=target.closest("#setup-pin-btn");
  if(setupPinButton){openSetupPinModal();return;}
  const changePinButton=target.closest("#change-pin-btn");
  if(changePinButton){openChangePinModal();return;}
  const rotateRecoveryKeyButton=target.closest("#rotate-recovery-key-btn");
  if(rotateRecoveryKeyButton){openRotateRecoveryKeyModal();return;}
  const clearPinWaitButton=target.closest("#clear-pin-wait-btn");
  if(clearPinWaitButton){openClearPinWaitModal();return;}
  const removePinButton=target.closest("#remove-pin-btn");
  if(removePinButton){openResetPinModal();return;}
  const rememberPinButton=target.closest("#remember-pin-btn");
  if(rememberPinButton){
    event.preventDefault();
    openRememberPinModal(!state.security.is_pin_remembered);
    return;
  }
  const unlockAllButton=target.closest("#unlock-all-btn");
  if(unlockAllButton){openUnlockAllModal();return;}
  const checkUpdatesButton=target.closest("#check-updates-btn");
  if(checkUpdatesButton){
    if(typeof performUpdateCheck==="function")void performUpdateCheck({manual:true,showModal:false});
    return;
  }
  const updateGithubButton=target.closest("#open-update-github-btn");
  if(updateGithubButton){
    if(typeof openUpdateReleasePageFromUi==="function")void openUpdateReleasePageFromUi();
    return;
  }
  const startUpdateButton=target.closest("#start-update-btn");
  if(startUpdateButton){
    if(typeof openUpdateOfferModal==="function"){
      openUpdateOfferModal(state.app?.update||{});
      return;
    }
    if(typeof startUpdateFromUi==="function")void startUpdateFromUi();
    return;
  }
  const activityFilterButton=target.closest("[data-activity-filter]");
  if(activityFilterButton){
    const audit=ensureAuditLogState();
    audit.filter=activityFilterButton.dataset.activityFilter||"all";
    document.querySelectorAll("[data-activity-filter]").forEach(button=>{
      if(!(button instanceof HTMLElement))return;
      button.classList.toggle("active",button.dataset.activityFilter===audit.filter);
    });
    renderAuditLogRows();
    return;
  }
  const auditClearButton=target.closest("#audit-clear-btn");
  if(auditClearButton){
    openAuditLogClearFlow();
  }
}
async function handleRootChange(event){
  const target=event.target instanceof HTMLInputElement||event.target instanceof HTMLSelectElement?event.target:null;
  if(!target)return;
  if(typeof handleGamesRootChange==="function"){
    const handled=await handleGamesRootChange(event,target);
    if(handled)return;
  }
  if(target.id==="sort-select"){
    state.sorts[target.dataset.sortView]=target.value;
    render();
    return;
  }
  if(target.id==="theme-toggle"){await updateSettingsAndRender({theme:target.checked?"Dark":"Light"});return;}
  if(target.id==="language-select"){await updateSettingsAndRender({language:target.value});return;}
  if(target.id==="tray-toggle"){await updateSettingsAndRender({minimize_to_tray:target.checked});return;}
  if(target.id==="startup-toggle"){await updateSettingsAndRender({start_with_windows:target.checked});return;}
  if(target.id==="pin-active-account-toggle"){await updateSettingsAndRender({pin_active_account:target.checked});return;}
  if(target.id==="switch-guard-toggle"){await updateSettingsAndRender({switch_guard:target.checked});return;}
  if(target.id==="keyboard-shortcuts-toggle"){await updateSettingsAndRender({keyboard_shortcuts_enabled:target.checked});return;}
  if(target.id==="audit-range-select"){
    const audit=ensureAuditLogState();
    audit.range=target.value||"all";
    resetAuditLogState({preserveRange:true});
    renderAuditLogRows();
    void loadAuditLogPage({reset:true});
  }
}
function handleRootInput(event){
  const target=event.target instanceof HTMLInputElement?event.target:null;
  if(target&&typeof handleGamesRootInput==="function"){
    const handled=handleGamesRootInput(event,target);
    if(handled)return;
  }
  if(!target||target.id!=="search-input")return;
  state.search=target.value;
  renderSearchWithPreservedFocus(target);
}
function handleRootKeydown(event){
  const target=event.target instanceof HTMLInputElement?event.target:null;
  if(target&&target.id==="games-search-input"&&event.key==="Escape"&&target.value){
    event.preventDefault();
    target.value="";
    if(typeof handleGamesRootInput==="function"){
      void handleGamesRootInput(event,target);
      return;
    }
  }
  if(!target||target.id!=="search-input")return;
  if(event.key!=="Escape"||!target.value)return;
  event.preventDefault();
  state.search="";
  render({focusSearch:true,selectionStart:0,selectionEnd:0});
}
async function handleRootDoubleClick(event){
  const target=event.target instanceof Element?event.target:null;
  if(!target)return;
  const card=target.closest(".account-card");
  if(!card||target.closest(".card-top-actions")||target.closest(".card-footer")||target.closest(".menu"))return;
  const profileId=card.dataset.profileId;
  const profile=getProfileById(profileId);
  if(!profile||profile.is_locked)return;
  closeOpenMenuWithRender();
  await openProtectedProfileDetailModal(profileId);
}

function handleRootDragStart(event){
  const target=event.target instanceof Element?event.target:null;
  const card=target?target.closest(".account-card[data-reorderable='true']"):null;
  if(!card)return;
  if(reorderRequestInFlight||(target instanceof HTMLElement&&target.closest("button,input,select,textarea,a"))){
    event.preventDefault();
    return;
  }
  draggedProfileId=card.dataset.profileId||null;
  dragTargetProfileId=null;
  syncDragReorderClasses();
  if(event.dataTransfer&&draggedProfileId){
    event.dataTransfer.effectAllowed="move";
    event.dataTransfer.setData("text/plain",draggedProfileId);
  }
}

function handleRootDragOver(event){
  const target=event.target instanceof Element?event.target:null;
  const card=target?target.closest(".account-card[data-reorderable='true']"):null;
  if(!card)return;
  const profileId=card.dataset.profileId||"";
  if(!draggedProfileId||draggedProfileId===profileId)return;
  event.preventDefault();
  dragTargetProfileId=profileId;
  if(event.dataTransfer)event.dataTransfer.dropEffect="move";
  syncDragReorderClasses();
}

function handleRootDragLeave(event){
  const target=event.target instanceof Element?event.target:null;
  const card=target?target.closest(".account-card[data-reorderable='true']"):null;
  if(!card)return;
  const profileId=card.dataset.profileId||"";
  const nextTarget=event.relatedTarget;
  if(dragTargetProfileId!==profileId)return;
  if(nextTarget instanceof Node&&card.contains(nextTarget))return;
  dragTargetProfileId=null;
  syncDragReorderClasses();
}

function handleRootDrop(event){
  const target=event.target instanceof Element?event.target:null;
  const card=target?target.closest(".account-card[data-reorderable='true']"):null;
  if(!card)return;
  event.preventDefault();
  const profileId=card.dataset.profileId||"";
  const sourceId=draggedProfileId||(event.dataTransfer?event.dataTransfer.getData("text/plain"):"");
  const orderedProfileIds=buildReorderedProfileIds(state.view,sourceId,profileId);
  clearDragReorderState();
  if(!orderedProfileIds)return;
  void persistProfileReorder(orderedProfileIds);
}

function handleRootDragEnd(){
  clearDragReorderState();
}

async function performProfileSwitch(profileId){
  const profile=getProfileById(profileId);
  if(profile&&profile.is_locked){
    if(state.security.is_pin_remembered){
      const unlockResponse=await api().unlock_profile(profileId,"");
      applyState(unlockResponse.state);
      render();
      if(unlockResponse.ok){
        const switchResponse=await api().switch_profile(profileId);
        applyState(switchResponse.state);
        render();
      }
      return;
    }
    openUnlockModal(profileId,profile.display_name,{switchAfterUnlock:true});
    return;
  }
  const r=await api().switch_profile(profileId);
  applyState(r.state);
  render();
}
async function handleSwitchIntent(profileId){
  if(state.settings?.switch_guard){
    openSwitchGuardModal(profileId);
    return;
  }
  await performProfileSwitch(profileId);
}

function openLoginConfirmModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_login_title"))}</h2>
    <p>${esc(t("dialog_login_body"))}</p>
    <div class="warning-box">${icons.warn}<span>${esc(t("dialog_login_warning"))}</span></div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_continue"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{await runModalAction(()=>api().prepare_new_login());});
}

function openSaveModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("action_save"))}</h2>
    <p>${esc(t("section_quick_add_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_account_name"))}</label><input class="modal-input" id="save-name" maxlength="${PROFILE_NAME_MAX_LENGTH}" placeholder="${esc(t("placeholder_account_name"))}"></div>
    <div class="modal-hint">${esc(t("error_name_length"))}</div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn success" id="modal-confirm">${esc(t("action_save"))}</button>
    </div>
  </div></div>`);
  const input=document.getElementById("save-name");
  bindProfileNameInput("save-name");
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{const n=input.value;const errorKey=getProfileNameValidationError(n);if(errorKey){showToast(t(errorKey),"error");return;}await runModalAction(()=>api().save_current_profile(n.trim()));});
  focusInput(input);
}

function openRenameModal(id,name){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_rename_title"))}</h2>
    <div class="modal-field"><label>${esc(t("label_account_name"))}</label><input class="modal-input" id="rename-input" maxlength="${PROFILE_NAME_MAX_LENGTH}" value="${esc(name)}"></div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_save_changes"))}</button>
    </div>
  </div></div>`);
  const input=document.getElementById("rename-input");
  bindProfileNameInput("rename-input");
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{const n=input.value;const errorKey=getProfileNameValidationError(n);if(errorKey){showToast(t(errorKey),"error");return;}await runModalAction(()=>api().rename_profile(id,n.trim()));});
  focusInput(input,{placeCursorAtEnd:true});
}

function openUpdateModal(id){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_update_title"))}</h2>
    <p>${esc(t("dialog_update_body"))}</p>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_update"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{await runModalAction(()=>api().update_profile(id));});
}

function openDeleteModal(id){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_delete_title"))}</h2>
    <p>${esc(t("dialog_delete_body"))}</p>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_delete"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{await runModalAction(()=>api().delete_profile(id));});
}

function openExportModal(){
  const selectedIds=new Set();
  const renderExportItems=()=>state.profiles.length?state.profiles.map(profile=>{
    const isSelected=selectedIds.has(profile.id);
    return `<button type="button" class="game-profile-option export-item-select ${isSelected?"is-selected":""}" data-export-profile="${profile.id}">
      <span class="game-profile-option-main">${esc(profile.display_name)}</span>
      ${profile.is_locked?`<span class="game-profile-option-lock" aria-label="${esc(t("label_locked"))}" title="${esc(t("label_locked"))}">${icons.lock}</span>`:""}
    </button>`;
  }).join(""):`<div style="padding:12px;color:var(--text-tertiary);font-size:12px">${esc(t("empty_accounts_title"))}</div>`;
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_export_title"))}</h2>
    <p>${esc(t("dialog_export_body"))}</p>
    <div class="export-header"><span>${esc(t("label_export_profiles"))}</span><div class="export-header-actions"><button type="button" id="sel-all">${esc(t("action_select_all"))}</button><button type="button" id="sel-clear">${esc(t("action_clear_selection"))}</button></div></div>
    <div class="game-profile-list export-list" id="export-list">${renderExportItems()}</div>
    <div class="modal-field"><label>${esc(t("label_password"))}</label>${renderSecretInput("exp-pw",t("placeholder_password"))}</div>
    <div class="modal-field"><label>${esc(t("label_password_confirm"))}</label>${renderSecretInput("exp-pw2",t("placeholder_password_confirm"))}</div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_export"))}</button>
    </div>
  </div></div>`);
  bindSecretInput("exp-pw");
  bindSecretInput("exp-pw2");
  const exportList=document.getElementById("export-list");
  const rerenderExportItems=()=>{
    exportList.innerHTML=renderExportItems();
    bindExportListInteractions();
  };
  const bindExportListInteractions=()=>{
    exportList.querySelectorAll("[data-export-profile]").forEach(button=>button.addEventListener("click",event=>{
      event.preventDefault();
      const profileId=button.getAttribute("data-export-profile")||"";
      if(selectedIds.has(profileId))selectedIds.delete(profileId);
      else selectedIds.add(profileId);
      rerenderExportItems();
    }));
  };
  const handleExportModalCancel=async()=>{
    closeModal();
    await clearProtectedDataGrantSafely();
  };
  document.getElementById("modal-cancel").addEventListener("click",()=>{void handleExportModalCancel();});
  document.getElementById("sel-all").addEventListener("click",()=>{
    state.profiles.forEach(profile=>selectedIds.add(profile.id));
    rerenderExportItems();
  });
  document.getElementById("sel-clear").addEventListener("click",()=>{
    selectedIds.clear();
    rerenderExportItems();
  });
  bindExportListInteractions();
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    const ids=[...selectedIds];
    const pw=document.getElementById("exp-pw").value,pw2=document.getElementById("exp-pw2").value;
    if(!ids.length){showToast(t("toast_no_export_selection"),"error");return;}
    if(pw!==pw2){showToast(t("toast_password_mismatch"),"error");return;}
    if(!isStrongExportPassword(pw)){showToast(t("error_export_password_weak"),"error");return;}
    const pr=await api().choose_export_destination();
    if(!pr.ok||!pr.path)return;
    const response=await runModalAction(()=>api().export_profiles(ids,pr.path,pw));
    if(response&&response.ok)await clearProtectedDataGrantSafely();
  });
}

function openImportModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_import_title"))}</h2>
    <p>${esc(t("dialog_import_body"))}</p>
    <div class="file-row"><span id="imp-path">${esc(t("label_import_hint"))}</span><button class="btn ghost" id="choose-pkg">${esc(t("action_choose_file"))}</button></div>
    <div class="modal-field"><label>${esc(t("label_password"))}</label>${renderSecretInput("imp-pw",t("placeholder_password"))}</div>
    <div class="modal-field"><label>${esc(t("label_conflict_strategy"))}</label><select class="modal-select" id="conflict-sel"><option value="rename">${esc(t("conflict_rename"))}</option><option value="skip">${esc(t("conflict_skip"))}</option></select></div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_import"))}</button>
    </div>
  </div></div>`);
  let sp="";
  bindSecretInput("imp-pw");
  document.getElementById("modal-cancel").addEventListener("click",()=>{closeModal();void clearProtectedDataGrantSafely();});
  document.getElementById("choose-pkg").addEventListener("click",async()=>{const pr=await api().choose_import_package();if(pr.ok&&pr.path){sp=pr.path;document.getElementById("imp-path").textContent=sp;showToast(t("toast_package_selected"));}});
  document.getElementById("modal-confirm").addEventListener("click",async()=>{const pw=document.getElementById("imp-pw").value;const st=document.getElementById("conflict-sel").value;const response=await runModalAction(()=>api().import_profiles(sp,pw,st));if(response&&response.ok)await clearProtectedDataGrantSafely();});
}

function requiresSecurityPinForDataActions(){
  return Boolean(state.security?.enabled)&&!Boolean(state.security?.is_pin_remembered);
}

function openProtectedDataModal(kind,onVerified){
  if(!requiresSecurityPinForDataActions()){
    onVerified();
    return;
  }
  const title=kind==="export"?t("dialog_export_title"):t("dialog_import_title");
  const body=t("dialog_verify_pin_body");
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(title)}</h2>
    <p>${esc(body)}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("data-security-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_continue"))}</button>
    </div>
  </div></div>`);
  bindPinInput("data-security-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("data-security-pin-input").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    const response=await api().verify_security_pin(pin);
    if(response&&response.state){applyState(response.state);render();}
    if(!response||!response.ok){
      syncPinEntryDisabledUi();
      if(response&&response.message)showToast(response.message_html||response.message,"error",Boolean(response.message_html));
      return;
    }
    closeModal();
    onVerified();
  });
  if(!isPinEntryDisabled())document.getElementById("data-security-pin-input").focus();
}

function openRecoveryKeyModal(recoveryKey){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_recovery_key_title"))}</h2>
    <p>${esc(t("dialog_recovery_key_body"))}</p>
    <div class="warning-box">${icons.warn}<span>${esc(t("dialog_recovery_key_warning"))}</span></div>
    <div class="recovery-key-row">
      <div class="recovery-key-box">
        <span class="recovery-key-text">${esc(recoveryKey)}</span>
        <button class="recovery-key-copy-btn" id="copy-recovery-key" title="${esc(t("action_copy_recovery_key"))}" aria-label="${esc(t("action_copy_recovery_key"))}">${icons.copy}</button>
      </div>
    </div>
    <div class="modal-actions">
      <button class="btn primary" id="modal-confirm" disabled>${esc(t("action_close"))}</button>
    </div>
  </div></div>`,{disableEscapeClose:true,disableBackdropClose:true});
  const closeButton=document.getElementById("modal-confirm");
  document.getElementById("copy-recovery-key").addEventListener("click",async()=>{
    const copied=await copyTextToClipboard(recoveryKey);
    showToast(t(copied?"toast_recovery_key_copied":"error_unknown"),copied?"success":"error");
    if(copied)closeButton.disabled=false;
  });
  document.getElementById("modal-confirm").addEventListener("click",closeModal);
}

function openSetupPinModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_setup_pin_title"))}</h2>
    <p>${esc(t("dialog_setup_pin_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_new"))}</label>${renderSecurePinInput("setup-pin-input")}</div>
    <div class="modal-field"><label>${esc(t("label_pin_confirm"))}</label>${renderSecurePinInput("setup-pin-confirm")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_set_pin"))}</button>
    </div>
  </div></div>`);
  bindPinInput("setup-pin-input");
  bindPinInput("setup-pin-confirm");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("setup-pin-input").value.trim();
    const confirm=document.getElementById("setup-pin-confirm").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    if(pin!==confirm){showToast(t("error_pin_confirmation"),"error");return;}
    const response=await runModalAction(()=>api().setup_security_pin(pin,""));
    if(response&&response.ok&&response.data&&response.data.recovery_key)openRecoveryKeyModal(response.data.recovery_key);
  });
  if(!isPinEntryDisabled())document.getElementById("setup-pin-input").focus();
}

function openChangePinModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_change_pin_title"))}</h2>
    <p>${esc(t("dialog_change_pin_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_recovery_key"))}</label><input class="modal-input" id="change-pin-recovery" maxlength="19" placeholder="XXXX-XXXX-XXXX-XXXX"></div>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("change-pin-current")}</div>
    <div class="modal-field"><label>${esc(t("label_pin_new"))}</label>${renderSecurePinInput("change-pin-new")}</div>
    <div class="modal-field"><label>${esc(t("label_pin_confirm"))}</label>${renderSecurePinInput("change-pin-confirm")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_change_pin"))}</button>
    </div>
  </div></div>`);
  bindRecoveryKeyInput("change-pin-recovery");
  bindPinInput("change-pin-current");
  bindPinInput("change-pin-new");
  bindPinInput("change-pin-confirm");
  const recoveryInput=document.getElementById("change-pin-recovery");
  const currentPinInput=document.getElementById("change-pin-current");
  const syncPinMode=()=>{const usingRecovery=Boolean(recoveryInput.value.trim());const disableCurrentPin=usingRecovery||isPinEntryDisabled();currentPinInput.disabled=disableCurrentPin;setPinInputToggleDisabled("change-pin-current",disableCurrentPin);currentPinInput.value=disableCurrentPin?"":currentPinInput.value;};
  recoveryInput.addEventListener("input",syncPinMode);
  syncPinMode();
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const recoveryKey=recoveryInput.value.trim();
    const currentPin=document.getElementById("change-pin-current").value.trim();
    const newPin=document.getElementById("change-pin-new").value.trim();
    const confirmPin=document.getElementById("change-pin-confirm").value.trim();
    if(recoveryKey){
      if(!isValidRecoveryKey(recoveryKey)){showToast(t("error_recovery_key_invalid"),"error");return;}
    }else if(!isValidPin(currentPin)){showToast(t("error_pin_format"),"error");return;}
    if(!isValidPin(newPin)){showToast(t("error_pin_format"),"error");return;}
    if(!recoveryKey&&currentPin===newPin){showToast(t("error_pin_same_as_current"),"error");return;}
    if(newPin!==confirmPin){showToast(t("error_pin_confirmation"),"error");return;}
    await runModalAction(()=>api().change_security_pin(currentPin,newPin,recoveryKey));
  });
  if(isPinEntryDisabled())focusInput(document.getElementById("modal-cancel"));else recoveryInput.focus();
}

function openResetPinModal(){
  const lockedCount=Number(state.security.locked_profile_count||0);
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_reset_pin_title"))}</h2>
    <p>${esc(t("dialog_reset_pin_body"))}</p>
    ${lockedCount>0?`<div class="warning-box">${icons.warn}<span>${esc(t("warning_reset_pin_locked_accounts",{count:lockedCount}))}</span></div>`:""}
    <div class="modal-field"><label>${esc(t("label_recovery_key"))}</label><input class="modal-input" id="reset-pin-recovery" maxlength="19" placeholder="XXXX-XXXX-XXXX-XXXX"></div>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("reset-pin-current")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_remove_pin"))}</button>
    </div>
  </div></div>`);
  bindRecoveryKeyInput("reset-pin-recovery");
  bindPinInput("reset-pin-current");
  const recoveryInput=document.getElementById("reset-pin-recovery");
  const currentPinInput=document.getElementById("reset-pin-current");
  const syncPinMode=()=>{const usingRecovery=Boolean(recoveryInput.value.trim());const disableCurrentPin=usingRecovery||isPinEntryDisabled();currentPinInput.disabled=disableCurrentPin;setPinInputToggleDisabled("reset-pin-current",disableCurrentPin);currentPinInput.value=disableCurrentPin?"":currentPinInput.value;};
  recoveryInput.addEventListener("input",syncPinMode);
  syncPinMode();
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const recoveryKey=recoveryInput.value.trim();
    const currentPin=currentPinInput.value.trim();
    if(recoveryKey){
      if(!isValidRecoveryKey(recoveryKey)){showToast(t("error_recovery_key_invalid"),"error");return;}
    }else if(!isValidPin(currentPin)){showToast(t("error_pin_format"),"error");return;}
    await runModalAction(()=>api().reset_security_pin(currentPin,recoveryKey));
  });
  recoveryInput.focus();
}

function openRememberPinModal(enableRemember){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(enableRemember?t("dialog_remember_pin_enable_title"):t("dialog_remember_pin_disable_title"))}</h2>
    <p>${esc(enableRemember?t("dialog_remember_pin_enable_body"):t("dialog_verify_pin_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("remember-pin-input")}</div>
    ${enableRemember?`<div class="modal-field"><label>${esc(t("label_pin_remember_duration"))}</label><select class="modal-select" id="remember-pin-duration">${PIN_REMEMBER_OPTIONS.map(option=>`<option value="${option}" ${option==="session"?"selected":""}>${esc(rememberPinOptionLabel(option))}</option>`).join("")}</select></div>`:""}
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_verify"))}</button>
    </div>
  </div></div>`);
  bindPinInput("remember-pin-input");
  syncPinEntryDisabledUi();
  const syncRememberPinModalPendingUi=()=>{
    const confirmButton=document.getElementById("modal-confirm");
    const cancelButton=document.getElementById("modal-cancel");
    const durationSelect=document.getElementById("remember-pin-duration");
    if(silentPendingState.rememberPinPending){
      setPinEntryInputDisabled("remember-pin-input",true);
      if(confirmButton)confirmButton.disabled=true;
      if(cancelButton)cancelButton.disabled=true;
      if(durationSelect instanceof HTMLSelectElement)durationSelect.disabled=true;
      return;
    }
    const locked=syncPinEntryDisabledUi();
    if(cancelButton)cancelButton.disabled=false;
    if(durationSelect instanceof HTMLSelectElement)durationSelect.disabled=locked;
    if(!locked){
      setPinEntryInputDisabled("remember-pin-input",false);
      if(confirmButton)confirmButton.disabled=false;
    }
  };
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    if(silentPendingState.rememberPinPending)return;
    const pin=document.getElementById("remember-pin-input").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    const durationKey=enableRemember?(document.getElementById("remember-pin-duration")?.value||""):"session";
    if(enableRemember&&!PIN_REMEMBER_OPTIONS.includes(durationKey)){showToast(t("error_pin_remember_duration"),"error");return;}
    silentPendingState.rememberPinPending=true;
    syncRememberPinModalPendingUi();
    try{
      await runModalAction(()=>api().set_pin_remembered(enableRemember,pin,durationKey));
    }finally{
      silentPendingState.rememberPinPending=false;
      syncRememberPinModalPendingUi();
    }
  });
  if(!isPinEntryDisabled())document.getElementById("remember-pin-input").focus();
}

function openRotateRecoveryKeyModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_rotate_recovery_key_title"))}</h2>
    <p>${esc(t("dialog_rotate_recovery_key_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("rotate-recovery-key-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_rotate_recovery_key"))}</button>
    </div>
  </div></div>`);
  bindPinInput("rotate-recovery-key-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("rotate-recovery-key-pin-input").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    const response=await runModalAction(()=>api().rotate_recovery_key(pin));
    if(response&&response.ok&&response.data&&response.data.recovery_key)openRecoveryKeyModal(response.data.recovery_key);
  });
  if(!isPinEntryDisabled())document.getElementById("rotate-recovery-key-pin-input").focus();
}

function openClearPinWaitModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_clear_pin_wait_title"))}</h2>
    <p>${esc(t("dialog_verify_recovery_key_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_recovery_key"))}</label><input class="modal-input" id="clear-pin-wait-recovery" maxlength="19" placeholder="XXXX-XXXX-XXXX-XXXX"></div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_verify"))}</button>
    </div>
  </div></div>`);
  bindRecoveryKeyInput("clear-pin-wait-recovery");
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    const recoveryKey=document.getElementById("clear-pin-wait-recovery").value.trim();
    if(!isValidRecoveryKey(recoveryKey)){showToast(t("error_recovery_key_invalid"),"error");return;}
    await runModalAction(()=>api().clear_pin_lockout_with_recovery(recoveryKey));
  });
  document.getElementById("clear-pin-wait-recovery").focus();
}

function isAccountDetailProtectionEnabled(){
  return Boolean(state.settings?.protect_account_detail)&&Boolean(state.security?.enabled);
}

function openProtectAccountDetailModal(enableProtection){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(enableProtection?t("dialog_protect_account_detail_enable_title"):t("dialog_protect_account_detail_disable_title"))}</h2>
    <p>${esc(t("dialog_verify_pin_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("protect-account-detail-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_verify"))}</button>
    </div>
  </div></div>`);
  bindPinInput("protect-account-detail-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("protect-account-detail-pin-input").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    await runModalAction(()=>api().set_account_detail_protection(enableProtection,pin));
  });
  if(!isPinEntryDisabled())document.getElementById("protect-account-detail-pin-input").focus();
}

function openAccountDetailPinModal(profileId){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_account_detail_pin_title"))}</h2>
    <p>${esc(t("dialog_verify_pin_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("account-detail-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_verify"))}</button>
    </div>
  </div></div>`);
  bindPinInput("account-detail-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("account-detail-pin-input").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    await openProfileDetailModal(profileId,null,pin,false);
  });
  if(!isPinEntryDisabled())document.getElementById("account-detail-pin-input").focus();
}

async function openProtectedProfileDetailModal(profileId){
  const profile=getProfileById(profileId);
  if(!profile||profile.is_locked)return;
  if(isAccountDetailProtectionEnabled()&&!state.security.is_pin_remembered){
    openAccountDetailPinModal(profileId);
    return;
  }
  await openProfileDetailModal(profileId,null,"",isAccountDetailProtectionEnabled());
}

function openLockModal(id,name){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_lock_title"))}</h2>
    <p>${esc(t("dialog_lock_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_account_name"))}</label><input class="modal-input" value="${esc(name)}" readonly></div>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("lock-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_lock"))}</button>
    </div>
  </div></div>`);
  bindPinInput("lock-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("lock-pin-input").value.trim();
    if(!state.security.is_pin_remembered&&!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    await runModalAction(()=>api().lock_profile(id,state.security.is_pin_remembered?"":pin));
  });
  if(!state.security.is_pin_remembered&&!isPinEntryDisabled())focusInput(document.getElementById("lock-pin-input"));
}

function openUnlockModal(id,name,{switchAfterUnlock=false}={}){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(switchAfterUnlock?t("dialog_unlock_switch_title"):t("dialog_unlock_title"))}</h2>
    <p>${esc(switchAfterUnlock?t("dialog_unlock_switch_body"):t("dialog_unlock_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_account_name"))}</label><input class="modal-input" value="${esc(name)}" readonly></div>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("unlock-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_unlock"))}</button>
    </div>
  </div></div>`);
  bindPinInput("unlock-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("unlock-pin-input").value.trim();
    if(!state.security.is_pin_remembered&&!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    const response=state.security.is_pin_remembered
      ?await runModalAction(()=>api().unlock_profile(id,""))
      :await runModalAction(()=>api().unlock_profile(id,pin));
    if(response&&response.ok&&switchAfterUnlock){
      const switchResponse=await api().switch_profile(id);
      applyState(switchResponse.state);
      render();
    }
  });
  if(!state.security.is_pin_remembered&&!isPinEntryDisabled())focusInput(document.getElementById("unlock-pin-input"));
}

function openUnlockAllModal(){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_unlock_all_title"))}</h2>
    <p>${esc(t("dialog_unlock_all_body"))}</p>
    <div class="modal-field"><label>${esc(t("label_pin_current"))}</label>${renderSecurePinInput("unlock-all-pin-input")}</div>
    ${renderPinEntryDisabledWarning()}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_unlock_all"))}</button>
    </div>
  </div></div>`);
  bindPinInput("unlock-all-pin-input");
  syncPinEntryDisabledUi();
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    if(isPinEntryDisabled())return;
    const pin=document.getElementById("unlock-all-pin-input").value.trim();
    if(!isValidPin(pin)){showToast(t("error_pin_format"),"error");return;}
    await runModalAction(()=>api().unlock_all_profiles(pin));
  });
  if(!isPinEntryDisabled())document.getElementById("unlock-all-pin-input").focus();
}

function openDiscardDetailModal(onSave){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_unsaved_detail_title"))}</h2>
    <p>${esc(t("dialog_unsaved_detail_body"))}</p>
    <div class="modal-actions">
      <button class="btn primary" id="modal-cancel">${esc(t("action_save_changes"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_discard_changes"))}</button>
    </div>
  </div></div>`,{backdropAction:"confirm",escapeAction:"confirm"});
  document.getElementById("modal-cancel").addEventListener("click",async()=>{if(typeof onSave==="function")await onSave();});
  document.getElementById("modal-confirm").addEventListener("click",closeModal);
}

function validateDetailUserPayload(user){
  const about=String(user.custom_description||"").trim();
  if(about&&(about.length<3||about.length>DETAIL_ABOUT_MAX_LENGTH))return t("error_detail_description_invalid");
  const tags=(user.tags||[]).map(tag=>sanitizeDetailTagValue(tag)).filter(Boolean);
  if(tags.length>TAG_MAX_COUNT)return t("error_detail_tags_invalid");
  const seen=new Set();
  for(const tag of tags){
    if(tag.length<3||tag.length>8||tag!==sanitizeDetailTagValue(tag))return t("error_detail_tags_invalid");
    const normalized=tag;
    if(seen.has(normalized))return t("error_detail_tags_invalid");
    seen.add(normalized);
  }
  return "";
}

function openSwitchGuardModal(profileId){
  const profile=getProfileById(profileId);
  const profileName=profile?.display_name||t("label_not_available");
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_switch_guard_title"))}</h2>
    <p>${esc(t("dialog_switch_guard_body",{profile_name:profileName}))}</p>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_go_back"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_switch"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",async()=>{closeModal();await performProfileSwitch(profileId);});
}

async function openProfileDetailModal(profileId,seedPayload=null,accessPin="",promptOnPinRequired=false){
  let payload=seedPayload;
  if(!payload){
    setBusy(true,t("toast_operation_started"));
    try{
      const response=await api().get_profile_detail(profileId,accessPin);
      if(response&&response.state)applyState(response.state);
      if(!response||!response.ok||!response.data){
        if(response&&response.code==="PIN_REQUIRED"&&promptOnPinRequired){
          render();
          openAccountDetailPinModal(profileId);
          return;
        }
        showToast(response&&response.message?response.message:t("error_unknown"),"error");
        render();
        return;
      }
      payload=response.data;
    }catch{
      showToast(t("error_unknown"),"error");
      render();
      return;
    }finally{setBusy(false);}
  }
  const modalState={
    profile:{...(payload.profile||{})},
    detail:JSON.parse(JSON.stringify(payload.detail||{epic:{},user:{notes:["","",""],tags:[],custom_description:"",is_favorite:false}})),
    canSync:Boolean(payload.can_sync),
  };
  modalState.detail.user.tags=(modalState.detail.user.tags||[]).map(sanitizeDetailTagValue).filter(Boolean).slice(0,TAG_MAX_COUNT);
  const buildUserSnapshot=value=>JSON.stringify({
    tags:[...(value.tags||[])],
    custom_description:value.custom_description||"",
    is_favorite:Boolean(value.is_favorite),
  });
  let initialUserSnapshot=buildUserSnapshot({
    tags:[...modalState.detail.user.tags],
    custom_description:modalState.detail.user.custom_description||"",
    is_favorite:Boolean(modalState.detail.user.is_favorite),
  });
  let initialProfileName=String(modalState.profile.display_name||"");
  let detailNameDraft=initialProfileName;
  let detailNameEditSessionValue=detailNameDraft;
  let isEditingDetailName=false;
  const buildSavedUserState=value=>({
    tags:[...(value.tags||[])],
    custom_description:String(value.custom_description||""),
    is_favorite:Boolean(value.is_favorite),
  });
  let lastSavedUserState=buildSavedUserState(modalState.detail.user);
  let lastSavedAboutValue=lastSavedUserState.custom_description;
  let aboutEditSessionValue=lastSavedAboutValue;
  let isEditingAbout=false;

  const avatarClass=modalState.profile.is_active?"active":modalState.profile.is_locked?"locked":isFav(profileId)?"favorite":"default";
  const avatarLetter=esc((initialProfileName||"?").charAt(0).toUpperCase());

  const renderDetailMiniLabel=(icon,label)=>`<span class="detail-label-with-icon">${icon}<span>${esc(label)}</span></span>`;
  const infoRow=(labelHtml,value,titleValue=value)=>`<div class="detail-row">
    <div class="detail-row-label">${labelHtml}</div>
    <div class="detail-row-value" title="${esc(titleValue)}">${esc(value)}</div>
  </div>`;

  const buildReadonlyRows=()=>[
    infoRow(renderDetailMiniLabel(icons.calendar,t("label_account_added_date")), formatRelativeDateTime(modalState.profile.created_at), formatDateTime(modalState.profile.created_at)),
    infoRow(renderDetailMiniLabel(icons.sync,t("label_last_synced_date")), formatRelativeDateTime(modalState.profile.last_synced_at), formatDateTime(modalState.profile.last_synced_at)),
    infoRow(renderDetailMiniLabel(icons.clockSmall,t("label_last_used_date")), formatRelativeDateTime(modalState.profile.last_used_at), formatDateTime(modalState.profile.last_used_at)),
  ].join("");

  const statusBadge=modalState.profile.is_active
    ?`<span class="detail-status-badge active">${esc(t("label_active")||"Aktif")}</span>`
    :modalState.profile.is_locked
      ?`<span class="detail-status-badge locked">${esc(t("label_locked")||"Kilitli")}</span>`
      :"";

  openModal(`<div class="modal-backdrop"><div class="modal modal-large detail-modal">
    <div class="detail-modal-header">
      <div class="detail-header-top">
        <div class="detail-avatar ${avatarClass}">${avatarLetter}</div>
        <div class="detail-header-info">
          <div class="detail-header-name-row">
            <div class="detail-name-inline-editor">
              <h2 id="detail-name-text">${esc(initialProfileName||t("action_account_detail"))}</h2>
              <input class="detail-name-input hidden" id="detail-name-input" maxlength="${PROFILE_NAME_MAX_LENGTH}" value="${esc(initialProfileName)}" aria-label="${esc(t("label_account_name"))}">
              <button type="button" class="detail-name-edit-btn" id="detail-name-edit-btn" title="${esc(t("action_rename"))}" aria-label="${esc(t("action_rename"))}">${icons.edit}</button>
            </div>
            ${statusBadge}
          </div>
          <p>${esc(t("dialog_account_detail_body"))}</p>
        </div>
        <div class="detail-header-actions">
          <button class="detail-action-btn ${modalState.detail.user.is_favorite?"is-active":""}" id="detail-favorite-toggle" title="${esc(t("action_favorite"))}">${modalState.detail.user.is_favorite?icons.starFilled:icons.starEmpty}</button>
          <button class="detail-action-btn detail-close-btn" id="modal-cancel" title="${esc(t("action_close"))}"><svg viewBox="0 0 24 24" width="16" height="16"><path fill="currentColor" d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12Z"/></svg></button>
        </div>
      </div>
    </div>
    <div class="detail-modal-body">
      <section class="detail-panel">
        <div class="detail-panel-title">${esc(t("section_account_information"))}</div>
        <div class="detail-info-rows" id="detail-info-rows">${buildReadonlyRows()}</div>
      </section>
      <section class="detail-panel">
        <div class="detail-panel-title">${esc(t("section_personal_workspace"))}</div>
        <div class="detail-workspace">
          <div class="modal-field">
            <div class="detail-field-head">
              <label for="detail-about">${renderDetailMiniLabel(icons.note,t("label_about"))}</label>
              <div class="detail-field-tools">
                <span class="detail-about-count hidden" id="detail-about-count">0/${DETAIL_ABOUT_MAX_LENGTH}</span>
                <button type="button" class="detail-name-edit-btn" id="detail-about-edit-btn" title="${esc(t("label_about"))}" aria-label="${esc(t("label_about"))}">${icons.edit}</button>
              </div>
            </div>
            <div class="detail-about-display" id="detail-about-display"></div>
            <div class="detail-about-editor hidden" id="detail-about-editor">
              <textarea class="detail-about-area" id="detail-about" maxlength="${DETAIL_ABOUT_MAX_LENGTH}" placeholder="${esc(t("placeholder_about"))}">${esc(lastSavedAboutValue)}</textarea>
            </div>
          </div>
          <div class="detail-tag-section">
            <div class="detail-field-head">
              <label for="detail-tag-input">${renderDetailMiniLabel(icons.tagSmall,t("label_tags"))}</label>
            </div>
            <div class="detail-tag-input-row">
              <input class="modal-input" id="detail-tag-input" maxlength="8" placeholder="${esc(t("placeholder_tag"))}">
              <button class="btn ghost" id="detail-add-tag">${esc(t("action_add_tag"))}</button>
            </div>
            <div class="detail-tag-list" id="detail-tag-list"></div>
          </div>
        </div>
      </section>
    </div>
    <div class="detail-modal-footer">
      <button class="btn primary" id="modal-confirm" disabled>${esc(t("action_save_changes"))}</button>
      <button class="btn ghost" id="detail-discard-btn" disabled>${esc(t("action_discard_changes"))}</button>
    </div>
  </div></div>`);

  const aboutInput=document.getElementById("detail-about");
  const aboutCount=document.getElementById("detail-about-count");
  const aboutDisplay=document.getElementById("detail-about-display");
  const aboutEditor=document.getElementById("detail-about-editor");
  const aboutEditButton=document.getElementById("detail-about-edit-btn");
  const tagInput=document.getElementById("detail-tag-input");
  const tagList=document.getElementById("detail-tag-list");
  const favoriteButton=document.getElementById("detail-favorite-toggle");
  const saveButton=document.getElementById("modal-confirm");
  const discardButton=document.getElementById("detail-discard-btn");
  const detailNameText=document.getElementById("detail-name-text");
  const detailNameInput=document.getElementById("detail-name-input");
  const detailNameEditButton=document.getElementById("detail-name-edit-btn");
  const detailAvatar=document.querySelector(".detail-avatar");
  const detailModal=document.querySelector("#modal-root .detail-modal");

  bindProfileNameInputElement(detailNameInput);

  const getCurrentDetailNameValue=()=>String(isEditingDetailName?detailNameInput.value:detailNameDraft).trim();
  const isNameDirty=()=>getCurrentDetailNameValue()!==initialProfileName;
  const getCurrentAboutValue=()=>String(aboutInput.value||"");
  const isAboutDirty=()=>getCurrentAboutValue().trim()!==String(lastSavedAboutValue||"").trim();
  const focusDetailModal=()=>{
    if(!detailModal)return;
    window.requestAnimationFrame(()=>{try{detailModal.focus();}catch{}});
  };
  const openDetailNameEditing=()=>{
    isEditingDetailName=true;
    detailNameEditSessionValue=detailNameDraft;
    syncDetailNameUi();
    focusDetailNameInput();
  };
  const syncDetailNameUi=()=>{
    const effectiveName=getCurrentDetailNameValue()||initialProfileName||t("action_account_detail");
    if(detailNameText){
      detailNameText.textContent=effectiveName;
      detailNameText.title=effectiveName;
      detailNameText.classList.toggle("hidden",isEditingDetailName);
    }
    if(detailNameInput){
      detailNameInput.classList.toggle("hidden",!isEditingDetailName);
      detailNameInput.value=isEditingDetailName?String(detailNameDraft??initialProfileName):effectiveName;
    }
    if(detailAvatar){
      detailAvatar.textContent=(effectiveName||"?").charAt(0).toUpperCase();
    }
  };
  const focusDetailNameInput=()=>{
    if(!detailNameInput)return;
    window.requestAnimationFrame(()=>{
      detailNameInput.focus();
      try{detailNameInput.setSelectionRange(0,detailNameInput.value.length);}catch{}
    });
  };
  const cancelDetailNameEditing=({focusModal=false}={})=>{
    detailNameDraft=detailNameEditSessionValue;
    if(detailNameInput)detailNameInput.value=detailNameDraft;
    isEditingDetailName=false;
    syncDetailNameUi();
    syncSaveState();
    if(focusModal)focusDetailModal();
  };
  const commitDetailNameEditing=({focusModal=false}={})=>{
    detailNameDraft=String(detailNameInput?.value??detailNameDraft);
    isEditingDetailName=false;
    syncDetailNameUi();
    syncSaveState();
    if(focusModal)focusDetailModal();
  };

  const collectUserPayload=()=>({
    notes:modalState.detail.user.notes||["","",""],
    tags:[...modalState.detail.user.tags],
    custom_description:getCurrentAboutValue().trim(),
    is_favorite:Boolean(modalState.detail.user.is_favorite),
  });
  const isDirty=()=>isNameDirty()||JSON.stringify({tags:[...modalState.detail.user.tags],custom_description:getCurrentAboutValue().trim(),is_favorite:Boolean(modalState.detail.user.is_favorite)})!==initialUserSnapshot;
  const syncSaveState=()=>{
    const dirty=isDirty();
    saveButton.disabled=!dirty;
    if(discardButton)discardButton.disabled=!dirty;
  };
  const syncAboutCounter=()=>{
    if(!aboutCount)return;
    const maxLength=Number(aboutInput.getAttribute("maxlength")||DETAIL_ABOUT_MAX_LENGTH);
    const currentLength=String(aboutInput.value||"").length;
    aboutCount.textContent=`${currentLength}/${maxLength}`;
    aboutCount.classList.toggle("is-near-limit",currentLength>=Math.max(0,maxLength-20));
  };
  const syncAboutUi=()=>{
    const displayText=getCurrentAboutValue().trim();
    if(aboutDisplay){
      aboutDisplay.textContent=displayText||t("empty_about");
      aboutDisplay.classList.toggle("is-placeholder",!displayText);
      aboutDisplay.classList.toggle("hidden",isEditingAbout);
    }
    if(aboutEditor)aboutEditor.classList.toggle("hidden",!isEditingAbout);
    if(aboutCount)aboutCount.classList.toggle("hidden",!isEditingAbout);
  };
  const focusAboutEditor=()=>{
    if(!aboutInput)return;
    window.requestAnimationFrame(()=>{
      aboutInput.focus();
      const length=aboutInput.value.length;
      try{aboutInput.setSelectionRange(length,length);}catch{}
    });
  };
  const openAboutEditing=()=>{
    isEditingAbout=true;
    aboutEditSessionValue=getCurrentAboutValue();
    syncAboutCounter();
    syncAboutUi();
    focusAboutEditor();
  };
  const cancelAboutEditing=({focusModal=false}={})=>{
    aboutInput.value=aboutEditSessionValue;
    isEditingAbout=false;
    syncAboutCounter();
    syncAboutUi();
    syncSaveState();
    if(focusModal)focusDetailModal();
  };
  const commitAboutEditing=({focusModal=false}={})=>{
    isEditingAbout=false;
    syncAboutCounter();
    syncAboutUi();
    syncSaveState();
    if(focusModal)focusDetailModal();
  };
  const revertDetailChanges=({focusModal=false}={})=>{
    detailNameDraft=initialProfileName;
    detailNameEditSessionValue=initialProfileName;
    isEditingDetailName=false;
    modalState.detail.user.tags=[...lastSavedUserState.tags];
    modalState.detail.user.is_favorite=Boolean(lastSavedUserState.is_favorite);
    lastSavedAboutValue=lastSavedUserState.custom_description;
    aboutEditSessionValue=lastSavedAboutValue;
    aboutInput.value=lastSavedAboutValue;
    tagInput.value="";
    isEditingAbout=false;
    syncDetailNameUi();
    syncAboutCounter();
    syncAboutUi();
    renderTags();
    syncFavoriteButton();
    syncSaveState();
    if(focusModal)focusDetailModal();
  };
  const renderTags=()=>{
    tagList.innerHTML=modalState.detail.user.tags.length
      ?modalState.detail.user.tags.map((tag,index)=>`<button type="button" class="detail-tag-badge" data-tag-index="${index}" title="${esc(`#${tag}`)}">${esc(`#${tag}`)}<span>&times;</span></button>`).join("")
      :`<div class="detail-tag-empty-state"><span class="detail-tag-empty-icon">#</span><span class="detail-tag-empty">${esc(t("empty_tags"))}</span></div>`;
    tagList.querySelectorAll("[data-tag-index]").forEach(button=>button.addEventListener("click",()=>{
      modalState.detail.user.tags.splice(Number(button.dataset.tagIndex),1);
      renderTags();
      syncSaveState();
    }));
  };
  const syncFavoriteButton=()=>{
    favoriteButton.classList.toggle("is-active",Boolean(modalState.detail.user.is_favorite));
    favoriteButton.innerHTML=`${modalState.detail.user.is_favorite?icons.starFilled:icons.starEmpty}`;
    favoriteButton.title=t(modalState.detail.user.is_favorite?"action_unfavorite":"action_favorite");
  };
  const attemptAddTag=()=>{
    const tagValue=sanitizeDetailTagValue(tagInput.value).trim();
    if(!tagValue){flashInvalidInput(tagInput);return;}
    const nextTags=[...modalState.detail.user.tags,tagValue];
    const errorMessage=validateDetailUserPayload({...collectUserPayload(),tags:nextTags});
    if(errorMessage){flashInvalidInput(tagInput);showToast(errorMessage,"error");return;}
    modalState.detail.user.tags=nextTags;
    tagInput.value="";
    renderTags();
    syncSaveState();
    tagInput.focus();
  };
  aboutInput.addEventListener("input",()=>{syncAboutCounter();syncAboutUi();syncSaveState();});
  detailNameText.addEventListener("dblclick",()=>{if(isEditingDetailName)return;openDetailNameEditing();});
  aboutDisplay.addEventListener("dblclick",()=>{if(isEditingAbout)return;openAboutEditing();});
  detailNameInput.addEventListener("input",()=>{detailNameDraft=detailNameInput.value;syncSaveState();});
  detailNameInput.addEventListener("keydown",event=>{
    if(event.key==="Enter"){
      event.preventDefault();
      event.stopPropagation();
      commitDetailNameEditing({focusModal:true});
      return;
    }
    if(event.key==="Escape"){
      event.preventDefault();
      event.stopPropagation();
      cancelDetailNameEditing({focusModal:true});
    }
  });
  detailNameInput.addEventListener("blur",()=>{
    window.requestAnimationFrame(()=>{
      if(!isEditingDetailName)return;
      const active=document.activeElement;
      if(active===detailNameEditButton||active===detailNameInput)return;
      commitDetailNameEditing();
    });
  });
  tagInput.addEventListener("beforeinput",e=>{
    if(!e.data)return;
    if(Array.from(String(e.data)).some(char=>!isSupportedTagCharacter(char))){
      e.preventDefault();
      flashInvalidInput(tagInput);
    }
  });
  tagInput.addEventListener("input",()=>{const sanitized=sanitizeDetailTagValue(tagInput.value);if(sanitized!==tagInput.value){tagInput.value=sanitized;flashInvalidInput(tagInput);}});
  tagInput.addEventListener("keydown",e=>{
    if(e.key==="Enter"){
      e.preventDefault();
      e.stopPropagation();
      attemptAddTag();
      return;
    }
    if(e.key!=="Escape")return;
    e.preventDefault();
    e.stopPropagation();
    if(tagInput.value){
      tagInput.value="";
      return;
    }
    const cancelButton=document.getElementById("modal-cancel");
    if(cancelButton&&!cancelButton.disabled){
      cancelButton.click();
      return;
    }
    closeModal();
  });
  document.getElementById("detail-add-tag").addEventListener("click",attemptAddTag);
  favoriteButton.addEventListener("click",()=>{modalState.detail.user.is_favorite=!modalState.detail.user.is_favorite;syncFavoriteButton();syncSaveState();});
  aboutEditButton.addEventListener("click",()=>{
    if(isEditingAbout){
      commitAboutEditing({focusModal:true});
      return;
    }
    openAboutEditing();
  });
  detailNameEditButton.addEventListener("click",()=>{
    if(isEditingDetailName){
      commitDetailNameEditing({focusModal:true});
      return;
    }
    openDetailNameEditing();
  });
  const saveDetailChanges=async({closeAfterSave=false}={})=>{
    if(isEditingDetailName)commitDetailNameEditing();
    if(isEditingAbout)commitAboutEditing();
    if(!isDirty()){
      syncSaveState();
      return;
    }
    const nextProfileName=getCurrentDetailNameValue();
    const nameDirty=isNameDirty();
    if(nameDirty){
      const errorKey=getProfileNameValidationError(nextProfileName);
      if(errorKey){
        showToast(t(errorKey),"error");
        if(!isEditingDetailName){
          isEditingDetailName=true;
          detailNameDraft=nextProfileName;
          syncDetailNameUi();
        }
        focusDetailNameInput();
        return;
      }
    }
    const payloadToSave=collectUserPayload();
    const errorMessage=validateDetailUserPayload(payloadToSave);
    if(errorMessage){showToast(errorMessage,"error");return;}
    if(nameDirty){
      const renameResponse=await api().rename_profile(profileId,nextProfileName);
      if(renameResponse&&renameResponse.state){
        applyState(renameResponse.state);
        render();
      }
      if(!renameResponse||!renameResponse.ok)return;
      modalState.profile.display_name=nextProfileName;
      initialProfileName=nextProfileName;
      detailNameDraft=nextProfileName;
      detailNameEditSessionValue=nextProfileName;
      isEditingDetailName=false;
      syncDetailNameUi();
    }
    const response=await runModalAction(()=>api().save_profile_detail(profileId,{user:payloadToSave}),{closeOnSuccess:false});
    if(response&&response.ok){
      if(response.profile_detail){
        modalState.profile={...(response.profile_detail.profile||modalState.profile)};
        modalState.detail=JSON.parse(JSON.stringify(response.profile_detail.detail||modalState.detail));
      }
      modalState.profile.display_name=initialProfileName;
      lastSavedUserState=buildSavedUserState(modalState.detail.user||payloadToSave);
      lastSavedAboutValue=lastSavedUserState.custom_description;
      aboutEditSessionValue=lastSavedAboutValue;
      aboutInput.value=lastSavedAboutValue;
      isEditingAbout=false;
      initialUserSnapshot=buildUserSnapshot(modalState.detail.user||payloadToSave);
      syncFavoriteButton();
      syncDetailNameUi();
      syncAboutCounter();
      syncAboutUi();
      renderTags();
      syncSaveState();
      if(closeAfterSave)closeModal();
    }
  };
  document.getElementById("modal-cancel").addEventListener("click",()=>{if(isDirty()){openDiscardDetailModal(()=>saveDetailChanges({closeAfterSave:true}));return;}closeModal();});
  saveButton.addEventListener("click",async()=>{await saveDetailChanges();});
  if(discardButton)discardButton.addEventListener("click",()=>{revertDetailChanges({focusModal:true});});
  aboutInput.addEventListener("keydown",async event=>{
    if(event.key==="Escape"){
      event.preventDefault();
      event.stopPropagation();
      cancelAboutEditing({focusModal:true});
      return;
    }
    if(event.key!=="Enter"||event.shiftKey)return;
    event.preventDefault();
    event.stopPropagation();
    commitAboutEditing({focusModal:true});
  });
  aboutInput.addEventListener("blur",()=>{
    window.requestAnimationFrame(()=>{
      if(!isEditingAbout)return;
      const active=document.activeElement;
      if(active===aboutEditButton||active===aboutInput)return;
      commitAboutEditing();
    });
  });
  if(detailModal){
    detailModal.addEventListener("mousedown",event=>{
      const target=event.target instanceof Element?event.target:null;
      if(!target)return;
      if(isEditingDetailName&&!target.closest("#detail-name-input")&&!target.closest("#detail-name-edit-btn")){
        commitDetailNameEditing();
      }
      if(isEditingAbout&&!target.closest("#detail-about")&&!target.closest("#detail-about-edit-btn")){
        commitAboutEditing();
      }
    },true);
  }

  syncAboutCounter();
  syncAboutUi();
  syncDetailNameUi();
  renderTags();
  syncFavoriteButton();
  syncSaveState();
  focusDetailModal();
}

window.addEventListener("app-event",e=>{
  const d=e.detail||{};
  if(d.type==="state:ready"&&d.payload){applyBackendStatePayload(d.payload);void migrateLegacyFavoritesIfNeeded();return;}
  if(d.type==="operation:start"){if(d.payload&&d.payload.silent)return;setBusy(true,t("toast_operation_started"));return;}
  if(d.type==="tray:switch-intent"&&d.payload&&d.payload.profile_id){
    if(state.busy)return;
    void (async()=>{
      const shouldContinue=await ensureCurrentSessionIsSavedOrAcknowledged(()=>handleSwitchIntent(d.payload.profile_id));
      if(!shouldContinue)return;
      await handleSwitchIntent(d.payload.profile_id);
    })();
    return;
  }
  if(d.type==="operation:finish"){if(!(d.payload&&d.payload.silent))setBusy(false);if(d.payload&&d.payload.message)showToast(d.payload.message_html||d.payload.message,d.payload.ok?"success":"error",Boolean(d.payload.message_html));}
});
document.addEventListener("click",e=>{
  const target=e.target instanceof Element?e.target:null;
  if(state.openMenuId===null||!target)return;
  if(target.closest("[data-action='menu']")||target.closest(".menu"))return;
  closeOpenMenu();
  render();
});
document.addEventListener("contextmenu",e=>{
  e.preventDefault();
},true);
document.addEventListener("keydown",e=>{
  if(!isBlockedInspectShortcut(e))return;
  e.preventDefault();
  e.stopPropagation();
},true);
document.addEventListener("keydown",e=>{
  if(!state.busy)return;
  if(e.key!=="Tab"&&e.key!=="Enter"&&e.key!==" ")return;
  e.preventDefault();
  e.stopPropagation();
  const busyOverlay=document.getElementById("busy-overlay");
  if(busyOverlay&&document.activeElement!==busyOverlay){
    try{busyOverlay.focus();}catch{}
  }
},true);
document.addEventListener("focusin",e=>{
  if(!state.busy)return;
  const busyOverlay=document.getElementById("busy-overlay");
  if(!busyOverlay||e.target===busyOverlay||busyOverlay.contains(e.target))return;
  try{busyOverlay.focus();}catch{}
},true);
document.addEventListener("scroll",event=>{
  const target=event.target instanceof Element?event.target:null;
  if(state.view!=="activity"||!target||!target.closest(".main"))return;
  syncAuditViewportScrollState();
  if(auditScrollFramePending)return;
  auditScrollFramePending=true;
  window.requestAnimationFrame(()=>{
    auditScrollFramePending=false;
    maybeLoadMoreAuditLogs();
  });
},true);
window.addEventListener("pywebviewready",async()=>{const p=await api().get_app_state();applyBackendStatePayload(p);maybeShowLockedSessionConflictToast();ensureSilentStateRefreshInterval();void migrateLegacyFavoritesIfNeeded();});
window.addEventListener("pywebviewready",()=>{if(typeof initializeUpdateClient==="function")initializeUpdateClient();});
window.addEventListener("focus",()=>{refreshStateSilently();});
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refreshStateSilently();});

window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",()=>{
  if(state&&state.settings&&String(state.settings.theme||"").toLowerCase()==="system"){
    const resolved=window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";
    document.body.dataset.theme=resolved;
    document.body.classList.toggle("theme-light",resolved==="light");
  }
});
