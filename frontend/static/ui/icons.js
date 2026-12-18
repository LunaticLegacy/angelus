/**
 * The shell's one stroke-icon set.
 *
 * Every icon is drawn on a 24×24 grid with strokes only, so a button's colour
 * flows into its icon (`currentColor`) and nothing needs a second file, a font
 * or a network request. Markup asks for an icon by name — `data-icon="refresh"`
 * — and `hydrateIcons()` paints it, which keeps the paths here instead of
 * scattered through the template.
 *
 * Sizes come from the container's font-size (`1em`), so a control that reads
 * `font-size:var(--fs-large)` gets a large icon for free.
 */

/** Path markup per name; keys are the vocabulary markup may ask for. */
const ICONS = {
  plan: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
  agents:
    '<circle cx="12" cy="5" r="2.4"/><circle cx="6" cy="18" r="2.4"/><circle cx="18" cy="18" r="2.4"/><path d="M11 7.2 7 15.8M13 7.2 17 15.8"/>',
  trace: '<path d="M3 12h3.5l2.2-5.5 3.1 11 2.2-5.5H21"/>',
  usage: '<path d="M5 20V11M12 20V4M19 20v-6"/>',
  notes: '<path d="M5 4.5h14v15H5z"/><path d="M8 9h8M8 12.5h8M8 16h5"/>',
  plugin: '<path d="M12 3.2 4 7.4v9.2l8 4.2 8-4.2V7.4z"/><path d="M4 7.4l8 4.3 8-4.3M12 11.7V21"/>',
  refresh: '<path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 4v4.2h-4.2"/>',
  send: '<path d="M4.5 12 20 4.5l-6.6 15-2.4-6.4z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  close: '<path d="M6.5 6.5 17.5 17.5M17.5 6.5 6.5 17.5"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3m-8 0 1 13h8l1-13M10 11v5m4-5v5"/>',
  sidebar: '<path d="M3.5 5.5h17v13h-17z"/><path d="M9.5 5.5v13"/>',
  search: '<circle cx="11" cy="11" r="6.2"/><path d="M15.6 15.6 20 20"/>',
  chevron: '<path d="M6.5 9.5 12 15l5.5-5.5"/>',
  external:
    '<path d="M13.5 4.5H20v6.5"/><path d="M20 4.5 11 13.5"/><path d="M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5H5.5A1.5 1.5 0 0 1 4 18.5V7.5A1.5 1.5 0 0 1 5.5 6H10"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h4M12 17h8"/><path d="M15 4.5v5M10 14.5v5"/>',
  tool: '<path d="M15.6 3.6a4.6 4.6 0 0 0-5.9 5.9L3.6 15.6a2 2 0 0 0 2.8 2.8l6.1-6.1a4.6 4.6 0 0 0 5.9-5.9l-2.9 2.9-2.8-2.8z"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.6M12 18.9v2.6M2.5 12h2.6M18.9 12h2.6M5.2 5.2 7 7M17 17l1.8 1.8M18.8 5.2 17 7M7 17l-1.8 1.8"/>',
  model: '<path d="M12 3.2 20.8 12 12 20.8 3.2 12z"/>',
  star: '<path d="M12 3.6 L14.7 9.1 L20.7 10 L16.4 14.2 L17.4 20.2 L12 17.4 L6.6 20.2 L7.6 14.2 L3.3 10 L9.3 9.1 Z"/>',
  collapse: '<path d="M14.5 6.5 9 12l5.5 5.5"/>',
 expand: '<path d="M9.5,6.5L15,12L9.5,17.5"/>',
 folder: '<path d="M3.5,7.5a1.5,1.5,0,0,1,1.5,-1.5h4l2,2.2h8a1.5,1.5,0,0,1,1.5,1.5v8.3a1.5,1.5,0,0,1,-1.5,1.5H5a1.5,1.5,0,0,1,-1.5,-1.5z"/>',
 sessions: '<path d="M4,5.5h16v10H9l-4,3v-13z"/><path d="M8,9h8M8,12h5"/>',
 move: '<path d="M3.5,7.5a1.5,1.5,0,0,1,1.5,-1.5h4l2,2.2h8a1.5,1.5,0,0,1,1.5,1.5v8.3a1.5,1.5,0,0,1,-1.5,1.5H5a1.5,1.5,0,0,1,-1.5,-1.5z"/><path d="M9,12.8h7M13.2,9.8l3,3-3,3"/>',
 split: '<path d="M4,5.5h16v13H4z"/><path d="M12,5.5v13"/>',
 edit: '<path d="M4 20 L5 15 L16 4 L20 8 L9 19 Z"/><path d="M13 7 L17 11"/>',
 download: '<path d="M12 4v10"/><path d="M8 10.5 12 14.5l4-4"/><path d="M5 17.5v2h14v-2"/>',
 upload: '<path d="M12 14.5V4.5"/><path d="M8 8 12 4l4 4"/><path d="M5 17.5v2h14v-2"/>',
};

/**
 * Markup for one icon.
 *
 * @param {string} name Key in the icon set; unknown names fall back to the
 *   generic plugin glyph so a typo degrades instead of rendering nothing.
 * @returns {string} A self-contained `<svg>` sized in `em`.
 */
export function icon(name) {
  const body = ICONS[name] || ICONS.plugin;
  return (
    '<svg class="icon" viewBox="0 0 24 24" width="1em" height="1em" fill="none" ' +
    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
    `stroke-linejoin="round" aria-hidden="true" focusable="false">${body}</svg>`
  );
}

/**
 * Paint every `data-icon` host inside a subtree.
 *
 * The icon is inserted rather than replacing the host's content, so a control
 * may keep a tooltip span beside it. Safe to call twice.
 *
 * @param {Document|Element} [root] Subtree to hydrate; defaults to the page.
 * @returns {void}
 */
export function hydrateIcons(root = document) {
  const scope = typeof root.querySelectorAll === "function" ? root : document;
  const hosts = [...(scope.matches?.("[data-icon]") ? [scope] : []), ...scope.querySelectorAll("[data-icon]")];
  hosts.forEach((host) => {
    if (host.querySelector(":scope > .icon")) return;
    host.insertAdjacentHTML("afterbegin", icon(host.dataset.icon));
  });
}

/**
 * Swap one host's icon in place.
 *
 * `hydrateIcons` skips a host that already carries an icon, so a control whose
 * glyph depends on state - the theme toggle - has to drop the old svg first.
 * Writing text into such a host instead is how it ends up with two glyphs.
 *
 * @param {Element} host Element carrying `data-icon`.
 * @param {string} name New icon name.
 * @returns {void}
 */
export function setIcon(host, name) {
  if (!host) return;
  host.dataset.icon = name;
  host.querySelector(":scope > .icon")?.remove();
  hydrateIcons(host);
}

/** Names the set answers for, so tooling can check a template. */
export const ICON_NAMES = Object.keys(ICONS);
