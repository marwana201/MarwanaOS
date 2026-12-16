"""R4g/R4h GUI-acceptance driver — env-gated test scaffolding.

Activeert UITSLUITEND wanneer ``MARWANAI_ACCEPT_OUT`` in de
omgeving staat; normale launches worden hier volstrekt niet door
beïnvloed. Draait in de workspace-subprocess: injecteert een JS-driver
die de échte bridge + engine gebruikt voor de worksheet-flow
(request -> preview -> confirm/cancel) en rapporteert
voortgang/resultaten als JSON-bestand dat de parent-harness pollt
(stdout is bezet door de launcher-handshake-markers).

Env:
  MARWANAI_ACCEPT_OUT   pad van het JSON-resultaatbestand (verplicht)
  MARWANAI_ACCEPT_MODE  "worksheet" (default) | "cancel" | "multi" |
                        "double" | "spam" | "walkthrough" |
                        "anim_seed" | "anim_resume" | "animation" |
                        "anim_cancel" | "anim_owner_preview"
  MARWANAI_ACCEPT_KEEP_OPEN  "1" = na_afloop venster NIET destroyen
                        (owner-preview delivery)
"""
from __future__ import annotations

import json
import os
import threading
import time

_DRIVER_JS = r"""
(async () => {
  const out = {steps: {}, flows: []};
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  window.__r4g_events = [];
  window.__r4g_phase = 'init';
  const orig = window.MarwanAI && window.MarwanAI._onEvent;
  if (orig) {
    window.MarwanAI._onEvent = function (env) {
      try { window.__r4g_events.push(env); } catch (e) {}
      return orig.apply(this, arguments);
    };
  }
  const api = window.pywebview.api;
  const call = (op, payload) => api.mwai_call({
    v: 1, id: 'r4g' + Math.random().toString(36).slice(2, 10),
    op, session: null, payload});
  const callS = (op, payload, session) => api.mwai_call({
    v: 1, id: 'r4g' + Math.random().toString(36).slice(2, 10),
    op, session, payload});
  const evs = t => (window.__r4g_events || []).filter(e => e && e.type === t);
  const waitFor = async (pred, ms, step) => {
    step = step || 400; const t0 = Date.now();
    while (Date.now() - t0 < ms) {
      try { if (pred()) return true; } catch (e) {}
      await sleep(step);
    }
    return false;
  };
  const lastMsgs = n => evs('chat.message').slice(-(n || 3)).map(e => {
    const m = e.payload && e.payload.message;
    return m ? {role: m.role,
                content: String(m.content || '').slice(0, 300)} : null;
  }).filter(Boolean);
  const doneCount = () => evs('stream.done').length;

  // Één volledige worksheet-flow in een sessie.
  // request -> preview -> action ('ja'|'annuleer'|custom) -> done
  const wsFlow = async (topic, action, tag) => {
    const f = {tag, topic};
    const r1 = await callS('chat.send',
      {text: 'Maak een werkblad over ' + topic +
              ' voor havo 3, ongeveer 20 min', session: null}, null);
    const d1 = (r1 && r1.data) || {};
    f.send_request = (r1 && r1.ok && d1.accepted) ? 'PASS'
      : 'FAIL:' + JSON.stringify(r1).slice(0, 160);
    f.session_id = d1.session_id;
    f.sid = d1.session_id;
    const sid = d1.session_id;
    const baseDone = doneCount();
    const okPrev = await waitFor(() => evs('chat.message').some(e => {
      const m = e.payload && e.payload.message;
      return m && String(m.content || '').includes('WERKBLADVOORSTEL');
    }), 300000);
    f.preview = okPrev ? 'PASS' : 'FAIL:timeout';
    const okDone1 = await waitFor(() => doneCount() >= baseDone + 1,
      90000);
    f.first_done = okDone1 ? 'PASS' : 'FAIL:timeout';
    // kleine pauze: parent-harness kan hier IPC demonteren (ipc_fail)
    window.__r4g_phase = 'preview_seen_' + tag;
    await sleep(2500);
    const r2 = await callS('chat.send', {text: action, session: sid}, sid);
    const d2 = (r2 && r2.data) || {};
    f.confirm_send = (r2 && r2.ok && d2.accepted) ? 'PASS'
      : 'FAIL:' + JSON.stringify(r2).slice(0, 160);
    const ok2 = await waitFor(() => doneCount() >= baseDone + 2,
      120000);
    f.second_done = ok2 ? 'PASS' : 'FAIL:timeout';
    await sleep(3000);   // IPC POST + Math Studio-open moet landen
    f.last_messages = lastMsgs(3);
    out.flows.push(f);
    return f;
  };

  // ANIMATION_03: whiteboard.add_lesson is LEVEL_MUTATING → de echte
  // flow toont een tool.confirm.request-dialog. De driver keurt die
  // automatisch goed (test-driving; de dialog zelf is frontend-code).
  setInterval(() => {
    for (const e of (window.__r4g_events || [])) {
      if (e && e.type === 'tool.confirm.request' && !e.__auto_done) {
        e.__auto_done = true;
        const cid = e.payload && e.payload.confirm_id;
        out.steps = out.steps || {};
        out.steps['confirm_' + (cid || 'x')] = 'auto-approved';
        if (cid) {
          call('tool.confirm.respond',
               {confirm_id: cid, approved: true}).catch(() => {});
        }
      }
    }
  }, 400);

  // ANIMATION_03: één volledige animatie-flow in een sessie.
  // request -> ANIMATIEVOORSTEL -> edit -> undo -> preview ->
  // 'zet in een nieuwe les' -> placement-bevestiging.
  const animSend = async (sid, text, baseDone, waitMs) => {
    const r = sid === null || sid === undefined
      ? await call('chat.send', {text, session: null})
      : await callS('chat.send', {text, session: sid}, sid);
    const d = (r && r.data) || {};
    const ok = !!(r && r.ok && d.accepted);
    const done = await waitFor(() => doneCount() >= baseDone + 1,
      waitMs || 120000);
    return {ok, done, session_id: d.session_id};
  };
  const lastAssistant = () => {
    const ms = evs('chat.message').filter(e => {
      const m = e.payload && e.payload.message;
      return m && m.role === 'assistant';
    });
    const m = ms.length ? ms[ms.length - 1].payload.message : null;
    return m ? String(m.content || '') : '';
  };
  const animFlow = async (tag) => {
    const f = {tag};
    window.__r4g_phase = 'anim_request_' + tag;
    const r1 = await animSend(null,
      'Maak een interactieve animatie over de stelling van ' +
      'Pythagoras.', 0, 300000);
    f.send_request = r1.ok ? 'PASS' : 'FAIL';
    f.first_done = r1.done ? 'PASS' : 'FAIL:timeout';
    const sid = r1.session_id;
    f.sid = sid;
    out.session_id = sid;
    // user-bubbles renderen client-side; chat.message-events
    // bevatten alleen assistant-records. Informational tellen.
    const userMsgs = evs('chat.message').filter(e => {
      const m = e.payload && e.payload.message;
      return m && m.role === 'user' &&
        String(m.content || '').includes('Pythagoras');
    });
    f.user_msg_events = userMsgs.length;   // 0 = normal (frontend)
    f.preview_text = lastAssistant().includes('ANIMATIEVOORSTEL')
      ? 'PASS' : 'FAIL';
    // edit: vertraag
    window.__r4g_phase = 'anim_edit_' + tag;
    const base = doneCount();
    const e1 = await animSend(sid, 'vertraag de animatie', base);
    f.edit_send = e1.ok ? 'PASS' : 'FAIL';
    f.edit_done = e1.done ? 'PASS' : 'FAIL:timeout';
    f.edit_applied = /vertraag|aangepast|gewijzigd/i
      .test(lastAssistant()) ? 'PASS' : 'FAIL';
    // undo
    window.__r4g_phase = 'anim_undo_' + tag;
    const base2 = doneCount();
    const u1 = await animSend(sid, 'herstel vorige versie', base2);
    f.undo_send = u1.ok ? 'PASS' : 'FAIL';
    f.undo_done = u1.done ? 'PASS' : 'FAIL:timeout';
    f.undo_applied = /hersteld|vorige|undo/i
      .test(lastAssistant()) ? 'PASS' : 'FAIL';
    // preview (native preview — opent browser-tab)
    window.__r4g_phase = 'anim_preview_' + tag;
    const base3 = doneCount();
    const p1 = await animSend(sid, 'preview', base3, 90000);
    f.preview_send = p1.ok ? 'PASS' : 'FAIL';
    f.preview_done = p1.done ? 'PASS' : 'FAIL:timeout';
    f.preview_reply = /preview/i.test(lastAssistant())
      ? 'PASS' : 'FAIL';
    // annuleren niet nodig — door naar lesplaatsing
    window.__r4g_phase = 'anim_lesson_' + tag;
    const base4 = doneCount();
    const l1 = await animSend(sid, 'zet in een nieuwe les', base4,
      240000);
    f.lesson_send = l1.ok ? 'PASS' : 'FAIL';
    f.lesson_done = l1.done ? 'PASS' : 'FAIL:timeout';
    // plaatsing is async: 'Bezig met plaatsen' is GEEN eindstatus.
    // Wacht op het echte placement-resultaat (chat.message zonder
    // nieuwe stream.done) — whiteboard-host spin-up kan ~30s duren.
    const placementSeen = await waitFor(() => {
      const ms = evs('chat.message').filter(e => {
        const m = e.payload && e.payload.message;
        const c = m && m.role === 'assistant'
          ? String(m.content || '') : '';
        return /aangemaakt|geplaatst|staat klaar|mislukt|onbereikbaar|geweigerd|fout|niet geplaatst/i.test(c) &&
          !/Bezig met plaatsen/.test(c);
      });
      return ms.length > 0;
    }, 180000, 1000);
    f.placement_result = placementSeen ? 'PASS' : 'FAIL:timeout';
    const lt = lastAssistant();
    f.lesson_reply = lt ? lt.slice(0, 300) : '';
    f.lesson_placed = placementSeen &&
      /staat klaar|aangemaakt|geplaatst|toegevoegd|lesschap|wit\s?e?\s?bord/i.test(lt) &&
      !/niet geplaatst|mislukt|onbereikbaar|geweigerd|fout/i.test(lt)
      ? 'PASS' : (placementSeen ? 'REVIEW' : 'FAIL');
    f.last_messages = lastMsgs(4);
    out.flows.push(f);
    return f;
  };
  // ANIMATION_24A-FIX: echte les-flow — request -> preview -> 'ja'
  // -> placement. Rapporteert de letterlijke replies zodat de
  // parent kan verifiëren wat de docent zag én wat er in de
  // whiteboard landde (document_id via /__wb_state apart).
  const lessonFlow = async (tag, requestText) => {
    const f = {tag};
    window.__r4g_phase = 'lesson_request_' + tag;
    const r1 = await animSend(null, requestText, 0, 300000);
    f.send_request = r1.ok ? 'PASS' : 'FAIL';
    f.first_done = r1.done ? 'PASS' : 'FAIL:timeout';
    const sid = r1.session_id;
    f.sid = sid;
    out.session_id = sid;
    // les-preview: pagination/structuur in de assistant-reply
    const pv = await waitFor(() => {
      const t = lastAssistant();
      return /pagina|les|onderwerp|doel| Anatomy|structuur/i.test(t) &&
        t.length > 40;
    }, 180000, 800);
    f.preview_seen = pv ? 'PASS' : 'FAIL:timeout';
    f.preview_text = lastAssistant().slice(0, 400);
    window.__r4g_phase = 'lesson_confirm_' + tag;
    const base = doneCount();
    const c1 = await animSend(sid, 'ja', base, 240000);
    f.confirm_send = c1.ok ? 'PASS' : 'FAIL';
    f.confirm_done = c1.done ? 'PASS' : 'FAIL:timeout';
    // placement is async — wacht op het echte eindresultaat.
    // Let op: de LESVOORSTEL-preview bevat "pagina's" — die mag
    // NIET als placement-match tellen (WP-24A-FIX: false-positive).
    const placementSeen = await waitFor(() => {
      const ms = evs('chat.message').filter(e => {
        const m = e.payload && e.payload.message;
        const c = m && m.role === 'assistant'
          ? String(m.content || '') : '';
        return !/LESVOORSTEL|Bezig met plaatsen/.test(c) &&
          /staat klaar|aangemaakt|geplaatst|toegevoegd|mislukt|onbereikbaar|geweigerd|fout|niet geplaatst|Bevestigd|verborgen|objecten/i.test(c);
      });
      return ms.length > 0;
    }, 240000, 1000);
    f.placement_result = placementSeen ? 'PASS' : 'FAIL:timeout';
    const lt = lastAssistant();
    f.placement_reply = lt ? lt.slice(0, 400) : '';
    f.placement_ok = placementSeen &&
      /staat klaar|aangemaakt|geplaatst|toegevoegd/i.test(lt) &&
      !/niet geplaatst|mislukt|onbereikbaar|geweigerd/i.test(lt)
      ? 'PASS' : (placementSeen ? 'REVIEW' : 'FAIL');
    f.last_messages = lastMsgs(4);
    out.flows.push(f);
    return f;
  };
  const animCancelFlow = async (tag) => {
    const f = {tag: tag + '-cancel'};
    const r1 = await animSend(null,
      'Maak een animatie over de stelling van Pythagoras.', 0,
      300000);
    const sid = r1.session_id;
    f.sid = sid;
    const base = doneCount();
    const c1 = await animSend(sid, 'annuleer', base);
    f.cancel_send = c1.ok ? 'PASS' : 'FAIL';
    f.cancel_done = c1.done ? 'PASS' : 'FAIL:timeout';
    f.cancel_reply = /geannuleerd|cancel/i.test(lastAssistant())
      ? 'PASS' : 'FAIL';
    // na annuleren mag 'ja' GEEN document openen
    const base2 = doneCount();
    const j1 = await animSend(sid, 'ja', base2, 90000);
    f.post_cancel_ja = j1.done ? 'PASS' : 'FAIL:timeout';
    f.last_messages = lastMsgs(3);
    out.flows.push(f);
    return f;
  };

  try {
    const MODE = __MODE__;
    const RESUME_SID = __SID__;
    if (MODE === 'lesson24a') {
      // WP-24A-FIX: echte owner-flow voor de whiteboard-les.
      const req = (window.__MARWANAI_OWNER_REQUEST ||
        'les over de loodrechte middellijn');
      await lessonFlow('l24a', req);
      out.owner_ready = true;
    } else if (MODE === 'animation') {
      await animFlow('a1');
    } else if (MODE === 'anim_cancel') {
      await animCancelFlow('a1');
    } else if (MODE === 'anim_seed') {
      // ANIMATION_03: request alleen — proposal blijft open voor de
      // parent-side herstart-hervatting (anim_resume).
      const f = {tag: 'seed'};
      const r1 = await animSend(null,
        'Maak een interactieve animatie over de stelling van ' +
        'Pythagoras.', 0, 300000);
      f.send_request = r1.ok ? 'PASS' : 'FAIL';
      f.first_done = r1.done ? 'PASS' : 'FAIL:timeout';
      f.sid = r1.session_id;
      out.session_id = r1.session_id;
      f.preview_text = lastAssistant().includes('ANIMATIEVOORSTEL')
        ? 'PASS' : 'FAIL';
      out.flows.push(f);
    } else if (MODE === 'anim_owner_preview') {
      // WP-06 owner delivery: request -> ANIMATIEVOORSTEL -> 'preview'
      // -> stop. Preview (browser) + sessie blijven open voor de
      // eigenaar — GEEN lesplaatsing, GEEN further automate.
      const f = {tag: 'owner_preview'};
      // ANIMATION_08A: MARWANAI_OWNER_REQUEST kan de request
      // overschrijven (bv. 'bedenk zelf …' of variant-verzoek).
      const ownReq = (window.__MARWANAI_OWNER_REQUEST ||
        'Maak een interactieve animatie over de stelling van ' +
        'Pythagoras.');
      const r1 = await animSend(null, ownReq, 0, 300000);
      f.send_request = r1.ok ? 'PASS' : 'FAIL';
      f.first_done = r1.done ? 'PASS' : 'FAIL:timeout';
      const sid = r1.session_id;
      f.sid = sid;
      out.session_id = sid;
      f.preview_text = lastAssistant().includes('ANIMATIEVOORSTEL')
        ? 'PASS' : 'FAIL';
      const baseP = doneCount();
      const p1 = await animSend(sid, 'preview', baseP, 90000);
      f.preview_send = p1.ok ? 'PASS' : 'FAIL';
      f.preview_done = p1.done ? 'PASS' : 'FAIL:timeout';
      f.preview_reply = /preview/i.test(lastAssistant())
        ? 'PASS' : 'FAIL';
      f.last_messages = lastMsgs(3);
      out.flows.push(f);
      out.owner_ready = true;
    } else if (MODE === 'anim_resume') {
      // hervat de open animatie-flow na procesherstart
      const f = {tag: 'resume', sid: RESUME_SID};
      const base = doneCount();
      const r = await animSend(RESUME_SID, 'ja', base, 90000);
      f.resume_send = r.ok ? 'PASS' : 'FAIL';
      f.resume_done = r.done ? 'PASS' : 'FAIL:timeout';
      f.last_messages = lastMsgs(3);
      out.flows.push(f);
    } else if (MODE === 'cancel') {
      await wsFlow('breuken', 'annuleer', 'cancel');
    } else if (MODE === 'multi') {
      // twee worksheets achter elkaar in DEZELFDE sessie
      const f1 = await wsFlow('breuken', 'ja', 'w1');
      // tweede request in dezelfde sessie
      const sid = f1.sid;
      const r = await callS('chat.send',
        {text: 'Maak nu een werkblad over procenten voor havo 3, ' +
                'ongeveer 15 min', session: sid}, sid);
      const okPrev = await waitFor(() => evs('chat.message').some(e => {
        const m = e.payload && e.payload.message;
        return m && String(m.content || '').includes('WERKBLADVOORSTEL') &&
               String(m.content || '').includes('Procenten');
      }), 300000);
      out.steps.second_preview = okPrev ? 'PASS' : 'FAIL:timeout';
      await sleep(2500);
      const r3 = await callS('chat.send', {text: 'ja', session: sid}, sid);
      const d3 = (r3 && r3.data) || {};
      out.steps.second_confirm =
        (r3 && r3.ok && d3.accepted) ? 'PASS' : 'FAIL';
      await waitFor(() => doneCount() >= 4, 120000);
      await sleep(3000);
      out.last_messages = lastMsgs(4);
    } else if (MODE === 'double') {
      const f = await wsFlow('breuken', 'ja', 'w1');
      // direct nog een 'ja' in dezelfde sessie — na open is de wf
      // gepopt; dit wordt een gewoon chatbericht (provider).
      const sid = f.sid;
      window.__r4g_phase = 'double_confirm';
      const baseDone = doneCount();
      const r3 = await callS('chat.send', {text: 'ja', session: sid}, sid);
      const d3 = (r3 && r3.data) || {};
      out.steps.double_send =
        (r3 && r3.ok && d3.accepted) ? 'PASS' : 'FAIL:' +
        JSON.stringify(r3).slice(0, 160);
      const ok3 = await waitFor(() => doneCount() >= baseDone + 1,
        90000);
      out.steps.double_done = ok3 ? 'PASS' : 'FAIL:timeout';
      await sleep(2000);
      out.last_messages = lastMsgs(3);
    } else if (MODE === 'spam') {
      // preview opbouwen, dan 3x 'ja' binnen ~1s — busy-gate mag maar
      // één accept geven; expect exact 1 MathStudio-open (parent-side)
      const f = {tag: 'spam'};
      const r1 = await callS('chat.send',
        {text: 'Maak een werkblad over breuken voor havo 3, ' +
                'ongeveer 20 min', session: null}, null);
      const d1 = (r1 && r1.data) || {};
      f.send_request = (r1 && r1.ok && d1.accepted) ? 'PASS' : 'FAIL';
      const sid = d1.session_id;
      f.sid = sid;
      const baseDone = doneCount();
      const okPrev = await waitFor(() => evs('chat.message').some(e => {
        const m = e.payload && e.payload.message;
        return m && String(m.content || '').includes('WERKBLADVOORSTEL');
      }), 300000);
      f.preview = okPrev ? 'PASS' : 'FAIL:timeout';
      await waitFor(() => doneCount() >= baseDone + 1, 90000);
      window.__r4g_phase = 'preview_seen_spam';
      await sleep(2500);
      f.spam_results = [];
      // drie confirms zo goed als tegelijk afvuren — de busy-gate mag
      // hooguit één accept geven
      const spamCalls = [0, 1, 2].map(() =>
        callS('chat.send', {text: 'ja', session: sid}, sid));
      const spamRes = await Promise.all(spamCalls);
      for (const rr of spamRes) {
        const dd = (rr && rr.data) || {};
        f.spam_results.push({
          ok: !!(rr && rr.ok),
          accepted: !!dd.accepted,
          reason: dd.reason || null});
      }
      await waitFor(() => doneCount() >= baseDone + 2, 120000);
      await sleep(3000);
      f.last_messages = lastMsgs(3);
      out.flows.push(f);
      out.steps = Object.assign(out.steps, f);
    } else if (MODE === 'walkthrough') {
      /* 14-stappen praticum op bridge-niveau */
      const w = out.steps;
      const d = r => (r && r.data) || {};
      w.ping = d(await call('lifecycle.ping')).pong ? 'PASS' : 'FAIL';
      const ls = d(await call('session.list', {}));
      w.session_list = Array.isArray(ls.sessions) ? 'PASS' : 'FAIL';
      const nc = d(await call('session.create', {}));
      const sid = nc.id;
      out.session_id = sid;
      w.session_create = sid ? 'PASS' : 'FAIL';
      // 4. echt gesprek (provider-afhankelijk)
      const baseDone = doneCount();
      const r1 = await callS('chat.send',
        {text: 'Wat is 2 + 2? Antwoord kort.', session: sid}, sid);
      const d1 = (r1 && r1.data) || {};
      w.chat_send = (r1 && r1.ok && d1.accepted) ? 'PASS' : 'FAIL';
      const okD = await waitFor(() => doneCount() >= baseDone + 1,
        180000);
      w.chat_done = okD ? 'PASS' : 'MODEL-DEPENDENT:timeout';
      const sg = d(await call('session.get', {id: sid}));
      const msgs = (sg.messages || []);
      w.chat_persisted = msgs.length >= 2 ? 'PASS' : 'FAIL';
      // 5. wiskunde in antwoord (model-afhankelijk)
      const lastA = [...msgs].reverse().find(m => m.role === 'assistant');
      w.math_in_answer = lastA && /[\$\\^{}_]/.test(lastA.content || '')
        ? 'PASS' : 'MODEL-DEPENDENT:no-math';
      // 6-9. worksheet flow
      const f = await wsFlow('breuken', 'ja', 'wt');
      for (const k of Object.keys(f)) {
        w['wt_' + k] = f[k];
      }
      // 10. terug naar chat: session.get werkt
      w.session_reopen = d(await call('session.get', {id: sid}))
        .messages ? 'PASS' : 'FAIL';
      // 11-13. provider state + interfacepref config is parent-side
      const ps = d(await call('provider.state', {}));
      w.provider_state = ps.choice_label ? 'PASS' : 'FAIL';
      const al = d(await call('attachments.list', {}));
      w.attachments = Array.isArray(al.pending) ? 'PASS' : 'FAIL';
      // 14. opslaan/verify domeinobjecten
      w.dom_composer = !!document.querySelector('#composer-input, ' +
        '[contenteditable], textarea');
    } else {
      // default: worksheet confirm-flow
      await wsFlow('breuken', 'ja', 'w1');
    }
    out.last_messages = lastMsgs(4);
    out.done_count = doneCount();
    window.__r4g_phase = 'finished';
  } catch (e) {
    out.error = String(e && e.stack || e);
    window.__r4g_phase = 'error';
  }
  window.__r4g_results = JSON.stringify(out);
})()
"""


def maybe_start(win) -> bool:
    """Start de acceptatie-driver als MARWANAI_ACCEPT_OUT gezet is.
    Returnt True wanneer de driver actief is."""
    out = os.environ.get("MARWANAI_ACCEPT_OUT")
    if not out:
        return False
    mode = os.environ.get("MARWANAI_ACCEPT_MODE", "worksheet")
    threading.Thread(target=_worker, args=(win, out, mode),
                     daemon=True, name="r4g-accept").start()
    return True


def _write(path: str, data: dict):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def _worker(win, out_path: str, mode: str):
    state = {"phase": "waiting_api", "mode": mode, "results": None}
    try:
        _write(out_path, state)
    except Exception:
        return
    # pywebview/js_api pas beschikbaar als de pagina geladen is
    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            if win.evaluate_js(
                    "!!(window.pywebview && window.pywebview.api && "
                    "typeof window.pywebview.api.mwai_call === 'function')"):
                break
        except Exception:
            pass
        time.sleep(0.25)
    else:
        state["phase"] = "fail:no_api"
        _write(out_path, state)
        return
    own_req = os.environ.get("MARWANAI_OWNER_REQUEST")
    if own_req:
        try:
            win.evaluate_js(
                "window.__MARWANAI_OWNER_REQUEST = "
                + json.dumps(own_req))
        except Exception:
            pass
    js = _DRIVER_JS.replace("__MODE__", json.dumps(mode))
    js = js.replace("__SID__",
                    json.dumps(os.environ.get(
                        "MARWANAI_ACCEPT_SID") or ""))
    try:
        win.evaluate_js(js)
    except Exception as exc:
        state["phase"] = f"fail:inject:{type(exc).__name__}"
        _write(out_path, state)
        return
    state["phase"] = "driver_running"
    _write(out_path, state)
    last_phase = None
    end = time.time() + 560
    while time.time() < end:
        try:
            res = win.evaluate_js("window.__r4g_results || null")
            phase = win.evaluate_js("window.__r4g_phase || null")
        except Exception:
            res = phase = None
        if phase and phase != last_phase:
            last_phase = phase
            state["phase"] = phase
            _write(out_path, state)
        if res:
            try:
                state["results"] = (json.loads(res)
                                    if isinstance(res, str) else res)
            except Exception:
                state["results"] = {"raw": str(res)[:2000]}
            state["phase"] = "done"
            _write(out_path, state)
            if os.environ.get("MARWANAI_ACCEPT_KEEP_OPEN"):
                # owner-preview delivery: laat venster + preview open
                return
            try:
                win.destroy()
            except Exception:
                pass
            return
        time.sleep(0.5)
    state["phase"] = "fail:timeout"
    _write(out_path, state)
    if os.environ.get("MARWANAI_ACCEPT_KEEP_OPEN"):
        return
    try:
        win.destroy()
    except Exception:
        pass
