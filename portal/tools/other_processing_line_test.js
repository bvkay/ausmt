"use strict";
// Survey-drawer "Other processing" line driver. Boots the REAL portal modules in jsdom against a
// synthetic MANIFEST and asserts:
//   * a survey with manifest other_processing rows gets ONE line, "Other processing on the survey
//     page", linking to /surveys/<slug>#other-processing, inside the drawer openSurvey renders;
//   * a survey with no rows, a row for another survey, a manifest with no other_processing key and a
//     manifest still in flight all render no line;
//   * a hostile slug is escaped in the emitted markup (no live element, no attribute break-out);
//   * opening the survey drawer while the manifest is still to come requests manifest.json once and
//     nothing else, renders no line until it lands, and the re-render on landing carries the line.
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const { JSDOM } = require("jsdom");

const PORTAL = path.resolve(__dirname, "..");
const SRC = path.join(PORTAL, "src");

const stub = () => new Proxy(function () {}, {
  get: (t, p) => { if (p === "then") return undefined; if (p === Symbol.iterator) return function* () {}; return stub(); },
  apply: () => stub(), construct: () => stub(),
});

const html = fs.readFileSync(path.join(PORTAL, "index.html"), "utf8");
const dom = new JSDOM(html, { url: "http://localhost/", runScripts: "outside-only", pretendToBeVisual: true });
const win = dom.window;
win.L = stub(); win.JSZip = stub();
win.AUSMT_CONFIG = { short_name: "AusMT" };
const requested = [];
let served = null;   // what a manifest.json request answers with; anything else answers 404
win.fetch = (u) => {
  requested.push(String(u));
  if (/(^|\/)manifest\.json$/.test(String(u)) && served) return Promise.resolve({ ok: true, json: () => Promise.resolve(served) });
  return Promise.resolve({ ok: false });
};

const MODULES = ["contract", "security", "state", "data", "plots", "mapattrib", "map", "filters", "drawer"];
let code = MODULES.map(f => fs.readFileSync(path.join(SRC, f + ".js"), "utf8")).join("\n");
// main.js is not booted here; its manifestLanded re-renders the open drawer, and this stand-in does
// exactly that and counts the calls.
code += "\nlet __landed=0;function manifestLanded(){__landed++;rehydrateOpenDrawer();}";
code += "\nwindow.__api={setManifest:(m)=>{MANIFEST=m;},setHydr:(k,v)=>{HYDR[k]=v;}," +
  "setSmeta:(o)=>{SMETA=o;},line:(slug)=>surveyOtherProcessingLine(slug),open:(sv)=>openSurvey(sv)," +
  "landed:()=>__landed,ready:()=>MANIFEST_READY};";
vm.runInContext(code, dom.getInternalVMContext());

function die(msg) { console.error("OTHER PROCESSING LINE FAILED: " + msg); process.exit(1); }
function ok(cond, msg) { if (!cond) die(msg); }

const A = win.__api;
const TEXT = "Other processing on the survey page";
const row = (slug, id) => ({ survey: "Survey " + slug, slug, id, label: "Set " + id, format: "edi-zip",
  url: "bundles/" + slug + "-processing-" + id + "-edi.zip", size: 100, sha256: "0".repeat(64),
  tier: "repo", license: "CC-BY-4.0", canon_license: "CC-BY-4.0", custodian: "Example", n_stations: 2 });

function anchors(markup) {
  const holder = win.document.createElement("div");
  holder.innerHTML = markup;
  return [...holder.querySelectorAll("a")].filter(a => a.textContent.indexOf(TEXT) >= 0);
}

// --- a survey with two sets: exactly one line, to the survey page's section --------------------
A.setManifest({ files: [], bundles: [], other_processing: [row("demo", "one"), row("demo", "two")] });
let found = anchors(A.line("demo"));
ok(found.length === 1, "a survey with sets must render exactly one line, got " + found.length);
ok(found[0].getAttribute("href") === "/surveys/demo#other-processing",
  "the line must link to /surveys/<slug>#other-processing, got " + found[0].getAttribute("href"));

(async () => {
// --- inside the drawer the portal actually renders, opened before the manifest has landed -------
A.setSmeta({ Demo: { slug: "demo", org: "Org" }, Plain: { slug: "plain", org: "Org" } });
served = { files: [], bundles: [], other_processing: [row("demo", "one"), row("demo", "two")] };
A.setManifest(undefined);
A.setHydr("manifest", "pending");
const before = requested.length;
A.open("Demo");
const opened = requested.slice(before);
ok(opened.length === 1 && /(^|\/)manifest\.json$/.test(opened[0]),
  "opening the survey drawer must request the manifest once and nothing else, got " + JSON.stringify(opened));
ok(anchors(win.document.getElementById("drawer").innerHTML).length === 0,
  "the line must not render before the manifest lands");
await A.ready();
ok(A.landed() === 1, "the landed manifest must re-render the drawer once, got " + A.landed());
found = anchors(win.document.getElementById("drawer").innerHTML);
ok(found.length === 1, "the survey drawer must carry the line once the manifest lands, got " + found.length);
ok(found[0].getAttribute("href") === "/surveys/demo#other-processing", "drawer line href");
ok(requested.length === before + 1, "the re-render must request nothing, got " + JSON.stringify(requested.slice(before)));
A.open("Plain");
ok(requested.length === before + 1, "a second drawer must not request the manifest again");
ok(anchors(win.document.getElementById("drawer").innerHTML).length === 0,
  "a survey with no set must not carry the line in its drawer");

// --- no line where there is no row for this survey ---------------------------------------------
A.setManifest({ files: [], bundles: [], other_processing: [] });
ok(A.line("demo") === "", "no rows must render no line");
A.setManifest({ files: [], bundles: [], other_processing: [row("other", "one")] });
ok(A.line("demo") === "", "a row for another survey must not render a line here");
A.setManifest({ files: [], bundles: [], other_processing: [Object.assign(row("other", "one"), { survey: "demo" })] });
ok(A.line("demo") === "", "a row is matched by its slug, never by its survey name");
A.setManifest({ files: [], bundles: [] });
ok(A.line("demo") === "", "a manifest with no other_processing list must render no line");
A.setManifest(null);
ok(A.line("demo") === "", "an absent manifest must render no line");
A.setManifest({ files: [], bundles: [], other_processing: [row("demo", "one")] });
A.setHydr("manifest", "pending");
ok(A.line("demo") === "", "no line may render while the manifest is in flight");
A.setHydr("manifest", "ready");
ok(A.line("") === "" && A.line(undefined) === "", "a survey with no slug must render no line");

// --- a hostile slug is escaped -------------------------------------------------------------------
const hostile = 'x"><img src=x onerror=alert(1)>';
A.setManifest({ files: [], bundles: [], other_processing: [row(hostile, "one")] });
const ht = A.line(hostile);
ok(ht.length > 0, "expected a line for the hostile-slug row");
const holder = win.document.createElement("div");
holder.innerHTML = ht;
ok(holder.querySelector("img") === null, "hostile slug produced a LIVE <img>");
ok(holder.querySelector("[onerror]") === null, "hostile slug produced a live onerror handler");
ok(ht.indexOf("<img") < 0, "raw <img markup leaked into the line");

console.log("OTHER PROCESSING LINE OK");
})().catch(e => die(String(e && e.stack || e)));
