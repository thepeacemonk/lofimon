(function () {
  const ctx = AGS_CONTEXT || {};
  let cfg = ctx.config || {};
  let plat = ctx.platform || {};
  let backups = ctx.backups || {};
  let currentPage = ctx.initialPage === "general" ? "engine" : (ctx.initialPage || "engine");
  let previewTheme = ctx.previewTheme || "light";
  const previewVariants = Object.assign(
    { lofi_town: "default", focumon: "paired" },
    ctx.previewVariants || {}
  );
  const previewCache = Object.assign({}, ctx.previews || {});

  const isDark = Boolean(ctx.isDark);
  const DEFAULT_ACCENT = isDark ? "#e0764e" : "#c95d36";

  const PAGE_META = [
    {
      group: "",
      id: "engine",
      title: "General",
      desc: "App speed, windows, and cache.",
      accent: DEFAULT_ACCENT,
      accentFg: isDark ? "#f0926e" : "#a84825",
      svg: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    },
    {
      group: "Games",
      id: "lofi_town",
      title: "lofi.town",
      desc: "Study rooms and music player.",
      accent: isDark ? "#a3bd49" : "#6c8222",
      accentFg: isDark ? "#c2d86e" : "#4b5c12",
      logo: "lofi_town",
    },
    {
      group: "Games",
      id: "focumon",
      title: "Focumon",
      desc: "Trainer card and background sync.",
      accent: "#eab308",
      accentFg: isDark ? "#facc15" : "#805d00",
      logo: "focumon",
    },
    {
      group: "Data",
      id: "backups",
      title: "Backups & Data",
      desc: "Safe saves, recovery, and reset.",
      accent: DEFAULT_ACCENT,
      accentFg: isDark ? "#f0926e" : "#a84825",
      svg: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m0 0-4-4m4 4 4-4"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg>',
    },
  ];

  const brandLogo = document.getElementById("agsBrandLogo");
  if (brandLogo && ctx.logos && ctx.logos.lofimon) {
    brandLogo.src = ctx.logos.lofimon;
  }

  document.documentElement.dataset.theme = isDark ? "dark" : "light";
  const stripFancy = () => {
    if (document.body && document.body.classList.contains("fancy")) {
      document.body.classList.remove("fancy");
    }
  };
  stripFancy();
  if (typeof MutationObserver === "function" && document.body) {
    new MutationObserver(stripFancy).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  }

  // ── On-demand Spring Engine (sleeps when idle) ───────────────────────────
  const Motion = (() => {
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const S = (x, k = 420, c = 32) => ({ x, v: 0, t: x, k, c: reduce ? 2 * Math.sqrt(k) : c });
    const tune = (s, k, c) => { s.k = k; s.c = reduce ? 2 * Math.sqrt(k) : c; };
    const step = (s, dt) => {
      if (reduce) {
        s.x = s.t;
        s.v = 0;
        return;
      }
      const a = -s.k * (s.x - s.t) - s.c * s.v;
      s.v += a * dt;
      s.x += s.v * dt;
    };
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

    const timers = [];
    const comps = [];
    let rafId = null;
    let last = 0;

    function ensureLoop() {
      if (rafId === null && (comps.length || timers.length)) {
        last = performance.now();
        rafId = requestAnimationFrame(tick);
      }
    }

    const after = (sec, fn) => {
      if (reduce && sec <= 0.15) {
        fn();
        return null;
      }
      const t = { t: sec, fn };
      timers.push(t);
      ensureLoop();
      return t;
    };
    const cancel = (t) => {
      if (!t) return;
      const i = timers.indexOf(t);
      if (i > -1) timers.splice(i, 1);
    };

    function tick(now) {
      const dt = Math.min((now - last) / 1000, 1 / 30);
      last = now;
      for (let i = timers.length - 1; i >= 0; i--) {
        if ((timers[i].t -= dt) <= 0) timers.splice(i, 1)[0].fn();
      }
      let active = timers.length > 0;
      const sub = 4;
      comps.forEach((c) => {
        if (!c.isActive()) return;
        active = true;
        for (let k = 0; k < sub; k++) c.frame(dt / sub);
        c.render();
      });
      if (active) {
        rafId = requestAnimationFrame(tick);
      } else {
        rafId = null;
      }
    }

    return {
      reduce, S, tune, step, clamp, after, cancel,
      wake() {
        if (reduce) {
          comps.forEach((c) => {
            if (!c.isActive()) return;
            c.frame(0);
            c.render();
          });
          return;
        }
        ensureLoop();
      },
      register(c) {
        comps.push(c);
        c.render();
        return () => {
          const i = comps.indexOf(c);
          if (i > -1) comps.splice(i, 1);
        };
      },
    };
  })();

  let dropdownCleanups = [];
  let uidSeq = 0;
  function cleanupDropdowns() {
    while (dropdownCleanups.length) {
      const fn = dropdownCleanups.pop();
      try { fn(); } catch (_e) {}
    }
  }

  function applyPalette(p) {
    if (!p) return;
    const r = document.documentElement.style;
    r.setProperty("--ags-outer", p.outer);
    r.setProperty("--ags-panel", p.panel);
    r.setProperty("--ags-surface", p.surface);
    r.setProperty("--ags-surface-alt", p.surface_alt);
    r.setProperty("--ags-inset", p.inset);
    r.setProperty("--ags-inset-hover", p.inset_hover);
    r.setProperty("--ags-hairline", p.hairline);
    r.setProperty("--ags-hairline-soft", p.hairline_soft);
    r.setProperty("--ags-fg", p.fg);
    r.setProperty("--ags-fg-muted", p.fg_muted);
    r.setProperty("--ags-fg-faint", p.fg_faint);
    r.setProperty("--ags-shadow", p.shadow);
    r.setProperty("--ags-danger", p.danger);
  }
  applyPalette(ctx.palette);

  function setAccent(hex, accentFg) {
    const color = hex || DEFAULT_ACCENT;
    document.documentElement.style.setProperty("--ags-accent", color);
    document.documentElement.style.setProperty("--ags-accent-fg", accentFg || color);
    const c = color.replace("#", "");
    if (c.length === 6) {
      const rv = parseInt(c.slice(0, 2), 16);
      const gv = parseInt(c.slice(2, 4), 16);
      const bv = parseInt(c.slice(4, 6), 16);
      const lin = (ch) => {
        const s = ch / 255;
        return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
      };
      const lum = 0.2126 * lin(rv) + 0.7152 * lin(gv) + 0.0722 * lin(bv);
      const contrastWhite = 1.05 / (lum + 0.05);
      const contrastDark = (lum + 0.05) / 0.068;
      document.documentElement.style.setProperty("--ags-accent-soft", `rgba(${rv},${gv},${bv},${isDark ? 0.16 : 0.12})`);
      document.documentElement.style.setProperty("--ags-on-accent", contrastWhite >= contrastDark ? "#ffffff" : "#18181b");
    }
  }

  function getPath(path, def) {
    let cur = cfg;
    for (const part of path.split(".")) {
      if (!cur || typeof cur !== "object" || !(part in cur)) return def;
      cur = cur[part];
    }
    return cur;
  }
  function setPathLocal(path, val) {
    const parts = path.split(".");
    let cur = cfg;
    for (let i = 0; i < parts.length - 1; i++) {
      if (!cur[parts[i]] || typeof cur[parts[i]] !== "object") cur[parts[i]] = {};
      cur = cur[parts[i]];
    }
    cur[parts[parts.length - 1]] = val;
  }

  let toastTimer = null;
  function toast(msg) {
    const el = document.getElementById("agsToast");
    el.textContent = msg;
    el.classList.add("is-show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("is-show"), 2600);
  }

  function setAutosave(state, text) {
    const el = document.getElementById("agsAutosave");
    el.dataset.state = state;
    document.getElementById("agsAutosaveText").textContent = text;
  }

  function bridgeCall(cmd) {
    return new Promise((resolve) => {
      if (typeof pycmd !== "function") {
        resolve({ ok: false, error: "Bridge unavailable" });
        return;
      }
      pycmd(cmd, (res) => resolve(res || { ok: true }));
    });
  }

  let pendingPatch = {};
  let patchTimer = null;
  function patchValue(path, val, immediate) {
    setPathLocal(path, val);
    pendingPatch[path] = val;
    setAutosave("saving", "Saving…");
    clearTimeout(patchTimer);
    const flush = async () => {
      const toSend = pendingPatch;
      pendingPatch = {};
      const res = await bridgeCall("ags:patch:" + encodeURIComponent(JSON.stringify(toSend)));
      if (!res || res.ok === false) {
        setAutosave("error", res && res.error ? res.error : "Save failed");
        return;
      }
      setAutosave("idle", "Saved");
      if (res.platform) {
        plat = res.platform;
        if (currentPage === "engine") updatePlatformUI();
      }
      if (res.preview_lofi_town) {
        previewCache.lofi_town = res.preview_lofi_town;
        updateIframe("lofi_town");
      }
      if (res.preview_focumon) {
        previewCache.focumon = res.preview_focumon;
        updateIframe("focumon");
      }
    };
    if (immediate) flush();
    else patchTimer = setTimeout(flush, 180);
  }

  async function runAction(action, arg) {
    const key = arg !== undefined ? action + ":" + arg : action;
    return await bridgeCall("ags:action:" + encodeURIComponent(key));
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function mkSection(title) {
    const section = el("section", "ags-section");
    if (title) section.appendChild(el("h2", "ags-section-title", title));
    const rows = el("div", "ags-rows");
    section.appendChild(rows);
    return { section, rows };
  }

  function mkRow(label, desc, ctrl, opts) {
    const o = opts || {};
    const row = el("div", "ags-row");
    const info = el("div", "ags-row-info");
    const labelId = "ags-lbl-" + (++uidSeq);
    const lbl = el("span", "ags-row-label", label);
    lbl.id = labelId;
    info.appendChild(lbl);
    if (desc) {
      const descEl = el("div", "ags-row-desc" + (o.monoDesc ? " is-mono" : ""), desc);
      if (o.descTitle) descEl.title = o.descTitle;
      info.appendChild(descEl);
    }
    if (o.subEl) info.appendChild(o.subEl);
    const right = el("div", "ags-row-ctrl");
    if (ctrl) {
      if (ctrl.matches && ctrl.matches("button.ags-switch, input.ags-input, button.ags-dd-trig")) {
        ctrl.setAttribute("aria-labelledby", labelId);
      } else if (ctrl.querySelector) {
        const innerTrig = ctrl.querySelector(".ags-dd-trig");
        if (innerTrig && !innerTrig.hasAttribute("aria-labelledby")) {
          innerTrig.setAttribute("aria-labelledby", labelId);
        }
      }
      right.appendChild(ctrl);
    }
    row.appendChild(info);
    row.appendChild(right);
    return row;
  }

  function mkToggle(path, def) {
    const btn = el("button", "ags-switch");
    btn.type = "button";
    const cur = Boolean(getPath(path, def));
    btn.setAttribute("role", "switch");
    btn.setAttribute("aria-checked", cur ? "true" : "false");
    btn.addEventListener("click", () => {
      const next = btn.getAttribute("aria-checked") !== "true";
      btn.setAttribute("aria-checked", next ? "true" : "false");
      patchValue(path, next, true);
    });
    return btn;
  }

  function mkText(path, def, placeholder) {
    const inp = el("input", "ags-input");
    inp.type = "text";
    inp.value = String(getPath(path, def) ?? "");
    if (placeholder) inp.placeholder = placeholder;
    inp.addEventListener("input", () => patchValue(path, inp.value, false));
    return inp;
  }

  function mkNumber(path, def, min, max, scale, unit) {
    const s = scale || 1;
    const inp = el("input", "ags-input is-num");
    inp.type = "number";
    inp.min = String(min);
    inp.max = String(max);
    const raw = Number(getPath(path, def * s));
    inp.value = String(Math.round(isFinite(raw) ? raw / s : def));
    inp.addEventListener("change", () => {
      let v = parseInt(inp.value, 10);
      if (!isFinite(v)) v = def;
      v = Math.max(min, Math.min(max, v));
      inp.value = String(v);
      patchValue(path, v * s, true);
    });
    if (!unit) return inp;
    const wrap = el("div", "ags-num-wrap");
    wrap.appendChild(inp);
    wrap.appendChild(el("span", "ags-unit", unit));
    return wrap;
  }

  function mkSelect(path, def, options) {
    const { S, tune, step, clamp, after, cancel, wake } = Motion;
    const uid = ++uidSeq;
    const cur = String(getPath(path, def));

    const dd = el("div", "ags-dd");
    const trig = el("button", "ags-dd-trig");
    trig.type = "button";
    const menuId = "ags-dd-menu-" + uid;
    trig.setAttribute("aria-haspopup", "listbox");
    trig.setAttribute("aria-expanded", "false");
    trig.setAttribute("aria-controls", menuId);

    const valWrap = el("span", "ags-dd-val");
    const sizer = el("span", "ags-dd-sizer");
    sizer.setAttribute("aria-hidden", "true");
    options.forEach((opt) => {
      const sRow = el("span");
      sRow.appendChild(el("b", "", opt.label));
      sizer.appendChild(sRow);
    });
    valWrap.appendChild(sizer);

    function makeSlot() {
      const slot = el("span", "ags-dd-slot");
      slot.appendChild(el("b", "", ""));
      return slot;
    }
    const va = makeSlot();
    const vb = makeSlot();
    valWrap.appendChild(va);
    valWrap.appendChild(vb);
    trig.appendChild(valWrap);

    const chevWrap = el("span");
    chevWrap.style.display = "contents";
    chevWrap.innerHTML = '<svg class="ags-dd-chev" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>';
    const chev = chevWrap.firstChild;
    trig.appendChild(chev);
    dd.appendChild(trig);

    const menu = el("div", "ags-dd-menu");
    menu.id = menuId;
    menu.setAttribute("role", "listbox");
    const hl = el("i", "ags-dd-hl");
    menu.appendChild(hl);

    const slots = [va, vb];
    let sel = Math.max(0, options.findIndex((o) => String(o.value) === cur));

    const opts = options.map((opt, i) => {
      const row = el("div", "ags-dd-opt");
      row.id = `ags-dd-${uid}-opt-${i}`;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", i === sel ? "true" : "false");
      row.appendChild(el("b", "", opt.label));
      const tickWrap = el("span");
      tickWrap.style.display = "contents";
      tickWrap.innerHTML = '<svg class="ags-dd-tick" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
      const tickSvg = tickWrap.firstChild;
      row.appendChild(tickSvg);
      menu.appendChild(row);
      return {
        el: row,
        i,
        value: opt.value,
        name: opt.label,
        tick: tickSvg.querySelector("path"),
        s: S(0, 340, 26),
        k: S(i === sel ? 1 : 0, 280, 28),
      };
    });

    document.body.appendChild(menu);

    const ROW = 34;
    const PAD = 5;
    const GAP = 6;
    const MH = PAD * 2 + ROW * opts.length + 2;
    const H = S(0, 340, 26);
    const C = S(0, 340, 22);
    const O = S(0, 420, 36);
    const TS = S(1, 520, 20);
    const R = S(1, 360, 28);
    const HT = S(PAD, 620, 36);
    const HB = S(PAD + ROW, 620, 36);
    const HO = S(0, 400, 32);

    let open = false;
    let hov = -1;
    let front = 0;
    let flipUp = false;
    let closeTimer = null;
    const staggerTimers = [];

    function isSettled(s) {
      return Math.abs(s.x - s.t) < 0.001 && Math.abs(s.v) < 0.01;
    }

    function applySlot(slot, opt) {
      slot.lastElementChild.textContent = opt.name;
    }
    applySlot(slots[0], opts[sel]);
    slots[0].style.opacity = "1";
    slots[1].style.opacity = "0";

    function positionMenu() {
      const r = trig.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const w = Math.max(r.width, 196);
      const left = Math.max(10, Math.min(r.left, vw - w - 10));
      const spaceBelow = vh - r.bottom - 12;
      const spaceAbove = r.top - 12;
      flipUp = spaceBelow < MH && spaceAbove > spaceBelow;
      menu.style.width = w.toFixed(1) + "px";
      menu.style.left = left.toFixed(1) + "px";
      if (flipUp) {
        menu.style.top = "auto";
        menu.style.bottom = (vh - r.top + GAP).toFixed(1) + "px";
        menu.style.transformOrigin = "50% 100%";
      } else {
        menu.style.bottom = "auto";
        menu.style.top = (r.bottom + GAP).toFixed(1) + "px";
        menu.style.transformOrigin = "50% 0";
      }
    }

    function clearStaggerTimers() {
      while (staggerTimers.length) cancel(staggerTimers.pop());
    }

    function hover(i, snap) {
      if (i === hov || i < 0 || i >= opts.length) return;
      const top = PAD + i * ROW;
      if (snap || hov < 0) {
        HT.x = HT.t = top;
        HB.x = HB.t = top + ROW;
        HT.v = HB.v = 0;
      } else {
        const down = i > hov;
        tune(down ? HB : HT, 620, 36);
        tune(down ? HT : HB, 220, 22);
        HT.t = top;
        HB.t = top + ROW;
      }
      hov = i;
      HO.t = 1;
      trig.setAttribute("aria-activedescendant", opts[i].el.id);
      wake();
    }

    function setOpen(o) {
      if (open === o) return;
      open = o;
      if (closeTimer) { cancel(closeTimer); closeTimer = null; }
      clearStaggerTimers();
      trig.setAttribute("aria-expanded", o ? "true" : "false");
      if (o) positionMenu();
      H.t = o ? MH : 0;
      C.t = o ? 1 : 0;
      O.t = o ? 1 : 0;
      const n = opts.length;
      opts.forEach((p, i) => {
        if (Motion.reduce) {
          p.s.t = open ? 1 : 0;
          return;
        }
        const delay = o ? 0.025 + i * 0.025 : (n - 1 - i) * 0.012;
        staggerTimers.push(after(delay, () => { p.s.t = open ? 1 : 0; wake(); }));
      });
      if (o) hover(sel, true);
      else {
        hov = -1;
        HO.t = 0;
        trig.removeAttribute("aria-activedescendant");
      }
      wake();
    }

    function select(i) {
      if (i !== sel) {
        sel = i;
        front ^= 1;
        applySlot(slots[front], opts[i]);
        R.x = 0;
        R.v = 0;
        R.t = 1;
        patchValue(path, opts[i].value, true);
      }
      opts.forEach((p) => {
        p.k.t = p.i === sel ? 1 : 0;
        p.el.setAttribute("aria-selected", p.i === sel ? "true" : "false");
      });
      TS.x = 0.97;
      wake();
      if (closeTimer) cancel(closeTimer);
      closeTimer = after(0.14, () => {
        closeTimer = null;
        setOpen(false);
      });
    }

    trig.addEventListener("click", () => {
      TS.x = 0.975;
      setOpen(!open);
      wake();
    });
    opts.forEach((p) => {
      p.el.addEventListener("pointerenter", () => { if (open) hover(p.i); });
      p.el.addEventListener("pointermove", () => { if (open) hover(p.i); });
      p.el.addEventListener("click", () => { if (open) select(p.i); });
    });

    const onOutside = (e) => {
      if (!open) return;
      const pathNodes = e.composedPath ? e.composedPath() : [];
      if (!pathNodes.includes(dd) && !pathNodes.includes(menu)) setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (!open) setOpen(true);
        else hover(clamp(hov + (e.key === "ArrowDown" ? 1 : -1), 0, opts.length - 1));
      } else if (e.key === "Home" && open) {
        e.preventDefault();
        hover(0);
      } else if (e.key === "End" && open) {
        e.preventDefault();
        hover(opts.length - 1);
      } else if ((e.key === "Enter" || e.key === " ") && open && hov > -1) {
        e.preventDefault();
        select(hov);
      } else if (e.key === "Escape" && open) {
        e.preventDefault();
        e.stopPropagation();
        setOpen(false);
        trig.focus();
      } else if (e.key === "Tab" && open) {
        setOpen(false);
      }
    };
    const onScrollOrResize = () => {
      if (open) setOpen(false);
    };

    trig.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onOutside, true);
    window.addEventListener("resize", onScrollOrResize);
    const scroller = document.querySelector(".ags-page-scroll");
    if (scroller) scroller.addEventListener("scroll", onScrollOrResize, { passive: true });

    const unregister = Motion.register({
      isActive() {
        if (staggerTimers.length || closeTimer) return true;
        const mainMoving = [H, C, O, TS, R, HT, HB, HO].some((s) => !isSettled(s));
        if (mainMoving) return true;
        return opts.some((p) => !isSettled(p.s) || !isSettled(p.k));
      },
      frame(dt) {
        [H, C, O, TS, R, HT, HB, HO].forEach((s) => step(s, dt));
        opts.forEach((p) => { step(p.s, dt); step(p.k, dt); });
      },
      render() {
        trig.style.transform = `scale(${TS.x.toFixed(4)})`;
        chev.style.transform = `rotate(${(180 * C.x).toFixed(2)}deg)`;
        const h = Math.max(0, H.x);
        const o = clamp(O.x, 0, 1);
        menu.style.height = h.toFixed(2) + "px";
        menu.style.opacity = o.toFixed(3);
        menu.style.visibility = h < 1 ? "hidden" : "visible";
        menu.style.pointerEvents = open ? "auto" : "none";
        menu.style.transform = `scaleX(${(0.95 + 0.05 * clamp(H.x / MH, 0, 1.02)).toFixed(4)})`;
        const slideDir = flipUp ? 1 : -1;
        opts.forEach((p) => {
          const s = clamp(p.s.x, 0, 1);
          p.el.style.opacity = s.toFixed(3);
          p.el.style.transform = `translateY(${((p.s.x - 1) * 8 * -slideDir).toFixed(2)}px)`;
          p.tick.style.strokeDashoffset = (22 * (1 - clamp(p.k.x, 0, 1))).toFixed(2);
        });
        hl.style.opacity = (clamp(HO.x, 0, 1) * o).toFixed(3);
        const ht = clamp(Math.min(HT.x, HB.x - 12), PAD, MH - PAD - 14);
        const hb = clamp(HB.x, ht + 12, MH - PAD - 2);
        hl.style.height = Math.max(0, hb - ht).toFixed(2) + "px";
        hl.style.transform = `translateY(${ht.toFixed(2)}px)`;
        const r = R.x;
        const a = slots[front];
        const b = slots[front ^ 1];
        a.style.opacity = clamp(r, 0, 1).toFixed(3);
        a.style.transform = `translateY(${((1 - r) * 14).toFixed(2)}px)`;
        b.style.opacity = clamp(1 - r, 0, 1).toFixed(3);
        b.style.transform = `translateY(${(-r * 14).toFixed(2)}px)`;
      },
    });

    dropdownCleanups.push(() => {
      clearStaggerTimers();
      if (closeTimer) cancel(closeTimer);
      unregister();
      window.removeEventListener("pointerdown", onOutside, true);
      window.removeEventListener("resize", onScrollOrResize);
      if (scroller) scroller.removeEventListener("scroll", onScrollOrResize);
      if (menu.parentNode) menu.parentNode.removeChild(menu);
    });

    return dd;
  }

  function mkBtn(label, cls, onClick) {
    const b = el("button", "ags-btn" + (cls ? " " + cls : ""), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  function confirmAction(title, desc, confirmLabel) {
    const dialog = document.getElementById("agsConfirmDialog");
    if (!dialog || typeof dialog.showModal !== "function") {
      return Promise.resolve(window.confirm(desc));
    }
    document.getElementById("agsConfirmTitle").textContent = title;
    document.getElementById("agsConfirmDesc").textContent = desc;
    const confirmBtn = dialog.querySelector('button[value="confirm"]');
    if (confirmBtn) confirmBtn.textContent = confirmLabel || "Confirm";
    return new Promise((resolve) => {
      dialog.returnValue = "cancel";
      const onClose = () => {
        dialog.removeEventListener("close", onClose);
        resolve(dialog.returnValue === "confirm");
      };
      dialog.addEventListener("close", onClose);
      dialog.showModal();
    });
  }

  const confirmDialog = document.getElementById("agsConfirmDialog");
  if (confirmDialog) {
    confirmDialog.addEventListener("click", (e) => {
      if (e.target === confirmDialog) confirmDialog.close("cancel");
    });
  }

  function updateIframe(game) {
    const frame = document.querySelector(`.ags-preview-frame[data-game="${game}"]`);
    if (frame && previewCache[game] !== undefined) {
      frame.srcdoc = previewCache[game];
    }
  }

  function mkPreviewCard(game, variants) {
    const card = el("div", "ags-preview-card");
    const bar = el("div", "ags-preview-bar");
    bar.appendChild(el("span", "ags-preview-title", "Preview"));
    const right = el("div", "ags-preview-controls");

    if (variants && variants.length > 1) {
      const seg = el("div", "ags-seg");
      variants.forEach((v) => {
        const b = el("button", previewVariants[game] === v.value ? "is-active" : "", v.label);
        b.type = "button";
        b.addEventListener("click", async () => {
          previewVariants[game] = v.value;
          seg.querySelectorAll("button").forEach((x) => x.classList.remove("is-active"));
          b.classList.add("is-active");
          const res = await bridgeCall("ags:preview:" + encodeURIComponent(JSON.stringify({
            game, variant: v.value, theme: previewTheme,
          })));
          if (res && res.ok) {
            previewCache[game] = res.html;
            updateIframe(game);
          }
        });
        seg.appendChild(b);
      });
      right.appendChild(seg);
    }

    const tSeg = el("div", "ags-seg");
    ["light", "dark"].forEach((t) => {
      const b = el("button", previewTheme === t ? "is-active" : "", t === "light" ? "Light" : "Dark");
      b.type = "button";
      b.addEventListener("click", async () => {
        previewTheme = t;
        tSeg.querySelectorAll("button").forEach((x) => x.classList.remove("is-active"));
        b.classList.add("is-active");
        const res = await bridgeCall("ags:preview:" + encodeURIComponent(JSON.stringify({
          game, variant: previewVariants[game], theme: previewTheme,
        })));
        if (res && res.ok) {
          previewCache[game] = res.html;
          updateIframe(game);
        }
      });
      tSeg.appendChild(b);
    });
    right.appendChild(tSeg);
    bar.appendChild(right);
    card.appendChild(bar);

    const frame = el("iframe", "ags-preview-frame");
    frame.title = game === "lofi_town" ? "lofi.town preview" : "Focumon preview";
    frame.dataset.game = game;
    frame.setAttribute("sandbox", "allow-scripts");
    frame.srcdoc = previewCache[game] || "";
    card.appendChild(frame);
    return card;
  }

  function renderNav() {
    const nav = document.getElementById("agsNav");
    nav.innerHTML = "";
    let lastGroup = "";
    PAGE_META.forEach((p) => {
      if (p.group && p.group !== lastGroup) {
        nav.appendChild(el("div", "ags-nav-group", p.group));
        lastGroup = p.group;
      }
      const btn = el("button", "ags-nav-btn" + (currentPage === p.id ? " is-active" : ""));
      btn.type = "button";
      if (currentPage === p.id) btn.setAttribute("aria-current", "page");
      const icon = el("span", "ags-nav-icon");
      icon.setAttribute("aria-hidden", "true");
      if (p.logo && ctx.logos && ctx.logos[p.logo]) {
        icon.classList.add("is-logo");
        const img = el("img");
        img.src = ctx.logos[p.logo];
        img.alt = "";
        icon.appendChild(img);
      } else if (p.svg) {
        icon.innerHTML = p.svg;
      }
      btn.appendChild(icon);
      btn.appendChild(el("span", "ags-nav-label", p.title));
      btn.addEventListener("click", () => switchPage(p.id));
      nav.appendChild(btn);
    });
  }

  function renderBridge() {
    const elB = document.getElementById("agsBridge");
    const icon = document.getElementById("agsBridgeIcon");
    const txt = document.getElementById("agsBridgeText");
    const ver = document.getElementById("agsBridgeVer");
    if (ctx.onigiri && ctx.onigiri.connected) {
      elB.classList.add("is-connected");
      icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="m9 12 2 2 4-4"/></svg>';
      txt.textContent = "Onigiri";
      if (ver) {
        const rawVer = String(ctx.onigiri.version || "").trim();
        const shortVer = rawVer.split("-")[0];
        ver.textContent = shortVer ? "v" + shortVer : "";
        ver.title = rawVer ? "Onigiri " + rawVer : "";
      }
    } else {
      elB.classList.remove("is-connected");
      icon.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v4m0 4h.01"/></svg>';
      txt.textContent = "Standalone";
      if (ver) {
        ver.textContent = "";
        ver.title = "";
      }
    }
  }

  function friendlyBackendName(id) {
    const map = {
      auto: "Automatic",
      dormer: "Dormer",
      wkwebview: "Fast Native (Mac)",
      webview2: "Fast Native (Windows)",
      webkitgtk: "Fast Native (Linux)",
      native: "System WebView",
      qt_webengine: "Built-in Browser",
    };
    return map[String(id || "").toLowerCase()] || (id || "Automatic");
  }

  function friendlyOsName(osName, machine) {
    const o = String(osName || "").toLowerCase();
    const m = String(machine || "");
    const osLabel = o === "darwin" ? "macOS" : o.startsWith("win") ? "Windows" : o.startsWith("linux") ? "Linux" : String(osName || "");
    const archLabel = /arm64|aarch64/i.test(m)
      ? (osLabel === "macOS" ? "Apple Silicon" : "ARM64")
      : /x86_64|amd64/i.test(m)
        ? (osLabel === "macOS" ? "Intel" : "64-bit")
        : m;
    return [osLabel, archLabel].filter(Boolean).join(" · ") || "Unknown";
  }

  function activeEngineState() {
    const pref = String(plat.preference || getPath("general.engine_preference", "auto")).toLowerCase();
    const active = String(plat.active_backend || "").toLowerCase();
    const activeLabel = friendlyBackendName(active);
    const nativeMatch = pref === "native" && ["wkwebview", "webview2", "webkitgtk"].includes(active);
    const isFallback = pref !== "auto" && pref !== active && !nativeMatch;
    return {
      text: isFallback
        ? `${friendlyBackendName(pref)} unavailable · using ${activeLabel}`
        : `Using ${activeLabel}`,
      isFallback,
    };
  }

  function updateEngineNote(noteEl) {
    const node = noteEl || document.getElementById("agsActiveEngineNote");
    if (!node) return;
    const state = activeEngineState();
    node.className = "ags-row-note" + (state.isFallback ? " is-fallback" : "");
    node.innerHTML = "";
    node.appendChild(el("span", "ags-row-note-dot"));
    node.appendChild(el("span", "", state.text));
  }

  function paintBackendList(list) {
    if (!list) return;
    list.innerHTML = "";
    (plat.backends || []).forEach((b) => {
      const isCur = b.id === plat.active_backend;
      const row = el("div", "ags-engine-row");
      const meta = el("div", "ags-engine-meta");
      meta.appendChild(el("span", "ags-engine-name", b.label));
      if (b.detail) meta.appendChild(el("span", "ags-engine-detail", b.detail));
      if (b.path) meta.appendChild(el("span", "ags-mono", b.path));
      const badge = el(
        "span",
        "ags-badge" + (isCur ? " is-active" : b.available ? " is-ok" : ""),
        isCur ? "In use" : b.available ? "Available" : b.platform_match ? "Not installed" : "Other OS"
      );
      row.appendChild(meta);
      row.appendChild(badge);
      list.appendChild(row);
    });
  }

  function updatePlatformUI() {
    updateEngineNote();
    const osVal = document.getElementById("agsStatOs");
    if (osVal) osVal.textContent = friendlyOsName(plat.os, plat.machine);
    paintBackendList(document.getElementById("agsBackendList"));
  }

  function renderEnginePage(host) {
    const running = (ctx.legacy && ctx.legacy.running) || [];
    if (running.length) {
      const alert = el("div", "ags-alert");
      const ico = el("span");
      ico.style.display = "contents";
      ico.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>';
      alert.appendChild(ico.firstChild);
      alert.appendChild(el(
        "span",
        "",
        "Legacy add-on(s) still enabled: " + running.join(", ") +
        ". Disable them in Tools → Add-ons to avoid duplicate widgets."
      ));
      host.appendChild(alert);
    }

    const perf = mkSection("Performance");
    const engineNote = el("div", "ags-row-note");
    engineNote.id = "agsActiveEngineNote";
    updateEngineNote(engineNote);

    perf.rows.appendChild(mkRow(
      "Window mode",
      "Choose how game windows open.",
      mkSelect("general.engine_preference", "auto", [
        { value: "auto", label: "Automatic" },
        { value: "native", label: "System WebView" },
        { value: "dormer", label: "Dormer (macOS)" },
        { value: "qt_webengine", label: "Built-in Browser" },
      ]),
      { subEl: engineNote }
    ));

    perf.rows.appendChild(mkRow(
      "Unload when closed",
      "Stops audio and frees memory when a game window closes.",
      mkToggle("general.unload_on_hide", true)
    ));

    perf.rows.appendChild(mkRow(
      "Temporary files",
      "Fixes slow loads or glitches without signing you out.",
      mkBtn("Clear Cache", "", async () => {
        const res = await runAction("clear_cache");
        toast(res && res.message ? res.message : "Cache cleared");
      })
    ));
    host.appendChild(perf.section);

    // Progressive disclosure: technical details stay collapsed by default.
    const adv = el("details", "ags-adv");
    const summary = el("summary", "ags-adv-summary");
    const advChev = el("span");
    advChev.style.display = "contents";
    advChev.innerHTML = '<svg class="ags-adv-chev" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>';
    summary.appendChild(advChev.firstChild);
    summary.appendChild(el("span", "", "Advanced"));
    summary.appendChild(el("span", "ags-adv-hint", "· Diagnostics and custom paths"));
    adv.appendChild(summary);

    const advBody = el("div", "ags-adv-body");
    const sysSec = mkSection("");
    const osVal = el("span", "ags-row-value", friendlyOsName(plat.os, plat.machine));
    osVal.id = "agsStatOs";
    sysSec.rows.appendChild(mkRow("System", "Detected OS and architecture.", osVal));

    const dormerWrap = el("div", "ags-inline-group");
    const dormerInp = mkText("general.dormer_path", "", "Optional path");
    dormerInp.style.minWidth = "190px";
    dormerWrap.appendChild(dormerInp);
    dormerWrap.appendChild(mkBtn("Browse…", "", async () => {
      const res = await runAction("browse_dormer");
      if (res && res.ok && !res.cancelled) {
        setPathLocal("general.dormer_path", res.dormer_path);
        dormerInp.value = res.dormer_path;
        if (res.platform) plat = res.platform;
        toast("Updated Dormer path");
        updatePlatformUI();
      }
    }));
    sysSec.rows.appendChild(mkRow(
      "Dormer library",
      "Custom path to libdormer.dylib on macOS.",
      dormerWrap
    ));
    advBody.appendChild(sysSec.section);

    const diagSec = el("div", "ags-section");
    diagSec.appendChild(el("h3", "ags-section-title", "Available engines"));
    const list = el("div", "ags-engine-list");
    list.id = "agsBackendList";
    paintBackendList(list);
    diagSec.appendChild(list);
    advBody.appendChild(diagSec);

    adv.appendChild(advBody);
    host.appendChild(adv);
  }

  function renderLofiPage(host, headActions) {
    headActions.appendChild(mkBtn("Open lofi.town", "is-primary", () => runAction("open_lofi")));
    host.appendChild(mkPreviewCard("lofi_town", []));

    const sec = mkSection("Widget & window");
    sec.rows.appendChild(mkRow("Enable lofi.town", "Show menu entry and deck widget.", mkToggle("lofi_town.enabled", true)));
    sec.rows.appendChild(mkRow("Hide deck widget", "Hide the card while keeping the app accessible.", mkToggle("lofi_town.hide_widget", false)));
    sec.rows.appendChild(mkRow("Always on top", "Keep the window floating above Anki.", mkToggle("lofi_town.always_on_top", false)));
    sec.rows.appendChild(mkRow("Unload when closed", "Stops music and frees memory on close.", mkToggle("lofi_town.unload_on_hide", true)));
    host.appendChild(sec.section);

    if (!(ctx.onigiri && ctx.onigiri.connected)) {
      const sizeSec = mkSection("Standalone size");
      sizeSec.rows.appendChild(mkRow("Width", "Widget width without Onigiri.", mkNumber("lofi_town.manual_widget_width", 200, 120, 800, 1, "px")));
      sizeSec.rows.appendChild(mkRow("Height", "Widget height without Onigiri.", mkNumber("lofi_town.manual_widget_height", 200, 120, 800, 1, "px")));
      host.appendChild(sizeSec.section);
    }
  }

  function renderFocumonPage(host, headActions) {
    headActions.appendChild(mkBtn("Profile", "", () => runAction("focumon_profile")));
    headActions.appendChild(mkBtn("Open Focumon", "is-primary", () => runAction("open_focumon")));
    host.appendChild(mkPreviewCard("focumon", [
      { value: "paired", label: "Paired" },
      { value: "empty", label: "Empty" },
    ]));

    const trainer = mkSection("Trainer");
    const userWrap = el("div", "ags-inline-group");
    userWrap.appendChild(mkText("focumon.focumon_username", "", "Username"));
    const syncBtn = mkBtn("Sync", "", async () => {
      syncBtn.disabled = true;
      syncBtn.textContent = "Syncing…";
      const res = await runAction("focumon_sync");
      syncBtn.disabled = false;
      syncBtn.textContent = "Sync";
      if (res && res.ok) {
        if (res.preview_focumon) {
          previewCache.focumon = res.preview_focumon;
          updateIframe("focumon");
        }
        toast(res.message || "Synced");
      } else {
        toast((res && res.error) || "Sync failed");
      }
    });
    userWrap.appendChild(syncBtn);
    trainer.rows.appendChild(mkRow("Username", "From focumon.com/trainers/<username>.", userWrap));
    trainer.rows.appendChild(mkRow("Cache duration", "Minutes between background refreshes.", mkNumber("focumon.cache_ttl_minutes", 15, 1, 240, 1, "min")));
    host.appendChild(trainer.section);

    const win = mkSection("Widget & window");
    win.rows.appendChild(mkRow("Enable Focumon", "Show menu entry and deck widget.", mkToggle("focumon.enabled", true)));
    win.rows.appendChild(mkRow("Hide deck widget", "Hide the card while keeping the app accessible.", mkToggle("focumon.hide_deck_widget", false)));
    win.rows.appendChild(mkRow("Always on top", "Keep the window floating above Anki.", mkToggle("focumon.always_on_top", false)));
    host.appendChild(win.section);

    if (!(ctx.onigiri && ctx.onigiri.connected)) {
      const sizeSec = mkSection("Standalone size");
      sizeSec.rows.appendChild(mkRow("Width", "Widget width without Onigiri.", mkNumber("focumon.manual_widget_width", 200, 120, 800, 1, "px")));
      sizeSec.rows.appendChild(mkRow("Height", "Widget height without Onigiri.", mkNumber("focumon.manual_widget_height", 200, 120, 800, 1, "px")));
      host.appendChild(sizeSec.section);
    }
  }

  function renderBackupsPage(host) {
    const strip = el("div", "ags-meta-strip");
    const s1 = el("span");
    s1.appendChild(el("strong", "", String(backups.snapshot_count || 0)));
    s1.appendChild(document.createTextNode(" snapshots"));
    const s2 = el("span");
    s2.appendChild(el("strong", "", String(backups.archive_count || 0)));
    s2.appendChild(document.createTextNode(" archives"));
    const s3 = el("span", "", "Atomic saves with .bak");
    strip.appendChild(s1);
    strip.appendChild(el("span", "ags-meta-sep", "·"));
    strip.appendChild(s2);
    strip.appendChild(el("span", "ags-meta-sep", "·"));
    strip.appendChild(s3);
    host.appendChild(strip);

    const bkp = mkSection("Backups");
    const dir = backups.backup_dir || "Stored outside addons21";
    bkp.rows.appendChild(mkRow(
      "Create backup",
      dir,
      mkBtn("Back Up Now", "is-primary", async () => {
        const res = await runAction("backup_now");
        if (res && res.backups) backups = res.backups;
        toast((res && res.message) || "Backup saved");
        renderPage(false);
      }),
      { monoDesc: Boolean(backups.backup_dir), descTitle: backups.backup_dir || "" }
    ));
    bkp.rows.appendChild(mkRow(
      "Restore from mirror",
      "Restores missing files without overwriting newer ones.",
      mkBtn("Restore", "", async () => {
        const res = await runAction("restore_mirror");
        if (res && res.config) cfg = res.config;
        toast((res && res.message) || "Restored");
        renderPage(false);
      })
    ));
    host.appendChild(bkp.section);

    const maint = mkSection("Maintenance");
    maint.rows.appendChild(mkRow(
      "Import legacy add-ons",
      "Copies settings from standalone lofi.town and Focumon.",
      mkBtn("Run Import", "", async () => {
        const res = await runAction("rerun_migration");
        if (res && res.config) cfg = res.config;
        if (res && res.backups) backups = res.backups;
        toast((res && res.message) || "Import finished");
        renderPage(false);
      })
    ));
    maint.rows.appendChild(mkRow(
      "Reset settings",
      "Return all Lofimon preferences to defaults.",
      mkBtn("Reset…", "is-danger", async () => {
        const ok = await confirmAction(
          "Reset settings?",
          "All Lofimon preferences will return to their default values. Your backups will not be deleted.",
          "Reset defaults"
        );
        if (!ok) return;
        const res = await runAction("reset_defaults");
        if (res && res.ok) {
          cfg = res.config;
          if (res.platform) plat = res.platform;
          if (res.previews) Object.assign(previewCache, res.previews);
          toast("Settings reset");
          renderPage(false);
        }
      })
    ));
    host.appendChild(maint.section);
  }

  function renderPage(animate) {
    cleanupDropdowns();
    const meta = PAGE_META.find((p) => p.id === currentPage) || PAGE_META[0];
    currentPage = meta.id;
    setAccent(meta.accent, meta.accentFg);
    document.getElementById("agsPageTitle").textContent = meta.title;
    document.getElementById("agsPageDesc").textContent = meta.desc;
    const headActions = document.getElementById("agsHeadActions");
    headActions.innerHTML = "";
    const host = document.getElementById("agsPage");
    host.classList.remove("is-entering");
    host.innerHTML = "";
    renderNav();

    if (currentPage === "engine") renderEnginePage(host);
    else if (currentPage === "lofi_town") renderLofiPage(host, headActions);
    else if (currentPage === "focumon") renderFocumonPage(host, headActions);
    else if (currentPage === "backups") renderBackupsPage(host);

    if (animate !== false) {
      void host.offsetWidth;
      host.classList.add("is-entering");
    }
  }

  function switchPage(pageId) {
    const next = pageId === "general" ? "engine" : pageId;
    if (next === currentPage) return;
    currentPage = next;
    const scroller = document.querySelector(".ags-page-scroll");
    if (scroller) scroller.scrollTop = 0;
    renderPage(true);
  }
  window.AGS_SWITCH_PAGE = switchPage;

  const donateBtn = document.getElementById("agsDonate");
  if (donateBtn) {
    donateBtn.addEventListener("click", () => {
      runAction("open_donate");
    });
  }

  document.getElementById("agsDone").addEventListener("click", () => {
    bridgeCall("ags:done");
  });

  renderBridge();
  renderPage(false);
  document.documentElement.classList.remove("ags-booting");
})();
