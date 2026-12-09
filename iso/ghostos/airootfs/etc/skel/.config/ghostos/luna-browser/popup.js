"use strict";
const $ = id => document.getElementById(id);
let captured = false;
let busy = false;
let page = null, pending = null;
function resetPage(){
  page=null;pending=null;$("links").replaceChildren();$("review").hidden=true;
  $("page").textContent="No page inspected.";
}
function resetExcerpt(){
  captured=false;$("excerpt").value="";$("answer").textContent="";
}
async function activeTab(){
  const tabs=await browser.tabs.query({active:true,currentWindow:true});
  if(tabs.length!==1||!Number.isInteger(tabs[0].id))throw new Error("No active tab.");
  return tabs[0].id;
}
async function execute(tabId,request){
  if(await activeTab()!==tabId)throw new Error("Active tab changed. Inspect again.");
  const result=await browser.scripting.executeScript({target:{tabId},func:pageTool,args:[request]});
  const item=result[0]?.result;
  if(!item||item.error||item.status!=="ok")throw new Error(item?.error||"Page operation unavailable.");
  return item;
}
async function operation(work){
  if(busy)return;
  busy=true;refresh();
  try{await work();}catch(e){resetPage();resetExcerpt();$("tool-status").textContent=String(e.message||e);}
  finally{busy=false;refresh();}
}
$("inspect").addEventListener("click",()=>operation(async()=>{
  resetPage();resetExcerpt();
  const tabId=await activeTab(),item=await execute(tabId,{operation:"inspect"});
  page={tabId,url:item.url,links:item.links};
  $("page").textContent=item.title||"HTTP(S) page";
  $("links").replaceChildren(...item.links.map((link,index)=>{
    const option=document.createElement("option");option.value=String(index);option.textContent=link.label;return option;
  }));
  $("excerpt").value=item.text;captured=Boolean(item.text);
  $("tool-status").textContent=(item.truncated?"Bounded excerpt. ":"")+"Review text before asking Luna. "+item.links.length+" eligible links.";
}));
for(const direction of ["up","down","top","bottom"])$(direction).addEventListener("click",()=>operation(async()=>{
  if(!page)return;
  const item=await execute(page.tabId,{operation:"scroll",expected:page.url,direction});
  $("tool-status").textContent=item.note;
}));
$("find").addEventListener("click",()=>operation(async()=>{
  if(!page)return;
  const item=await execute(page.tabId,{operation:"find",expected:page.url,query:$("find-query").value});
  $("tool-status").textContent=item.note+" Matches: "+item.count;
}));
$("follow").addEventListener("click",()=>{
  if(busy||!page)return;
  const link=page.links[Number($("links").value)];
  if(!link)return;
  pending={...link,tabId:page.tabId,expected:page.url};
  $("destination").textContent="Navigate to "+link.url+"? The site may redirect or perform an action. Review first.";
  $("review").hidden=false;refresh();
});
$("decline").addEventListener("click",()=>{pending=null;$("review").hidden=true;refresh();});
$("approve").addEventListener("click",()=>operation(async()=>{
  const plan=pending;if(!plan)return;
  pending=null;$("review").hidden=true;
  const item=await execute(plan.tabId,{operation:"follow",expected:plan.expected,target:plan.url,label:plan.label});
  if(item.target!==plan.url||await activeTab()!==plan.tabId||(await browser.tabs.get(plan.tabId)).url!==plan.expected)throw new Error("Navigation target changed.");
  resetPage();resetExcerpt();
  await browser.tabs.update(plan.tabId,{url:plan.url});
  $("tool-status").textContent="Navigation requested. Inspect the new page after loading.";
}));
$("links").addEventListener("change",()=>{pending=null;$("review").hidden=true;refresh();});
function refresh() {
  $("capture").disabled = busy;
  $("inspect").disabled=busy;
  for(const id of ["top","up","down","bottom","find","links","find-query"])$(id).disabled=busy||!page;
  $("follow").disabled=busy||!page||!page.links.length;
  $("approve").disabled=busy||!pending;
  $("decline").disabled=busy||!pending;
  $("ask").disabled = busy || !captured || !$("excerpt").value.trim() || !$("question").value.trim();
  $("excerpt").disabled = busy;
  $("question").disabled = busy;
}
function selectedText() {
  if (!["http:", "https:"].includes(location.protocol)) return {error:"Only HTTP(S) pages are supported."};
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || selection.rangeCount !== 1) return {error:"Select page text first."};
  const range = selection.getRangeAt(0);
  const node = range.commonAncestorContainer;
  const element = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
  if (!element || element.closest("input,textarea,select,form,[contenteditable]:not([contenteditable=false])")) return {error:"Form and editable content is not supported."};
  // Reject a selection spanning forms/editable elements, not just one inside them.
  const fragment = range.cloneContents();
  if (fragment.querySelector("input,textarea,select,form,[contenteditable]:not([contenteditable=false])")) return {error:"Select ordinary page text only."};
  const text = selection.toString().trim();
  return {text:text.slice(0,2500), truncated:text.length>2500};
}
$("capture").addEventListener("click",async()=>{
  if(busy)return;
  busy=true;resetPage();resetExcerpt();refresh();
  try{
    const tabs=await browser.tabs.query({active:true,currentWindow:true});
    if(tabs.length!==1 || !Number.isInteger(tabs[0].id))throw new Error("No active tab.");
    const results=await browser.scripting.executeScript({target:{tabId:tabs[0].id},func:selectedText});
    const item=results[0]?.result;
    if(!item || item.error || !item.text)throw new Error(item?.error || "No usable selection.");
    $("excerpt").value=item.text;captured=true;
    $("status").textContent=item.truncated?"Selection shortened to 2,500 characters. Review before sending.":"Review the selected text before sending.";
  }catch(e){$("status").textContent=String(e.message || e);}
  finally{busy=false;refresh();}
});
$("ask").addEventListener("click",async()=>{
  if(busy || !captured)return;
  const text=$("excerpt").value.trim(),question=$("question").value.trim();
  if(!text || text.length>2500 || !question || question.length>600)return;
  busy=true;refresh();$("answer").textContent="";$("status").textContent="Asking local Luna…";
  try{
    const response=await browser.runtime.sendNativeMessage("ghostos_luna_page",{version:1,text,question});
    if(!response || response.status!=="ok")throw new Error(response?.error || "Local host returned no answer.");
    $("answer").textContent=response.answer;
    $("status").textContent=response.truncated?"Output limit reached; answer may be incomplete.":"Local model answer (unverified).";
  }catch(e){$("status").textContent=String(e.message || e);}
  finally{busy=false;refresh();}
});
$("excerpt").addEventListener("input",refresh);
$("question").addEventListener("input",refresh);
refresh();
