"use strict";
// Survey-drawer "Other processing" line driver. Boots the REAL portal modules in jsdom against a
// synthetic MANIFEST and asserts:
//   * a survey with manifest other_processing rows gets ONE line, "Other processing on the survey
//     page", linking to /surveys/<slug>#other-processing, inside the drawer openSurvey renders;
//   * a survey with no rows, a row for another survey, a manifest with no other_processing key and a
//     manifest still in flight all render no line;
//   * a hostile slug is escaped in the emitted markup (no live element, no attribute break-out);
//   * opening the survey drawer requests nothing beyond what it requested before (manifest.json).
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
win.fetch = (u) => { requested.push(String(u)); return Promise.resolve({ ok: false }); };

const MODULES = ["contract", "security", "state", "data", "plots", "mapattrib", "map", "filters", "drawer"];
let code = MODULES.map(f => fs.readFileSync(path.join(SRC, f + ".js"), "utf8")).join("\n");
code += "\nwindow.__api={setManifest:(m)=>{MANIFEST=m;},setHydr:(k,v)=>{HYDR[k]=v;}," +
  "setSmeta:(o)=>{SMETA=o;},line:(slug)=>surveyOtherProcessingLine(slug),open:(sv)=>openSurvey(sv)};";
vm.runInContext(code, dom.getInternalVMContext());

function die(msg) { console.error("OTHER PROCESSING LINE FAILED: " + msg); process.exit(1); }
function ok(cond, msg) { if (!cond) die(msg); }

const A = win.__api;
const TEXT = "Other processing on the survey page";
const row = (survey, id) => ({ survey, id, label: "Set " + id, format: "edi",
  url: "bundles/" + survey + "-processing-" + id + "-edi.zip", size: 100, sha256: "0".repeat(64), stations: 2 });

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

// --- inside the drawer the portal actually renders ----------------------------------------------
A.setSmeta({ Demo: { slug: "demo", org: "Org" }, Plain: { slug: "plain", org: "Org" } });
const before = requested.length;
A.open("Demo");
const drawer = win.document.getElementById("drawer").innerHTML;
found = anchors(drawer);
ok(found.length === 1, "the survey drawer must carry the line once, got " + found.length);
ok(found[0].getAttribute("href") === "/surveys/demo#other-processing", "drawer line href");
ok(requested.slice(before).every(u => /(^|\/)manifest\.json$/.test(u)),
  "opening the survey drawer must request nothing beyond the manifest, got " + JSON.stringify(requested.slice(before)));
A.open("Plain");
ok(anchors(win.document.getElementById("drawer").innerHTML).length === 0,
  "a survey with no set must not carry the line in its drawer");

// --- no line where there is no row for this survey ---------------------------------------------
A.setManifest({ files: [], bundles: [], other_processing: [] });
ok(A.line("demo") === "", "no rows must render no line");
A.setManifest({ files: [], bundles: [], other_processing: [row("other", "one")] });
ok(A.line("demo") === "", "a row for another survey must not render a line here");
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
