"""Sidetilstand → kompakt tekst til modellen.

Vi sender ikke HTML. I stedet kører et lille JavaScript i siden, som finder
de interaktive elementer, der er synlige i vinduet, og giver hvert et kort id
(attributten data-agent-id). For hvert element beregnes rolle og tilgængeligt
navn efter de samme regler som browserens accessibility tree (forenklet):
aria-label, aria-labelledby, <label>, placeholder, tekstindhold, alt, title.

Teksten er kun den tekst, der er synlig i vinduet lige nu. Resten af siden
kan agenten nå med scroll eller spørge ind til med extract.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from playwright.sync_api import Page

ID_ATTR = "data-agent-id"

_OBSERVE_JS = r"""
({maxElements, idAttr}) => {
  const SELECTOR = [
    'a[href]', 'button', 'input:not([type=hidden])', 'select', 'textarea', 'summary',
    '[role=button]', '[role=link]', '[role=checkbox]', '[role=radio]', '[role=tab]',
    '[role=menuitem]', '[role=option]', '[role=switch]', '[role=textbox]', '[role=combobox]',
    '[contenteditable=""]', '[contenteditable=true]', '[onclick]'
  ].join(',');
  const vw = window.innerWidth, vh = window.innerHeight;
  document.querySelectorAll('[' + idAttr + ']').forEach(e => e.removeAttribute(idAttr));

  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const cut = (s, n) => s.length > n ? s.slice(0, n - 1) + '…' : s;

  function isRendered(el) {
    if (el.checkVisibility && !el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }
  function position(el) {
    const r = el.getBoundingClientRect();
    if (r.bottom <= 0) return 'above';
    if (r.top >= vh) return 'below';
    if (r.right <= 0 || r.left >= vw) return 'outside';
    return 'in';
  }
  function role(el) {
    const explicit = el.getAttribute('role');
    if (explicit) return explicit.split(' ')[0];
    const tag = el.tagName.toLowerCase();
    if (tag === 'a') return 'link';
    if (tag === 'button' || tag === 'summary') return 'button';
    if (tag === 'select') return el.multiple ? 'listbox' : 'combobox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'input') {
      const t = (el.type || 'text').toLowerCase();
      if (['button', 'submit', 'reset', 'image'].includes(t)) return 'button';
      if (t === 'checkbox') return 'checkbox';
      if (t === 'radio') return 'radio';
      if (t === 'range') return 'slider';
      if (t === 'search') return 'searchbox';
      return 'textbox';
    }
    if (el.isContentEditable) return 'textbox';
    return 'button';
  }
  function labelText(el) {
    const ids = el.getAttribute('aria-labelledby');
    if (ids) {
      const t = ids.split(/\s+/).map(id => document.getElementById(id)).filter(Boolean)
        .map(e => e.textContent).join(' ');
      if (clean(t)) return t;
    }
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
    if (el.labels && el.labels.length) return Array.from(el.labels).map(l => l.textContent).join(' ');
    return '';
  }
  function accName(el) {
    const tag = el.tagName.toLowerCase();
    let n = labelText(el);
    if (!clean(n) && tag === 'input' && ['button', 'submit', 'reset'].includes((el.type || '').toLowerCase()))
      n = el.value || (el.type === 'submit' ? 'Submit' : '');
    if (!clean(n) && !['input', 'select', 'textarea'].includes(tag)) n = el.innerText || el.textContent;
    if (!clean(n)) {
      const img = el.querySelector && el.querySelector('img[alt]');
      if (img) n = img.alt;
    }
    if (!clean(n)) n = el.getAttribute('placeholder') || el.getAttribute('title') || '';
    return cut(clean(n), 100);
  }

  const elements = [];
  let above = 0, below = 0;
  const seen = new Set();
  for (const el of document.querySelectorAll(SELECTOR)) {
    if (seen.has(el)) continue;
    seen.add(el);
    if (!isRendered(el)) continue;
    const pos = position(el);
    if (pos === 'above') { above++; continue; }
    if (pos === 'below') { below++; continue; }
    if (pos === 'outside') continue;
    if (elements.length >= maxElements) { below++; continue; }
    const id = elements.length + 1;
    el.setAttribute(idAttr, String(id));
    const tag = el.tagName.toLowerCase();
    const r = el.getBoundingClientRect();
    const info = {
      id, role: role(el), name: accName(el), tag,
      type: tag === 'input' ? (el.type || 'text').toLowerCase() : null,
      autocomplete: el.getAttribute('autocomplete'),
      inputName: el.getAttribute('name'),
      elementId: el.id || null,
      placeholder: el.getAttribute('placeholder'),
      disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true',
      href: tag === 'a' ? el.href : null,
      // Placering i vinduet. Bruges kun af UI'et til at tegne numre oven på screenshottet.
      box: [r.left, r.top, r.width, r.height].map(Math.round),
    };
    if (tag === 'input' || tag === 'textarea') {
      if (['checkbox', 'radio'].includes(info.type)) info.checked = el.checked;
      else info.value = info.type === 'password' ? (el.value ? '•••' : '') : cut(el.value || '', 60);
    }
    if (tag === 'select') {
      info.options = Array.from(el.options).slice(0, 15).map(o => clean(o.textContent));
      info.value = el.selectedIndex >= 0 ? clean(el.options[el.selectedIndex].textContent) : '';
    }
    if (tag === 'summary' && el.parentElement && el.parentElement.tagName === 'DETAILS')
      info.expanded = el.parentElement.open;
    elements.push(info);
  }

  // Synlig tekst: tekstnoder, hvis rektangel ligger i vinduet.
  const parts = [];
  let lastBlock = null;
  const visCache = new Map();
  const parentVisible = el => {
    if (!visCache.has(el))
      visCache.set(el, !el.checkVisibility || el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}));
    return visCache.get(el);
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const p = node.parentElement;
      if (!p || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE'].includes(p.tagName)) return NodeFilter.FILTER_REJECT;
      if (!clean(node.textContent)) return NodeFilter.FILTER_REJECT;
      // Fx tekst i en lukket <details>: har layout-rektangler, men er ikke synlig
      if (!parentVisible(p)) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    }
  });
  const range = document.createRange();
  let hiddenText = 0;
  while (walker.nextNode()) {
    const node = walker.currentNode;
    range.selectNodeContents(node);
    const rects = Array.from(range.getClientRects());
    const visible = rects.some(r => r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw);
    if (!visible) { if (rects.some(r => r.width > 0)) hiddenText += clean(node.textContent).length; continue; }
    let block = node.parentElement;
    while (block && block !== document.body && getComputedStyle(block).display.startsWith('inline')) block = block.parentElement;
    if (block !== lastBlock && parts.length) parts.push('\n');
    else if (parts.length) parts.push(' ');
    parts.push(clean(node.textContent));
    lastBlock = block;
  }
  const text = parts.join('').replace(/ *\n */g, '\n').replace(/\n{2,}/g, '\n');

  const docH = Math.max(document.documentElement.scrollHeight, document.body.scrollHeight);
  return {
    url: location.href, title: document.title, elements, text,
    elementsAbove: above, elementsBelow: below, textOutsideView: hiddenText,
    scrollY: Math.round(window.scrollY), viewportHeight: vh, pageHeight: docH,
  };
}
"""


@dataclass
class Observation:
    url: str
    title: str
    elements: list[dict]
    text: str
    text_truncated: bool = False
    elements_above: int = 0
    elements_below: int = 0
    text_outside_view: int = 0
    scroll_y: int = 0
    viewport_height: int = 0
    page_height: int = 0
    screenshot: bytes | None = field(default=None, repr=False)

    def element(self, element_id: int) -> dict | None:
        return next((e for e in self.elements if e["id"] == element_id), None)

    def to_text(self) -> str:
        """Den kompakte repræsentation, modellen ser."""
        lines = [f"URL: {self.url}", f"Titel: {self.title}"]
        if self.page_height > self.viewport_height:
            bottom = min(self.scroll_y + self.viewport_height, self.page_height)
            lines.append(f"Scroll: viser {self.scroll_y}-{bottom} px af {self.page_height} px")
        lines.append("")
        lines.append("Interaktive elementer i synsfeltet:")
        if self.elements_above:
            lines.append(f"  ({self.elements_above} elementer over synsfeltet, brug scroll up)")
        if not self.elements:
            lines.append("  (ingen)")
        lines.extend(format_element(e) for e in self.elements)
        if self.elements_below:
            lines.append(f"  ({self.elements_below} elementer under synsfeltet, brug scroll down)")
        lines.append("")
        lines.append("Synlig tekst:")
        lines.append(self.text or "(ingen synlig tekst)")
        if self.text_truncated:
            lines.append("[... teksten er forkortet. Brug scroll eller extract for at læse resten]")
        elif self.text_outside_view:
            lines.append(f"[{self.text_outside_view} tegn tekst ligger uden for synsfeltet. Brug scroll eller extract]")
        return "\n".join(lines)


def format_element(e: dict) -> str:
    s = f'[{e["id"]}] {e["role"]} "{e["name"]}"'
    extras = []
    if e.get("value"):
        extras.append(f'value="{e["value"]}"')
    if "checked" in e:
        extras.append("checked" if e["checked"] else "unchecked")
    if "expanded" in e:
        extras.append("expanded" if e["expanded"] else "collapsed")
    if e.get("options"):
        extras.append("options: " + ", ".join(e["options"]))
    if e.get("type") == "password":
        extras.append("password")
    if e.get("disabled"):
        extras.append("disabled")
    return s + (" " + " ".join(extras) if extras else "")


def observe(page: Page, text_limit: int = 3000, max_elements: int = 80, screenshot: bool = False) -> Observation:
    raw = page.evaluate(_OBSERVE_JS, {"maxElements": max_elements, "idAttr": ID_ATTR})
    text: str = raw["text"]
    truncated = len(text) > text_limit
    if truncated:
        text = text[:text_limit]
    return Observation(
        url=raw["url"],
        title=raw["title"],
        elements=raw["elements"],
        text=text,
        text_truncated=truncated,
        elements_above=raw["elementsAbove"],
        elements_below=raw["elementsBelow"],
        text_outside_view=raw["textOutsideView"],
        scroll_y=raw["scrollY"],
        viewport_height=raw["viewportHeight"],
        page_height=raw["pageHeight"],
        screenshot=page.screenshot(type="png") if screenshot else None,
    )


def full_page_text(page: Page, limit: int = 40_000) -> str:
    """Hele sidens tekst (til extract og målkontrol), ikke kun det synlige."""
    text = page.evaluate("() => document.body ? document.body.innerText : ''")
    return text[:limit]
