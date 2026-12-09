"use strict";
function pageTool(request) {
  const MAX_TEXT=2500, MAX_LINKS=30;
  if(!["http:","https:"].includes(location.protocol))return {error:"Only HTTP(S) pages are supported."};
  if(!request || !["inspect","scroll","find","follow"].includes(request.operation))return {error:"Unsupported page operation."};
  const blocked="form,input,textarea,select,button,[contenteditable]:not([contenteditable=false]),[hidden],[aria-hidden=true],script,style,template,noscript,iframe,object,svg,canvas";
  function visible(el) {
    if(!el || el.closest(blocked))return false;
    let depth=0;
    for(let p=el;p;p=p.parentElement){
      if(++depth>128)return false;
      const style=getComputedStyle(p);
      if(style.display==="none" || style.visibility!=="visible" || Number(style.opacity)===0)return false;
    }
    return el.getClientRects().length>0;
  }
  function text(value,max){return String(value||"").replace(/\s+/g," ").trim().slice(0,max);}
  function safeLink(el){
    if(!visible(el)||el.hasAttribute("download")||el.hasAttribute("ping")||el.getAttribute("role")==="button")return null;
    const raw=el.getAttribute("href");
    if(!raw||raw.length>2048)return null;
    let url;
    try{url=new URL(raw,location.href);}catch{return null;}
    if(!["http:","https:"].includes(url.protocol)||url.origin!==location.origin||url.username||url.password)return null;
    // Do not pass query strings, fragments or obvious account/action URLs through the tool.
    let decoded;
    try{decoded=decodeURIComponent(url.pathname);}catch{return null;}
    if(url.search||url.hash||/\b(?:logout|signout|sign-out|delete|remove|checkout|purchase|unsubscribe|oauth|authorize|reset|payment|transfer|admin)\b/i.test(decoded))return null;
    if(/%(?:2f|5c|00|0a|0d|25)/i.test(url.pathname))return null;
    let label=text(el.innerText,100);
    if(!label||/\b(?:log out|sign out|delete|remove|purchase|buy|checkout|unsubscribe|pay|transfer|submit)\b/i.test(label))return null;
    return {label,url:url.href};
  }
  function links(){
    const rows=[];const seen=new Set();let checked=0;
    for(const el of document.querySelectorAll("a[href]")){
      if(++checked>1000||rows.length>=MAX_LINKS)break;
      const item=safeLink(el);
      if(!item||seen.has(item.url))continue;
      seen.add(item.url);rows.push(item);
    }
    return rows;
  }
  if(request.operation==="inspect"){
    let excerpt="",count=0,clipped=false;
    const walker=document.createTreeWalker(document.body||document.documentElement,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()){
      if(++count>2500){clipped=true;break;}
      const node=walker.currentNode;
      if(!visible(node.parentElement))continue;
      const part=text(node.nodeValue,MAX_TEXT);
      if(!part)continue;
      if(excerpt.length+part.length+1>MAX_TEXT){excerpt=(excerpt+" "+part).slice(0,MAX_TEXT);clipped=true;break;}
      excerpt+=(excerpt?" ":"")+part;
    }
    return {status:"ok",url:location.href,title:text(document.title,150),text:excerpt,links:links(),truncated:clipped};
  }
  if(request.expected!==location.href)return {error:"Page changed. Inspect again."};
  if(request.operation==="scroll"){
    if(!["up","down","top","bottom"].includes(request.direction))return {error:"Invalid scroll direction."};
    if(request.direction==="top")window.scrollTo(0,0);
    else if(request.direction==="bottom")window.scrollTo(0,document.documentElement.scrollHeight);
    else window.scrollBy(0,(request.direction==="down"?1:-1)*Math.max(100,window.innerHeight*.8));
    return {status:"ok",note:"Scroll requested."};
  }
  if(request.operation==="find"){
    const term=text(request.query,120).toLocaleLowerCase();
    if(!term)return {error:"Enter a search term."};
    const walker=document.createTreeWalker(document.body||document.documentElement,NodeFilter.SHOW_TEXT);
    let count=0,match=null,checked=0;
    while(walker.nextNode()&&++checked<=2500){
      const node=walker.currentNode;
      if(visible(node.parentElement)&&String(node.nodeValue).toLocaleLowerCase().includes(term)){count++;if(!match)match=node.parentElement;}
    }
    if(match)match.scrollIntoView({block:"center"});
    return {status:"ok",count,note:count?"Scrolled to first matching text node.":"No matching visible text within scan limit."};
  }
  const target=links().find(item=>item.url===request.target&&item.label===request.label);
  if(!target)return {error:"Link changed or is no longer allowed. Inspect again."};
  // Navigation is explicit; do not click page handlers or dispatch arbitrary events.
  return {status:"ok",target:target.url};
}
