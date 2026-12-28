/*
 * DocuWaves help window: the documentation inside your own application.
 *
 *   <script src="https://docs.example.com/help.js" data-project="handbook" async></script>
 *
 * A round "?" button in the corner opens the documentation in a window at
 * the side of the page; the application underneath stays usable. Any element
 * can open one page of it:
 *
 *   <a href="#" data-docuwaves-help="installing">How do I install this?</a>
 *   <button data-docuwaves-help="installing#on-a-server">?</button>
 *
 * Attributes on the script tag:
 *   data-project   the project's slug (needed)
 *   data-page      the page the button opens (otherwise the project's start)
 *   data-lang      a language code, on a site with several languages
 *   data-version   a documentation version of that project
 *   data-label     what the button and the window are called
 *   data-accent    a CSS colour for the button
 *   data-side      "left" puts both on the left
 *   data-button    "off" leaves the button out
 *
 * From a script: DocuWavesHelp.open("installing"), DocuWavesHelp.close().
 *
 * Built like widget.js next to it: plain JavaScript with an address that
 * stays the same, drawn inside a shadow root so that neither side's CSS
 * reaches the other. The documentation is in a frame (`?embed=help`), so
 * it can't read the application and the application can't read it; the one
 * thing that comes out is the Escape key.
 */
(function () {
  "use strict";
  var script = document.currentScript;
  if (!script || !script.src) return;
  var base = new URL(script.src).origin;
  var opt = function (name, fallback) {
    var v = script.getAttribute("data-" + name);
    return v === null || v === "" ? fallback : v;
  };
  var project = opt("project", "");
  if (!project) {
    console.warn("DocuWaves help: the script tag needs data-project.");
    return;
  }
  var lang = opt("lang", "");
  var version = opt("version", "");
  var german = (lang || document.documentElement.lang || navigator.language || "").toLowerCase().indexOf("de") === 0;
  var label = opt("label", german ? "Hilfe" : "Help");
  var side = opt("side", "right") === "left" ? "left" : "right";

  var css =
    ":host{all:initial}" +
    "*{box-sizing:border-box;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}" +
    "button{cursor:pointer}button:focus-visible{outline:2px solid var(--a);outline-offset:2px}" +
    ".open{position:fixed;bottom:20px;SIDE:20px;z-index:2147483645;width:48px;height:48px;border:0;border-radius:50%;background:var(--a);color:#fff;font-size:22px;font-weight:700;box-shadow:0 6px 20px rgba(0,0,0,.25)}" +
    ".win{position:fixed;top:12px;bottom:12px;SIDE:12px;z-index:2147483646;width:min(440px,calc(100vw - 24px));display:flex;flex-direction:column;background:#fff;color:#101828;border-radius:14px;box-shadow:0 20px 50px rgba(0,0,0,.35);overflow:hidden}" +
    ".head{display:flex;align-items:center;padding:8px 8px 8px 16px;font-weight:600;font-size:15px}" +
    ".head span{flex:1}.x{border:0;background:none;color:inherit;font-size:20px;line-height:1;width:36px;height:36px;border-radius:8px}.x:hover{background:rgba(127,127,127,.18)}" +
    "iframe{flex:1;width:100%;border:0;border-top:1px solid rgba(127,127,127,.3)}" +
    "[hidden]{display:none!important}" +
    "@media (prefers-color-scheme:dark){.win{background:#101828;color:#f2f4f7}}";

  var host = document.createElement("span");
  host.className = "docuwaves-help";
  host.style.setProperty("--a", opt("accent", "#2563eb"));
  var root = host.attachShadow({ mode: "open" });
  var style = document.createElement("style");
  style.textContent = css.replace(/SIDE/g, side);
  root.appendChild(style);

  var button = null, win = null, frame = null, back = null;

  if (opt("button", "on") !== "off") {
    button = document.createElement("button");
    button.type = "button";
    button.className = "open";
    button.textContent = "?";
    button.title = label;
    button.setAttribute("aria-label", label);
    button.addEventListener("click", function () { open(opt("page", "")); });
    root.appendChild(button);
  }

  function address(page) {
    var parts = String(page || "").split("#");
    return base +
      (lang ? "/" + encodeURIComponent(lang) : "") +
      "/p/" + encodeURIComponent(project) +
      (version ? "/" + encodeURIComponent(version) : "") +
      (parts[0] ? "/pages/" + encodeURIComponent(parts[0]) : "") +
      "?embed=help" +
      (parts[1] ? "#" + encodeURIComponent(parts[1]) : "");
  }

  function build() {
    win = document.createElement("div");
    win.className = "win";
    // Not modal: reading the instructions and following them happen at the
    // same time.
    win.setAttribute("role", "dialog");
    win.setAttribute("aria-label", label);
    var head = document.createElement("div");
    head.className = "head";
    var name = document.createElement("span");
    name.textContent = label;
    var x = document.createElement("button");
    x.type = "button";
    x.className = "x";
    x.textContent = "×";
    x.setAttribute("aria-label", german ? "Schließen" : "Close");
    x.addEventListener("click", close);
    head.appendChild(name);
    head.appendChild(x);
    frame = document.createElement("iframe");
    frame.title = label;
    win.appendChild(head);
    win.appendChild(frame);
    win.hidden = true;
    root.appendChild(win);
  }

  function open(page) {
    if (!win) build();
    var next = address(page);
    // The same page again: keep the place the reader had got to.
    if (frame.getAttribute("src") !== next) frame.src = next;
    if (win.hidden) back = document.activeElement === host ? button : document.activeElement;
    win.hidden = false;
    if (button) button.hidden = true;
    win.querySelector(".x").focus();
  }

  function close() {
    if (!win || win.hidden) return;
    win.hidden = true;
    if (button) button.hidden = false;
    if (back && back.focus) back.focus();
  }

  document.addEventListener("click", function (e) {
    var t = e.target && e.target.closest ? e.target.closest("[data-docuwaves-help]") : null;
    if (!t) return;
    e.preventDefault();
    open(t.getAttribute("data-docuwaves-help"));
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") close();
  });
  window.addEventListener("message", function (e) {
    if (frame && e.source === frame.contentWindow && e.data === "docuwaves:close") close();
  });

  // The script can run before there is a body.
  if (document.body) document.body.appendChild(host);
  else document.addEventListener("DOMContentLoaded", function () { document.body.appendChild(host); });

  window.DocuWavesHelp = { open: open, close: close };
})();
