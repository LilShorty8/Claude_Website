/*
 * Two Toned Web — site widget.
 * Drop-in script for a generated static site. Configure via a global before load:
 *
 *   <script>window.TTW = { businessId: "acme-hvac", apiBase: "https://api.example.com" };</script>
 *   <script src="https://api.example.com/widget.js" defer></script>
 *
 * It (1) takes over the site's contact form and posts real leads, (2) adds a
 * floating AI-receptionist chat, and (3) adds a "Book online" flow. No build
 * step, no dependencies.
 */
(function () {
  "use strict";
  var CFG = window.TTW || {};
  var API = (CFG.apiBase || "").replace(/\/+$/, "");
  var BIZ = CFG.businessId;
  if (!API || !BIZ) {
    console.warn("[TTW] widget not configured (need window.TTW.apiBase + businessId)");
    return;
  }

  // --- tiny helpers --------------------------------------------------------
  function api(path, body) {
    return fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); });
  }
  function el(tag, attrs, html) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (html != null) e.innerHTML = html;
    return e;
  }
  function sessionId() {
    var k = "ttw_sess_" + BIZ, v = localStorage.getItem(k);
    if (!v) {
      v = (window.crypto && crypto.randomUUID) ? crypto.randomUUID()
          : "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem(k, v);
    }
    return v;
  }

  // --- styles --------------------------------------------------------------
  var css = document.createElement("style");
  css.textContent = [
    ".ttw-fab{position:fixed;right:20px;bottom:20px;z-index:2147483000;display:flex;gap:10px}",
    ".ttw-fab button{border:none;cursor:pointer;border-radius:99px;padding:13px 18px;font:600 15px/1 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;box-shadow:0 6px 22px rgba(0,0,0,.22)}",
    ".ttw-chat-btn{background:#1e3a8a;color:#fff}.ttw-book-btn{background:#fff;color:#1e3a8a}",
    ".ttw-panel{position:fixed;right:20px;bottom:84px;width:360px;max-width:calc(100vw - 40px);height:520px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 48px rgba(0,0,0,.28);z-index:2147483000;display:none;flex-direction:column;overflow:hidden;font:15px/1.45 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0f172a}",
    ".ttw-panel.open{display:flex}",
    ".ttw-hd{background:#1e3a8a;color:#fff;padding:14px 16px;display:flex;justify-content:space-between;align-items:center}",
    ".ttw-hd b{font-size:.98rem}.ttw-hd small{opacity:.8;display:block;font-weight:400;font-size:.78rem}",
    ".ttw-hd .x{background:none;border:none;color:#fff;font-size:1.3rem;cursor:pointer;line-height:1}",
    ".ttw-body{flex:1;overflow-y:auto;padding:16px;background:#f8fafc}",
    ".ttw-msg{max-width:82%;padding:9px 13px;border-radius:14px;margin-bottom:10px;white-space:pre-wrap}",
    ".ttw-msg.bot{background:#fff;border:1px solid #e2e8f0;border-bottom-left-radius:4px}",
    ".ttw-msg.me{background:#1e3a8a;color:#fff;margin-left:auto;border-bottom-right-radius:4px}",
    ".ttw-foot{border-top:1px solid #e2e8f0;padding:10px;display:flex;gap:8px;background:#fff}",
    ".ttw-foot input{flex:1;border:1px solid #cbd5e1;border-radius:10px;padding:10px;font:inherit}",
    ".ttw-foot button{border:none;background:#1e3a8a;color:#fff;border-radius:10px;padding:0 15px;cursor:pointer;font-weight:600}",
    ".ttw-slots{display:grid;grid-template-columns:1fr 1fr;gap:8px}",
    ".ttw-slots button{border:1px solid #cbd5e1;background:#fff;border-radius:10px;padding:9px;cursor:pointer;font:inherit;text-align:left}",
    ".ttw-slots button.sel{background:#1e3a8a;color:#fff;border-color:#1e3a8a}",
    ".ttw-field{margin-bottom:10px}.ttw-field label{display:block;font-size:.78rem;font-weight:600;color:#64748b;margin-bottom:4px}",
    ".ttw-field input{width:100%;border:1px solid #cbd5e1;border-radius:10px;padding:9px;font:inherit}",
    ".ttw-primary{width:100%;border:none;background:#1e3a8a;color:#fff;border-radius:10px;padding:12px;cursor:pointer;font-weight:600;font-size:1rem}",
    ".ttw-note{font-size:.82rem;color:#16a34a;margin-top:8px}",
    "@media(prefers-reduced-motion:reduce){.ttw-panel{transition:none}}",
  ].join("");
  document.head.appendChild(css);

  // ======================================================================= //
  //  1) Contact-form takeover                                               //
  // ======================================================================= //
  function wireForms() {
    // Prefer an explicit hook, but Claude names the form freely per site, so
    // fall back to ANY form that has a phone/tel field — that's a contact form.
    var forms = [].slice.call(
      document.querySelectorAll("#serviceForm, form[data-ttw-lead]")
    );
    if (!forms.length) {
      [].slice.call(document.querySelectorAll("form")).forEach(function (f) {
        if (f.querySelector('input[type="tel"], [name="phone"], [name="tel"], [name*="phone" i]')) {
          forms.push(f);
        }
      });
    }
    forms.forEach(function (form) {
      if (form.__ttwWired) return;
      form.__ttwWired = true;
      // Capture phase + stopImmediatePropagation neutralizes the site's inline
      // "no backend" handler so ours is the only one that runs.
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        e.stopImmediatePropagation();
        submitLeadForm(form);
      }, true);
    });
  }

  function fieldVal(form, names) {
    for (var i = 0; i < names.length; i++) {
      var f = form.querySelector('[name="' + names[i] + '"]');
      if (f && f.value.trim()) return f.value.trim();
    }
    return "";
  }

  function submitLeadForm(form) {
    var payload = {
      business_id: BIZ,
      name: fieldVal(form, ["name", "fullname", "your-name"]),
      phone: fieldVal(form, ["phone", "tel", "phone-number"]),
      email: fieldVal(form, ["email", "e-mail"]),
      detail: fieldVal(form, ["detail", "details", "message", "notes", "comments"]),
      source: "form",
    };
    var btn = form.querySelector('button[type="submit"], button:not([type])');
    var orig = btn ? btn.textContent : "";
    if (btn) { btn.disabled = true; btn.textContent = "Sending…"; }
    var msg = form.querySelector("#formMsg, .form-msg");
    api("/api/v1/leads", payload).then(function (res) {
      if (res.ok && res.j.ok) {
        var first = (payload.name || "there").split(" ")[0];
        if (msg) { msg.textContent = "Thanks, " + first + "! Your request is in — the team will call you back shortly."; msg.classList.add("show"); }
        if (btn) btn.textContent = "Request sent ✓";
        form.reset();
      } else {
        if (msg) { msg.textContent = (res.j && res.j.detail) || "Something went wrong — please call us instead."; msg.classList.add("show"); }
        if (btn) { btn.disabled = false; btn.textContent = orig; }
      }
    }).catch(function () {
      if (msg) { msg.textContent = "Network error — please call us instead."; msg.classList.add("show"); }
      if (btn) { btn.disabled = false; btn.textContent = orig; }
    });
  }

  // ======================================================================= //
  //  2) Chat receptionist  +  3) Booking                                    //
  // ======================================================================= //
  var panel, body, mode = "chat";

  function buildUI() {
    var fab = el("div", { class: "ttw-fab" });
    var chatBtn = el("button", { class: "ttw-chat-btn", "aria-label": "Chat with us" }, "💬 Chat");
    var bookBtn = el("button", { class: "ttw-book-btn" }, "Book online");
    fab.appendChild(chatBtn); fab.appendChild(bookBtn);
    document.body.appendChild(fab);

    panel = el("div", { class: "ttw-panel", role: "dialog", "aria-label": "Chat" });
    panel.innerHTML =
      '<div class="ttw-hd"><div><b class="ttw-title">Chat with us</b>' +
      '<small class="ttw-sub">Ask a question or leave your number</small></div>' +
      '<button class="x" aria-label="Close">×</button></div>' +
      '<div class="ttw-body"></div>';
    document.body.appendChild(panel);
    body = panel.querySelector(".ttw-body");

    panel.querySelector(".x").addEventListener("click", function () { panel.classList.remove("open"); });
    chatBtn.addEventListener("click", function () { mode = "chat"; openChat(); });
    bookBtn.addEventListener("click", function () { mode = "book"; openBooking(); });
  }

  // ---- chat ----
  function openChat() {
    panel.querySelector(".ttw-title").textContent = "Chat with us";
    panel.querySelector(".ttw-sub").textContent = "Ask a question or leave your number";
    body.innerHTML = "";
    // restore footer input
    var existingFoot = panel.querySelector(".ttw-foot");
    if (existingFoot) existingFoot.remove();
    var foot = el("div", { class: "ttw-foot" });
    var input = el("input", { placeholder: "Type your message…", "aria-label": "Message" });
    var send = el("button", {}, "Send");
    foot.appendChild(input); foot.appendChild(send);
    panel.appendChild(foot);
    panel.classList.add("open");

    if (!body.__greeted) {
      addMsg("bot", "Hi! 👋 How can we help with your heating or cooling today? If you leave your name and number, we'll call you right back.");
      body.__greeted = true;
    }
    function doSend() {
      var text = input.value.trim();
      if (!text) return;
      addMsg("me", text); input.value = ""; send.disabled = true;
      var typing = addMsg("bot", "…");
      api("/api/v1/chat", { business_id: BIZ, session_id: sessionId(), message: text })
        .then(function (res) {
          typing.textContent = (res.ok && res.j.reply) ? res.j.reply
            : "Sorry — please call us and we'll help right away.";
        }).catch(function () { typing.textContent = "Network hiccup — please call us."; })
        .finally(function () { send.disabled = false; input.focus(); });
    }
    send.addEventListener("click", doSend);
    input.addEventListener("keydown", function (e) { if (e.key === "Enter") doSend(); });
    input.focus();
  }

  function addMsg(who, text) {
    var m = el("div", { class: "ttw-msg " + who }, "");
    m.textContent = text;
    body.appendChild(m);
    body.scrollTop = body.scrollHeight;
    return m;
  }

  // ---- booking ----
  var selectedSlot = null;
  function openBooking() {
    panel.querySelector(".ttw-title").textContent = "Book a visit";
    panel.querySelector(".ttw-sub").textContent = "Pick a time that works for you";
    var foot = panel.querySelector(".ttw-foot");
    if (foot) foot.remove();
    body.innerHTML = '<p style="color:#64748b;margin:0 0 12px">Loading available times…</p>';
    panel.classList.add("open");
    selectedSlot = null;

    fetch(API + "/api/v1/bookings/slots?business_id=" + encodeURIComponent(BIZ))
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var slots = (j && j.slots) || [];
        if (!slots.length) { body.innerHTML = '<p>No open times right now — please call us.</p>'; return; }
        body.innerHTML = "";
        var grid = el("div", { class: "ttw-slots" });
        slots.slice(0, 12).forEach(function (iso) {
          var b = el("button", { "data-slot": iso }, fmtSlot(iso));
          b.addEventListener("click", function () {
            selectedSlot = iso;
            [].forEach.call(grid.children, function (c) { c.classList.remove("sel"); });
            b.classList.add("sel");
          });
          grid.appendChild(b);
        });
        body.appendChild(grid);

        var f = el("div", { style: "margin-top:16px" });
        f.innerHTML =
          '<div class="ttw-field"><label>Your name</label><input class="ttw-bn"></div>' +
          '<div class="ttw-field"><label>Phone</label><input class="ttw-bp" type="tel"></div>' +
          '<div class="ttw-field"><label>What do you need?</label><input class="ttw-bd" placeholder="e.g. AC not cooling"></div>';
        var submit = el("button", { class: "ttw-primary" }, "Request this time");
        f.appendChild(submit);
        body.appendChild(f);

        submit.addEventListener("click", function () {
          if (!selectedSlot) { alert("Please pick a time above."); return; }
          var phone = f.querySelector(".ttw-bp").value.trim();
          if (!phone) { alert("Please enter a phone number."); return; }
          submit.disabled = true; submit.textContent = "Sending…";
          api("/api/v1/bookings", {
            business_id: BIZ,
            name: f.querySelector(".ttw-bn").value.trim(),
            phone: phone,
            service: f.querySelector(".ttw-bd").value.trim(),
            slot_start: selectedSlot,
            notes: "",
          }).then(function (res) {
            if (res.ok && res.j.ok) {
              body.innerHTML = '<div class="ttw-note" style="font-size:1rem">✓ Requested ' +
                fmtSlot(selectedSlot) + '. We\'ll call to confirm shortly.</div>';
            } else {
              submit.disabled = false; submit.textContent = "Request this time";
              alert((res.j && res.j.detail) || "Could not book — please call us.");
            }
          }).catch(function () {
            submit.disabled = false; submit.textContent = "Request this time";
            alert("Network error — please call us.");
          });
        });
      })
      .catch(function () { body.innerHTML = '<p>Could not load times — please call us.</p>'; });
  }

  function fmtSlot(iso) {
    try {
      var d = new Date(iso);
      return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" }) +
             " · " + d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    } catch (e) { return iso; }
  }

  // --- boot ---
  function boot() { wireForms(); buildUI(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
