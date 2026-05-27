const gamesViewState={
  loaded:false,
  loading:false,
  errorMessage:"",
  games:[],
  openMenuId:null,
  searchQuery:"",
  sortOrder:"az",
};
const GAME_ASK_EVERY_TIME_SENTINEL="__ASK_EVERY_TIME__";

function updateGamesViewStateFromResponse(response){
  if(response&&response.data&&Array.isArray(response.data.games)){
    gamesViewState.games=response.data.games;
    gamesViewState.loaded=true;
    gamesViewState.errorMessage="";
  }
  if(response&&response.state){
    applyState(response.state);
  }
}

function rerenderGamesView(options={}){
  if(state.view!=="games")return;
  if(typeof window.requestAppRender==="function")window.requestAppRender(options);
  else render(options);
}

function rerenderGamesSearchWithPreservedFocus(input){
  rerenderGamesView({
    focusInputId:"games-search-input",
    selectionStart:input.selectionStart??0,
    selectionEnd:input.selectionEnd??0,
  });
}

async function ensureGamesViewLoaded(forceRefresh=false){
  if(gamesViewState.loading)return;
  if(gamesViewState.loaded&&!forceRefresh)return;
  gamesViewState.loading=true;
  gamesViewState.errorMessage="";
  rerenderGamesView({preserveScroll:false});
  try{
    const response=await api().get_installed_games(Boolean(forceRefresh));
    if(response&&response.ok){
      updateGamesViewStateFromResponse(response);
    }else{
      gamesViewState.errorMessage=(response&&response.message)||t("error_unknown");
    }
  }catch{
    gamesViewState.errorMessage=t("error_unknown");
  }finally{
    gamesViewState.loading=false;
    rerenderGamesView({preserveScroll:false});
  }
}

function getGameByEntryId(gameId){
  return gamesViewState.games.find(game=>String(game.id||"")===String(gameId||""))||null;
}

function getGameByAppName(appName){
  return gamesViewState.games.find(game=>String(game.app_name||"")===String(appName||""))||null;
}

function getGamePairingProfiles(game){
  const profileIds=listOrEmpty((game&&game.pairing&&game.pairing.profile_ids)||[]);
  return profileIds.map(profileId=>getProfileById(profileId)).filter(Boolean);
}

function getGameLaunchMode(game){
  return String((game&&game.pairing&&game.pairing.launch_mode)||"auto").trim().toLowerCase()==="ask"?"ask":"auto";
}

function getGameDefaultProfileId(game){
  return String((game&&game.pairing&&game.pairing.default_profile_id)||"").trim()||null;
}

function getGamePairingState(game){
  const selectedProfileIds=listOrEmpty(game&&game.pairing&&game.pairing.profile_ids).map(profileId=>String(profileId||"").trim()).filter(Boolean);
  const launchMode=getGameLaunchMode(game);
  const defaultProfileId=getGameDefaultProfileId(game);
  return {
    selectedProfileIds,
    defaultProfileId,
    launchMode,
  };
}

function listOrEmpty(value){
  return Array.isArray(value)?value:[];
}

function gamePosterSeed(text){
  const source=String(text||"GAME");
  let hash=0;
  for(let index=0;index<source.length;index+=1){
    hash=(hash*31+source.charCodeAt(index))>>>0;
  }
  return hash;
}

function gamePosterStyle(game){
  if(game&&game.cover_data_url){
    return `background-image:url('${String(game.cover_data_url)}');`;
  }
  const seed=gamePosterSeed(`${game.app_name||""}:${game.display_name||""}`);
  const hueA=seed%360;
  const hueB=(seed*7+96)%360;
  const hueC=(seed*13+180)%360;
  return `background:
    radial-gradient(circle at 18% 18%, hsla(${hueA}, 92%, 68%, 0.95), transparent 42%),
    radial-gradient(circle at 82% 18%, hsla(${hueB}, 88%, 60%, 0.88), transparent 36%),
    linear-gradient(145deg, hsla(${hueC}, 78%, 24%, 1), hsla(${hueA}, 74%, 10%, 1));`;
}

function gamePosterInitials(game){
  const text=String(game.display_name||game.app_name||"?").trim();
  const parts=text.split(/[\s\-_:]+/).filter(Boolean);
  if(parts.length>=2)return `${parts[0][0]||""}${parts[1][0]||""}`.toUpperCase();
  return text.slice(0,2).toUpperCase();
}

function gameHasCover(game){
  return Boolean(game&&String(game.cover_data_url||"").trim());
}

function gamePosterSelectorValue(value){
  return String(value||"").replace(/\\/g,"\\\\").replace(/"/g,'\\"');
}

function updateGameCoverInState(appName,coverDataUrl){
  const normalizedAppName=String(appName||"").trim();
  if(!normalizedAppName)return false;
  const game=getGameByAppName(normalizedAppName);
  if(!game)return false;
  const normalizedCoverDataUrl=String(coverDataUrl||"").trim();
  if(String(game.cover_data_url||"").trim()===normalizedCoverDataUrl)return false;
  game.cover_data_url=normalizedCoverDataUrl;
  return true;
}

function applyGameCoverToDom(appName,coverDataUrl){
  if(state.view!=="games")return false;
  const poster=document.querySelector(`[data-game-poster-app="${gamePosterSelectorValue(appName)}"]`);
  if(!poster)return false;
  poster.style.cssText=String(gamePosterStyle({cover_data_url:coverDataUrl,app_name:appName,display_name:""})||"");
  poster.classList.toggle("has-cover",Boolean(String(coverDataUrl||"").trim()));
  const initials=poster.querySelector(".game-poster-initials");
  if(initials)initials.classList.toggle("hidden",Boolean(String(coverDataUrl||"").trim()));
  return true;
}

function formatGamePairingSummary(game){
  const pairing=game&&game.pairing?game.pairing:{profile_ids:[],default_profile_id:null,launch_mode:"auto"};
  const pairedProfiles=getGamePairingProfiles(game);
  if(!game||!game.is_available)return t(game&&game.status==="missing_folder"?"games_status_missing_folder":"games_status_manifest_mismatch");
  if(!pairedProfiles.length)return t("games_status_unpaired");
  if(getGameLaunchMode(game)==="ask")return t("games_ask_every_time");
  const defaultProfile=pairing.default_profile_id?getProfileById(pairing.default_profile_id):null;
  if(defaultProfile)return t("games_default_summary",{profile_name:defaultProfile.display_name});
  if(pairedProfiles.length===1)return t("games_default_summary",{profile_name:pairedProfiles[0].display_name});
  return t("games_ask_every_time");
}

function formatGameMetaLine(game){
  const pairedProfiles=getGamePairingProfiles(game);
  if(!pairedProfiles.length)return"";
  if(pairedProfiles.length===1)return t("games_meta_single_pairing",{count:pairedProfiles.length});
  return t("games_meta_multi_pairing",{count:pairedProfiles.length});
}

function getGamesSearchQuery(){
  return String(gamesViewState.searchQuery||"").trim();
}

function getVisibleGames(){
  const query=getGamesSearchQuery().toLocaleLowerCase("tr-TR");
  const visibleGames=[...gamesViewState.games].filter(game=>{
    if(!query)return true;
    const displayName=String(game.display_name||"").toLocaleLowerCase("tr-TR");
    const appName=String(game.app_name||"").toLocaleLowerCase("tr-TR");
    return displayName.includes(query)||appName.includes(query);
  });
  visibleGames.sort((left,right)=>{
    const comparison=String(left.display_name||left.app_name||"").localeCompare(
      String(right.display_name||right.app_name||""),
      "tr",
      {sensitivity:"base"},
    );
    return gamesViewState.sortOrder==="za"?comparison*-1:comparison;
  });
  return visibleGames;
}

function renderGamesToolbar(){
  return `
    <div class="search-field">
      <span class="search-icon-wrapper">${icons.search}</span>
      <input class="search-box" id="games-search-input" maxlength="64" placeholder="${esc(t("placeholder_search_games"))}" value="${esc(gamesViewState.searchQuery)}">
      ${gamesViewState.searchQuery?`<button class="search-clear-btn" id="games-search-clear-btn" type="button" title="${esc(t("action_close"))}" aria-label="${esc(t("action_close"))}"><svg viewBox="0 0 24 24" width="14" height="14"><path fill="currentColor" d="M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12Z"/></svg></button>`:""}
    </div>
    <select class="sort-select" id="games-sort-select">
      <option value="az" ${gamesViewState.sortOrder==="az"?"selected":""}>${esc(t("sort_games_az"))}</option>
      <option value="za" ${gamesViewState.sortOrder==="za"?"selected":""}>${esc(t("sort_games_za"))}</option>
    </select>
  `;
}

function renderGameMenu(game){
  if(gamesViewState.openMenuId!==game.id)return"";
  return `<div class="game-menu" data-game-menu="true">
    <button class="game-menu-item" data-game-action="open-settings" data-game-id="${esc(game.id)}">${esc(t("action_game_settings"))}</button>
  </div>`;
}

function renderGamesGrid(){
  if(gamesViewState.loading&&!gamesViewState.loaded){
    return `<div class="games-empty-state is-loading">
      <div class="games-empty-icon">${icons.gamepad}</div>
      <h3>${esc(t("label_loading"))}</h3>
      <p>${esc(t("games_loading_body"))}</p>
    </div>`;
  }
  if(gamesViewState.errorMessage){
    return `<div class="games-empty-state is-error">
      <div class="games-empty-icon">${icons.warn}</div>
      <h3>${esc(t("error_unknown"))}</h3>
      <p>${esc(gamesViewState.errorMessage)}</p>
    </div>`;
  }
  if(!gamesViewState.games.length){
    return `<div class="games-empty-state">
      <div class="games-empty-icon">${icons.gamepad}</div>
      <h3>${esc(t("empty_games_title"))}</h3>
      <p>${esc(t("empty_games_body"))}</p>
    </div>`;
  }
  const visibleGames=getVisibleGames();
  if(!visibleGames.length){
    return `<div class="empty-state">
      <div class="empty-icon">${icons.search}</div>
      <h3>${esc(t("empty_search_results_title"))}</h3>
      <p>${esc(t("empty_search_results_body",{query:getGamesSearchQuery()}))}</p>
    </div>`;
  }
  return `<div class="games-grid">
    ${visibleGames.map(game=>{
      const pairingSummary=formatGamePairingSummary(game);
      const playLabel=game.is_available?t("action_play"):t("label_unavailable");
      const metaLine=formatGameMetaLine(game);
      return `<article class="game-card ${!game.is_available?"is-unavailable":""} ${gamesViewState.openMenuId===game.id?"is-menu-open":""}" data-game-card="${esc(game.id)}">
        <div class="game-poster ${gameHasCover(game)?"has-cover":""}" data-game-poster-app="${esc(game.app_name||"")}" style="${esc(gamePosterStyle(game))}">
          <div class="game-poster-glow"></div>
          <div class="game-poster-initials ${gameHasCover(game)?"hidden":""}">${esc(gamePosterInitials(game))}</div>
          <div class="game-poster-overlay"></div>
        </div>
        <div class="game-card-body">
          <h3 class="game-card-title">${esc(game.display_name)}</h3>
          <p class="game-card-summary">${esc(pairingSummary)}</p>
          <div class="game-card-meta ${metaLine||game.is_custom?"":"is-empty"}">
            ${metaLine?`<span>${esc(metaLine)}</span>`:""}
            ${game.is_custom?`<span class="game-meta-chip">${esc(t("games_meta_custom_path"))}</span>`:""}
          </div>
          <div class="game-card-footer">
            <button class="btn primary game-play-btn" data-game-action="play" data-game-id="${esc(game.id)}" ${!game.is_available?'disabled':''}>
              ${icons.playFilled}<span>${esc(playLabel)}</span>
            </button>
            <div class="game-card-menu-wrap">
              <button class="game-card-menu-btn" data-game-action="toggle-menu" data-game-id="${esc(game.id)}" aria-label="${esc(t("label_more"))}">${icons.more}</button>
              ${renderGameMenu(game)}
            </div>
          </div>
        </div>
      </article>`;
    }).join("")}
  </div>`;
}

function renderGamesView(){
  return `
    <div class="section-head">
      ${renderSectionHeading(icons.gamepad,t("nav_games"),t("section_games_subtitle"))}
    </div>
    <div class="toolbar">${renderGamesToolbar()}</div>
    ${renderGamesGrid()}
    <div class="fab-container">
      <button class="fab-btn fab-primary" data-game-action="add-folder" title="${esc(t("action_add_game_folder"))}">${icons.folderAdd}</button>
      <button class="fab-btn fab-secondary" data-game-action="refresh-list" title="${esc(t("action_refresh"))}">${icons.sync}</button>
    </div>`;
}

function buildGameProfilesOptions(selectedIds){
  const selectedSet=new Set(listOrEmpty(selectedIds));
  return getProfilesInCustomOrder().map(profile=>`<label class="game-profile-option ${selectedSet.has(profile.id)?"is-selected":""}">
    <input type="checkbox" value="${esc(profile.id)}" ${selectedSet.has(profile.id)?"checked":""}>
    <span class="game-profile-option-main">${esc(profile.display_name)}</span>
    ${profile.is_locked?`<span class="game-profile-option-lock" aria-label="${esc(t("label_locked"))}" title="${esc(t("label_locked"))}">${icons.lock}</span>`:""}
  </label>`).join("");
}

function buildGameDefaultOptions(selectedIds,launchMode,defaultProfileId){
  const selectedProfiles=listOrEmpty(selectedIds).map(profileId=>getProfileById(profileId)).filter(Boolean);
  return [
    `<option value="${GAME_ASK_EVERY_TIME_SENTINEL}" ${launchMode==="ask"?"selected":""}>${esc(t("action_ask_every_time"))}</option>`,
    ...selectedProfiles.map(profile=>`<option value="${esc(profile.id)}" ${profile.id===defaultProfileId?"selected":""}>${esc(profile.display_name)}</option>`),
  ].join("");
}

function openGamePinModal({title,body,onConfirm,onCancel}){
  openModal(`<div class="modal-backdrop"><div class="modal game-pin-modal">
    <h2>${esc(title)}</h2>
    <p>${esc(body)}</p>
    <div class="modal-field">
      <label for="game-pin-input">${esc(t("label_security_pin"))}</label>
      ${renderSecurePinInput("game-pin-input","1234")}
    </div>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm">${esc(t("action_confirm"))}</button>
    </div>
  </div></div>`,{escapeAction:"cancel",backdropAction:"cancel"});
  bindPinInput("game-pin-input");
  const pinInput=document.getElementById("game-pin-input");
  const confirmButton=document.getElementById("modal-confirm");
  const cancelButton=document.getElementById("modal-cancel");
  const submit=async()=>{
    const value=sanitizePinValue(pinInput.value||"");
    pinInput.value=value;
    const handled=await onConfirm(value);
    if(handled!==false)closeModal();
  };
  confirmButton.addEventListener("click",()=>{void submit();});
  cancelButton.addEventListener("click",()=>{closeModal();if(typeof onCancel==="function")onCancel();});
  pinInput.addEventListener("keydown",event=>{
    if(event.key!=="Enter")return;
    event.preventDefault();
    void submit();
  });
}

function openGameSelectProfileModal(game,profiles){
  openModal(`<div class="modal-backdrop"><div class="modal game-select-modal">
    <div class="game-select-glow"></div>
    <header class="game-select-header">
      <h2 class="game-select-title">${esc(t("dialog_game_select_profile_title") || "Hesap Seçimi")}</h2>
      <p class="game-select-subtitle">${esc(t("dialog_game_select_profile_body",{game_name:game.display_name}))}</p>
    </header>
    <div class="game-select-list">
      ${listOrEmpty(profiles).map(profile=>{
        const isLocked=Boolean(profile.is_locked);
        const statusClass=isLocked?"is-locked":"is-open";
        const statusDotBg=isLocked?"#F87171":"#34D399";
        const statusLabel=isLocked?(t("label_locked")||"Kilitli"):(t("label_locked")==="Kilitli"?"Açık":"Open");
        return `<button class="game-select-option ${statusClass}" data-game-select-profile="${esc(profile.id)}">
          <span class="game-select-profile-name">${esc(profile.display_name)}</span>
          <div class="game-select-status-wrap">
            <span class="game-select-status-dot" style="background-color: ${statusDotBg}"></span>
            <span class="game-select-status-text">${esc(statusLabel)}</span>
          </div>
        </button>`;
      }).join("")}
    </div>
    <div class="modal-actions game-select-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.querySelectorAll("[data-game-select-profile]").forEach(button=>{
    button.addEventListener("click",()=>{
      closeModal();
      void attemptGameLaunch(game,{profileId:button.getAttribute("data-game-select-profile")||""});
    });
  });
}

function openGameRunningConfirmModal(game,options){
  openModal(`<div class="modal-backdrop"><div class="modal">
    <h2>${esc(t("dialog_game_running_confirm_title"))}</h2>
    <p>${esc(t("dialog_game_running_confirm_body",{game_name:game.display_name,profile_name:options.targetProfileName||""}))}</p>
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn danger" id="modal-confirm">${esc(t("action_continue"))}</button>
    </div>
  </div></div>`);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  document.getElementById("modal-confirm").addEventListener("click",()=>{
    closeModal();
    void attemptGameLaunch(game,{profileId:options.profileId||"",confirmCloseRunningEpic:true});
  });
}

function openGamePairingModal(game,initialSelection=null,initialDefaultProfileId=null){
  const initialPairingState=getGamePairingState(game);
  const selectedIds=listOrEmpty(initialSelection||initialPairingState.selectedProfileIds);
  const defaultProfileId=initialDefaultProfileId!==null?String(initialDefaultProfileId||""):(initialPairingState.defaultProfileId||"");
  const launchMode=(initialDefaultProfileId!==null&&String(initialDefaultProfileId||"")===GAME_ASK_EVERY_TIME_SENTINEL)?"ask":initialPairingState.launchMode;
  openModal(`<div class="modal-backdrop"><div class="modal game-pairing-modal">
    <h2>${esc(t("dialog_game_pairing_title"))}</h2>
    <p>${esc(t("dialog_game_pairing_body",{game_name:game.display_name}))}</p>
    <div class="modal-field">
      <label>${esc(t("label_game_paired_accounts"))}</label>
      <div class="game-profile-list" id="game-profile-list">${buildGameProfilesOptions(selectedIds)}</div>
    </div>
    <div class="modal-field">
      <label for="game-default-profile-select">${esc(t("label_game_default_account"))}</label>
      <select class="modal-select" id="game-default-profile-select">${buildGameDefaultOptions(selectedIds,launchMode,defaultProfileId)}</select>
    </div>
    ${game.is_custom?`<div class="modal-actions modal-actions-inline-start"><button class="btn danger ghost" id="game-remove-custom-path">${esc(t("action_remove_game_path"))}</button></div>`:""}
    <div class="modal-actions">
      <button class="btn ghost" id="modal-cancel">${esc(t("action_cancel"))}</button>
      <button class="btn primary" id="modal-confirm" disabled>${esc(t("action_save_changes"))}</button>
    </div>
  </div></div>`,{escapeAction:"cancel",backdropAction:"cancel"});

  const profileList=document.getElementById("game-profile-list");
  const defaultSelect=document.getElementById("game-default-profile-select");
  const confirmButton=document.getElementById("modal-confirm");
  const currentPairingState={
    selectedProfileIds:[...selectedIds].sort(),
    defaultProfileId:launchMode==="ask"?null:(defaultProfileId||null),
    launchMode,
  };
  const getModalPairingState=()=>{
    const selectedProfileIds=Array.from(profileList.querySelectorAll("input[type='checkbox']:checked")).map(input=>String(input.value||"")).sort();
    const selectedDefaultValue=String(defaultSelect.value||"").trim();
    const nextLaunchMode=selectedProfileIds.length>0&&selectedDefaultValue===GAME_ASK_EVERY_TIME_SENTINEL?"ask":"auto";
    const normalizedDefaultProfileId=selectedProfileIds.length>0&&nextLaunchMode!=="ask"?(selectedDefaultValue||null):null;
    return {
      selectedProfileIds,
      defaultProfileId:normalizedDefaultProfileId,
      defaultProfileValue:nextLaunchMode==="ask"?GAME_ASK_EVERY_TIME_SENTINEL:normalizedDefaultProfileId,
      launchMode:nextLaunchMode,
    };
  };
  const syncConfirmState=()=>{
    const nextState=getModalPairingState();
    const dirty=
      JSON.stringify(nextState.selectedProfileIds)!==JSON.stringify(currentPairingState.selectedProfileIds)||
      nextState.defaultProfileId!==currentPairingState.defaultProfileId||
      nextState.launchMode!==currentPairingState.launchMode;
    confirmButton.disabled=!dirty;
  };
  const syncDefaultOptions=()=>{
    const nextSelectedIds=Array.from(profileList.querySelectorAll("input[type='checkbox']:checked")).map(input=>input.value);
    const currentState=getModalPairingState();
    const preservedValue=currentState.launchMode==="ask"?GAME_ASK_EVERY_TIME_SENTINEL:(currentState.defaultProfileId||"");
    defaultSelect.innerHTML=buildGameDefaultOptions(nextSelectedIds,currentState.launchMode,currentState.defaultProfileId);
    if(currentState.launchMode==="ask"){
      defaultSelect.value=GAME_ASK_EVERY_TIME_SENTINEL;
    }else if(nextSelectedIds.includes(preservedValue)){
      defaultSelect.value=preservedValue;
    }else{
      defaultSelect.value=GAME_ASK_EVERY_TIME_SENTINEL;
    }
    syncConfirmState();
  };
  profileList.querySelectorAll("input[type='checkbox']").forEach(input=>{
    input.addEventListener("change",()=>{
      const option=input.closest(".game-profile-option");
      if(option)option.classList.toggle("is-selected",input.checked);
      syncDefaultOptions();
    });
  });
  defaultSelect.addEventListener("change",syncConfirmState);
  document.getElementById("modal-cancel").addEventListener("click",closeModal);
  const removeCustomPathButton=document.getElementById("game-remove-custom-path");
  if(removeCustomPathButton){
    removeCustomPathButton.addEventListener("click",async()=>{
      const response=await api().remove_custom_game(game.custom_path||"");
      updateGamesViewStateFromResponse(response);
      closeModal();
      rerenderGamesView({preserveScroll:false});
    });
  }
  document.getElementById("modal-confirm").addEventListener("click",async()=>{
    const nextPairingState=getModalPairingState();
    const selectedProfileIds=nextPairingState.selectedProfileIds;
    const defaultProfileValue=nextPairingState.defaultProfileValue;
    const response=await api().pair_game(game.app_name,selectedProfileIds,defaultProfileValue,"");
    if(response&&response.code==="PIN_REQUIRED"){
      closeModal();
      openGamePinModal({
        title:t("dialog_game_pin_title"),
        body:t("dialog_game_pairing_pin_body"),
        onCancel:()=>openGamePairingModal(game,selectedProfileIds,defaultProfileValue),
        onConfirm:async pinValue=>{
          const retryResponse=await api().pair_game(game.app_name,selectedProfileIds,defaultProfileValue,pinValue);
          if(retryResponse&&retryResponse.ok){
            updateGamesViewStateFromResponse(retryResponse);
            rerenderGamesView({preserveScroll:false});
            return true;
          }
          if(retryResponse&&retryResponse.state){
            applyState(retryResponse.state);
            render();
          }
          return false;
        },
      });
      return;
    }
    if(response&&response.ok){
      updateGamesViewStateFromResponse(response);
      closeModal();
      rerenderGamesView({preserveScroll:false});
      return;
    }
    if(response&&response.state){
      applyState(response.state);
      render();
    }
  });
  syncConfirmState();
}

async function attemptGameLaunch(game,{profileId="",confirmCloseRunningEpic=false,pin=""}={}){
  const response=await api().launch_game(game.app_name,profileId,pin,Boolean(confirmCloseRunningEpic));
  if(response&&response.state){
    applyState(response.state);
  }
  if(response&&response.ok){
    rerenderGamesView({preserveScroll:false});
    return;
  }
  if(!response){
    rerenderGamesView({preserveScroll:false});
    return;
  }
  if(response.code==="GAME_PROFILE_SELECTION_REQUIRED"){
    openGameSelectProfileModal(game,(response.data&&response.data.profiles)||[]);
    rerenderGamesView({preserveScroll:false});
    return;
  }
  if(response.code==="GAME_EPIC_CONFIRM_REQUIRED"){
    const targetProfile=(response.data&&getProfileById(response.data.profile_id))||null;
    openGameRunningConfirmModal(game,{
      profileId:profileId||((response.data&&response.data.profile_id)||""),
      targetProfileName:targetProfile?targetProfile.display_name:"",
    });
    rerenderGamesView({preserveScroll:false});
    return;
  }
  if(response.code==="GAME_PIN_REQUIRED"){
    openGamePinModal({
      title:t("dialog_game_pin_title"),
      body:t("dialog_game_pin_body",{profile_name:(getProfileById((response.data&&response.data.profile_id)||profileId)||{}).display_name||""}),
      onConfirm:pinValue=>attemptGameLaunch(game,{profileId,confirmCloseRunningEpic,pin:pinValue}),
    });
    rerenderGamesView({preserveScroll:false});
    return;
  }
  rerenderGamesView({preserveScroll:false});
}

async function handleGamesRootClick(event,target){
  if(state.view!=="games")return false;

  const clickedMenuAction=target.closest("[data-game-action]");
  const clickedMenuButton=target.closest("[data-game-action='toggle-menu']");
  if(gamesViewState.openMenuId&&target&&!target.closest(".game-menu")&&!clickedMenuButton){
    gamesViewState.openMenuId=null;
    rerenderGamesView({preserveScroll:true});
  }

  const actionElement=clickedMenuAction;
  const clearSearchButton=target.closest("#games-search-clear-btn");
  if(clearSearchButton){
    event.preventDefault();
    gamesViewState.searchQuery="";
    rerenderGamesView({focusInputId:"games-search-input",selectionStart:0,selectionEnd:0});
    return true;
  }
  if(!actionElement)return false;
  const action=actionElement.getAttribute("data-game-action")||"";
  const gameId=actionElement.getAttribute("data-game-id")||"";
  const game=getGameByEntryId(gameId);

  switch(action){
    case "refresh-list":
      event.preventDefault();
      void ensureGamesViewLoaded(true);
      return true;
    case "add-folder":{
      event.preventDefault();
      const selection=await api().choose_game_directory();
      if(!selection||!selection.ok||!selection.path)return true;
      const response=await api().add_custom_game(selection.path);
      updateGamesViewStateFromResponse(response);
      rerenderGamesView({preserveScroll:false});
      return true;
    }
    case "toggle-menu":
      event.preventDefault();
      gamesViewState.openMenuId=gamesViewState.openMenuId===gameId?null:gameId;
      rerenderGamesView({preserveScroll:true});
      return true;
    case "open-settings":
      event.preventDefault();
      gamesViewState.openMenuId=null;
      if(game)openGamePairingModal(game);
      rerenderGamesView({preserveScroll:true});
      return true;
    case "play":
      event.preventDefault();
      if(!game)return true;
      gamesViewState.openMenuId=null;
      if(!game.is_available){
        rerenderGamesView({preserveScroll:true});
        return true;
      }
      if(!listOrEmpty(game.pairing?.profile_ids).length){
        openGamePairingModal(game);
        rerenderGamesView({preserveScroll:true});
        return true;
      }
      await attemptGameLaunch(game,{});
      return true;
    default:
      return false;
  }
}

async function handleGamesRootChange(_event,_target){
  if(state.view!=="games")return false;
  if(_target&&_target.id==="games-sort-select"){
    gamesViewState.sortOrder=String(_target.value||"az")==="za"?"za":"az";
    rerenderGamesView({preserveScroll:false});
    return true;
  }
  return false;
}

function handleGamesRootInput(_event,target){
  if(state.view!=="games")return false;
  if(target&&target.id==="games-search-input"){
    gamesViewState.searchQuery=String(target.value||"");
    rerenderGamesSearchWithPreservedFocus(target);
    return true;
  }
  return false;
}

window.addEventListener("app-event",event=>{
  const detail=event&&event.detail?event.detail:{};
  if(detail.type!=="game-cover:ready"||!detail.payload)return;
  const appName=String(detail.payload.app_name||"").trim();
  const coverDataUrl=String(detail.payload.cover_data_url||"").trim();
  if(!appName||!coverDataUrl)return;
  const updated=updateGameCoverInState(appName,coverDataUrl);
  const patched=applyGameCoverToDom(appName,coverDataUrl);
  if(updated&&!patched&&state.view==="games"){
    rerenderGamesView({preserveScroll:true});
  }
});
