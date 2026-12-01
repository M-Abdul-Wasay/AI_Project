/*
 * Ilm chat widget (styled after the Ilm proposal deck: navy / electric blue / amber, Segoe UI) - a floating Ilm logo that pops open a chat panel.
 * Drop it on any page:  <script src="http://127.0.0.1:8000/ui/ilm-widget.js"></script>
 * Backend URL = the origin this script was loaded from (override with window.ILM_BACKEND = "http://...").
 * No libraries: Markdown rendering and streaming are done here so it works fully offline.
 */
(function () {
  "use strict";
  if (window.__ilmWidget) return;
  window.__ilmWidget = true;

  const SCRIPT = document.currentScript;
  const SCRIPT_URL = SCRIPT && SCRIPT.src ? new URL(SCRIPT.src, location.href) : null;
  const API = (window.ILM_BACKEND ||
    (SCRIPT_URL && SCRIPT_URL.protocol.startsWith("http") ? SCRIPT_URL.origin : "http://127.0.0.1:8000")).replace(/\/$/, "");
  const LOGO = SCRIPT_URL ? new URL("assets/ilm-mark.png", SCRIPT_URL).href : API + "/ui/assets/ilm-mark.png";
  const KEY = "ilm-widget-v1";

  // ------------------------------------------------------------ state
  const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } })();
  const state = {
    session: saved.session || newId(),
    messages: Array.isArray(saved.messages) ? saved.messages.slice(-40) : [],
    folder: saved.folder || "",
    open: false,
    wide: !!saved.wide,
    busy: false,
    controller: null,
  };
  function newId() { return (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)); }
  function persist() {
    try {
      localStorage.setItem(KEY, JSON.stringify({
        session: state.session, folder: state.folder, wide: state.wide,
        messages: state.messages.filter(m => !m.pending).slice(-40).map(m => ({
          role: m.role, text: m.text, error: m.error, sources: m.sources, stats: m.stats, file: m.file,
          slides: m.slides, focus_file: m.focus_file })),
      }));
    } catch (e) { /* storage full or blocked: not important */ }
  }

  // ------------------------------------------------------------ styles
  const css = `
  .ilm-root{--navy:#0E1530;--navy-2:#1B2A5B;--slate:#4B5675;--muted:#8A94AB;--line:#DCE2F0;--line-2:#E8ECF5;
    --blue:#3B5BFF;--blue-2:#2F6BFF;--blue-soft:#DDE4FF;--teal:#0EA5A0;--amber:#F5A524;--red:#B23A48;--card:#FFFFFF;
    --shadow:0 8px 24px -12px rgba(27,42,91,.28);--font:"Segoe UI",system-ui,-apple-system,sans-serif;
    position:fixed;right:28px;bottom:28px;z-index:2147483000;font:15px/1.55 var(--font);color:var(--navy);-webkit-font-smoothing:antialiased}
  .ilm-root *{box-sizing:border-box}
  .ilm-eyebrow{font-size:10.5px;font-weight:600;letter-spacing:.18em;text-transform:uppercase;color:var(--muted)}
  /* launcher: the logo on a white card, like the deck */
  .ilm-launch{width:64px;height:64px;border-radius:18px;border:1px solid var(--line-2);padding:9px;cursor:pointer;background:var(--card);
    box-shadow:0 14px 34px -12px rgba(27,42,91,.45);transition:transform .2s ease,box-shadow .2s ease;position:relative;display:block;margin-left:auto}
  .ilm-launch:hover{transform:translateY(-2px);box-shadow:0 18px 40px -12px rgba(59,91,255,.45)}
  .ilm-launch:focus-visible{outline:3px solid var(--blue);outline-offset:3px}
  .ilm-launch img{width:100%;height:100%;display:block;object-fit:contain}
  .ilm-dot{position:absolute;top:-4px;right:-4px;width:14px;height:14px;border-radius:50%;border:3px solid #fff;background:var(--muted)}
  .ilm-root .ok{--led:var(--teal)}.ilm-root .warn{--led:var(--amber)}.ilm-root .bad{--led:var(--red)}
  .ilm-dot.ok,.ilm-dot.warn,.ilm-dot.bad{background:var(--led)}
  /* panel: mint-to-periwinkle gradient with the big soft circle */
  .ilm-panel{position:absolute;right:0;bottom:82px;width:410px;height:min(660px,calc(100vh - 124px));
    background:linear-gradient(165deg,#EEF2FB 0%,#E4F1F3 55%,#D7EEEB 100%);border:1px solid rgba(255,255,255,.8);border-radius:16px;
    box-shadow:0 30px 70px -20px rgba(14,21,48,.38);display:flex;flex-direction:column;overflow:hidden;overflow:clip;isolation:isolate;
    transform-origin:bottom right;transform:translateY(14px) scale(.96);opacity:0;pointer-events:none;
    transition:transform .24s cubic-bezier(.2,.8,.2,1),opacity .18s ease,width .25s ease,height .25s ease}
  .ilm-panel::before{content:"";position:absolute;z-index:-1;width:520px;height:520px;border-radius:50%;right:-260px;top:-170px;
    background:radial-gradient(circle,rgba(190,203,255,.85) 0%,rgba(199,210,254,.55) 55%,rgba(199,210,254,0) 72%)}
  .ilm-root.open .ilm-panel{transform:none;opacity:1;pointer-events:auto}
  .ilm-root.wide .ilm-panel{width:min(780px,calc(100vw - 56px));height:min(840px,calc(100vh - 124px))}
  .ilm-head{display:flex;align-items:center;gap:10px;padding:16px 12px 10px 18px}
  .ilm-head .ilm-mark{width:30px;height:42px;object-fit:contain;flex:none}
  .ilm-title{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
  .ilm-word{font-size:24px;line-height:1;font-weight:600;letter-spacing:-.01em;color:var(--navy)}
  .ilm-status{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--slate);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .ilm-led{width:7px;height:7px;border-radius:50%;background:var(--led,var(--muted));flex:none;box-shadow:0 0 0 3px rgba(138,148,171,.18)}
  .ilm-icon{width:34px;height:34px;border:0;border-radius:9px;background:transparent;color:var(--slate);cursor:pointer;display:grid;place-items:center}
  .ilm-icon:hover{background:rgba(255,255,255,.8);color:var(--navy)}.ilm-icon svg{width:18px;height:18px}
  .ilm-icon:focus-visible{outline:2px solid var(--blue)}
  .ilm-scope{display:flex;align-items:center;gap:10px;padding:2px 18px 12px}
  .ilm-scope select{flex:1;min-width:0;background:var(--card);color:var(--navy);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font:inherit;font-size:13.5px;cursor:pointer}
  .ilm-scope select:focus{outline:2px solid var(--blue);outline-offset:0}
  .ilm-body{flex:1;overflow-y:auto;padding:6px 18px 18px;display:flex;flex-direction:column;gap:14px;scrollbar-width:thin;scrollbar-color:#C3CBE0 transparent}
  /* welcome: headline + card list, mirroring the deck's slides */
  .ilm-welcome{padding:10px 0 0}
  .ilm-welcome h3{margin:4px 0 6px;font-size:28px;line-height:1.15;font-weight:600;letter-spacing:-.015em;color:var(--navy)}
  .ilm-welcome p{margin:0 0 16px;color:var(--slate);font-size:14.5px}
  .ilm-chips{display:flex;flex-direction:column;gap:8px}
  .ilm-chip{display:flex;align-items:baseline;gap:12px;width:100%;border:1px solid var(--line-2);background:var(--card);color:var(--slate);
    border-radius:8px;padding:12px 14px;font:inherit;font-size:14px;cursor:pointer;text-align:left;box-shadow:var(--shadow);transition:transform .15s ease,border-color .15s ease}
  .ilm-chip b{flex:none;width:62px;font-size:10.5px;font-weight:600;letter-spacing:.16em;color:var(--teal)}
  .ilm-chip:hover{border-color:var(--blue);transform:translateX(2px);color:var(--navy)}
  .ilm-chip:focus-visible{outline:2px solid var(--blue)}
  /* messages */
  .ilm-msg{display:flex;flex-direction:column;max-width:100%}
  .ilm-msg.user{align-items:flex-end}
  .ilm-bubble{max-width:86%;padding:10px 14px;border-radius:10px;overflow-wrap:anywhere}
  .ilm-msg.user .ilm-bubble{background:var(--blue);color:#fff;white-space:pre-wrap;box-shadow:0 8px 20px -10px rgba(59,91,255,.7)}
  .ilm-msg.bot .ilm-bubble{max-width:100%;width:100%;background:var(--card);border:1px solid var(--line-2);box-shadow:var(--shadow);padding:14px 16px;color:var(--slate)}
  .ilm-msg.error .ilm-bubble{border-left:3px solid var(--red);color:var(--red)}
  .ilm-meta{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:8px;font-size:12px;color:var(--muted)}
  .ilm-meta .ilm-eyebrow{color:var(--teal);margin-right:2px}
  .ilm-src{background:rgba(255,255,255,.75);border:1px solid var(--line);border-radius:999px;padding:2px 10px;color:var(--slate);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .ilm-spacer{flex:1}
  .ilm-copy{border:0;background:transparent;color:var(--muted);cursor:pointer;font:inherit;font-size:12px;padding:2px 6px;border-radius:6px}
  .ilm-copy:hover{background:rgba(255,255,255,.8);color:var(--navy)}
  .ilm-file{display:inline-flex;align-items:center;gap:6px;margin-top:10px;padding:8px 14px;border-radius:999px;background:var(--blue);color:#fff!important;text-decoration:none;font-weight:600;font-size:12px;letter-spacing:.08em;text-transform:uppercase}
  .ilm-progress{height:3px;border-radius:3px;background:var(--line-2);overflow:hidden;margin-bottom:10px}
  .ilm-progress i{display:block;height:100%;background:var(--blue);transition:width .3s ease}
  .ilm-typing{display:inline-flex;gap:5px;padding:4px 0}.ilm-typing i{width:7px;height:7px;border-radius:50%;background:var(--blue);animation:ilm-b 1.2s infinite ease-in-out}
  .ilm-typing i:nth-child(2){animation-delay:.15s}.ilm-typing i:nth-child(3){animation-delay:.3s;background:var(--amber)}
  @keyframes ilm-b{0%,80%,100%{opacity:.35;transform:translateY(0)}40%{opacity:1;transform:translateY(-4px)}}
  .ilm-foot{padding:12px 14px 14px;display:flex;gap:8px;align-items:flex-end;background:rgba(255,255,255,.6);border-top:1px solid rgba(220,226,240,.8);backdrop-filter:blur(8px)}
  .ilm-foot textarea{flex:1;resize:none;border:1px solid var(--line);background:var(--card);color:var(--navy);border-radius:10px;padding:10px 12px;font:inherit;
    max-height:140px;min-height:44px;outline:none;overflow-y:hidden;line-height:1.45;transition:border-color .15s ease,box-shadow .15s ease}
  .ilm-foot textarea::placeholder{color:var(--muted)}
  .ilm-foot textarea:focus{border-color:var(--blue);box-shadow:0 0 0 3px var(--blue-soft)}
  .ilm-send{width:44px;height:44px;border:0;border-radius:10px;background:var(--blue);color:#fff;cursor:pointer;display:grid;place-items:center;flex:none;transition:background .15s ease}
  .ilm-send:hover{background:var(--blue-2)}.ilm-send:disabled{background:#B7C3EE;cursor:default}.ilm-send svg{width:20px;height:20px}
  .ilm-send.stop{background:var(--navy-2)}
  .ilm-send:focus-visible{outline:2px solid var(--navy);outline-offset:2px}
  /* rendered Markdown */
  .ilm-md{font-size:14.5px;line-height:1.6}
  .ilm-md>*:first-child{margin-top:0}.ilm-md>*:last-child{margin-bottom:0}
  .ilm-md p{margin:0 0 10px}.ilm-md strong{color:var(--navy);font-weight:600}
  .ilm-md h1,.ilm-md h2,.ilm-md h3,.ilm-md h4{margin:18px 0 8px;line-height:1.3;color:var(--navy);font-weight:600}
  .ilm-md h1{font-size:20px}.ilm-md h2{font-size:17px;letter-spacing:-.005em}.ilm-md h3{font-size:15.5px}
  .ilm-md h4{font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;color:var(--teal)}
  .ilm-md ul,.ilm-md ol{margin:0 0 10px;padding-left:20px}.ilm-md li{margin:4px 0}.ilm-md li>ul,.ilm-md li>ol{margin:4px 0}
  .ilm-md li::marker{color:var(--blue);font-weight:600}
  .ilm-md code{background:#F1F4FB;border:1px solid var(--line-2);color:var(--navy-2);padding:1px 6px;border-radius:5px;font:13px/1.5 "Cascadia Code",Consolas,monospace}
  .ilm-md pre{background:var(--navy);color:#DCE2F0;padding:12px 14px;border-radius:8px;overflow-x:auto;margin:0 0 10px}
  .ilm-md pre code{background:none;border:0;padding:0;color:inherit}
  .ilm-md blockquote{margin:0 0 10px;padding:8px 12px;border-left:3px solid var(--teal);color:var(--slate);background:#F3FAFA;border-radius:0 8px 8px 0}
  .ilm-md table{border-collapse:collapse;margin:0 0 12px;font-size:13.5px;display:block;overflow-x:auto;max-width:100%}
  .ilm-md th,.ilm-md td{border-bottom:1px solid var(--line);padding:7px 12px;text-align:left}
  .ilm-md th{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);font-weight:600;border-bottom:2px solid var(--line)}
  .ilm-md hr{border:0;border-top:1px solid var(--line);margin:14px 0}
  .ilm-md a{color:var(--blue);text-decoration:none;font-weight:600}.ilm-md a:hover{text-decoration:underline}
  .ilm-md .ilm-cite{display:inline-block;font-size:11.5px;font-weight:600;color:var(--blue);background:var(--blue-soft);border-radius:999px;padding:0 8px;margin:0 1px;vertical-align:1px;white-space:nowrap}
  .ilm-md .ilm-cite{border:0;font-family:inherit;line-height:1.6;cursor:pointer;transition:background .15s ease,color .15s ease}
  .ilm-md .ilm-cite:hover{background:var(--blue);color:#fff}
  .ilm-md .ilm-cite.off{cursor:default;color:var(--slate);background:var(--line-2)}
  .ilm-md .ilm-cite.off:hover{color:var(--slate);background:var(--line-2)}
  button.ilm-src{font:inherit;font-size:12px;cursor:pointer}
  button.ilm-src:hover{border-color:var(--blue);color:var(--blue)}
  /* slide viewer */
  .ilm-viewer{position:absolute;inset:0;z-index:5;display:flex;flex-direction:column;background:linear-gradient(165deg,#EEF2FB 0%,#E4F1F3 60%,#D7EEEB 100%);
    opacity:0;transform:translateY(10px);pointer-events:none;transition:opacity .18s ease,transform .2s ease}
  .ilm-viewer.show{opacity:1;transform:none;pointer-events:auto}
  .ilm-vhead{display:flex;align-items:flex-start;gap:10px;padding:16px 12px 10px 18px}
  .ilm-vhead div{flex:1;min-width:0}
  .ilm-vhead .ilm-eyebrow{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .ilm-vtitle{margin:4px 0 0;font-size:19px;line-height:1.25;font-weight:600;color:var(--navy)}
  .ilm-vbody{flex:1;overflow:auto;padding:4px 18px 12px}
  .ilm-vframe{position:relative;background:var(--card);border-radius:8px;box-shadow:var(--shadow);border:1px solid var(--line-2);overflow:hidden;min-height:120px}
  .ilm-vframe img{display:block;width:100%;height:auto}
  .ilm-vframe img[hidden]{display:none}
  .ilm-vwait{padding:34px 18px;text-align:center;color:var(--slate);font-size:13.5px}
  .ilm-vwait i{display:block;width:34px;height:34px;margin:0 auto 12px;border-radius:50%;border:3px solid var(--blue-soft);border-top-color:var(--blue);animation:ilm-spin .9s linear infinite}
  @keyframes ilm-spin{to{transform:rotate(360deg)}}
  .ilm-vtext{margin-top:12px;background:rgba(255,255,255,.7);border:1px solid var(--line-2);border-radius:8px;padding:12px 14px;color:var(--slate);font-size:13.5px;white-space:pre-wrap;max-height:220px;overflow:auto}
  .ilm-vtext:empty{display:none}
  .ilm-vfoot{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:12px 18px 16px}
  .ilm-vfoot span{font-size:12px;font-weight:600;letter-spacing:.14em;color:var(--muted)}
  .ilm-vbtn{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--card);color:var(--navy);border-radius:999px;padding:7px 14px;font:inherit;font-size:13px;font-weight:600;cursor:pointer}
  .ilm-vbtn:hover:not(:disabled){border-color:var(--blue);color:var(--blue)}
  .ilm-vbtn:disabled{opacity:.4;cursor:default}
  .ilm-vbtn:focus-visible{outline:2px solid var(--blue)}
  .ilm-md .ilm-answer{background:#FFF7E9;border-left:3px solid var(--amber);border-radius:0 8px 8px 0;padding:10px 12px;color:var(--navy)}
  @media (max-width:520px){.ilm-root{right:16px;bottom:16px}.ilm-panel,.ilm-root.wide .ilm-panel{position:fixed;inset:0;width:auto;height:auto;border-radius:0}
    .ilm-root.open .ilm-launch{display:none}}
  @media (prefers-reduced-motion:reduce){.ilm-panel,.ilm-launch,.ilm-chip{transition:none}.ilm-typing i{animation:none}}
  
  `;

  // ------------------------------------------------------------ markdown
  function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }

  function inline(s) {
    // s is already HTML-escaped
    const codes = [];
    s = s.replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return "\u0000" + (codes.length - 1) + "\u0000"; });
    s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
         .replace(/__(.+?)__/g, "<strong>$1</strong>")
         .replace(/(^|[^*\w])\*(?!\s)(.+?)\*(?!\w)/g, "$1<em>$2</em>")
         .replace(/(^|[^_\w])_(?!\s)(.+?)_(?!\w)/g, "$1<em>$2</em>")
         .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
         .replace(/\[((?:Slides?|Pages?)\s[^\]]{1,120})\]/gi, (_, c) => `<button type="button" class="ilm-cite" data-cite="${c}" title="Open ${c}">${c.replace(/\s+of\s+.*$/i, "").replace(/\s+-\s+.*$/, "")}</button>`);
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => "<code>" + codes[+i] + "</code>");
  }

  function renderMarkdown(src) {
    const lines = esc(src.replace(/\r\n?/g, "\n")).split("\n");
    let html = "", i = 0;
    const isTableSep = l => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
    const cells = l => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => inline(c.trim()));

    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }

      let m = line.match(/^\s*```\s*([\w+-]*)/);
      if (m) {                                             // fenced code (also while still streaming)
        const buf = []; i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) buf.push(lines[i++]);
        i++;
        html += "<pre><code>" + buf.join("\n") + "</code></pre>";
        continue;
      }
      if ((m = line.match(/^\s*(#{1,4})\s+(.*)$/))) {
        const n = m[1].length; html += `<h${n}>${inline(m[2].replace(/\s*#+\s*$/, ""))}</h${n}>`; i++; continue;
      }
      if ((m = line.match(/^\s*==\s*(.+?)\s*==\s*$/))) { html += `<h2>${inline(m[1])}</h2>`; i++; continue; }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { html += "<hr>"; i++; continue; }
      if (/^\s*&gt;/.test(line)) {
        const buf = [];
        while (i < lines.length && /^\s*&gt;/.test(lines[i])) buf.push(lines[i++].replace(/^\s*&gt;\s?/, ""));
        html += "<blockquote>" + renderMarkdown(unesc(buf.join("\n"))) + "</blockquote>";
        continue;
      }
      if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        const head = cells(line); i += 2;
        let t = "<table><thead><tr>" + head.map(c => `<th>${c}</th>`).join("") + "</tr></thead><tbody>";
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          t += "<tr>" + cells(lines[i]).map(c => `<td>${c}</td>`).join("") + "</tr>"; i++;
        }
        html += t + "</tbody></table>";
        continue;
      }
      if (/^\s*([-*+•]|\d+[.)])\s+/.test(line)) {          // lists, with nesting by indentation
        const items = [];
        while (i < lines.length) {
          const l = lines[i];
          const lm = l.match(/^(\s*)([-*+•]|\d+[.)])\s+(.*)$/);
          if (lm) { items.push({ indent: lm[1].replace(/\t/g, "    ").length, ordered: /\d/.test(lm[2]), start: parseInt(lm[2], 10), text: lm[3] }); i++; continue; }
          if (l.trim() && /^\s{2,}/.test(l) && items.length) { items[items.length - 1].text += " " + l.trim(); i++; continue; }
          break;
        }
        html += buildList(items, 0, items.length);
        continue;
      }
      const buf = [];                                      // paragraph
      while (i < lines.length && lines[i].trim() && !/^\s*(#{1,4}\s|```|&gt;|([-*+•]|\d+[.)])\s+)/.test(lines[i]) &&
             !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))) buf.push(lines[i++]);
      if (!buf.length) { buf.push(lines[i++]); }
      const text = buf.map(inline).join("<br>");
      html += /^\s*(&lt;)?\s*<strong>\s*(Final\s+)?Answer:?/i.test(text) ? `<p class="ilm-answer">${text}</p>` : `<p>${text}</p>`;
    }
    return html;
  }
  function unesc(s) { return s.replace(/&gt;/g, ">").replace(/&lt;/g, "<").replace(/&quot;/g, '"').replace(/&amp;/g, "&"); }
  function buildList(items, from, to) {
    if (from >= to) return "";
    const base = items[from].indent, ordered = items[from].ordered;
    const startAttr = ordered && items[from].start > 1 ? ` start="${items[from].start}"` : "";
    let out = ordered ? `<ol${startAttr}>` : "<ul>", k = from;
    while (k < to) {
      let j = k + 1;
      while (j < to && items[j].indent > base) j++;
      out += "<li>" + inline(items[k].text) + buildList(items, k + 1, j) + "</li>";
      k = j;
    }
    return out + (ordered ? "</ol>" : "</ul>");
  }

  // ------------------------------------------------------------ DOM
  const ICONS = {
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    expand: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></svg>',
    shrink: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/></svg>',
    reset: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>',
    send: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    stop: '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>',
  };
  const SUGGESTIONS = [   // [label, text]; text ending in a space is completed by the student
    ["Outline", "What's in my latest lecture slides?"],
    ["Explain", "Explain slide 5 of "],
    ["Solve", "Solve the practice questions in "],
    ["Notes", "Make study notes from "],
    ["Quiz", "Quiz me on "],
  ];

  const style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  const root = document.createElement("div");
  root.className = "ilm-root" + (state.wide ? " wide" : "");
  root.innerHTML = `
    <section class="ilm-panel" role="dialog" aria-label="Ilm study assistant" aria-hidden="true">
      <header class="ilm-head">
        <img class="ilm-mark" alt="" src="${LOGO}">
        <div class="ilm-title"><span class="ilm-word">ilm</span><span class="ilm-status"><i class="ilm-led"></i><span>Connecting...</span></span></div>
        <button class="ilm-icon" data-act="reset" title="New chat" aria-label="New chat">${ICONS.reset}</button>
        <button class="ilm-icon" data-act="wide" title="Bigger" aria-label="Toggle size">${state.wide ? ICONS.shrink : ICONS.expand}</button>
        <button class="ilm-icon" data-act="close" title="Close" aria-label="Close">${ICONS.close}</button>
      </header>
      <div class="ilm-scope"><label class="ilm-eyebrow" for="ilm-folder">From</label><select id="ilm-folder"><option value="">All my files</option></select></div>
      <div class="ilm-body" aria-live="polite"></div>
      <div class="ilm-viewer" role="dialog" aria-label="Slide viewer" aria-hidden="true">
        <div class="ilm-vhead"><div><span class="ilm-eyebrow ilm-vfile"></span><h4 class="ilm-vtitle"></h4></div>
          <button class="ilm-icon" data-act="vclose" title="Back to chat" aria-label="Close slide">${ICONS.close}</button></div>
        <div class="ilm-vbody"><div class="ilm-vframe"><img alt=""><div class="ilm-vwait"></div></div><div class="ilm-vtext"></div></div>
        <div class="ilm-vfoot"><button class="ilm-vbtn" data-act="vprev">&larr; Prev</button><span class="ilm-vcount"></span>
          <button class="ilm-vbtn" data-act="vnext">Next &rarr;</button></div>
      </div>
      <form class="ilm-foot">
        <textarea rows="1" placeholder="Ask about your slides..." aria-label="Message"></textarea>
        <button class="ilm-send" type="submit" aria-label="Send">${ICONS.send}</button>
      </form>
    </section>
    <button class="ilm-launch" aria-label="Open Ilm" title="Ask Ilm"><img alt="Ilm" src="${LOGO}"><span class="ilm-dot"></span></button>`;
  document.body.appendChild(root);

  const $ = s => root.querySelector(s);
  const panel = $(".ilm-panel"), body = $(".ilm-body"), input = $("textarea"), sendBtn = $(".ilm-send");
  const statusEl = $(".ilm-status span"), led = $(".ilm-led"), dot = $(".ilm-dot"), folderSel = $("#ilm-folder");

  // ------------------------------------------------------------ rendering messages
  function messageEl(msg) {
    const wrap = document.createElement("div");
    wrap.className = "ilm-msg " + (msg.role === "user" ? "user" : msg.error ? "bot error" : "bot");
    const bubble = document.createElement("div");
    bubble.className = "ilm-bubble";
    wrap.appendChild(bubble);
    fillMessage(wrap, msg);
    return wrap;
  }

  function fillMessage(wrap, msg) {
    wrap.__msg = msg;
    const bubble = wrap.firstChild;
    if (msg.role === "user") { bubble.textContent = msg.text; return; }
    let html = "";
    if (msg.progress && msg.pending && msg.progress.of > 1) {
      html += `<div class="ilm-progress" title="Part ${msg.progress.part} of ${msg.progress.of}"><i style="width:${Math.round(100 * msg.progress.part / msg.progress.of)}%"></i></div>`;
    }
    if (msg.error) html += `<p>${esc(msg.error)}</p>`;
    if (msg.text) html += `<div class="ilm-md">${renderMarkdown(msg.text)}</div>`;
    else if (msg.pending && !msg.error) html += '<span class="ilm-typing"><i></i><i></i><i></i></span>';
    if (msg.file) html += `<a class="ilm-file" href="${API}/outputs/${encodeURIComponent(msg.file)}" download>Download ${esc(msg.file)}</a>`;
    bubble.innerHTML = html;
    if (!msg.pending) bubble.querySelectorAll(".ilm-cite").forEach(b => { if (!resolveRef(msg, b.dataset.cite)) b.classList.add("off"); });

    let meta = wrap.querySelector(".ilm-meta");
    if (meta) meta.remove();
    if (msg.pending || (!msg.text && !msg.error)) return;
    meta = document.createElement("div");
    meta.className = "ilm-meta";
    if ((msg.sources || []).length) {
      const lab = document.createElement("span");
      lab.className = "ilm-eyebrow"; lab.textContent = "Sources";
      meta.appendChild(lab);
    }
    (msg.sources || []).slice(0, 6).forEach(s => {
      const ref = resolveRef(msg, s);
      const chip = document.createElement(ref ? "button" : "span");
      chip.className = "ilm-src"; chip.textContent = s; chip.title = ref ? "Open " + s : s;
      if (ref) { chip.type = "button"; chip.dataset.cite = s; }
      meta.appendChild(chip);
    });
    const gap = document.createElement("span");
    gap.className = "ilm-spacer";
    meta.appendChild(gap);
    if (msg.text) {
      const copy = document.createElement("button");
      copy.className = "ilm-copy"; copy.type = "button"; copy.textContent = "Copy";
      copy.onclick = () => navigator.clipboard && navigator.clipboard.writeText(msg.text).then(() => {
        copy.textContent = "Copied"; setTimeout(() => (copy.textContent = "Copy"), 1200);
      });
      meta.appendChild(copy);
    }
    if (msg.stats && msg.stats.tokens) {
      const s = document.createElement("span");
      s.textContent = `${msg.stats.tokens} tokens · ${msg.stats.tps} tok/s`;
      meta.appendChild(s);
    }
    wrap.appendChild(meta);
  }

  function renderAll() {
    body.innerHTML = "";
    if (!state.messages.length) {
      const w = document.createElement("div");
      w.className = "ilm-welcome";
      w.innerHTML = `<div class="ilm-eyebrow">Offline study assistant</div><h3>Ask your slides.</h3>
        <p>Explanations, worked examples and notes, cited to the exact slide.</p><div class="ilm-chips"></div>`;
      const chips = w.querySelector(".ilm-chips");
      SUGGESTIONS.forEach(([label, t]) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "ilm-chip";
        b.innerHTML = `<b>${esc(label.toUpperCase())}</b><span>${esc(t.endsWith(" ") ? t + "..." : t)}</span>`;
        b.onclick = () => { if (t.endsWith(" ")) { input.value = t; input.focus(); autosize(); } else send(t); };
        chips.appendChild(b);
      });
      body.appendChild(w);
      return;
    }
    state.messages.forEach(m => { m.el = messageEl(m); body.appendChild(m.el); });
    scrollDown(true);
  }

  function nearBottom() { return body.scrollHeight - body.scrollTop - body.clientHeight < 120; }
  function scrollDown(force) { if (force || nearBottom()) body.scrollTop = body.scrollHeight; }

  // ------------------------------------------------------------ talking to the backend
  async function send(text) {
    text = (text || "").trim();
    if (!text || state.busy) return;
    if (!state.messages.length) body.innerHTML = "";
    const user = { role: "user", text };
    const bot = { role: "bot", text: "", pending: true, sources: [] };
    state.messages.push(user, bot);
    user.el = messageEl(user); bot.el = messageEl(bot);
    body.append(user.el, bot.el);
    scrollDown(true);
    input.value = ""; autosize();
    setBusy(true);

    let frame = 0;
    const repaint = () => { if (frame) return; frame = requestAnimationFrame(() => { frame = 0; const stick = nearBottom(); fillMessage(bot.el, bot); if (stick) scrollDown(true); }); };

    state.controller = new AbortController();
    try {
      const res = await fetch(API + "/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: state.session, text, folder_id: state.folder || null }),
        signal: state.controller.signal,
      });
      if (!res.ok || !res.body) throw new Error(`Backend error ${res.status}`);
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let cut;
        while ((cut = buf.indexOf("\n\n")) >= 0) {
          const raw = buf.slice(0, cut); buf = buf.slice(cut + 2);
          const line = raw.split("\n").find(l => l.startsWith("data:"));
          if (!line) continue;
          let ev; try { ev = JSON.parse(line.slice(5)); } catch (e) { continue; }
          if (ev.token) bot.text += ev.token;
          if (ev.progress) bot.progress = ev.progress;
          if (ev.error) bot.error = ev.error;
          if (ev.done) {
            bot.sources = ev.sources || [];
            bot.slides = ev.slides || [];
            bot.focus_file = ev.focus_file || null;
            bot.stats = ev.stats;
            if (ev.filename) bot.file = ev.filename;
          }
          repaint();
        }
      }
    } catch (e) {
      if (e.name === "AbortError") bot.text += bot.text ? "\n\n_(stopped)_" : "_(stopped)_";
      else bot.error = "Can't reach Ilm. Is it running? Start it with: py ilm.py";
    } finally {
      bot.pending = false;
      state.controller = null;
      if (frame) cancelAnimationFrame(frame), frame = 0;
      fillMessage(bot.el, bot);
      scrollDown();
      setBusy(false);
      persist();
    }
  }

  function setBusy(b) {
    state.busy = b;
    sendBtn.innerHTML = b ? ICONS.stop : ICONS.send;
    sendBtn.classList.toggle("stop", b);
    sendBtn.setAttribute("aria-label", b ? "Stop" : "Send");
    sendBtn.disabled = !b && !input.value.trim();
  }

  async function getJSON(path) {
    const r = await fetch(API + path, { cache: "no-store" });
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }

  function setLed(cls) { dot.className = "ilm-dot " + cls; led.className = "ilm-led " + cls; }

  async function refreshStatus() {
    try {
      const h = await getJSON("/health");
      let text, cls;
      if (!h.llm) { text = "Model is offline - run py ilm.py"; cls = "bad"; }
      else if (h.indexing) { text = "Online · learning your files..."; cls = "warn"; }
      else { text = h.solver ? "Online · ready to study" : "Online"; cls = "ok"; }
      if (!h.rag) text += " · slide search off";
      statusEl.textContent = text; setLed(cls);
      if (h.rag && state.open) refreshFolders(h.indexing);
    } catch (e) {
      statusEl.textContent = "Backend not running - run py ilm.py"; setLed("bad");
    }
  }

  async function refreshFolders(indexing) {
    try {
      const { folders } = await getJSON("/folders");
      const keep = state.folder;
      folderSel.innerHTML = '<option value="">All my files</option>';
      folders.forEach(f => {
        const o = document.createElement("option");
        o.value = f.id;
        const prog = f.state === "indexing" && f.total ? ` (learning ${f.done}/${f.total})` : "";
        o.textContent = (f.name || f.path) + prog;
        folderSel.appendChild(o);
      });
      folderSel.value = folders.some(f => f.id === keep) ? keep : "";
      if (indexing) {
        const f = folders.find(x => x.state === "indexing");
        if (f && f.total) statusEl.textContent = `Online · learning ${f.name} ${f.done}/${f.total}`;
      }
    } catch (e) { /* RAG off */ }
  }

  // ------------------------------------------------------------ slide viewer
  // "[Slide 5]", "[Slide 5 of Lecture 6.pptx - Title]", "Lecture 6.pptx, slide 5"  ->  {fid, num, file}
  function resolveRef(msg, cite) {
    if (!msg || !cite) return null;
    const m = cite.match(/(?:slides?|pages?)\s*(\d+)/i);
    if (!m) return null;
    const num = +m[1];
    let file = (cite.match(/^(.*?),\s*(?:slide|page)\s*\d+/i) || cite.match(/\bof\s+(.+?)(?:\s+-\s+.*)?$/i) || [])[1];
    file = file && file.trim().toLowerCase();
    const slides = msg.slides || [];
    const sameFile = s => !file || s.file.toLowerCase() === file;
    let hit = slides.find(s => s.num === num && sameFile(s));
    if (hit) return { fid: hit.fid, num, file: hit.file };
    const ff = msg.focus_file;
    if (ff && (!file || ff.name.toLowerCase() === file)) return { fid: ff.fid, num, file: ff.name };
    hit = slides.find(sameFile);                          // cited a slide we did not send, but we know the file
    return hit ? { fid: hit.fid, num, file: hit.file } : null;
  }

  const viewer = $(".ilm-viewer"), vImg = $(".ilm-vframe img"), vWait = $(".ilm-vwait"), vText = $(".ilm-vtext");
  const vFile = $(".ilm-vfile"), vTitle = $(".ilm-vtitle"), vCount = $(".ilm-vcount");
  const vPrev = $('[data-act="vprev"]'), vNext = $('[data-act="vnext"]');
  const view = { fid: null, num: 0, count: 0, token: 0 };

  async function openSlide(ref) {
    const token = ++view.token;
    Object.assign(view, { fid: ref.fid, num: ref.num });
    viewer.classList.add("show"); viewer.setAttribute("aria-hidden", "false");
    vFile.textContent = ref.file || ""; vTitle.textContent = `Slide ${ref.num}`; vText.textContent = "";
    vImg.hidden = true; vImg.removeAttribute("src");
    vWait.hidden = false; vWait.innerHTML = "<i></i>Opening the slide...";
    vPrev.disabled = vNext.disabled = true;
    let info;
    try { info = await getJSON(`/slide/${ref.fid}/${ref.num}/info`); }
    catch (e) { if (token === view.token) vWait.textContent = "Couldn't find this slide. The file may have been moved or deleted."; return; }
    if (token !== view.token) return;
    const kind = info.kind === "page" ? "Page" : "Slide";
    view.count = info.count;
    vFile.textContent = info.file;
    vTitle.textContent = `${kind} ${info.num}` + (info.title ? ` · ${info.title}` : "");
    vCount.textContent = info.count ? `${info.num} / ${info.count}` : "";
    vPrev.disabled = info.num <= 1; vNext.disabled = !info.count || info.num >= info.count;
    vText.textContent = info.text || "";
    if (!info.image) {
      vWait.textContent = "Install Microsoft PowerPoint or LibreOffice to see slide pictures. Here is the slide's text:";
      return;
    }
    vWait.innerHTML = "<i></i>Rendering the slide" + (info.kind === "slide" ? " (the first slide of a deck takes a few seconds)..." : "...");
    vImg.onload = () => { if (token === view.token) { vWait.hidden = true; vImg.hidden = false; vText.textContent = ""; } };
    vImg.onerror = () => { if (token === view.token) vWait.textContent = "Couldn't draw this slide. Here is its text:"; };
    vImg.alt = vTitle.textContent;
    vImg.src = `${API}/slide/${ref.fid}/${ref.num}.png`;
  }
  function closeSlide() { viewer.classList.remove("show"); viewer.setAttribute("aria-hidden", "true"); view.token++; }
  function stepSlide(d) {
    const n = view.num + d;
    if (view.fid && n >= 1 && (!view.count || n <= view.count)) openSlide({ fid: view.fid, num: n, file: vFile.textContent });
  }
  body.addEventListener("click", e => {
    const el = e.target.closest(".ilm-cite, button.ilm-src");
    if (!el || el.classList.contains("off")) return;
    const ref = resolveRef(el.closest(".ilm-msg") && el.closest(".ilm-msg").__msg, el.dataset.cite);
    if (ref) openSlide(ref);
  });
  root.querySelector('[data-act="vclose"]').onclick = closeSlide;
  vPrev.onclick = () => stepSlide(-1);
  vNext.onclick = () => stepSlide(1);
  viewer.addEventListener("keydown", e => {
    if (e.key === "ArrowLeft") stepSlide(-1);
    if (e.key === "ArrowRight") stepSlide(1);
  });

  // ------------------------------------------------------------ events
  function autosize() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight + 2, 140) + "px";
    input.style.overflowY = input.scrollHeight > 140 ? "auto" : "hidden";
    if (!state.busy) sendBtn.disabled = !input.value.trim();
  }
  function setOpen(open) {
    state.open = open;
    root.classList.toggle("open", open);
    panel.setAttribute("aria-hidden", String(!open));
    if (open) { refreshStatus(); setTimeout(() => input.focus(), 150); scrollDown(true); }
  }

  $(".ilm-launch").onclick = () => setOpen(!state.open);
  root.querySelector('[data-act="close"]').onclick = () => setOpen(false);
  root.querySelector('[data-act="wide"]').onclick = e => {
    state.wide = !state.wide;
    root.classList.toggle("wide", state.wide);
    e.currentTarget.innerHTML = state.wide ? ICONS.shrink : ICONS.expand;
    persist();
  };
  root.querySelector('[data-act="reset"]').onclick = () => {
    if (state.controller) state.controller.abort();
    fetch(API + "/reset/" + encodeURIComponent(state.session), { method: "POST" }).catch(() => {});
    state.session = newId();
    state.messages = [];
    persist(); renderAll(); input.focus();
  };
  folderSel.onchange = () => { state.folder = folderSel.value; persist(); };
  $(".ilm-foot").onsubmit = e => {
    e.preventDefault();
    if (state.busy) { state.controller && state.controller.abort(); return; }
    send(input.value);
  };
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $(".ilm-foot").requestSubmit(); }
  });
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !state.open) return;
    if (viewer.classList.contains("show")) closeSlide(); else setOpen(false);
  });

  state.messages.forEach(m => { m.pending = false; });
  renderAll();
  setBusy(false);
  refreshStatus();
  setInterval(() => { if (state.open || document.visibilityState === "visible") refreshStatus(); }, 8000);

  window.IlmWidget = { open: () => setOpen(true), close: () => setOpen(false), send, renderMarkdown };
})();
