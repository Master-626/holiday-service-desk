"use strict";
// Keep the archive and editable state in this tab only. A portable session is explicit.
const $ = id => document.getElementById(id);
const node = (tag, value, cls) => {
  const el = document.createElement(tag);
  if (value !== null && value !== undefined) el.textContent = String(value);
  if (cls) el.className = cls;
  return el;
};
const elid = (tag,id,value) => Object.assign(node(tag,value),{id});
const button = (label,fn,cls) => {const b=node("button",label,cls); b.type="button"; b.addEventListener("click",fn);return b;};
const option=(value,label)=>new Option(label,value);
const cap = (v,max=4000)=>typeof v==="string" && !!v.trim() && v.length<=max;
const plain = o=>o!==null && typeof o==="object" && !Array.isArray(o);
const findLabels={mismatch:"Mismatch",match:"Match",insufficient:"Insufficient",outside:"Outside coverage"};
const findIcons={mismatch:"≠",match:"✓",insufficient:"?",outside:"↗"};
const states={confirmed:"Reviewed",follow_up:"Follow up",dismissed:"Dismissed"};
const pages={board:["Holiday service review","Compare published notices with the service days in a GTFS feed."],notices:["Notice register","Record what the operator published, including the route scope and source."],workspace:["Review workspace","Open a feed, restore a review or take a portable copy with you."]};
const pageSize=50;
let state={feed_name:"",feed_base64:"",notices:[],decisions:{},result:{rows:[],routes:[]},sample:false};
let activeId=null,page=0,tab="board",busy=false,dirty=false,editing=-1;
let routeNames=new Map(),noticesById=new Map();
function say(s,error=false){const x=$("feedback");x.hidden=!s;x.classList.toggle("error",error);x.textContent=s||"";}
async function request(path,payload,raw=false){
  let r;
  try {r=await fetch("/api/"+path,payload===undefined?{cache:"no-store"}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),cache:"no-store"});}
  catch {throw Error("Could not reach the local workbench. Restart the server at the same address and retry. Your current tab has not been replaced.");}
  if(!r.ok){let message;try{message=(await r.json()).error;}catch{}throw Error(message||("The local server returned HTTP "+r.status+"."));}
  return raw?r.blob():r.json();
}
async function work(fn,form=false){
  if(busy)return;
  busy=true;document.body.setAttribute("aria-busy","true");say("");
  try{await fn();}
  catch(e){if(form){$("form-error").textContent=e.message;$("form-error").hidden=false;}else say(e.message+" Current workspace retained.",true);}
  finally{busy=false;document.body.removeAttribute("aria-busy");}
}
function unsaved(){return !dirty||confirm("Replace this review? Save a session first to keep changes not yet downloaded.");}
function dropDecisions(){return !Object.keys(state.decisions).length||confirm("Changing the notice register invalidates existing review decisions. Save a session first if you need the old record. Continue?");}
function switchTab(key){
  if(!Object.hasOwn(pages,key))key="board";
  tab=key;
  for(const k of Object.keys(pages)){
    $("view-"+k).hidden=k!==key;
    const b=$("tab-"+k);
    if(k===key)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  }
  [$("title").textContent,$("subtitle").textContent]=pages[key];
}
function go(key){switchTab(key);history.replaceState(null,"","#"+key);}
Object.keys(pages).forEach(k=>$("tab-"+k).onclick=()=>go(k));
document.querySelector(".brand").onclick=e=>{e.preventDefault();go("board");};
window.addEventListener("hashchange",()=>switchTab(location.hash.slice(1)));
$("change-inputs").onclick=()=>go("workspace");
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue="";}});
function expectation(n){
  if(!n)return "Unknown notice";
  if(n.kind==="reference")return "Same service as "+n.reference_date;
  if(n.kind==="window")return "First departures within "+n.start+"–"+n.end;
  return "No service";
}
async function compute(feed,notes){
  if(notes.length)return request("audit",{feed_base64:feed,notices:notes});
  const meta=await request("inspect",{feed_base64:feed});
  return {...meta,rows:[]};
}
function selectInitial(){activeId=(state.result.rows.find(r=>r.status==="mismatch")||state.result.rows[0]||{}).id||null;page=0;}
function commit(next,reset=true){
  state=next;
  routeNames=new Map(next.result.routes.map(r=>[r.id,r.name]));
  noticesById=new Map(next.notices.map(n=>[n.id,n]));
  if(reset){selectInitial();$("status-filter").value="";$("route-filter").value="";}
  render();
}
async function demo(initial=false){
  if(!initial&&!unsaved())return;
  const data=await request("demo");
  const result=await compute(data.feed_base64,data.notices);
  commit({...data,result,decisions:{},sample:true});dirty=false;
  if(!initial){go("board");say("Bundled example loaded.");}
}
$("load-demo").onclick=()=>work(()=>demo());
function b64(file){return new Promise((resolve,reject)=>{const fr=new FileReader();fr.onerror=()=>reject(Error("This file could not be read."));fr.onload=()=>resolve(String(fr.result).split(",")[1]);fr.readAsDataURL(file);});}
$("feed-file").onchange=async function(){
  const f=this.files[0];this.value="";if(!f||!unsaved())return;
  await work(async()=>{
    if(f.size>36*1024*1024)throw Error("Choose a feed ZIP of 36 MiB or less for the browser workbench.");
    const feed_base64=await b64(f);const result=await compute(feed_base64,[]);
    commit({feed_name:f.name,feed_base64,notices:[],decisions:{},result,sample:false});dirty=false;go("notices");say("Feed opened. Add the first published notice.");
  });
};
function validDecisions(ds,result){
  if(!plain(ds))throw Error("Invalid session decisions. Open an unmodified session file.");
  const ids=new Set(result.rows.map(r=>r.id)),clean=Object.create(null);
  for(const [k,v] of Object.entries(ds)){
    if(!ids.has(k)||!plain(v)||!result.audit_id||v.audit_id!==result.audit_id)throw Error("Saved decisions do not match this feed and notice register. Restore the original session.");
    if(!Object.hasOwn(states,v.state)||!cap(v.note)||!cap(v.reviewer))throw Error("A saved decision is incomplete. Restore the original session.");
    clean[k]={state:v.state,note:v.note.trim(),reviewer:v.reviewer.trim(),audit_id:v.audit_id};
  }
  return clean;
}
$("session-file").onchange=async function(){
  const f=this.files[0];this.value="";if(!f||!unsaved())return;
  await work(async()=>{
    if(f.size>50*1024*1024)throw Error("The session exceeds the 50 MiB browser limit.");
    let d;try{d=JSON.parse(await f.text());}catch{throw Error("Not a valid JSON session.");}
    if(!plain(d)||d.version!==1||!cap(d.feed_name,1000)||!cap(d.feed_base64,50*1024*1024)||!Array.isArray(d.notices))throw Error("Invalid session format. Use a version 1 workbench session, not an exported report.");
    const result=await compute(d.feed_base64,d.notices),decisions=validDecisions(d.decisions,result);
    commit({feed_name:d.feed_name,feed_base64:d.feed_base64,notices:d.notices,decisions,result,sample:false});dirty=false;go("board");say("Session restored. Saved decisions were checked against this audit.");
  });
};
function download(blob,name){const a=node("a");const url=URL.createObjectURL(blob);a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);}
$("save-session").onclick=()=>{if(busy||!state.feed_base64)return;const {feed_base64,feed_name,notices,decisions}=state;download(new Blob([JSON.stringify({version:1,feed_base64,feed_name,notices,decisions},null,2)],{type:"application/json"}),"holiday-service-session.json");dirty=false;say("Session download requested. Keep the file to resume this review.");};
$("download-report").onclick=()=>work(async()=>{const format=$("export-format").value;const data=await request("export",{feed_base64:state.feed_base64,notices:state.notices,decisions:state.decisions,format},true);download(data,"holiday-ledger."+format);say("Report download requested. Reports include all findings, not just the filtered view.");});
function render(){
  const {result,notices}=state;
  $("feed-name").textContent=state.feed_name||"No feed open";
  const cov=result.coverage;
  $("feed-meta").textContent=state.feed_name?result.routes.length+" routes · "+notices.length+" notices"+(cov?" · "+cov.start+" to "+cov.end:""):"Open a local ZIP or load the example.";
  $("sample-label").hidden=!state.sample;
  $("total-rows").textContent=result.rows.length;$("total-notices").textContent=notices.length;
  $("new-notice").disabled=!state.feed_base64;$("save-session").disabled=!state.feed_base64;
  $("download-report").disabled=!result.rows.length;
  const route=$("route-filter"),oldRoute=route.value;
  const routeIds=Array.from(new Set(result.rows.map(r=>r.route_id))).sort();
  route.replaceChildren(option("","All routes"),...routeIds.map(id=>option(id,id)));
  if(routeIds.includes(oldRoute))route.value=oldRoute;
  renderNotices();renderBoard();
}
function renderSummary(){
  const wrap=$("summary-strip"),total={mismatch:0,match:0,insufficient:0,outside:0};
  state.result.rows.forEach(r=>{if(Object.hasOwn(total,r.status))total[r.status]++;});
  const items=[];
  for(const k of Object.keys(total)){
    const b=button("",()=>{const f=$("status-filter");f.value=f.value===k?"":k;page=0;renderBoard();},"metric "+k);
    b.append(node("i",findIcons[k],"symbol"),node("strong",total[k]),node("span",findLabels[k]));
    b.setAttribute("aria-label","Filter "+findLabels[k]+": "+total[k]);b.setAttribute("aria-pressed",String($("status-filter").value===k));b.classList.toggle("selected",$("status-filter").value===k);items.push(b);
  }
  wrap.replaceChildren(...items);
}
function renderBoard(){
  renderSummary();
  const status=$("status-filter").value,route=$("route-filter").value;
  const filtered=state.result.rows.filter(r=>(!route||r.route_id===route)&&(!status||(status==="unreviewed"?!state.decisions[r.id]:r.status===status)));
  const pageCount=Math.max(1,Math.ceil(filtered.length/pageSize));page=Math.max(0,Math.min(page,pageCount-1));
  const start=page*pageSize,visible=filtered.slice(start,start+pageSize);
  if(!visible.some(r=>r.id===activeId))activeId=visible[0]?.id||null;
  const frag=document.createDocumentFragment();
  for(const r of visible){
    const tr=node("tr");tr.classList.toggle("active",r.id===activeId);
    const select=()=>{if(activeId!==r.id){activeId=r.id;for(const row of $("board-rows").rows){const chosen=row.querySelector("button").dataset.rowId===r.id;row.classList.toggle("active",chosen);row.querySelector("button").setAttribute("aria-pressed",String(chosen));}renderEvidence(r);}};
    const c=node("td"),b=button("",select,"route-button");
    b.setAttribute("aria-label","Inspect "+r.route_id+", "+r.date+", direction "+r.direction+", "+r.notice_id);b.setAttribute("aria-pressed",String(r.id===activeId));b.dataset.rowId=r.id;
    b.append(node("span",r.route_id,"route-token"),node("small",r.notice_id));c.append(b);
    const sx=node("td");sx.append(node("span",findLabels[r.status]||r.status,"pill "+r.status));
    if(state.decisions[r.id])sx.append(node("span",states[state.decisions[r.id].state],"review-label"));
    tr.append(c,node("td",r.date,"day"),node("td",r.direction,"dir"),sx);tr.onclick=select;frag.append(tr);
  }
  $("board-rows").replaceChildren(frag);
  $("visible-count").textContent=filtered.length+" shown";
  const emp=$("board-empty");emp.hidden=!!visible.length;emp.textContent=state.notices.length?"No findings match these filters. Choose All findings or All routes.":"No findings yet. Add a published expectation in the notice register.";
  let pager=$("ledger-pages");if(!pager){pager=elid("div","ledger-pages");pager.className="pager";$("board-empty").after(pager);}
  pager.hidden=pageCount<=1;
  if(pageCount>1){const prev=button("Previous",()=>{page--;renderBoard();}),next=button("Next",()=>{page++;renderBoard();});prev.disabled=page===0;next.disabled=page===pageCount-1;pager.replaceChildren(prev,node("span","Page "+(page+1)+" of "+pageCount),next);}
  renderEvidence(visible.find(r=>r.id===activeId));
}
$("status-filter").onchange=$("route-filter").onchange=()=>{page=0;renderBoard();};
function fact(dl,k,v){const line=node("div");line.append(node("dt",k),node("dd",v));dl.append(line);}
function dayPanel(snapshot,label){
  const s=node("section",null,"snapshot");s.append(node("b",label));
  const run=node("div",null,"time-pair");
  const first=snapshot.first_departure,last=snapshot.last_departure;
  run.append(node("span",first||"—"),node("i","→"),node("span",last||"—"));
  s.append(run,node("small","First / last exact departure"));
  const blocks=snapshot.frequency_blocks||[];
  s.append(node("p",snapshot.scheduled_count+" scheduled"+(blocks.length?" · "+blocks.length+" frequency block"+(blocks.length===1?"":"s"):"")));
  return s;
}
function renderEvidence(r){
  const root=$("evidence-sheet"),head=node("div",null,"evidence-head");head.append(node("span","Evidence slip"),node("small",r?r.notice_id:"No selection"));root.replaceChildren(head);
  if(!r){root.append(node("p","Select a route finding to inspect the service day, calendar rules and review decision.","empty"));return;}
  const b=node("div",null,"evidence-body"),title=node("div",null,"evidence-title"),n=noticesById.get(r.notice_id),ev=r.evidence||{};
  title.append(node("span",r.route_id,"route-token"),node("h3",routeNames.get(r.route_id)||"Unknown route"));b.append(title,node("p",r.date+"  /  Direction "+r.direction,"evidence-meta"));
  const finding=node("div",null,"finding-box "+r.status);finding.append(node("span",findLabels[r.status],"pill "+r.status),node("p",r.summary));b.append(finding);
  const facts=node("dl",null,"facts");fact(facts,"Expectation",expectation(n));fact(facts,"Source",r.source);b.append(facts);
  if(ev.target){
    const board=node("div",null,"snapshots");
    board.append(dayPanel(ev.target,"Service day"+(ev.reference?" · "+ev.target.date:"")));
    if(ev.reference)board.append(dayPanel(ev.reference,"Reference · "+ev.reference.date));
    b.append(board);
    if(ev.target.frequency_blocks?.length){const f=ev.target.frequency_blocks[0];b.append(node("p","Frequency: "+f.start+"–"+f.end_exclusive+" (end excluded), every "+f.headway_secs+" s. "+(f.exact_times?"Exact times.":"Headway only; no exact departures inferred."),"trace-hint"));}
    if(ev.target.calendar?.length){const c=ev.target.calendar.find(c=>c.exception_type)||ev.target.calendar.find(c=>c.active)||ev.target.calendar[0];
      const anchor=c.calendar_dates_line?"calendar_dates.txt:"+c.calendar_dates_line:c.calendar_line?"calendar.txt:"+c.calendar_line:null;
      b.append(node("p",[c.service_id,c.resolution,anchor].filter(Boolean).join(" · "),"trace-hint"));}
  }
  const details=node("details",null,"trace");details.id="trace";details.append(node("summary","Inspect full source evidence"));details.ontoggle=()=>{if(details.open&&!details.querySelector("pre"))details.append(node("pre",JSON.stringify(ev,null,2)));};b.append(details);
  const d=state.decisions[r.id],review=node("details",null,"decision-block");review.id="review-decision";
  review.append(node("summary",d?"Decision: "+states[d.state]+" · "+d.reviewer:"Record review decision"));
  const form=node("form"),fields=node("div",null,"form-grid"),l1=node("label","Disposition"),st=elid("select","decision-state");
  Object.keys(states).forEach(k=>st.add(option(k,states[k])));st.value=d?.state||"follow_up";l1.append(st);
  const l2=node("label","Reviewer"),who=elid("input","reviewer");who.value=d?.reviewer||"";who.required=true;who.maxLength=4000;who.placeholder="Name or initials";l2.append(who);fields.append(l1,l2);
  const l3=node("label","Decision note"),note=elid("textarea","decision-note");note.rows=2;note.required=true;note.maxLength=4000;note.placeholder="Evidence checked or follow-up needed";note.value=d?.note||"";l3.append(note);
  const save=elid("button","save-decision","Save decision");save.className="primary";save.type="submit";
  form.append(fields,l3,save);form.onsubmit=e=>{e.preventDefault();if(busy)return;if(!cap(who.value)||!cap(note.value)){say("Enter both a reviewer and a non-empty decision note.",true);return;}state.decisions[r.id]={state:st.value,reviewer:who.value.trim(),note:note.value.trim(),audit_id:state.result.audit_id};dirty=true;renderBoard();say("Decision saved in this tab. Download a session to keep it.");};
  review.append(form);b.append(review);root.append(b);
}
function renderNotices(){
  const list=$("notice-list");list.replaceChildren();
  if(!state.notices.length){list.append(node("p","No operator notices recorded. Enter a service date, route scope and source to start the review.","empty"));return;}
  state.notices.forEach((n,i)=>{
    const item=node("article",null,"notice-item"),txt=node("div"),actions=node("div",null,"notice-actions");
    txt.append(node("h3",n.id+" · "+n.date),node("p",expectation(n)+"  /  "+(n.routes[0]==="*"?"All routes":n.routes.join(", ")),"notice-desc"),node("p",n.source,"notice-source"));
    actions.append(button("Edit",()=>openNotice(i)),button("Remove",()=>{if(busy||!confirm("Remove notice "+n.id+" from this register?")||!dropDecisions())return;work(async()=>{const notes=state.notices.filter((_,idx)=>idx!==i);await updateNotes(notes);say("Notice removed. The review ledger has been updated.");});}));
    item.append(txt,actions);list.append(item);
  });
}
function noticeFields(){
  const ref=$("notice-kind").value==="reference",win=$("notice-kind").value==="window",some=$("scope-type").value==="some";
  $("ref-option").hidden=!ref;$("reference-date").required=ref;$("window-option").hidden=!win;$("start-time").required=$("end-time").required=win;
  $("route-option").hidden=!some;$("notice-routes").required=some;
}
$("notice-kind").onchange=$("scope-type").onchange=noticeFields;
function openNotice(index=-1){
  if(busy||!state.feed_base64)return;
  editing=index;const n=state.notices[index]||{id:"",date:"",routes:["*"],source:"",kind:"suspended"};
  $("notice-form").reset();$("form-error").hidden=true;$("dialog-title").textContent=index<0?"Add notice":"Edit notice";
  $("notice-id").value=n.id;$("notice-date").value=n.date;$("notice-source").value=n.source;$("scope-type").value=n.routes[0]==="*"?"all":"some";
  $("notice-routes").value=n.routes[0]==="*"?"":n.routes.join("\n");$("route-hint").textContent="In this feed: "+state.result.routes.slice(0,20).map(x=>x.id).join(", ")+(state.result.routes.length>20?" …":"");
  $("notice-kind").value=n.kind;$("reference-date").value=n.reference_date||"";$("start-time").value=n.start||"";$("end-time").value=n.end||"";
  noticeFields();$("notice-dialog").showModal();$("notice-id").focus();
}
$("new-notice").onclick=()=>openNotice();$("close-notice").onclick=$("cancel-notice").onclick=()=>{if(!busy)$("notice-dialog").close();};
$("notice-dialog").oncancel=e=>{if(busy)e.preventDefault();};
async function updateNotes(notes){const result=await compute(state.feed_base64,notes);if(result.audit_id!==state.result.audit_id)state.decisions={};commit({...state,notices:notes,result});dirty=true;}
$("notice-form").onsubmit=e=>{
  e.preventDefault();
  if(busy||!dropDecisions())return;
  work(async()=>{
    $("form-error").hidden=true;
    const n={id:$("notice-id").value.trim(),date:$("notice-date").value,source:$("notice-source").value.trim(),kind:$("notice-kind").value,
      routes:$("scope-type").value==="all"?["*"]:$("notice-routes").value.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)};
    if(n.kind==="reference")n.reference_date=$("reference-date").value;
    if(n.kind==="window"){n.start=$("start-time").value.trim();n.end=$("end-time").value.trim();}
    const notes=state.notices.slice();if(editing<0)notes.push(n);else notes[editing]=n;
    await updateNotes(notes);$("notice-dialog").close();go("board");say("Notice saved and checked. The ledger uses the updated register.");
  },true);
};
switchTab(location.hash.slice(1));render();work(()=>demo(true));
