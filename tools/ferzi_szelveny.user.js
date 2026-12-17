// ==UserScript==
// @name         Ferzi – egykattintásos Tippmixpro-szelvény
// @namespace    ferzi3dprint
// @version      1.0
// @description  A Ferzi value-bot Telegram-linkjéből a javasolt tippet a szelvényre teszi és beírja a tétet. A fogadást NEM teszi meg: a „Fogadás” gombot mindig te nyomod meg.
// @match        https://www.tippmixpro.hu/*
// @match        https://sports2.tippmixpro.hu/*
// @grant        GM.setValue
// @grant        GM.getValue
// @grant        GM_setValue
// @grant        GM_getValue
// @run-at       document-idle
// ==/UserScript==
(function () {
  "use strict";
  const KEY = "ferzi_pending", MAX_AGE = 3 * 60 * 1000;
  const set = (k, v) => (typeof GM !== "undefined" && GM.setValue) ? GM.setValue(k, v) : Promise.resolve(GM_setValue(k, v));
  const get = (k, d) => (typeof GM !== "undefined" && GM.getValue) ? GM.getValue(k, d) : Promise.resolve(GM_getValue(k, d));
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  function toast(msg, warn) {
    try {
      const d = document.createElement("div");
      d.textContent = "Ferzi: " + msg;
      d.style.cssText = "position:fixed;left:50%;top:14px;transform:translateX(-50%);z-index:2147483647;padding:10px 16px;border-radius:12px;" +
        "font:600 14px system-ui;box-shadow:0 6px 24px rgba(0,0,0,.35);color:#111;background:" + (warn ? "#ffb4a2" : "#c9f7b0");
      document.body.appendChild(d); setTimeout(() => d.remove(), 7000);
    } catch (e) {}
  }

  // React/Angular mezőbe érték beírása úgy, hogy a felület is észrevegye
  function typeInto(input, value) {
    const proto = Object.getPrototypeOf(input);
    const setter = Object.getOwnPropertyDescriptor(proto, "value") || Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
    input.focus(); setter.set.call(input, String(value));
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    input.blur();
  }

  function findStakeInput() {
    const ins = [...document.querySelectorAll("input")].filter(i => i.offsetParent !== null && /text|number|tel|^$/.test(i.type || ""));
    return ins.find(i => /stake|tet|tét|amount|osszeg|összeg/i.test((i.name || "") + (i.id || "") + (i.className || "") + (i.placeholder || "") + (i.getAttribute("aria-label") || "")))
        || ins.find(i => /tét/i.test((i.closest("[class*=lip],[class*=zelv],[class*=Slip]") || {}).innerText || ""));
  }

  async function fillStake(tet) {
    for (let i = 0; i < 40; i++) {               // max ~20 mp-ig várunk, hogy a szelvényen megjelenjen a tipp
      const inp = findStakeInput();
      if (inp) { typeInto(inp, tet); toast(`tét beírva: ${tet} Ft – ellenőrizd az oddsot, és nyomd meg a Fogadás gombot.`); return true; }
      await sleep(500);
    }
    return false;
  }

  async function onMain() {
    const m = location.hash.match(/ferzi=([^&]+)(?:&tet=(\d+))?(?:&odds=([\d.]*))?/);
    if (m) {
      const [oid, offer] = decodeURIComponent(m[1]).split(",");
      await set(KEY, JSON.stringify({ oid, offer, tet: m[2] || "", min: parseFloat(m[3] || "0") || 0, ts: Date.now(), added: false }));
      history.replaceState(null, "", location.pathname + location.search);
      toast("tipp betöltése…");
    }
    // a tét-mező lehet a főoldalon vagy az eseményes keretben is – mindkettő próbálkozik
    for (let i = 0; i < 60; i++) {
      const p = JSON.parse((await get(KEY, "null")) || "null");
      if (!p || Date.now() - p.ts > MAX_AGE) return;
      if (p.added && p.tet && !p.stakeDone) {
        if (await fillStake(p.tet)) { p.stakeDone = true; await set(KEY, JSON.stringify(p)); }
        return;
      }
      await sleep(500);
    }
  }

  async function onEvent() {
    for (let i = 0; i < 60; i++) {
      const p = JSON.parse((await get(KEY, "null")) || "null");
      if (!p || Date.now() - p.ts > MAX_AGE) return;
      if (p.added) {
        if (p.tet && !p.stakeDone && await fillStake(p.tet)) { p.stakeDone = true; await set(KEY, JSON.stringify(p)); }
        return;
      }
      let btn = document.querySelector(`button[data-ubt-label="${p.oid}"]`) || (p.offer && document.querySelector(`button[data-ubt-label="${p.offer}"]`));
      if (!btn && i === 6) {   // nincs a „Népszerű” fülön → „Összes” fül
        const tab = [...document.querySelectorAll("a,button,[role=tab]")].find(e => /^\s*összes\s*$/i.test(e.innerText || ""));
        if (tab) tab.click();
      }
      if (btn) {
        const odds = parseFloat(((btn.querySelector(".OddsButton__Odds") || btn).innerText || "").replace(",", "."));
        if (p.min && odds && odds < p.min) {
          toast(`az odds ${odds}-re esett (legalább ${p.min} kellene) – már nem éri meg, nem tettem a szelvényre.`, true);
          await set(KEY, "null"); return;
        }
        btn.scrollIntoView({ block: "center" }); btn.click();
        p.added = true; await set(KEY, JSON.stringify(p));
        toast(`szelvényre téve (${btn.title || ""} @ ${odds || "?"})`);
        if (p.tet && await fillStake(p.tet)) { p.stakeDone = true; await set(KEY, JSON.stringify(p)); }
        return;
      }
      await sleep(500);
    }
    toast("nem találtam a tippet ezen az oldalon – lehet, hogy levették.", true);
  }

  if (location.hostname.startsWith("sports2.")) onEvent(); else onMain();
})();
