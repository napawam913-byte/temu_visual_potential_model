"""
Stealth JavaScript injected via ``context.add_init_script``.

Patches the most common Playwright / Chromium automation fingerprints:
  1.  navigator.webdriver  → undefined
  2.  window.chrome        → realistic object
  3.  navigator.plugins    → three fake PDF plugins
  4.  navigator.languages  → ['en-US', 'en']
  5.  permissions.query    → doesn't leak 'denied' for notifications
  6.  WebGL getParameter   → spoof renderer / vendor strings
  7.  Canvas toDataURL     → inject ±1 bit noise on fingerprint calls
  8.  AudioBuffer.getChannelData → tiny noise on first 200 samples
  9.  navigator.hardwareConcurrency / deviceMemory → plausible values
  10. screen dimensions    → consistent with viewport (injected at runtime)

Usage:
    js = build_stealth_js(viewport_width=1440, viewport_height=900)
    await context.add_init_script(js)
"""

from __future__ import annotations

_TEMPLATE = r"""
(function () {
  'use strict';

  // ── 1. Remove webdriver flag ────────────────────────────────────────────
  try {
    Object.defineProperty(navigator, 'webdriver', {
      get: () => undefined,
      configurable: true,
    });
  } catch (_) {}

  // ── 2. window.chrome ────────────────────────────────────────────────────
  if (!window.chrome) {
    const csi = () => ({
      onloadT: Date.now(),
      pageT: 500 + Math.random() * 3000,
      startE: Date.now() - 100,
      tran: 15,
    });
    const loadTimes = () => ({
      commitLoadTime: Date.now() / 1000,
      connectionInfo: 'h2',
      finishDocumentLoadTime: 0,
      finishLoadTime: 0,
      firstPaintAfterLoadTime: 0,
      firstPaintTime: 0,
      navigationType: 'Other',
      npnNegotiatedProtocol: 'h2',
      requestTime: Date.now() / 1000,
      startLoadTime: Date.now() / 1000,
      wasAlternateProtocolAvailable: false,
      wasFetchedViaSpdy: true,
      wasNpnNegotiated: true,
    });
    try {
      window.chrome = {
        app: {
          isInstalled: false,
          InstallState: { DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed' },
          RunningState: { CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running' },
        },
        runtime: {
          connect: () => ({ disconnect: () => {}, onDisconnect: { addListener: () => {} }, onMessage: { addListener: () => {} }, postMessage: () => {} }),
          sendMessage: () => {},
          onMessage: { addListener: () => {}, removeListener: () => {} },
          onConnect: { addListener: () => {}, removeListener: () => {} },
          id: undefined,
        },
        loadTimes,
        csi,
      };
    } catch (_) {}
  }

  // ── 3. navigator.plugins ────────────────────────────────────────────────
  try {
    const fakeMimes = (types) =>
      types.map((t) => ({ type: t, suffixes: 'pdf', description: '', enabledPlugin: null }));

    const fakePlugin = (name, filename, mimes) => {
      const pl = Object.create(Plugin.prototype);
      Object.defineProperty(pl, 'name', { value: name });
      Object.defineProperty(pl, 'filename', { value: filename });
      Object.defineProperty(pl, 'description', { value: '' });
      const mimeArr = fakeMimes(mimes);
      Object.defineProperty(pl, 'length', { value: mimeArr.length });
      mimeArr.forEach((m, i) => { pl[i] = m; });
      pl.item = (i) => pl[i];
      pl.namedItem = (t) => mimeArr.find((m) => m.type === t) || null;
      return pl;
    };

    const plugins = [
      fakePlugin('PDF Viewer', 'internal-pdf-viewer', ['application/pdf', 'text/pdf']),
      fakePlugin('Chrome PDF Viewer', 'internal-pdf-viewer', ['application/pdf']),
      fakePlugin('Chromium PDF Viewer', 'internal-pdf-viewer', ['application/pdf']),
    ];

    Object.defineProperty(navigator, 'plugins', {
      get: () => {
        const arr = Object.create(PluginArray.prototype);
        plugins.forEach((p, i) => { arr[i] = p; });
        Object.defineProperty(arr, 'length', { value: plugins.length });
        arr.item = (i) => arr[i];
        arr.namedItem = (n) => plugins.find((p) => p.name === n) || null;
        arr.refresh = () => {};
        return arr;
      },
      configurable: true,
    });
  } catch (_) {}

  // ── 4. navigator.languages ──────────────────────────────────────────────
  try {
    Object.defineProperty(navigator, 'languages', {
      get: () => Object.freeze(['en-US', 'en']),
      configurable: true,
    });
  } catch (_) {}

  // ── 5. permissions.query ────────────────────────────────────────────────
  try {
    const origQuery = navigator.permissions.query.bind(navigator.permissions);
    navigator.permissions.query = (params) => {
      if (params && params.name === 'notifications') {
        const perm = Notification.permission;
        return Promise.resolve({ state: perm === 'default' ? 'prompt' : perm, onchange: null });
      }
      return origQuery(params);
    };
  } catch (_) {}

  // ── 6. WebGL renderer / vendor spoofing ─────────────────────────────────
  const WEBGL_VENDOR   = 'Intel Inc.';
  const WEBGL_RENDERER = 'Intel(R) Iris(TM) Plus Graphics';

  const patchWebGL = (Ctx) => {
    if (!Ctx) return;
    const proto = Ctx.prototype;
    const origGetParam = proto.getParameter;
    proto.getParameter = function (param) {
      if (param === 37445) return WEBGL_VENDOR;    // UNMASKED_VENDOR_WEBGL
      if (param === 37446) return WEBGL_RENDERER;  // UNMASKED_RENDERER_WEBGL
      return origGetParam.call(this, param);
    };
  };
  try { patchWebGL(window.WebGLRenderingContext);  } catch (_) {}
  try { patchWebGL(window.WebGL2RenderingContext); } catch (_) {}

  // ── 7. Canvas fingerprint noise ─────────────────────────────────────────
  // Only perturb canvases used for fingerprinting (small, ≤ 256px wide)
  try {
    const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function (type, ...rest) {
      if (this.width <= 256 && this.height <= 256) {
        const ctx = this.getContext('2d');
        if (ctx) {
          try {
            const w = Math.max(1, this.width);
            const h = Math.max(1, this.height);
            const img = ctx.getImageData(0, 0, w, h);
            // ±1 bit on the first few pixels — invisible but changes hash
            for (let i = 0; i < Math.min(img.data.length, 64); i += 4) {
              img.data[i]     = Math.max(0, Math.min(255, img.data[i]     + (Math.random() < 0.5 ? 1 : -1)));
              img.data[i + 1] = Math.max(0, Math.min(255, img.data[i + 1] + (Math.random() < 0.5 ? 1 : -1)));
              img.data[i + 2] = Math.max(0, Math.min(255, img.data[i + 2] + (Math.random() < 0.5 ? 1 : -1)));
            }
            ctx.putImageData(img, 0, 0);
          } catch (_) {}
        }
      }
      return origToDataURL.call(this, type, ...rest);
    };
  } catch (_) {}

  // ── 8. AudioContext fingerprint noise ────────────────────────────────────
  try {
    const origGetChannelData = AudioBuffer.prototype.getChannelData;
    AudioBuffer.prototype.getChannelData = function (channel) {
      const data = origGetChannelData.call(this, channel);
      // Inject sub-LSB noise — inaudible, changes fingerprint hash
      const count = Math.min(data.length, 200);
      for (let i = 0; i < count; i++) {
        data[i] += (Math.random() - 0.5) * 1e-4;
      }
      return data;
    };
  } catch (_) {}

  // ── 9. Hardware fingerprints ─────────────────────────────────────────────
  try {
    Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8, configurable: true });
    Object.defineProperty(navigator, 'deviceMemory',        { get: () => 8, configurable: true });
  } catch (_) {}

  // ── 10. Screen dimensions (set from Python at context creation time) ────
  try {
    const VW = __VIEWPORT_WIDTH__;
    const VH = __VIEWPORT_HEIGHT__;
    if (VW && VH) {
      const def = (obj, key, val) => Object.defineProperty(obj, key, { get: () => val, configurable: true });
      def(screen, 'width',       VW);
      def(screen, 'height',      VH);
      def(screen, 'availWidth',  VW);
      def(screen, 'availHeight', VH - 40);  // subtract approximate taskbar
      def(screen, 'colorDepth',  24);
      def(screen, 'pixelDepth',  24);
    }
  } catch (_) {}

  // ── 11. Hide Playwright-specific error stack traces ──────────────────────
  try {
    const origErr = window.Error;
    window.Error = function (...args) {
      const e = new origErr(...args);
      if (e.stack) {
        e.stack = e.stack.replace(/\s*at\s+.*playwright.*\n?/gi, '');
      }
      return e;
    };
    Object.setPrototypeOf(window.Error, origErr);
  } catch (_) {}

})();
"""


def build_stealth_js(viewport_width: int = 1280, viewport_height: int = 800) -> str:
    """
    Return the stealth script with the given viewport dimensions baked in.

    Call once per browser context and pass to ``context.add_init_script``.
    """
    return (
        _TEMPLATE
        .replace("__VIEWPORT_WIDTH__", str(viewport_width))
        .replace("__VIEWPORT_HEIGHT__", str(viewport_height))
    )
