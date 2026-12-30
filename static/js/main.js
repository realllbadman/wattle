/* Wattle Poke Co. The cart holds only product codes and quantities;
   every price shown here comes from the server. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); };
  var money = function (n) { return (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-AU", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  var niceDate = function (iso) { return new Date(iso + "T12:00:00Z").toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }); };

  function api(url, body) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .catch(function () { throw new Error("We couldn't reach the shop. Check your connection and try again."); })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (d) {
          if (r.ok) return d;
          var err = new Error(typeof d.detail === "string" ? d.detail
            : Array.isArray(d.detail) ? "Please check: " + d.detail.map(function (x) { return String(x.loc[x.loc.length - 1]).replace(/_/g, " "); }).join(", ") + "."
            : "Something went wrong. Please try again.");
          err.status = r.status;
          throw err;
        });
      });
  }

  /* ---- cart storage ---- */
  var KEY = "wattle-cart";
  function load() {
    try {
      var c = JSON.parse(localStorage.getItem(KEY)) || [];
      return c.filter(function (i) { return i && typeof i.slug === "string" && i.quantity > 0; })
        .map(function (i) { return { slug: i.slug, quantity: Math.min(99, Math.floor(i.quantity)) }; });
    } catch (e) { return []; }
  }
  function save(c) { try { localStorage.setItem(KEY, JSON.stringify(c)); } catch (e) { toast("Your browser is blocking the cart."); } badge(); render(); }
  function badge() { var n = load().reduce(function (t, i) { return t + i.quantity; }, 0); $$("[data-count]").forEach(function (b) { b.textContent = n; }); }
  function add(slug, n) {
    var c = load(), hit = c.filter(function (i) { return i.slug === slug; })[0];
    if (hit) hit.quantity = Math.min(99, hit.quantity + n); else c.push({ slug: slug, quantity: n });
    save(c); openDrawer("cart");
  }
  function setQty(slug, n) { save(n < 1 ? load().filter(function (i) { return i.slug !== slug; }) : load().map(function (i) { return i.slug === slug ? { slug: slug, quantity: Math.min(99, n) } : i; })); }

  /* ---- cart display ---- */
  var form = $("#checkout"), latest = null, seq = 0, coupon = "";
  function shipKey() { var r = form && $("[name=shipping]:checked", form); return r ? r.value : ""; }
  function lineHtml(l, small) {
    var note = !l.in_stock ? "Out of stock" : l.preorder ? "Pre-order: ships on release (" + niceDate(l.release_date) + ")" : "";
    return '<div class="line' + (small ? " sm" : "") + '"><a href="' + esc(l.url) + '" tabindex="-1" aria-hidden="true"><img src="' + esc(l.image) + '" alt=""></a><div class="mid"><a href="' + esc(l.url) + '">' + esc(l.name) + "</a>" +
      (note ? '<span class="tag">' + esc(note) + "</span>" : "") +
      (small === "fixed" ? "<small>Quantity: " + l.quantity + "</small>" :
        '<div class="qty"><button type="button" data-set="' + esc(l.slug) + '" data-n="' + (l.quantity - 1) + '" aria-label="One less">−</button><input value="' + l.quantity + '" inputmode="numeric" data-qty="' + esc(l.slug) + '" aria-label="Quantity of ' + esc(l.name) + '"><button type="button" data-set="' + esc(l.slug) + '" data-n="' + (l.quantity + 1) + '" aria-label="One more">+</button></div><button type="button" class="link" data-set="' + esc(l.slug) + '" data-n="0">Remove</button>') +
      "</div><b>" + money(l.line_total) + "</b></div>";
  }
  function sums(q) {
    var out = '<div class="sums"><div><span>Subtotal</span><b>' + money(q.subtotal) + "</b></div>";
    if (q.discount) out += '<div class="off"><span>' + esc(q.discount_label) + "</span><b>" + money(-q.discount) + "</b></div>";
    if (q.shipping_key === "tbc") out += "<div><span>Shipping</span><span>To be confirmed</span></div>";
    else if (q.shipping_key) out += "<div><span>" + esc(q.shipping_label) + " shipping</span><b>" + money(q.shipping) + "</b></div>";
    else out += "<div><span>Shipping</span><span>Chosen at checkout</span></div>";
    return out + '<div class="tot"><span>Total (AUD)</span><span>' + money(q.total) + "</span></div></div>";
  }
  function notices(q) {
    var out = q.problems.map(function (p) { return '<div class="error">' + esc(p) + "</div>"; }).join("");
    if (q.min_to_go > 0) out += '<div class="notice"><b>' + money(q.min_to_go) + " to go</b> to reach the " + money(q.min_order) + " minimum order.<progress max=" + q.min_order + " value=" + q.subtotal + "></progress></div>";
    else if (q.sale && q.sale.to_go > 0) out += '<div class="notice">Spend <b>' + money(q.sale.to_go) + "</b> more to get " + q.sale.percent + "% off with the " + esc(q.sale.name) + ".<progress max=" + q.sale.threshold + " value=" + q.subtotal + "></progress></div>";
    return out;
  }
  function render() {
    var c = load(), mine = ++seq, mini = $("[data-minicart]");
    var full = $("#cartpage") || $("#co");
    if (!c.length) {
      latest = null;
      mini.innerHTML = '<div class="empty"><p>Nothing in here yet.</p><a class="btn btn-main" href="/shop">Browse the shop</a></div>';
      if (full && !($("#done") && !$("#done").hidden)) { full.hidden = true; $("#cartempty").hidden = false; }
      return Promise.resolve();
    }
    return api("/api/orders/quote", { items: c, coupon: coupon, shipping: shipKey() }).then(function (q) {
      if (mine !== seq) return;
      latest = q;
      if (q.missing.length) {
        save(c.filter(function (i) { return q.missing.indexOf(i.slug) < 0; }));
        toast("Something in your cart is no longer sold, so we took it out."); return;
      }
      var blocked = q.problems.length || q.min_to_go > 0;
      mini.innerHTML = q.lines.map(function (l) { return lineHtml(l, "mini"); }).join("") + sums(q) + notices(q) +
        '<a class="btn btn-main btn-lg btn-block" href="/checkout"' + (blocked ? " hidden" : "") + '>Go to checkout</a><p></p><a class="btn btn-line btn-block" href="/cart">View cart</a>';
      if (full) { full.hidden = false; $("#cartempty").hidden = true; }
      $$("main [data-notices]").forEach(function (e) { e.innerHTML = notices(q); });
      $$("main [data-sums]").forEach(function (e) { e.innerHTML = sums(q); });
      var e = $("[data-cartlines]"); if (e) e.innerHTML = q.lines.map(function (l) { return lineHtml(l); }).join("");
      e = $("[data-colines]"); if (e) e.innerHTML = q.lines.map(function (l) { return lineHtml(l, "fixed"); }).join("") + '<a href="/cart">Edit cart</a>';
      e = $("[data-tocheckout]"); if (e) e.hidden = !!blocked;
      e = $("#couponmsg"); if (e) e.textContent = q.coupon_message;
      e = $("#place"); if (e) e.disabled = !!blocked;
    }).catch(function (err) {
      if (mine !== seq) return;
      mini.innerHTML = '<div class="error">' + esc(err.message) + "</div>";
      $$("main [data-notices]").forEach(function (e) { e.innerHTML = '<div class="error">' + esc(err.message) + "</div>"; });
    });
  }

  /* ---- drawers and messages ---- */
  var opener = null, toastTimer;
  function openDrawer(id) { closeDrawers(); opener = document.activeElement; var d = document.getElementById(id); d.hidden = false; document.body.classList.add("locked"); $("[data-close]", d).focus(); }
  function closeDrawers() { $$(".drawer").forEach(function (d) { d.hidden = true; }); document.body.classList.remove("locked"); if (opener) { opener.focus({ preventScroll: true }); opener = null; } }
  function toast(t) { var e = $(".toast"); e.textContent = t; e.classList.add("on"); clearTimeout(toastTimer); toastTimer = setTimeout(function () { e.classList.remove("on"); }, 3200); }

  document.addEventListener("click", function (ev) {
    var t = ev.target.closest("[data-add],[data-set],[data-open],[data-close],[data-scroll],[data-step],[data-thumb],[data-zoom]");
    if (ev.target.classList.contains("drawer")) return closeDrawers();
    if (!t) return;
    var d = t.dataset;
    if (d.add) { var inp = t.closest(".addrow") && $("#qty"); add(d.add, inp ? Math.max(1, parseInt(inp.value, 10) || 1) : 1); }
    else if (d.set) setQty(d.set, +d.n);
    else if (d.open) openDrawer(d.open);
    else if ("close" in d) closeDrawers();
    else if (d.scroll) { var r = document.getElementById(d.scroll); r.scrollBy({ left: d.dir * r.clientWidth * 0.8, behavior: "smooth" }); }
    else if (d.step) { var q = $("#qty"); q.value = Math.min(99, Math.max(1, (parseInt(q.value, 10) || 1) + +d.step)); }
    else if (d.thumb) { $("#mainimg").src = d.thumb; $(".zoom img").src = d.thumb; $$("[data-thumb]").forEach(function (b) { b.classList.toggle("on", b === t); }); }
    else if ("zoom" in d) $("dialog.zoom").showModal();
  });
  document.addEventListener("change", function (ev) {
    if (ev.target.dataset.qty) setQty(ev.target.dataset.qty, parseInt(ev.target.value, 10) || 1);
    if ("submit" in ev.target.dataset) ev.target.form.submit();
  });
  document.addEventListener("keydown", function (ev) {
    var open = $(".drawer:not([hidden])");
    if (!open) return;
    if (ev.key === "Escape") return closeDrawers();
    if (ev.key === "Tab") {
      var f = $$("a[href],button,input", open).filter(function (e) { return e.offsetParent && e.tabIndex >= 0; }), a = f[0], z = f[f.length - 1];
      if (ev.shiftKey && document.activeElement === a) { ev.preventDefault(); z.focus(); }
      else if (!ev.shiftKey && document.activeElement === z) { ev.preventDefault(); a.focus(); }
    }
  });
  var zoom = $("dialog.zoom"); if (zoom) zoom.addEventListener("click", function () { zoom.close(); });

  /* ---- search as you type ---- */
  $$("[data-search]").forEach(function (f) {
    var input = $("input", f), box = $(".hits", f), timer, n = 0;
    input.addEventListener("input", function () {
      clearTimeout(timer); var q = input.value.trim(), mine = ++n;
      if (q.length < 2) { box.hidden = true; return; }
      timer = setTimeout(function () {
        fetch("/api/search?q=" + encodeURIComponent(q)).then(function (r) { return r.json(); }).then(function (d) {
          if (mine !== n) return;
          box.innerHTML = d.items.map(function (p) { return '<a href="' + esc(p.url) + '"><img src="' + esc(p.image) + '" alt=""><span>' + esc(p.name) + "</span><b>" + money(p.price) + "</b></a>"; }).join("") +
            (d.count > d.items.length ? '<a href="/shop?q=' + encodeURIComponent(q) + '"><b>See all ' + d.count + " results</b></a>" : d.count ? "" : "<p>No matches. Try fewer words.</p>");
          box.hidden = false;
        }).catch(function () { box.hidden = true; });
      }, 160);
    });
    f.addEventListener("focusout", function () { setTimeout(function () { if (!f.contains(document.activeElement)) box.hidden = true; }, 150); });
  });

  /* ---- countdowns, ticker, scrolling bits ---- */
  var clocks = $$("[data-until]").map(function (e) { return { b: $$("b", e), at: Date.parse(e.dataset.until), done: false }; });
  function tick() {
    clocks.forEach(function (c) {
      var s = Math.max(0, Math.floor((c.at - Date.now()) / 1000));
      [Math.floor(s / 86400), Math.floor(s / 3600) % 24, Math.floor(s / 60) % 60, s % 60].forEach(function (v, i) { c.b[i].textContent = i ? String(v).padStart(2, "0") : v; });
    });
  }
  if (clocks.length) { tick(); setInterval(tick, 1000); }
  var msgs = $$("[data-ticker] span"), cur = 0;
  if (msgs.length > 1) setInterval(function () { msgs[cur].classList.remove("on"); cur = (cur + 1) % msgs.length; msgs[cur].classList.add("on"); }, 4500);
  var top = $(".totop"), bar = $("[data-buybar]"), row = $("#addrow");
  function onScroll() {
    top.hidden = scrollY < 700;
    if (bar) { bar.hidden = row.getBoundingClientRect().bottom > 0; document.body.classList.toggle("has-bar", !bar.hidden); }
  }
  addEventListener("scroll", onScroll, { passive: true }); onScroll();
  top.addEventListener("click", function () { scrollTo({ top: 0 }); });

  /* ---- shop: load more ---- */
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-more]");
    if (!b || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    ev.preventDefault();
    if (b.dataset.busy) return;
    b.dataset.busy = "1"; b.textContent = "Loading…";
    fetch(b.href).then(function (r) { if (!r.ok) throw 0; return r.text(); }).then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html"), grid = $("[data-grid]"), first = grid.children.length;
      $$("[data-grid] > *", doc).forEach(function (c) { grid.appendChild(document.importNode(c, true)); });
      $("[data-pager]").replaceWith(document.importNode($("[data-pager]", doc), true));
      var s = $("[data-showing]"), from = +s.dataset.start;
      s.textContent = "Showing " + from + " to " + (from + grid.children.length - 1) + " of " + s.dataset.total;
      if (grid.children[first]) $("h3 a", grid.children[first]).focus({ preventScroll: true });
    }).catch(function () { location.href = b.href; });
  });
  document.addEventListener("click", function (ev) { var d = $(".pricefilter[open]"); if (d && !d.contains(ev.target)) d.open = false; });

  /* ---- simple forms ---- */
  function values(f) { var o = {}; new FormData(f).forEach(function (v, k) { o[k] = v; }); return o; }
  $$("[data-form]").forEach(function (f) {
    f.addEventListener("submit", function (ev) {
      ev.preventDefault(); var b = $("button", f), m = $(".msg", f); b.disabled = true;
      api(f.dataset.form, values(f)).then(function () { m.textContent = f.dataset.done; f.reset(); }, function (e) { m.textContent = e.message; }).then(function () { b.disabled = false; });
    });
  });
  var su = $("#signup");
  if (su) su.addEventListener("submit", function (ev) {
    ev.preventDefault(); var b = $("button", su), m = $(".msg", su), d = values(su), end = $("#signedup"); b.disabled = true; m.textContent = "";
    d.games = new FormData(su).getAll("games"); d.agree = !!d.agree;
    api("/api/newsletter", d).then(function () {
      $("[data-name]", end).textContent = d.first_name.trim(); $("[data-email]", end).textContent = d.email.trim();
      su.parentNode.hidden = true; $(".title").hidden = true; end.hidden = false; end.focus(); window.scrollTo(0, 0);
    }, function (e) { m.textContent = e.message; b.disabled = false; });
  });
  var lk = $("#lookup");
  if (lk) lk.addEventListener("submit", function (ev) {
    ev.preventDefault(); var m = $(".msg", lk); m.textContent = ""; $("#found").innerHTML = "";
    var words = { pending: "Received, waiting for payment", contacted: "We've been in touch about payment", paid: "Paid, getting it ready", shipped: "Shipped", completed: "Completed", cancelled: "Cancelled" };
    api("/api/orders/lookup", values(lk)).then(function (o) {
      $("#found").innerHTML = '<div class="box"><h2>' + esc(o.ref) + "</h2><p><b>" + esc(words[o.status] || o.status) + "</b></p>" + o.items.map(function (l) { return lineHtml(l, "fixed"); }).join("") + sums(Object.assign({ shipping_key: "x" }, o)) + "</div>";
    }, function (e) { m.textContent = e.message; });
  });

  /* ---- checkout ---- */
  if (form) {
    var err = $("#coerror"), btn = $("#place");
    var fail = function (t) { err.textContent = t; err.hidden = false; err.scrollIntoView({ block: "center" }); };
    var swap = function () {
      var r = $("[name=shipping]:checked", form), intl = r && r.dataset.intl === "1";
      $("[data-country]").hidden = $("[data-region]").hidden = !intl; $("[data-austate]").hidden = intl;
      form.elements.country.required = intl; form.elements.state.required = !intl;
    };
    $$("[name=shipping]", form).forEach(function (r) { r.addEventListener("change", function () { swap(); render(); }); }); swap();
    $("#applycoupon").addEventListener("click", function () { coupon = $("#coupon").value.trim(); render(); if (!coupon) $("#couponmsg").textContent = "Enter a code first."; });
    $("#coupon").addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); $("#applycoupon").click(); } });
    form.addEventListener("input", function (e) { e.target.classList.remove("bad"); });
    form.addEventListener("submit", function (ev) {
      ev.preventDefault(); err.hidden = true;
      var bad = $$("input,select,textarea", form).filter(function (e) { var no = !e.checkValidity() || (e.required && e.type !== "checkbox" && !e.value.trim()); e.classList.toggle("bad", no); return no; });
      if (bad.length) {
        fail("Please check: " + bad.map(function (e) { return e.name === "terms" ? "the terms and conditions tick box" : $("span", e.closest("label")).textContent.trim().toLowerCase(); }).join(", ") + ".");
        bad[0].focus({ preventScroll: true }); return;
      }
      if (!latest) return fail("Your cart is still loading. Please try again in a moment.");
      var v = values(form), intl = $("[name=shipping]:checked", form).dataset.intl === "1";
      v.state = intl ? v.region : v.state; delete v.region; v.country = intl ? v.country : "Australia";
      v.terms = true; v.items = load(); v.coupon = coupon; v.expected_total = latest.total;
      btn.disabled = true; btn.textContent = "Placing your order…";
      api("/api/orders/", v).then(function (o) {
        $("#co").hidden = true; $("#done").hidden = false; $("[data-ref]").textContent = o.ref;
        var keys = Object.keys(o.payment_details);
        $("[data-pay]").innerHTML = keys.length
          ? "<p>Please pay <b>" + money(o.total) + "</b> by " + esc(o.payment_method) + ". Your order ships once the payment clears.</p><dl>" + keys.map(function (k) { return "<dt>" + esc(k) + "</dt><dd>" + esc(o.payment_details[k]) + "</dd>"; }).join("") + "<dt>Reference</dt><dd>" + esc(o.ref) + "</dd></dl>"
          : "<p>Your total is <b>" + money(o.total) + "</b>. We'll email payment details to " + esc(o.email) + ". Your order ships once the payment clears.</p>";
        $("[data-predone]").hidden = !o.has_preorder;
        save([]); scrollTo(0, 0); $("#done").focus();
      }).catch(function (e) { if (e.status === 409) render(); fail(e.message); })
        .then(function () { btn.disabled = false; btn.textContent = "Place order"; });
    });
  }

  addEventListener("storage", function (e) { if (e.key === KEY) { badge(); render(); } });
  badge(); render();
})();
