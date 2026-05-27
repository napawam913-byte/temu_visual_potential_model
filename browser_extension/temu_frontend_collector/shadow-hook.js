(function () {
  "use strict";

  if (window.__temuFinderShadowHookLoaded) {
    return;
  }
  window.__temuFinderShadowHookLoaded = true;

  var originalAttachShadow = Element.prototype.attachShadow;
  if (typeof originalAttachShadow !== "function") {
    return;
  }

  function normalizeSpace(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function syncShadowText(host, root) {
    if (!host || !root || !host.setAttribute) {
      return;
    }
    var text = normalizeSpace(root.innerText || root.textContent || "");
    if (text) {
      host.setAttribute("data-temu-finder-shadow-text", text.slice(0, 6000));
      host.setAttribute("data-temu-finder-shadow-at", String(Date.now()));
    }
  }

  function watchShadowRoot(host, root) {
    syncShadowText(host, root);
    try {
      var observer = new MutationObserver(function () {
        syncShadowText(host, root);
      });
      observer.observe(root, {
        childList: true,
        subtree: true,
        characterData: true
      });
    } catch (error) {
      // The collector can still work from the first snapshot.
    }
  }

  Element.prototype.attachShadow = function (init) {
    var nextInit = init || {};
    if (nextInit.mode === "closed") {
      nextInit = Object.assign({}, nextInit, { mode: "open" });
    }
    var root = originalAttachShadow.call(this, nextInit);
    watchShadowRoot(this, root);
    return root;
  };
})();
