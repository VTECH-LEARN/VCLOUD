"use strict";
const $=id=>document.getElementById(id);
let csrf="",path="",items=[],filter="all",grid=false,uploading=false,loadingId=0;
const bytes=n=>{if(!n)return "0 B";let i=Math.min(4,Math.floor(Math.log(n)/Math.log(1024)));return Number((n/(1024**i)).toFixed(i?1:0))+" "+["B","KB","MB","GB","TB"][i]};
const join=(a,b)=>a?a+"/"+b:b;
const url=(route,p)=>"/api/"+route+"?path="+encodeURIComponent(p);
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
function showLogin(){csrf="";$("app").hidden=true;$("login").hidden=false;$("password").value="";$("username").focus()}
function showApp(user){$("login").hidden=true;$("app").hidden=false;$("username-display").textContent=user;path="";filter="all";updateNav();load()}
async function api(route,method="GET",body,auth=true){
  const headers={"X-VCloud-Request":"1"}; if(csrf)headers["X-CSRF-Token"]=csrf;
  if(body!==undefined)headers["Content-Type"]="application/json";
  const r=await fetch(route,{method,headers,body:body===undefined?undefined:JSON.stringify(body),credentials:"same-origin",cache:"no-store"});
  const result=await r.json();if(!r.ok){if(r.status===401&&auth)showLogin();throw Error(result.error||"Request failed.");}return result;
}
function notice(message,error=false){const n=$("notice");n.hidden=false;n.className=error?"error-notice":"";n.textContent=message}
async function load(){
  const id=++loadingId, requested=path;
  try{
    const data=await api(url("files",requested));if(id!==loadingId)return;
    items=data.items;const s=data.storage;$("file-count").textContent=items.filter(x=>x.type==="file").length;$("folder-count").textContent=items.filter(x=>x.type==="folder").length;
    $("free-space").textContent=bytes(s.free);$("meter-fill").style.width=(100*s.used/s.total)+"%";$("storage-text").textContent=bytes(s.used)+" of "+bytes(s.total)+" used";
    $("page-title").textContent=path?path.split("/").at(-1):"My files";breadcrumb();render();
  }catch(e){if(id===loadingId)notice(e.message,true)}
}
function breadcrumb(){const b=$("breadcrumb");b.replaceChildren();const parts=path?path.split("/"):[];["My files",...parts].forEach((name,i)=>{if(i)b.append(el("span","","/"));const bt=el("button","",name);bt.onclick=()=>navigate(parts.slice(0,i).join("/"));b.append(bt)})}
function navigate(p){path=p;filter="all";$("search").value="";$("notice").hidden=true;updateNav();load()}
function updateNav(){$("home").classList.toggle("selected",filter==="all");$("photos").classList.toggle("selected",filter==="image");$("videos").classList.toggle("selected",filter==="video");$("filter-label").textContent={all:"All files",image:"Images in this folder",video:"Videos in this folder"}[filter]}
function fileAction(label,icon,handler,extra=""){const b=el("button",extra,icon);b.title=label;b.setAttribute("aria-label",label);b.onclick=handler;return b}
function openItem(item){const p=join(path,item.name);if(item.type==="folder")navigate(p);else if(item.media)preview(item,p);else location.href=url("download",p)}
function preview(item,p){$("preview-title").textContent=item.name;$("preview-download").href=url("download",p);const c=$("preview-content");c.replaceChildren();let tag=item.media.startsWith("image/")?"img":item.media.startsWith("video/")?"video":"audio";const media=el(tag);media.src=url("preview",p);if(tag==="img")media.alt=item.name;else{media.controls=true;media.preload="metadata";if(tag==="video")media.playsInline=true}media.addEventListener("error",()=>{c.append(el("p","subtle","Preview unavailable in this browser. You can download the original."))},{once:true});c.append(media);$("preview-dialog").showModal()}
function render(){
  const root=$("files"),needle=$("search").value.trim().toLowerCase();root.replaceChildren();
  let shown=items.filter(x=>x.name.toLowerCase().includes(needle)&&(filter==="all"||(x.media||"").startsWith(filter+"/")));
  $("view-list").classList.toggle("active",!grid);$("view-grid").classList.toggle("active",grid);
  if(!shown.length){let empty=el("div","empty");empty.append(el("div","empty-icon","▱"),el("strong","",items.length?"No matching items":"This folder is empty"),el("div","",items.length?"Try a different search or filter.":"Upload a file or create a folder."));root.append(empty);return}
  const table=el("div",grid?"file-grid":"file-table");if(!grid){const head=el("div","file-row file-head");head.append(el("div","","Name"),el("div","size-head","Size"),el("div","date-head","Modified"),el("div","","Actions"));table.append(head)}
  for(const item of shown){
    const row=el("div","file-row"),name=el("button","file-name");const type=item.type==="folder"?"folder":item.media?.split("/")[0]||"file";
    name.append(el("span","file-icon "+type,({folder:"▱",image:"▧",video:"▷",audio:"♫",file:"▤"})[type]||"▤"),el("span","",item.name));name.title=item.name;name.onclick=()=>openItem(item);
    const actions=el("div","file-actions"),p=join(path,item.name);
    if(item.type==="file"){const download=el("a","","↓");download.href=url("download",p);download.download=item.name;download.title="Download";download.setAttribute("aria-label","Download "+item.name);actions.append(download)}
    actions.append(fileAction("Rename "+item.name,"✎",()=>openInput("Rename item",item.name,async value=>{await api("/api/rename","POST",{path:p,name:value});notice("Renamed.");load()})),fileAction("Delete "+item.name,"×",()=>confirmDelete(item,p),"remove"));
    row.append(name,el("span","file-size",item.type==="folder"?"—":bytes(item.size)),el("span","file-date",new Date(item.modified*1000).toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"})),actions);table.append(row);
  }root.append(table)
}
let inputAction=null;
function openInput(title,value,action){$("input-title").textContent=title;$("item-name").value=value;$("input-error").textContent="";inputAction=action;$("input-dialog").showModal();$("item-name").focus();$("item-name").select()}
$("input-form").onsubmit=async e=>{e.preventDefault();const b=$("input-confirm");b.disabled=true;try{await inputAction($("item-name").value);$("input-dialog").close()}catch(e){$("input-error").textContent=e.message}finally{b.disabled=false}};
$("input-cancel").onclick=()=>$("input-dialog").close();
let deletePath;
function confirmDelete(item,p){deletePath=p;$("delete-text").textContent='Delete "'+item.name+'"?';$("delete-error").textContent="";$("delete-dialog").showModal()}
$("delete-confirm").onclick=async()=>{const b=$("delete-confirm");b.disabled=true;try{await api("/api/delete","POST",{path:deletePath});$("delete-dialog").close();notice("Deleted.");load()}catch(e){$("delete-error").textContent=e.message}finally{b.disabled=false}};
$("delete-cancel").onclick=()=>$("delete-dialog").close();
$("preview-close").onclick=()=>$("preview-dialog").close();
$("preview-dialog").addEventListener("close",()=>{$("preview-content").replaceChildren();$("preview-download").removeAttribute("href")});
$("new-folder").onclick=()=>{const p=path;openInput("Create folder","",async name=>{await api("/api/mkdir","POST",{path:join(p,name)});notice("Folder created.");load()})};
$("upload").onclick=()=>$("file-input").click();
function uploadOne(file,p){return new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();xhr.open("PUT",url("upload",join(p,file.name)));xhr.setRequestHeader("X-VCloud-Request","1");xhr.setRequestHeader("X-CSRF-Token",csrf);xhr.upload.onprogress=e=>{if(e.lengthComputable){const percent=Math.round(100*e.loaded/e.total);$("upload-progress").value=percent;$("upload-pct").textContent=percent+"%"}};xhr.onload=()=>{if(xhr.status>=200&&xhr.status<300)resolve();else{if(xhr.status===401)showLogin();let msg="Upload failed.";try{msg=JSON.parse(xhr.responseText).error||msg}catch{}reject(Error(msg))}};xhr.onerror=()=>reject(Error("Connection lost."));xhr.send(file)})}
$("file-input").onchange=async()=>{if(uploading)return;const files=[...$("file-input").files],p=path;if(!files.length)return;uploading=true;$("upload").disabled=true;$("upload-panel").hidden=false;let success=0,errors=[];for(const file of files){$("upload-name").textContent=file.name;$("upload-progress").value=0;$("upload-pct").textContent="0%";try{await uploadOne(file,p);success++}catch(e){errors.push(file.name+": "+e.message);if(!csrf)break}}$("upload-panel").hidden=true;$("upload").disabled=false;uploading=false;$("file-input").value="";notice(success+" uploaded."+ (errors.length?" "+errors.join(" • "):""),!!errors.length);load()};
$("search").oninput=render;$("refresh").onclick=load;$("view-list").onclick=()=>{grid=false;render()};$("view-grid").onclick=()=>{grid=true;render()};
$("home").onclick=()=>navigate("");$("photos").onclick=()=>{filter="image";updateNav();render()};$("videos").onclick=()=>{filter="video";updateNav();render()};
async function logout(){try{await api("/api/logout","POST",{});showLogin()}catch(e){notice(e.message,true)}}
$("logout").onclick=$("mobile-logout").onclick=logout;
$("login-form").onsubmit=async e=>{e.preventDefault();$("sign-in").disabled=true;$("login-error").textContent="";try{const s=await api("/api/login","POST",{username:$("username").value,password:$("password").value},false);csrf=s.csrf;$("password").value="";showApp(s.username)}catch(e){$("login-error").textContent=e.message}finally{$("sign-in").disabled=false}};
(async()=>{try{const s=await api("/api/session");if(s.authenticated){csrf=s.csrf;showApp(s.username)}else showLogin()}catch(e){showLogin();$("login-error").textContent=e.message}})();
