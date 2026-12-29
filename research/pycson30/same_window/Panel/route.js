'use strict';
// A click in our devtools panel allows one foreground tab to visit
// only the prescribed public product pages. No tabs permission, no URL input.
const allowed=[968397,968438,773774,773764];
chrome.runtime.onMessage.addListener((m,sender,reply)=>{
  if(sender.id!==chrome.runtime.id || sender.url!==chrome.runtime.getURL('panel.html') ||
     m?.task!=='one-nav' || !Number.isSafeInteger(m.tabId) || m.tabId<0 || !allowed.includes(m.goods))return;
  chrome.tabs.get(m.tabId,tab=>{
    if(chrome.runtime.lastError || !tab?.active || tab.incognito || tab.discarded){reply(false);return}
    chrome.tabs.update(m.tabId,{url:'https://buff.163.com/goods/'+m.goods+'#tab=buying'},()=>{
      reply(!chrome.runtime.lastError);
    });
  });
  return true;
});
