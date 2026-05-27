(function(){
  function currentUpdateState(){
    return state.app?.update||{};
  }

  function hasAvailableUpdate(update){
    const latest=String(update?.latest_version||"").trim();
    const current=String(update?.current_version||state.app?.version||"").trim();
    return Boolean(latest)&&latest!==current;
  }

  function canStartUpdate(update){
    return hasAvailableUpdate(update)&&Boolean(update?.can_update_in_place)&&Boolean(String(update?.asset_url||"").trim());
  }

  function renderInlineMarkdown(text){
    return String(text||"").split(/(`[^`]+`)/g).map(part=>{
      if(part.startsWith("`")&&part.endsWith("`")&&part.length>=2){
        return `<code>${esc(part.slice(1,-1))}</code>`;
      }
      return esc(part)
        .replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>")
        .replace(/__([^_]+)__/g,"<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g,"<em>$1</em>")
        .replace(/_([^_]+)_/g,"<em>$1</em>");
    }).join("");
  }

  function renderMarkdownSection(text){
    const lines=String(text||"").replace(/\r\n?/g,"\n").split("\n");
    const html=[];
    let paragraph=[];
    let listItems=[];
    let orderedList=null;

    const flushParagraph=()=>{
      if(!paragraph.length)return;
      html.push(`<p>${paragraph.map(renderInlineMarkdown).join("<br>")}</p>`);
      paragraph=[];
    };

    const flushList=()=>{
      if(!listItems.length)return;
      const tag=orderedList?"ol":"ul";
      html.push(`<${tag}>${listItems.map(item=>`<li>${renderInlineMarkdown(item)}</li>`).join("")}</${tag}>`);
      listItems=[];
      orderedList=null;
    };

    for(const rawLine of lines){
      const line=rawLine.trim();
      const headingMatch=line.match(/^(#{1,6})\s+(.+)$/);
      const unorderedMatch=line.match(/^[-*+]\s+(.+)$/);
      const orderedMatch=line.match(/^\d+\.\s+(.+)$/);

      if(!line){
        flushParagraph();
        flushList();
        continue;
      }

      if(headingMatch){
        flushParagraph();
        flushList();
        const level=Math.min(headingMatch[1].length,6);
        html.push(`<h${level}>${renderInlineMarkdown(headingMatch[2])}</h${level}>`);
        continue;
      }

      if(unorderedMatch){
        flushParagraph();
        if(orderedList!==false){
          flushList();
          orderedList=false;
        }
        listItems.push(unorderedMatch[1]);
        continue;
      }

      if(orderedMatch){
        flushParagraph();
        if(orderedList!==true){
          flushList();
          orderedList=true;
        }
        listItems.push(orderedMatch[1]);
        continue;
      }

      flushList();
      paragraph.push(line);
    }

    flushParagraph();
    flushList();
    return html.join("");
  }

  function renderEmptyReleaseNotesState(emptyClass=""){
    const iconHtml=typeof icons!=="undefined"&&icons.package?icons.package:"";
    return `<div class="${emptyClass||"release-notes-empty"} release-notes-empty-state">
      <div class="release-notes-empty-icon">${iconHtml}</div>
      <div class="release-notes-empty-title">${esc(t("empty_release_notes_title"))}</div>
      <p class="release-notes-empty-body">${esc(t("empty_release_notes_body"))}</p>
    </div>`;
  }

  function renderReleaseNotesMarkdown(notes,{containerClass="",emptyClass=""}={}){
    const text=String(notes||"").replace(/\r\n?/g,"\n").trim();
    if(!text)return renderEmptyReleaseNotesState(emptyClass);

    const sections=[];
    const fencePattern=/```([a-zA-Z0-9_-]+)?\n([\s\S]*?)```/g;
    let cursor=0;
    let match;

    while((match=fencePattern.exec(text))){
      const before=text.slice(cursor,match.index);
      if(before.trim())sections.push(renderMarkdownSection(before));
      const language=String(match[1]||"").trim();
      const codeText=String(match[2]||"").replace(/\n$/,"");
      sections.push(
        `<pre class="release-notes-code-block">${language?`<span class="release-notes-code-language">${esc(language)}</span>`:""}<code>${esc(codeText)}</code></pre>`
      );
      cursor=match.index+match[0].length;
    }

    const after=text.slice(cursor);
    if(after.trim())sections.push(renderMarkdownSection(after));

    const content=sections.join("")||`<p>${renderInlineMarkdown(text)}</p>`;
    return `<div class="${containerClass||"release-notes-surface"}"><div class="release-notes-markdown">${content}</div></div>`;
  }

  function openUpdateOfferModal(updateOverride=null){
    const update=updateOverride||currentUpdateState();
    const hasVersionDifference=hasAvailableUpdate(update);
    const canUpdate=canStartUpdate(update);
    const releaseDate=update.published_at?formatRelativeDateTime(update.published_at):"-";
    const releaseDateTitle=update.published_at?formatDateTime(update.published_at):"";

    openModal(`<div class="modal-backdrop"><div class="modal update-modal">
      <h2>${esc(t("dialog_update_offer_title"))}</h2>
      <p>${esc(t("dialog_update_offer_body"))}</p>
      <div class="update-modal-summary">
        <div class="update-summary-row"><span>${esc(t("label_current_version"))}</span><strong>${esc(formatAppVersionDisplay(update.current_version||state.app?.version))}</strong></div>
        <div class="update-summary-row ${hasVersionDifference?"is-update-available":""}"><span>${esc(t("label_latest_version"))}</span><strong class="${hasVersionDifference?"update-summary-highlight":""}">${esc(formatAppVersionDisplay(update.latest_version))}</strong></div>
        <div class="update-summary-row"><span>${esc(t("label_release_date"))}</span><strong ${releaseDateTitle?`title="${esc(releaseDateTitle)}"`:""}>${esc(releaseDate)}</strong></div>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" id="dismiss-update-btn">${esc(t("action_not_now"))}</button>
        ${canUpdate?`<button class="btn primary" id="start-update-now-btn">${esc(t("action_update_now"))}</button>`:""}
      </div>
    </div></div>`);

    const dismissButton=document.getElementById("dismiss-update-btn");
    if(dismissButton)dismissButton.addEventListener("click",async()=>{
      if(typeof dismissUpdateOfferFromUi==="function")await dismissUpdateOfferFromUi(update.tag||"");
      closeModal();
    });

    const startButton=document.getElementById("start-update-now-btn");
    if(startButton)startButton.addEventListener("click",()=>{
      closeModal();
      if(typeof startUpdateFromUi==="function")void startUpdateFromUi();
    });
  }

  window.hasAvailableUpdate=hasAvailableUpdate;
  window.canStartUpdate=canStartUpdate;
  window.renderReleaseNotesMarkdown=renderReleaseNotesMarkdown;
  window.openUpdateOfferModal=openUpdateOfferModal;
})();
