"use strict";
// Run against a new server and a fresh browser context. No persisted profile or external feed.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");
const {createInterface} = require("node:readline");
const {chromium} = require("playwright");
const repo = path.resolve(__dirname, "..");
const data = path.join(repo, "holidaydesk", "data");

async function startServer() {
  const proc = spawn(process.env.PYTHON || "python", ["-m", "holidaydesk", "serve", "--port", "0"], {
    cwd: repo, stdio: ["ignore", "pipe", "pipe"], windowsHide: true, env:{...process.env, PYTHONIOENCODING:"utf-8"}
  });
  let log = "";
  proc.stderr.on("data", b => {log += b.toString().slice(0,1000);});
  try {
    const url = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error("Timed out waiting for local desk: "+log)), 15000);
      const lines=createInterface({input:proc.stdout});
      const done=(fn,val)=>{clearTimeout(timeout);lines.close();fn(val);};
      lines.on("line", line => {const m=line.match(/http:\/\/127\.0\.0\.1:\d+\//);if(m)done(resolve,m[0]);});
      proc.once("error", e => done(reject,e));
      proc.once("exit", code => done(reject,Error("Desk exited "+code+": "+log)));
    });
    return {proc,url};
  } catch(e) {proc.kill();throw e;}
}

async function bytes(downloadPromise, action) {
  const [download] = await Promise.all([downloadPromise, action()]);
  assert.equal(await download.failure(),null);
  return fs.readFile(await download.path());
}

(async()=>{
  const {proc,url}=await startServer();
  let browser;
  try {
    browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{channel:"chrome"});
    const context=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
    const p=await context.newPage(),jsErrors=[],consoleErrors=[],badResponses=[];
    p.on("pageerror",e=>jsErrors.push(e.message));p.on("console",m=>{if(m.type()==="error")consoleErrors.push(m.text());});
    p.on("response",r=>{if(r.status()>=400)badResponses.push([r.status(),new URL(r.url()).pathname]);});
    p.on("dialog",d=>d.accept());
    p.setDefaultTimeout(10000);
    const L=s=>p.locator(s),click=s=>L(s).click(),fill=(s,x)=>L(s).fill(x),select=(s,x)=>L(s).selectOption(x);
    const msg=t=>p.waitForFunction(t=>document.getElementById("feedback").textContent.includes(t),t);
    const formMsg=t=>p.waitForFunction(t=>!document.getElementById("form-error").hidden&&document.getElementById("form-error").textContent.toLowerCase().includes(t),t);
    const reviewRows=()=>L("#board-rows tr").count();
    const uploadSession=async packet=>{
      await click("#tab-workspace");
      await L("#session-file").setInputFiles({name:"round-trip.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(packet))});
    };
    await p.goto(url);
    await L("#board-rows button").first().waitFor();
    assert((await reviewRows())>=5);
    assert(await L("#sample-label").isVisible());
    assert.match(await L("#evidence-sheet").innerText(),/Harbor Link/);
    if(process.env.HSD_QA_SCREENSHOT)await p.screenshot({path:process.env.HSD_QA_SCREENSHOT});
    await select("#status-filter","outside");assert((await reviewRows())>0);
    for(const x of await L("#board-rows .pill").allTextContents())assert.equal(x,"Outside coverage");
    await select("#status-filter","");await select("#route-filter","N7");await click("#board-rows button");
    assert.match(await L("#evidence-sheet").innerText(),/25:10/);
    await click("#trace summary");assert.match(await L("#trace pre").innerText(),/stop_times/);
    await select("#route-filter","");
    console.log("ok - live demo, finding filters, extended service day and source evidence");

    await click("#tab-workspace");await L("#feed-file").setInputFiles(path.join(data,"demo.zip"));
    await msg("Add the first");assert.equal(await reviewRows(),0);assert(!(await L("#sample-label").isVisible()));
    await click("#new-notice");await fill("#notice-id","QA-1");await fill("#notice-date","2026-12-25");
    await fill("#notice-source","Local operator QA circular §1");await select("#scope-type","some");await fill("#notice-routes","H1");
    await click("#submit-notice");await msg("Notice saved");assert((await reviewRows())>0);
    assert.match(await L("#evidence-sheet").innerText(),/Mismatch/);
    await click("#tab-notices");await L("#notice-list button").filter({hasText:"Edit"}).click();
    await select("#notice-kind","reference");await fill("#reference-date","2026-12-20");await click("#submit-notice");
    await msg("Notice saved");assert.match(await L("#evidence-sheet").innerText(),/Reference · 2026-12-20/);
    await click("#tab-notices");await click("#new-notice");await fill("#notice-id","QA-1");await fill("#notice-date","2026-12-24");
    await fill("#notice-source","QA circular §2 <literal>");await select("#scope-type","some");await fill("#notice-routes","N7");
    await select("#notice-kind","window");await fill("#start-time","24:00");await fill("#end-time","26:00");
    await click("#submit-notice");await formMsg("duplicate");
    await fill("#notice-id","QA-2");await click("#submit-notice");await msg("Notice saved");
    await click("#tab-notices");const rm=L("#notice-list article").filter({hasText:"QA-1"}).getByRole("button",{name:"Remove"});
    await rm.click();await msg("Notice removed");assert.equal(await L("#notice-list article").count(),1);
    await click("#tab-board");assert.equal(await reviewRows(),1);
    assert.match(await L("#evidence-sheet").innerText(),/<literal>/);
    console.log("ok - feed upload, three expectation kinds, notice CRUD, inline recovery");

    await click("#review-decision summary");await select("#decision-state","follow_up");await fill("#reviewer","Dispatch QA");
    await fill("#decision-note","Check the 25:10 origin against the notice.");await click("#save-decision");await msg("Decision saved");
    await select("#export-format","json");const report=JSON.parse(await bytes(p.waitForEvent("download"),()=>click("#download-report")));
    assert.equal(report.rows.length,1);const rowId=report.rows[0].id;
    assert.equal(report.decisions[rowId].state,"follow_up");assert.equal(report.decisions[rowId].audit_id,report.audit_id);
    await select("#export-format","csv");assert.match((await bytes(p.waitForEvent("download"),()=>click("#download-report"))).toString(),/evidence_json/);
    await select("#export-format","html");assert.match((await bytes(p.waitForEvent("download"),()=>click("#download-report"))).toString(),/Dispatch QA/);
    await click("#tab-workspace");const session=JSON.parse(await bytes(p.waitForEvent("download"),()=>click("#save-session")));
    assert.equal(session.version,1);assert.deepEqual(session.decisions,report.decisions);
    await click("#load-demo");await msg("example loaded");assert(await L("#sample-label").isVisible());
    await uploadSession(session);await msg("Session restored");assert.match(await L("#review-decision summary").innerText(),/Dispatch QA/);
    const altered=structuredClone(session);altered.notices[0].source+=" changed";
    await uploadSession(altered);await msg("do not match");assert.equal(await L("#total-rows").innerText(),"1");
    const wrong=structuredClone(session);wrong.decisions[rowId].state="misc";
    await uploadSession(wrong);await msg("decision is incomplete");assert.equal(await L("#total-rows").innerText(),"1");
    await L("#feed-file").setInputFiles({name:"broken.zip",mimeType:"application/zip",buffer:Buffer.from("not a zip")});await msg("Current workspace retained");
    await click("#tab-board");assert.match(await L("#review-decision summary").innerText(),/Dispatch QA/);
    await select("#export-format","json");const after=JSON.parse(await bytes(p.waitForEvent("download"),()=>click("#download-report")));
    assert.deepEqual(after,report);
    console.log("ok - named decision, HTML/CSV/JSON downloads, portable session, rollback after stale session and malformed ZIP");

    await click("#tab-workspace");await click("#load-demo");await msg("example loaded");
    await p.setViewportSize({width:375,height:800});
    for(const tab of ["board","notices","workspace"]){
      await click("#tab-"+tab);
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),"mobile overflow: "+tab);
    }
    assert.deepEqual(jsErrors,[]);
    assert.deepEqual(badResponses,[[400,"/api/audit"],[400,"/api/inspect"]]);
    assert(consoleErrors.every(x=>/Failed to load resource.*400/.test(x)),"Unexpected console errors: "+JSON.stringify(consoleErrors));
    console.log("ok - phone-width layout, expected 400s only, no JS errors");
  } finally {if(browser)await browser.close();proc.kill();}
})().catch(e=>{console.error(e);process.exitCode=1;});
