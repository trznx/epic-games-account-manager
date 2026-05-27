(function(){
  let autoCheckStarted=false;
  let updateCheckInFlight=null;
  let periodicUpdateCheckTimer=null;
  let lastUpdateCheckStartedAt=0;
  let lastSuccessfulUpdateCheckAt=0;

  const SILENT_UPDATE_CHECK_INTERVAL_MS=2*60*60*1000;
  const SILENT_UPDATE_CHECK_RETRY_MS=5*60*1000;

  function markUpdateCheckStart(){
    lastUpdateCheckStartedAt=Date.now();
  }

  function shouldRunPeriodicUpdateCheck(){
    if(!lastSuccessfulUpdateCheckAt){
      return !lastUpdateCheckStartedAt || (Date.now()-lastUpdateCheckStartedAt)>=SILENT_UPDATE_CHECK_RETRY_MS;
    }
    if((Date.now()-lastSuccessfulUpdateCheckAt)>=SILENT_UPDATE_CHECK_INTERVAL_MS)return true;
    return Boolean(state.app?.update?.status==="error"&&(Date.now()-lastUpdateCheckStartedAt)>=SILENT_UPDATE_CHECK_RETRY_MS);
  }

  async function performUpdateCheck({manual=false,showModal=false}={}){
    if(updateCheckInFlight)return updateCheckInFlight;
    if(!window.pywebview||!window.pywebview.api)return null;
    if(state.busy)return null;
    markUpdateCheckStart();
    const request=(async()=>{
      if(state.app?.update){
        state.app.update={...state.app.update,status:"checking"};
        render();
      }
      try{
        const response=await api().check_for_updates(Boolean(manual));
        if(response&&response.state){
          applyState(response.state);
          render();
        }
        if(response?.ok)lastSuccessfulUpdateCheckAt=Date.now();
        if(!response?.ok){
          if(manual&&response?.message)showToast(response.message,"error");
          return response;
        }
        if(showModal&&response.data?.should_prompt&&typeof openUpdateOfferModal==="function"&&!state.modal){
          openUpdateOfferModal(response.data.release||state.app?.update||{});
        }
        return response;
      }catch{
        if(manual)showToast(t("error_update_check_failed"),"error");
        return null;
      }
    })();
    updateCheckInFlight=request;
    try{
      return await request;
    }finally{
      if(updateCheckInFlight===request)updateCheckInFlight=null;
    }
  }

  async function openUpdateReleasePageFromUi(){
    if(!window.pywebview||!window.pywebview.api)return;
    const response=await api().open_update_release_page();
    if(response&&response.state){
      applyState(response.state);
      render();
    }
    if(response&&!response.ok&&response.message)showToast(response.message,"error");
  }

  async function dismissUpdateOfferFromUi(tag){
    if(!window.pywebview||!window.pywebview.api)return;
    const response=await api().dismiss_update_offer(String(tag||""));
    if(response&&response.state){
      applyState(response.state);
      render();
    }
  }

  async function startUpdateFromUi(){
    if(!window.pywebview||!window.pywebview.api)return;
    const response=await api().start_update();
    if(response&&response.state){
      applyState(response.state);
      render();
    }
    if(!response?.ok){
      if(response?.message)showToast(response.message,"error");
      return response;
    }
    if(response?.data?.should_quit){
      await api().quit_for_update();
    }
    return response;
  }

  async function performPeriodicUpdateCheck(){
    if(!state.app?.update?.auto_check_enabled)return null;
    if(!shouldRunPeriodicUpdateCheck())return null;
    return performUpdateCheck({manual:false,showModal:false});
  }

  function initializeUpdateClient(){
    if(autoCheckStarted)return;
    if(!state.app?.update){
      window.setTimeout(()=>{initializeUpdateClient();},150);
      return;
    }
    autoCheckStarted=true;
    if(!state.app?.update?.auto_check_enabled)return;
    void performUpdateCheck({manual:false,showModal:true});
    periodicUpdateCheckTimer=window.setInterval(()=>{void performPeriodicUpdateCheck();},SILENT_UPDATE_CHECK_INTERVAL_MS);
    window.addEventListener("focus",()=>{void performPeriodicUpdateCheck();});
    document.addEventListener("visibilitychange",()=>{if(!document.hidden)void performPeriodicUpdateCheck();});
  }

  window.performUpdateCheck=performUpdateCheck;
  window.openUpdateReleasePageFromUi=openUpdateReleasePageFromUi;
  window.dismissUpdateOfferFromUi=dismissUpdateOfferFromUi;
  window.startUpdateFromUi=startUpdateFromUi;
  window.initializeUpdateClient=initializeUpdateClient;
})();
