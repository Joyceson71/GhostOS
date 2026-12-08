"use strict";
const $ = id => document.getElementById(id);
let captured = false;
let busy = false;
function refresh() {
  $("capture").disabled = busy;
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
  busy=true;captured=false;$("excerpt").value="";$("answer").textContent="";refresh();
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
