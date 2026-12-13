/* MarwanAI transcript renderer — safe Markdown + LaTeX.
 *
 * Builds real DOM nodes only: all text goes through textContent, code
 * spans are <code>, links are restricted to http(s)/mailto, and math is
 * rendered exclusively through MathLive's convertLatexToMarkup (the only
 * innerHTML path, fed solely by the vendored library's own output).
 * No external CDN; works fully offline.
 *
 * R4e fix: span extraction uses private-use sentinels instead of "M0"
 * tokens. Previously a literal "M3"/"C0" in user text could be mistaken
 * for a placeholder, and placeholders embedded mid-sentence were never
 * reached because the plain-text scanner consumed them whole — inline
 * math like "de afgeleide van $x^2$ is" silently stayed literal. */
import { convertLatexToMarkup } from '/vendor/mathlive/mathlive.min.mjs'

const S_MATH_O = '', S_MATH_C = ''
const S_CODE_O = '', S_CODE_C = ''
const SPAN_RE = new RegExp(
  `${S_MATH_O}(\\d+)${S_MATH_C}|${S_CODE_O}(\\d+)${S_CODE_C}`)

function latexMarkup(latex) {
  try {
    return convertLatexToMarkup(latex, { defaultMode: 'math' })
  } catch (e) {
    const esc = String(latex).replace(/&/g, '&amp;')
      .replace(/</g, '&lt;').replace(/>/g, '&gt;')
    return `<code class="md-math-error">${esc}</code>`
  }
}

/* ---------- span extraction (math + code, order-safe) ---------- */
const MATH_RES = [
  { re: /\$\$([\s\S]+?)\$\$/g, display: true },
  { re: /\\\[([\s\S]+?)\\\]/g, display: true },
  { re: /\$([^$\n]+?)\$/g, display: false },
  { re: /\\\(([\s\S]+?)\\\)/g, display: false },
]

function extractSpans(text) {
  const spans = []
  // code spans FIRST so `$x$` inside backticks stays literal
  let work = String(text).replace(/`([^`\n]+)`/g, (_, code) => {
    spans.push({ kind: 'code', value: code })
    return `${S_CODE_O}${spans.length - 1}${S_CODE_C}`
  })
  for (const { re, display } of MATH_RES) {
    work = work.replace(re, (_, latex) => {
      spans.push({ kind: 'math', latex, display })
      return `${S_MATH_O}${spans.length - 1}${S_MATH_C}`
    })
  }
  return { work, spans }
}

/* ---------- inline tokenizer ---------- */
// Order matters: protected spans first (sentinel pairs), then code
// spans written literally in nested markup, then emphasis/links.
function tokenizeInline(text, spans) {
  const tokens = []
  let i = 0
  const push = (type, value, extra) =>
    tokens.push(Object.assign({ type, value }, extra))
  while (i < text.length) {
    const rest = text.slice(i)
    let m
    // sentinel span (math or code) — must start the token
    if ((m = new RegExp(`^${S_MATH_O}(\\d+)${S_MATH_C}`).exec(rest))) {
      const sp = spans[+m[1]]
      if (sp && sp.kind === 'math') {
        push('math', sp); i += m[0].length; continue
      }
    }
    if ((m = new RegExp(`^${S_CODE_O}(\\d+)${S_CODE_C}`).exec(rest))) {
      const sp = spans[+m[1]]
      if (sp && sp.kind === 'code') {
        push('code', sp.value); i += m[0].length; continue
      }
    }
    // inline code `...` (nested markdown may still contain raw ticks)
    if ((m = /^`([^`\n]+)`/.exec(rest))) {
      push('code', m[1]); i += m[0].length; continue
    }
    // link [text](url)
    if ((m = /^\[([^\]]+)\]\(([^)\s]+)\)/.exec(rest))) {
      push('link', m[1], { href: m[2] }); i += m[0].length; continue
    }
    // bold **..**
    if ((m = /^\*\*([^*]+)\*\*/.exec(rest))) {
      push('bold', m[1]); i += m[0].length; continue
    }
    // italic *..* (single, not part of **)
    if ((m = /^\*([^*\n]+)\*/.exec(rest))) {
      push('italic', m[1]); i += m[0].length; continue
    }
    // strikethrough ~~..~~
    if ((m = /^~~([^~]+)~~/.exec(rest))) {
      push('strike', m[1]); i += m[0].length; continue
    }
    // plain char run until next special char or sentinel start
    const next = rest.search(new RegExp(`[\`*~\\[${S_MATH_O}${S_CODE_O}]`))
    if (next === -1) { push('text', rest); break }
    if (next === 0) { push('text', rest[0]); i += 1; continue }
    push('text', rest.slice(0, next)); i += next
  }
  return tokens
}

function renderInlineTokens(tokens, parent, spans) {
  for (const tok of tokens) {
    switch (tok.type) {
      case 'text':
        parent.appendChild(document.createTextNode(tok.value)); break
      case 'code': {
        const c = document.createElement('code'); c.textContent = tok.value
        parent.appendChild(c); break
      }
      case 'bold': {
        const b = document.createElement('strong')
        renderInlineTokens(tokenizeInline(tok.value, spans), b, spans)
        parent.appendChild(b); break
      }
      case 'italic': {
        const em = document.createElement('em')
        renderInlineTokens(tokenizeInline(tok.value, spans), em, spans)
        parent.appendChild(em); break
      }
      case 'strike': {
        const s = document.createElement('s')
        renderInlineTokens(tokenizeInline(tok.value, spans), s, spans)
        parent.appendChild(s); break
      }
      case 'link': {
        const href = String(tok.href || '')
        if (/^(https?:|mailto:)/i.test(href)) {
          const a = document.createElement('a')
          a.href = href; a.textContent = tok.value
          a.target = '_blank'; a.rel = 'noopener noreferrer'
          parent.appendChild(a)
        } else {
          parent.appendChild(document.createTextNode(tok.value))
        }
        break
      }
      case 'math': {
        // convertLatexToMarkup output is MathLive's own trusted markup —
        // the single innerHTML path in this renderer. The LaTeX source
        // rides along in dataset.latex for the source popover (R4e).
        const span = document.createElement(
          tok.value.display ? 'div' : 'span')
        span.className = tok.value.display ?
          'mw-math-display md-math' : 'mw-math-inline md-math'
        span.dataset.latex = String(tok.value.latex || '')
        span.title = 'LaTeX'
        span.innerHTML = latexMarkup(tok.value.latex)
        parent.appendChild(span)
        break
      }
    }
  }
}

/* ---------- block parser ---------- */
export function renderMarkdown(container, source) {
  container.innerHTML = ''
  container.classList.add('md-body')
  const text = String(source || '')
  const lines = text.split(/\r?\n/)
  let i = 0
  const el = (tag, cls) => {
    const e = document.createElement(tag)
    if (cls) e.className = cls
    return e
  }
  // extraction is per text-run; spans are resolved inside tokenizeInline
  const inline = (s, parent) => {
    const { work, spans } = extractSpans(s)
    renderInlineTokens(tokenizeInline(work, spans), parent, spans)
  }

  while (i < lines.length) {
    const line = lines[i]

    // fenced code block ``` ... ```
    if (/^```/.test(line.trim())) {
      const buf = []
      i++
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        buf.push(lines[i]); i++
      }
      i++  // closing fence (or EOF)
      const pre = el('pre', 'md-codeblock')
      const code = document.createElement('code')
      code.textContent = buf.join('\n')
      pre.appendChild(code)
      container.appendChild(pre)
      continue
    }

    // heading # .. ######
    const h = /^(#{1,6})\s+(.*)$/.exec(line)
    if (h) {
      const level = Math.min(h[1].length, 4)
      const node = el(`h${level}`, 'md-h')
      inline(h[2].trim(), node)
      container.appendChild(node); i++; continue
    }

    // horizontal rule
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      container.appendChild(el('hr', 'md-hr')); i++; continue
    }

    // blockquote > ... (consecutive lines)
    if (/^>\s?/.test(line)) {
      const q = el('blockquote', 'md-quote')
      const buf = []
      while (i < lines.length && /^>\s?/.test(lines[i])) {
        buf.push(lines[i].replace(/^>\s?/, '')); i++
      }
      inline(buf.join(' '), q)
      container.appendChild(q); continue
    }

    // unordered list - / * / +
    if (/^\s*[-*+]\s+/.test(line)) {
      const ul = el('ul', 'md-list')
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        const li = el('li')
        inline(lines[i].replace(/^\s*[-*+]\s+/, ''), li)
        ul.appendChild(li); i++
      }
      container.appendChild(ul); continue
    }

    // ordered list 1. 2. ...
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const ol = el('ol', 'md-list')
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        const li = el('li')
        inline(lines[i].replace(/^\s*\d+[.)]\s+/, ''), li)
        ol.appendChild(li); i++
      }
      container.appendChild(ol); continue
    }

    // blank line
    if (!line.trim()) { i++; continue }

    // paragraph: gather until blank line or block start
    const buf = [line]
    i++
    while (i < lines.length && lines[i].trim() &&
           !/^(#{1,6}\s|```|>|\s*[-*+]\s|\s*\d+[.)]\s|\s*(-{3,}|\*{3,}|_{3,})\s*$)/
             .test(lines[i])) {
      buf.push(lines[i]); i++
    }
    const p = el('p', 'md-p')
    // soft line breaks -> space; hard breaks (two spaces) -> <br>
    const joined = buf.join('\n')
    const hardSplit = joined.split(/ {2}\n/)
    hardSplit.forEach((chunk, idx) => {
      if (idx > 0) p.appendChild(document.createElement('br'))
      inline(chunk.replace(/\n/g, ' '), p)
    })
    container.appendChild(p)
  }
  return container
}
