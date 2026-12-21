"""The upgrade card (MCP Apps) and the "x free requests left" line, hosted only.

MCP Apps (`io.modelcontextprotocol/ui`) lets a tool point at a `ui://` HTML
resource that the host renders in a sandboxed iframe. The SDK ships it as
`mcp.server.apps` (2.x). We use it for one thing: `show_upgrade`, a card with
the catknows mark and one button to Skool's plan picker. The refusal text asks
the AI to call it, and always carries the link as text too, because Claude
Code, Cursor and most clients have no Apps support.

The card has no external script, font, image or request: the logo is inline
SVG (the same mark as deploy/web/favicon.svg), styles and script are inline,
which the spec's default CSP allows. The button asks the host to open the link
(`ui/open-link`); if the host never answered `ui/initialize`, it stays a plain
link.

The same extension also appends the "x of 25 free requests left" line to a
tool's result. It goes in as one more text block: `structuredContent` and the
blocks the tool produced stay exactly as they were.
"""

from __future__ import annotations

import contextvars
from typing import Any, Callable

from . import quota

RESOURCE_URI = "ui://catknows/upgrade.html"

# One dict per tool call. The tools/call interceptor sets it, the tool (running
# in a worker thread with a copy of this context) writes into the same dict.
CALL: contextvars.ContextVar[dict | None] = contextvars.ContextVar("catknows_call", default=None)

# deploy/web/favicon.svg, verbatim (test_free_requests.py keeps them equal).
LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="186 56 128 128">
<rect x="186" y="56" width="128" height="128" rx="26" fill="#0F0E0C"/>
<path d="M250 108 C 250 132, 240 146, 226 146 C 214 146, 208 137, 208 128" fill="none" stroke="#F5F0EB" stroke-width="7" stroke-linecap="round"/>
<path d="M250 108 C 250 132, 260 146, 274 146 C 286 146, 292 137, 292 128" fill="none" stroke="#F5F0EB" stroke-width="7" stroke-linecap="round"/>
<path d="M250 104 C 243 96, 232 92, 226 99 C 219 106, 224 116, 250 132 C 276 116, 281 106, 274 99 C 268 92, 257 96, 250 104 Z" fill="#FF5C8A" transform="translate(250 112) scale(1.35) translate(-250 -112)"/>
</svg>
"""

CARD_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>catknows: free requests</title>
<style>
*{box-sizing:border-box;margin:0}
body{font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#F5F0EB;background:transparent}
.card{background:#0F0E0C;border:1px solid #2A2622;border-radius:14px;padding:18px 20px;max-width:460px;
display:flex;gap:16px;align-items:flex-start}
.logo{flex:0 0 56px;width:56px;height:56px}
.logo svg{width:56px;height:56px;display:block}
h1{font-size:1.05rem;line-height:1.35;margin-bottom:6px}
p{color:#CFC8C1;font-size:.92rem;margin-bottom:8px}
.btn{display:inline-block;margin-top:6px;padding:10px 16px;border-radius:9px;background:#FF5C8A;color:#0F0E0C;
font-weight:600;text-decoration:none}
.btn:hover{background:#ff7aa0}
.btn:focus-visible{outline:2px solid #F5F0EB;outline-offset:3px}
.small{font-size:.8rem;color:#9C948C;margin-top:10px}
</style></head><body>
<div class="card" id="card">
<div class="logo" aria-hidden="true">__LOGO__</div>
<div>
<h1 id="head">Get unlimited catknows with Premium on Skool</h1>
<p id="body">Premium in catknows, my Skool community, makes your requests unlimited (__PRICE__).
Use the same Skool account you connected to catknows.</p>
<a class="btn" id="go" href="__PLANS__" target="_blank" rel="noopener noreferrer">Get Premium on Skool</a>
<p class="small" id="when">Every Skool account gets __LIMIT__ free requests a month. Nothing gets deleted.</p>
</div></div>
<script>
(function(){
  var PLANS = "__PLANS__", seq = 0, waiting = {}, ready = false;
  function post(m){ try { window.parent.postMessage(m, "*"); } catch (e) {} }
  function request(method, params){
    return new Promise(function(resolve, reject){
      var id = ++seq; waiting[id] = {ok: resolve, no: reject};
      post({jsonrpc: "2.0", id: id, method: method, params: params || {}});
    });
  }
  function notify(method, params){ post({jsonrpc: "2.0", method: method, params: params || {}}); }
  function size(){
    var c = document.getElementById("card");
    notify("ui/notifications/size-changed", {width: Math.ceil(c.scrollWidth) + 2, height: Math.ceil(c.scrollHeight) + 2});
  }
  function fill(result){
    var s = result && result.structuredContent;
    if (!s) return;
    if (s.unlimited) {
      document.getElementById("head").textContent = "Your catknows has no request limit";
      document.getElementById("body").textContent = "Premium, VIP or founder: nothing to do here :)";
      document.getElementById("go").style.display = "none";
      document.getElementById("when").textContent = "";
    } else if (typeof s.used === "number" && typeof s.limit === "number") {
      document.getElementById("head").textContent = s.used >= s.limit
        ? "You've used your " + s.limit + " free catknows requests this month"
        : (s.limit - s.used) + " of " + s.limit + " free catknows requests left this month";
      if (s.resets_on_text) {
        document.getElementById("when").textContent =
          "Your free requests reset on " + s.resets_on_text + ". Nothing gets deleted.";
      }
    }
    size();
  }
  window.addEventListener("message", function(e){
    if (e.source !== window.parent) return;
    var m = e.data;
    if (!m || m.jsonrpc !== "2.0") return;
    if (m.id != null && !m.method && waiting[m.id]) {
      var w = waiting[m.id]; delete waiting[m.id];
      if (m.error) w.no(m.error); else w.ok(m.result);
    } else if (m.method === "ui/notifications/tool-result") {
      fill(m.params);
    } else if (m.method && m.id != null) {
      post({jsonrpc: "2.0", id: m.id, result: {}});
    }
  });
  document.getElementById("go").addEventListener("click", function(ev){
    if (!ready) return;
    ev.preventDefault();
    request("ui/open-link", {url: PLANS}).catch(function(){ window.open(PLANS, "_blank", "noopener"); });
  });
  request("ui/initialize", {
    appInfo: {name: "catknows-upgrade", version: "1"},
    appCapabilities: {},
    protocolVersion: "2026-01-26"
  }).then(function(){ ready = true; notify("ui/notifications/initialized", {}); size(); },
          function(){});
})();
</script>
</body></html>
"""


def card_html() -> str:
    return (CARD_HTML.replace("__LOGO__", LOGO_SVG.strip())
            .replace("__PLANS__", quota.PLANS_URL)
            .replace("__LIMIT__", str(quota.FREE_LIMIT))
            .replace("__PRICE__", quota.PRICE))


SHOW_UPGRADE_DOC = (
    "Show the catknows upgrade card (hosted only). Call it once when a catknows tool "
    "says the free requests for this month are used up, or when the person asks how to "
    "get unlimited requests. It reads nothing from Skool and costs no free request."
)


def extension(status: Callable[[], dict]):
    """The Apps extension with show_upgrade, plus the free-requests line. None without SDK support.

    ``status`` answers show_upgrade for the calling account (mcp_server knows who that is).
    """
    try:
        from mcp.server.apps import Apps
        from mcp.types import TextContent
    except ImportError:  # SDK without MCP Apps: text and link only
        return None

    class UpgradeApps(Apps):
        async def intercept_tool_call(self, params: Any, ctx: Any, call_next: Any) -> Any:
            token = CALL.set({})
            try:
                result = await call_next(ctx)
                line = (CALL.get() or {}).get("notice")
            finally:
                CALL.reset(token)
            content = getattr(result, "content", None)
            if line and isinstance(content, list) and not getattr(result, "is_error", False):
                result = result.model_copy(update={"content": [*content, TextContent(type="text", text=line)]})
            return result

    apps = UpgradeApps()

    @apps.tool(resource_uri=RESOURCE_URI, name="show_upgrade", title="Show the catknows upgrade card",
               description=SHOW_UPGRADE_DOC)
    def show_upgrade() -> dict[str, Any]:
        return status()

    apps.add_html_resource(RESOURCE_URI, card_html(), name="catknows upgrade card",
                           description="Card with a button to Premium in the catknows community", prefers_border=False)
    return apps
