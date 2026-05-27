(function(){
  const KEYBOARD_SHORTCUTS=[
    {id:"add-account",labelKey:"shortcut_label_add_account",icon:"login",combo:["CTRL","+","N"],matches:e=>normalizeShortcutKey(e.key)==="n"},
    {id:"save-account",labelKey:"shortcut_label_save_account",icon:"save",combo:["CTRL","+","S"],matches:e=>normalizeShortcutKey(e.key)==="s"},
    {id:"remember-pin",labelKey:"shortcut_label_remember_pin",icon:"rememberPin",combo:["CTRL","+","H"],matches:e=>normalizeShortcutKey(e.key)==="h"},
    {id:"export",labelKey:"shortcut_label_export",icon:"package",combo:["CTRL","+","E"],matches:e=>normalizeShortcutKey(e.key)==="e"},
    {id:"import",labelKey:"shortcut_label_import",icon:"package",combo:["CTRL","+","I"],matches:e=>normalizeShortcutKey(e.key)==="i"},
    {id:"open-settings",labelKey:"shortcut_open_settings",icon:"settings",combo:["CTRL","+",","],matches:e=>e.key===","},
  ];

  let shortcutInFlight=false;
  const SHORTCUT_LABEL_FALLBACKS={
    "add-account":{EN:"Add Account",TR:"Hesap Ekle"},
    "save-account":{EN:"Save Account",TR:"Hesap Kaydet"},
    "remember-pin":{EN:"Remember PIN",TR:"PIN Hatırla"},
    "export":{EN:"Export",TR:"Dışa Aktar"},
    "import":{EN:"Import",TR:"İçe Aktar"},
    "open-settings":{EN:"Open Settings",TR:"Ayarları Aç"},
  };

  function shortcutsEnabled(){
    return state.settings?.keyboard_shortcuts_enabled!==false;
  }

  function normalizeShortcutKey(value){
    const key=String(value||"");
    if(["i","I","ı","İ"].includes(key))return "i";
    return key.toLowerCase();
  }

  function isEditableTarget(target){
    if(!(target instanceof HTMLElement))return false;
    const tag=target.tagName;
    return tag==="INPUT"||tag==="TEXTAREA"||tag==="SELECT"||target.isContentEditable;
  }

  function canRunShortcut(target){
    return !state.busy&&!state.modal&&!shortcutInFlight&&shortcutsEnabled()&&!isEditableTarget(target);
  }

  function getKeyboardShortcutDefinitions(){
    return KEYBOARD_SHORTCUTS.map(def=>({...def}));
  }

  function getKeyboardShortcutLabel(def){
    const translated=t(def.labelKey);
    if(translated!==def.labelKey)return translated;
    const language=state.settings?.language||"EN";
    const fallback=SHORTCUT_LABEL_FALLBACKS[def.id]||{};
    return fallback[language]||fallback.EN||def.id;
  }

  function openSettingsFromShortcut(){
    state.settingsTab="general";
    state.view="settings";
    closeOpenMenu();
    state.search="";
    render({preserveScroll:false});
  }

  async function runShortcut(id){
    switch(id){
      case "add-account":{
        const shouldContinue=await ensureCurrentSessionIsSavedOrAcknowledged(()=>openLoginConfirmModal());
        if(!shouldContinue)return;
        openLoginConfirmModal();
        return;
      }
      case "save-account":
        openSaveModal();
        return;
      case "remember-pin":
        if(!state.security?.enabled)return;
        openRememberPinModal(!state.security.is_pin_remembered);
        return;
      case "export":
        openProtectedDataModal("export",openExportModal);
        return;
      case "import":
        openProtectedDataModal("import",openImportModal);
        return;
      case "open-settings":
        openSettingsFromShortcut();
        return;
    }
  }

  document.addEventListener("keydown",e=>{
    if(e.defaultPrevented||e.repeat)return;
    if(!e.ctrlKey||e.altKey||e.metaKey||e.shiftKey)return;
    if(!canRunShortcut(e.target))return;
    const shortcut=KEYBOARD_SHORTCUTS.find(def=>def.matches(e));
    if(!shortcut)return;
    e.preventDefault();
    shortcutInFlight=true;
    void (async()=>{
      try{
        await runShortcut(shortcut.id);
      }finally{
        window.setTimeout(()=>{shortcutInFlight=false;},0);
      }
    })();
  },true);

  window.getKeyboardShortcutDefinitions=getKeyboardShortcutDefinitions;
  window.getKeyboardShortcutLabel=getKeyboardShortcutLabel;
})();
