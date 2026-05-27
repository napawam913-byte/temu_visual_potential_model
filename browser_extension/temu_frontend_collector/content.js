(function () {
  "use strict";

  if (window.__temuKeywordCounterLoaded) {
    return;
  }
  window.__temuKeywordCounterLoaded = true;

  var CARD_SELECTOR = 'div[role="group"][aria-label]';
  var TOP_LIMIT = 100;
  var MAX_LISTINGS = 500;
  var SCAN_DEBOUNCE_MS = 300;
  var MIN_KEYWORD_COUNT = 2;
  var SCHEMA_VERSION = "temu_frontend_unified_v1";
  var SOURCE_PLATFORM = "temu";
  var ASSISTANT_FIELDS = [
    "assistantDailySold",
    "assistantWeekSold",
    "assistantMonthSold",
    "assistantTotalSold",
    "assistantDailySales",
    "assistantWeekSales",
    "assistantMonthSales",
    "assistantTotalSales",
    "assistantListedAt",
    "assistantSupplyPrice",
    "assistantCategory",
    "assistantRemainingStock",
    "assistantRating",
    "assistantReviewCount",
    "assistantShopType",
    "assistantShopOpenedAt",
    "assistantRawText"
  ];

  var stopwords = new Set([
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "best",
    "by",
    "for",
    "from",
    "hot",
    "in",
    "is",
    "new",
    "of",
    "on",
    "or",
    "sale",
    "the",
    "to",
    "with",
    "without",
    "temu",
    "的",
    "和",
    "与",
    "及",
    "或",
    "用",
    "为",
    "在",
    "新",
    "热卖",
    "特价",
    "促销"
  ]);

  var weakProductWords = new Set([
    "pc",
    "pcs",
    "piece",
    "pieces",
    "set",
    "pack",
    "item",
    "items",
    "个",
    "件",
    "只",
    "支",
    "片",
    "包",
    "组",
    "套",
    "款"
  ]);

  var blacklistTerms = new Set([
    "suitable",
    "perfect",
    "ideal",
    "suitable perfect"
  ]);

  var englishBoundaryWords = new Set([
    "as",
    "at",
    "by",
    "for",
    "from",
    "in",
    "of",
    "on",
    "to",
    "with",
    "without"
  ]);

  var quantityUnits = new Set([
    "pc",
    "pcs",
    "piece",
    "pieces",
    "pack",
    "packs",
    "set",
    "sets",
    "item",
    "items",
    "unit",
    "units",
    "pair",
    "pairs",
    "ct",
    "count",
    "qty"
  ]);

  var nonSingularWords = new Set([
    "christmas",
    "xmas"
  ]);

  var attributeWords = new Set([
    "large",
    "big",
    "small",
    "mini",
    "tiny",
    "red",
    "blue",
    "green",
    "black",
    "white",
    "pink",
    "purple",
    "yellow",
    "gold",
    "silver",
    "clear",
    "transparent",
    "christmas",
    "christma",
    "chirstma",
    "chirstmas",
    "xmas",
    "halloween",
    "easter",
    "wooden",
    "stainless",
    "steel",
    "metal",
    "plastic",
    "silicone",
    "leather",
    "cotton",
    "waterproof",
    "portable",
    "foldable",
    "adjustable",
    "reusable",
    "disposable",
    "decorative",
    "cute",
    "soft",
    "hard",
    "heavy",
    "lightweight",
    "round",
    "square",
    "rectangular"
  ]);

  var productCategoryHeads = new Set([
    "ball",
    "cup",
    "case",
    "bag",
    "toy",
    "holder",
    "protector",
    "cover",
    "brush",
    "light",
    "lamp",
    "rack",
    "box",
    "organizer",
    "bottle",
    "plate",
    "bowl",
    "spoon",
    "fork",
    "knife",
    "mat",
    "pad",
    "pillow",
    "blanket",
    "towel",
    "cloth",
    "shirt",
    "dress",
    "shoe",
    "sock",
    "hat",
    "cap",
    "glove",
    "sticker",
    "decoration",
    "ornament",
    "tool",
    "charger",
    "cable",
    "adapter",
    "camera",
    "screen",
    "stand",
    "tray",
    "basket",
    "container"
  ]);

  var protectedCategoryPhrases = new Set([
    "wooden ball",
    "stainless steel cup",
    "phone case",
    "silicone case"
  ]);

  var seenGoodsIds = new Set();
  var listings = [];
  var keywordStats = new Map();
  var scanTimer = 0;
  var panel = null;
  var tableBody = null;
  var listingTableBody = null;
  var assistantBlockCache = {
    at: 0,
    blocks: []
  };
  var statusEl = null;
  var statListingsEl = null;
  var statSoldEl = null;
  var statAssistantEl = null;
  var statKeywordsEl = null;
  var activeView = "keywords";
  var keywordSortMode = "count";

  function normalizeBlacklistTerm(term) {
    return String(term || "")
      .toLowerCase()
      .replace(/&amp;/g, " and ")
      .replace(/['’]/g, "")
      .replace(/[^a-z0-9\u4e00-\u9fff\s]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function addBlacklistTerms(values) {
    if (!Array.isArray(values)) {
      return;
    }
    values.forEach(function (value) {
      var normalized = normalizeBlacklistTerm(value);
      if (normalized) {
        blacklistTerms.add(normalized);
      }
    });
  }

  function loadBlacklist() {
    if (typeof chrome === "undefined" || !chrome.runtime || !chrome.runtime.getURL) {
      return Promise.resolve();
    }

    return fetch(chrome.runtime.getURL("blacklist.json"))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Blacklist not found");
        }
        return response.json();
      })
      .then(function (data) {
        if (Array.isArray(data)) {
          addBlacklistTerms(data);
          return;
        }
        addBlacklistTerms(data.terms);
        addBlacklistTerms(data.phrases);
      })
      .catch(function () {
        // Keep the built-in blacklist if the optional JSON cannot be loaded.
      });
  }

  function parseSold(text) {
    if (!text) {
      return 0;
    }

    var normalized = String(text).replace(/,/g, "");
    var match = normalized.match(/(\d+(?:\.\d+)?)\s*([kKmM])?\+?\s*sold/i);
    if (!match) {
      return 0;
    }

    var value = Number(match[1]);
    var unit = match[2] ? match[2].toUpperCase() : "";
    if (!Number.isFinite(value)) {
      return 0;
    }
    if (unit === "K") {
      return Math.round(value * 1000);
    }
    if (unit === "M") {
      return Math.round(value * 1000000);
    }
    return Math.round(value);
  }

  function parsePrice(text) {
    if (!text) {
      return {
        text: "",
        value: 0
      };
    }
    var normalized = String(text).replace(/\s+/g, "");
    var match = normalized.match(/([$€£¥])(\d+(?:[.,]\d+)?)/);
    var currency = "";
    var numericText = "";
    if (match) {
      currency = match[1];
      numericText = match[2];
    } else {
      match = normalized.match(/(\d+(?:[.,]\d+)?)([$€£¥])/);
      numericText = match ? match[1] : "";
      currency = match ? match[2] : "";
    }

    var parts = numericText.split(/[.,]/);
    var normalizedNumber = parts[0] || "";
    if (parts.length > 1) {
      normalizedNumber += "." + parts[1].slice(0, 2);
    }
    var priceText = normalizedNumber ? currency + normalizedNumber : "";
    var value = normalizedNumber ? Number(normalizedNumber) : 0;
    return {
      text: priceText,
      value: Number.isFinite(value) ? value : 0
    };
  }

  function parseCompactNumber(value) {
    if (value == null) {
      return 0;
    }
    var text = String(value)
      .replace(/,/g, "")
      .replace(/[$￥¥€£]/g, "")
      .replace(/\s+/g, "")
      .trim();
    var match = text.match(/(-?\d+(?:\.\d+)?)([KkMmWw万萬亿億])?/);
    if (!match) {
      return 0;
    }
    var number = Number(match[1]);
    if (!Number.isFinite(number)) {
      return 0;
    }
    var unit = match[2] || "";
    if (unit === "K" || unit === "k") {
      number *= 1000;
    } else if (unit === "M" || unit === "m") {
      number *= 1000000;
    } else if (unit === "W" || unit === "w" || unit === "万" || unit === "萬") {
      number *= 10000;
    } else if (unit === "亿" || unit === "億") {
      number *= 100000000;
    }
    return Math.round(number);
  }

  function parsePriceRange(value) {
    var text = String(value || "").replace(/,/g, "");
    var matches = text.match(/\d+(?:\.\d+)?/g) || [];
    var numbers = matches.map(function (item) {
      return Number(item);
    }).filter(Number.isFinite);
    if (!numbers.length) {
      return { min: 0, max: 0 };
    }
    return {
      min: Math.min.apply(Math, numbers),
      max: Math.max.apply(Math, numbers)
    };
  }

  function currentSearchKeyword() {
    var params = new URLSearchParams(window.location.search || "");
    var keys = ["search_key", "q", "query", "keyword", "search_query"];
    for (var i = 0; i < keys.length; i += 1) {
      var value = params.get(keys[i]);
      if (value) {
        return normalizeSpace(value);
      }
    }
    return "";
  }

  function cardText(card) {
    return normalizeSpace(textFrom(card));
  }

  function extractAllPrices(text) {
    var values = [];
    var matches = String(text || "").match(/[$￥¥€£]\s*\d+(?:[.,]\d+)?/g) || [];
    matches.forEach(function (match) {
      var parsed = parsePrice(match);
      if (parsed.value > 0) {
        values.push({
          value: parsed.value,
          text: parsed.text || match
        });
      }
    });
    return values;
  }

  function extractOriginalPrice(card, currentPrice) {
    var prices = extractAllPrices(cardText(card)).filter(function (price) {
      return price.value > 0;
    });
    var best = null;
    prices.forEach(function (price) {
      if (currentPrice && price.value <= currentPrice) {
        return;
      }
      if (!best || price.value > best.value) {
        best = price;
      }
    });
    return best || { value: 0, text: "" };
  }

  function extractPromoInfo(card) {
    var text = cardText(card);
    var tags = [];
    [
      /Mega\s*Sale/i,
      /LAST\s*DAY/i,
      /Star\s*store/i,
      /Top\s*rated/i,
      /Best\s*seller/i,
      /Choice/i,
      /Free\s*shipping/i,
      /ONLY\s+\d+\s+LEFT/i
    ].forEach(function (pattern) {
      var match = text.match(pattern);
      if (match) {
        tags.push(match[0]);
      }
    });
    var savedMatch = text.match(/Saved\s*[$￥¥€£]?\s*\d+(?:\.\d+)?/i);
    var onlyLeftMatch = text.match(/ONLY\s+(\d+)\s+LEFT/i);
    return {
      tags: Array.from(new Set(tags)).join("|"),
      savedText: savedMatch ? normalizeSpace(savedMatch[0]) : "",
      frontRemainingStock: onlyLeftMatch ? Number(onlyLeftMatch[1]) : "",
      hasMegaSale: /Mega\s*Sale/i.test(text) ? 1 : 0,
      hasLastDay: /LAST\s*DAY/i.test(text) ? 1 : 0,
      hasStarStore: /Star\s*store/i.test(text) ? 1 : 0
    };
  }

  function normalizeTitle(title) {
    return String(title || "")
      .toLowerCase()
      .replace(/&amp;/g, " and ")
      .replace(/['’]/g, "")
      .replace(/[^a-z0-9\u4e00-\u9fff\s]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function normalizeEnglishWord(word) {
    var value = String(word || "").toLowerCase();
    if (nonSingularWords.has(value)) {
      return value;
    }
    if (value.length <= 3) {
      return value;
    }
    if (/ies$/.test(value) && value.length > 4) {
      return value.slice(0, -3) + "y";
    }
    if (/(ches|shes|xes|zes|ses)$/.test(value) && value.length > 5) {
      return value.slice(0, -2);
    }
    if (/s$/.test(value) && !/(ss|us|is)$/.test(value)) {
      return value.slice(0, -1);
    }
    return value;
  }

  function normalizeClassToken(word) {
    var value = String(word || "").toLowerCase();
    if (nonSingularWords.has(value)) {
      return value;
    }
    if (/ies$/.test(value) && value.length > 4) {
      return value.slice(0, -3) + "y";
    }
    if (/(ches|shes|xes|zes|ses)$/.test(value) && value.length > 5) {
      return value.slice(0, -2);
    }
    if (/s$/.test(value) && !/(ss|us|is|mas)$/.test(value)) {
      return value.slice(0, -1);
    }
    return value;
  }

  function classifyKeyword(keyword) {
    var parts = normalizeTitle(keyword).match(/[a-z0-9]+|[\u4e00-\u9fff]+/g) || [];
    var tokens = parts.map(normalizeClassToken);
    var value = tokens.join(" ");
    if (!value) {
      return "other";
    }
    if (protectedCategoryPhrases.has(value)) {
      return "product_category";
    }
    if (tokens.length === 1) {
      if (attributeWords.has(tokens[0])) {
        return "modifier";
      }
      if (productCategoryHeads.has(tokens[0])) {
        return "product_category";
      }
      return "other";
    }
    if (productCategoryHeads.has(tokens[tokens.length - 1])) {
      return "product_category";
    }
    if (tokens.every(function (token) {
      return attributeWords.has(token);
    })) {
      return "modifier";
    }
    return "other";
  }

  function isQuantityUnit(word) {
    return quantityUnits.has(String(word || "").toLowerCase());
  }

  function isQuantityToken(word) {
    return /^\d+(?:\.\d+)?(?:pc|pcs|piece|pieces|pack|packs|set|sets|item|items|unit|units|pair|pairs|ct|count|qty)$/i.test(String(word || ""));
  }

  function removeQuantityParts(parts) {
    var cleaned = [];
    for (var index = 0; index < parts.length; index += 1) {
      var part = parts[index];
      if (/^[a-z0-9]+$/.test(part)) {
        var nextPart = index + 1 < parts.length ? parts[index + 1] : "";
        if (isQuantityToken(part) || isQuantityUnit(part)) {
          continue;
        }
        if (/^\d+(?:\.\d+)?$/.test(part) && isQuantityUnit(nextPart)) {
          index += 1;
          continue;
        }
      }
      cleaned.push(part);
    }
    return cleaned;
  }

  function splitTitleSegments(title) {
    return String(title || "")
      .toLowerCase()
      .replace(/&amp;/g, " and ")
      .replace(/['’]/g, "")
      .split(/[\n\r,;:()[\]{}|/]+|\s+[-–—]+\s+/)
      .map(function (segment) {
        return segment.trim();
      })
      .filter(Boolean);
  }

  function isBadPhrase(words) {
    if (!words.length) {
      return true;
    }
    if (blacklistTerms.has(words.join(" "))) {
      return true;
    }
    if (words.some(function (word) {
      return blacklistTerms.has(word);
    })) {
      return true;
    }
    if (stopwords.has(words[0]) || stopwords.has(words[words.length - 1])) {
      return true;
    }
    if (weakProductWords.has(words[0]) || weakProductWords.has(words[words.length - 1])) {
      return true;
    }
    if (words.every(function (word) {
      return stopwords.has(word) || weakProductWords.has(word);
    })) {
      return true;
    }
    return false;
  }

  function extractKeywords(title) {
    var terms = new Set();
    splitTitleSegments(title).forEach(function (segment) {
      var parts = removeQuantityParts(normalizeTitle(segment).match(/[a-z0-9]+|[\u4e00-\u9fff]+/g) || []);
      var englishWords = [];

      parts.forEach(function (part) {
        if (/^[a-z0-9]+$/.test(part)) {
          var normalizedWord = normalizeEnglishWord(part);
          if (englishBoundaryWords.has(normalizedWord)) {
            extractEnglishNgrams(englishWords).forEach(function (term) {
              terms.add(term);
            });
            englishWords = [];
            return;
          }
          if (normalizedWord && !stopwords.has(normalizedWord) && !isQuantityUnit(part) && !isQuantityToken(part) && !blacklistTerms.has(normalizedWord)) {
            englishWords.push(normalizedWord);
          }
          return;
        }

        extractEnglishNgrams(englishWords).forEach(function (term) {
          terms.add(term);
        });
        englishWords = [];

        if (/^[\u4e00-\u9fff]+$/.test(part)) {
          extractChineseNgrams(part).forEach(function (term) {
            terms.add(term);
          });
        }
      });

      extractEnglishNgrams(englishWords).forEach(function (term) {
        terms.add(term);
      });
    });

    return Array.from(terms);
  }

  function extractEnglishNgrams(words) {
    var terms = new Set();
    for (var n = 1; n <= 3; n += 1) {
      for (var i = 0; i <= words.length - n; i += 1) {
        var phraseWords = words.slice(i, i + n);
        if (isBadPhrase(phraseWords)) {
          continue;
        }

        var phrase = phraseWords.join(" ");
        if (phrase.length < 3 || /^\d+$/.test(phrase) || blacklistTerms.has(phrase)) {
          continue;
        }
        terms.add(phrase);
      }
    }
    return Array.from(terms);
  }

  function pruneRedundantTerms(terms) {
    var values = Array.from(terms);
    var multiWordTerms = values.filter(function (term) {
      return term.indexOf(" ") !== -1;
    });
    var pruned = new Set(values);

    values.forEach(function (term) {
      if (term.indexOf(" ") !== -1) {
        return;
      }
      var isCovered = multiWordTerms.some(function (phrase) {
        return phrase.split(" ").indexOf(term) !== -1;
      });
      if (isCovered) {
        pruned.delete(term);
      }
    });

    return pruned;
  }

  function extractChineseNgrams(text) {
    var clean = String(text || "").replace(/[^\u4e00-\u9fff]/g, "");
    var terms = new Set();
    if (clean.length < 2) {
      return [];
    }

    if (clean.length <= 8 && !stopwords.has(clean) && !weakProductWords.has(clean)) {
      terms.add(clean);
    }

    var maxSize = Math.min(5, clean.length);
    for (var size = 2; size <= maxSize; size += 1) {
      for (var index = 0; index <= clean.length - size; index += 1) {
        var phrase = clean.slice(index, index + size);
        if (stopwords.has(phrase) || weakProductWords.has(phrase)) {
          continue;
        }
        if (stopwords.has(phrase[0]) || stopwords.has(phrase[phrase.length - 1])) {
          continue;
        }
        terms.add(phrase);
      }
    }

    return Array.from(terms);
  }

  function extractIdFromUrl(url) {
    var match = String(url || "").match(/-g-(\d+)\.html/i);
    return match ? match[1] : "";
  }

  function textFrom(el) {
    return el ? (el.innerText || el.textContent || "").trim() : "";
  }

  function normalizeSpace(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function hasAssistantSignal(text) {
    return /Temu\s*选品助手|销量[:：]|销售额[:：]|总销量[:：]|总销售额[:：]|上架时间[:：]|供货价[:：]|品类[:：]|剩余库存[:：]|评分\/评论数[:：]|店铺类型[:：]|开店时间[:：]/.test(text);
  }

  function textFromNodeWithShadow(node) {
    if (!node) {
      return "";
    }

    var pieces = [];
    if (node.getAttribute) {
      var capturedShadowText = node.getAttribute("data-temu-finder-shadow-text");
      if (capturedShadowText) {
        pieces.push(capturedShadowText);
      }
    }

    var directText = textFrom(node);
    if (directText) {
      pieces.push(directText);
    }

    if (node.shadowRoot) {
      var shadowText = textFrom(node.shadowRoot);
      if (shadowText) {
        pieces.push(shadowText);
      }
    }

    if (node.tagName === "TEMPLATE" && node.content) {
      var templateText = textFrom(node.content);
      if (templateText) {
        pieces.push(templateText);
      }
    }

    if (node.querySelectorAll) {
      Array.from(node.querySelectorAll("template[shadowrootmode]")).slice(0, 6).forEach(function (template) {
        var nestedText = textFrom(template.content || template);
        if (nestedText) {
          pieces.push(nestedText);
        }
      });
    }

    return normalizeSpace(pieces.join(" "));
  }

  function addUniqueNode(nodes, node) {
    if (node && nodes.indexOf(node) === -1) {
      nodes.push(node);
    }
  }

  function assistantTextFromCandidate(node) {
    var text = textFromNodeWithShadow(node);
    if (text.length > 3000) {
      return "";
    }
    return hasAssistantSignal(text) ? text : "";
  }

  function rectArea(rect) {
    return Math.max(0, rect.width || 0) * Math.max(0, rect.height || 0);
  }

  function horizontalOverlap(left, right) {
    return Math.max(0, Math.min(left.right, right.right) - Math.max(left.left, right.left));
  }

  function collectAssistantBlocks() {
    var now = Date.now();
    if (now - assistantBlockCache.at < 1000) {
      return assistantBlockCache.blocks;
    }

    var seen = new Set();
    var blocks = [];
    Array.from(document.querySelectorAll("body *")).forEach(function (node) {
      if (!node || /^(SCRIPT|STYLE|NOSCRIPT|SVG|PATH)$/i.test(node.tagName || "")) {
        return;
      }

      var text = assistantTextFromCandidate(node);
      if (!text || seen.has(text)) {
        return;
      }

      var rect = node.getBoundingClientRect ? node.getBoundingClientRect() : null;
      if (!rect || rect.width < 80 || rect.height < 35) {
        return;
      }

      seen.add(text);
      blocks.push({
        node: node,
        text: text,
        rect: rect,
        area: rectArea(rect)
      });
    });

    blocks.sort(function (a, b) {
      return a.area - b.area;
    });
    assistantBlockCache = {
      at: now,
      blocks: blocks
    };
    return blocks;
  }

  function findAssistantTextByGeometry(card) {
    if (!card || !card.getBoundingClientRect) {
      return "";
    }

    var cardRect = card.getBoundingClientRect();
    var best = null;
    collectAssistantBlocks().forEach(function (block) {
      var overlap = horizontalOverlap(cardRect, block.rect);
      var overlapRatio = cardRect.width > 0 ? overlap / cardRect.width : 0;
      if (overlapRatio < 0.25) {
        return;
      }

      var verticalDistance = block.rect.top >= cardRect.top - 20 ?
        Math.abs(block.rect.top - cardRect.bottom) :
        10000 + Math.abs(cardRect.top - block.rect.bottom);
      var score = verticalDistance + (1 - overlapRatio) * 200 + Math.min(block.area / 10000, 50);
      if (!best || score < best.score) {
        best = {
          score: score,
          text: block.text
        };
      }
    });

    return best ? best.text : "";
  }

  function findAssistantTextNearCard(card) {
    var candidates = [];
    var current = card;

    for (var depth = 0; current && depth < 6; depth += 1) {
      addUniqueNode(candidates, current);

      var next = current.nextElementSibling;
      for (var nextHop = 0; next && nextHop < 5; nextHop += 1) {
        addUniqueNode(candidates, next);
        next = next.nextElementSibling;
      }

      var previous = current.previousElementSibling;
      for (var previousHop = 0; previous && previousHop < 2; previousHop += 1) {
        addUniqueNode(candidates, previous);
        previous = previous.previousElementSibling;
      }

      current = current.parentElement;
    }

    for (var i = 0; i < candidates.length; i += 1) {
      var text = assistantTextFromCandidate(candidates[i]);
      if (text) {
        return text;
      }
    }
    return findAssistantTextByGeometry(card);
  }

  function firstAssistantMatch(text, pattern) {
    var match = text.match(pattern);
    return match ? normalizeSpace(match[1]) : "";
  }

  function escapeRegex(value) {
    return String(value || "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function cleanAssistantValue(value) {
    return normalizeSpace(value).replace(/[，,。;；]+$/g, "");
  }

  function assistantTextField(text, label, nextLabels) {
    var stops = (nextLabels || []).map(function (nextLabel) {
      return escapeRegex(nextLabel) + "\\s*[:：]?";
    });
    stops.push("查看详情");
    stops.push("$");

    return cleanAssistantValue(firstAssistantMatch(
      text,
      new RegExp(escapeRegex(label) + "\\s*[:：]?\\s*(.+?)(?=\\s*(?:" + stops.join("|") + "))")
    ));
  }

  function assistantInfoHasData(info) {
    return ASSISTANT_FIELDS.some(function (field) {
      return field !== "assistantRawText" && Boolean(info && info[field]);
    });
  }

  function parseAssistantInfoFromText(text) {
    var normalized = normalizeSpace(text);
    var info = {};
    if (!normalized || !hasAssistantSignal(normalized)) {
      return info;
    }
    info.assistantRawText = normalized.slice(0, 2000);

    var soldMatch = normalized.match(/销量\s*[:：]?\s*周\s*([^\s]+)\s*月\s*([^\s]+)\s*总\s*([^\s]+)/);
    if (soldMatch) {
      info.assistantWeekSold = cleanAssistantValue(soldMatch[1]);
      info.assistantMonthSold = cleanAssistantValue(soldMatch[2]);
      info.assistantTotalSold = cleanAssistantValue(soldMatch[3]);
    }

    var salesMatch = normalized.match(/销售额\s*[:：]?\s*周\s*([^\s]+)\s*月\s*([^\s]+)\s*总\s*([^\s]+)/);
    if (salesMatch) {
      info.assistantWeekSales = cleanAssistantValue(salesMatch[1]);
      info.assistantMonthSales = cleanAssistantValue(salesMatch[2]);
      info.assistantTotalSales = cleanAssistantValue(salesMatch[3]);
    }

    if (!info.assistantTotalSold) {
      info.assistantTotalSold = cleanAssistantValue(firstAssistantMatch(normalized, /总销量\s*[:：]?\s*([^\s]+(?:\s*件)?)/));
    }
    if (!info.assistantTotalSales) {
      info.assistantTotalSales = cleanAssistantValue(firstAssistantMatch(normalized, /总销售额\s*[:：]?\s*([¥￥$€£]?\s*[\d,.]+(?:\s*[KkMmWw万])?)/));
    }

    info.assistantListedAt = assistantTextField(normalized, "上架时间", ["供货价", "品类", "店铺类型"]);
    info.assistantSupplyPrice = assistantTextField(normalized, "供货价", ["品类", "店铺类型"]);
    info.assistantCategory = assistantTextField(normalized, "品类", ["店铺类型"]);
    info.assistantShopType = assistantTextField(normalized, "店铺类型", [
      "销量",
      "销售额",
      "总销量",
      "总销售额",
      "上架时间",
      "供货价",
      "品类",
      "店铺类型"
    ]);

    return info;
  }

  function assistantFieldByLabel(text, label, nextLabels) {
    var stops = (nextLabels || []).map(function (nextLabel) {
      return escapeRegex(nextLabel) + "\\s*[:\\uff1a]?";
    });
    stops.push("\\u67e5\\u770b\\u8be6\\u60c5");
    stops.push("$");
    return cleanAssistantValue(firstAssistantMatch(
      text,
      new RegExp(escapeRegex(label) + "\\s*[:\\uff1a]?\\s*(.+?)(?=\\s*(?:" + stops.join("|") + "))")
    ));
  }

  function assistantSegmentByLabel(text, label, nextLabels) {
    var stops = (nextLabels || []).map(function (nextLabel) {
      return escapeRegex(nextLabel) + "\\s*[:\\uff1a]?";
    });
    stops.push("\\u67e5\\u770b\\u8be6\\u60c5");
    stops.push("$");
    return normalizeSpace(firstAssistantMatch(
      text,
      new RegExp(escapeRegex(label) + "\\s*[:\\uff1a]?\\s*(.+?)(?=\\s*(?:" + stops.join("|") + "))")
    ));
  }

  function assistantMetricValue(segment, marker) {
    var match = String(segment || "").match(new RegExp(
      escapeRegex(marker) + "\\s*([¥￥$€£]?\\s*[\\d,.]+\\s*(?:[KkMmWw\\u4e07\\u4ebf])?)"
    ));
    return match ? cleanAssistantValue(match[1]) : "";
  }

  function parseAssistantSeries(text, label, nextLabels) {
    var day = "\\u65e5";
    var week = "\\u5468";
    var month = "\\u6708";
    var total = "\\u603b";
    var segment = assistantSegmentByLabel(text, label, nextLabels);
    var flexible = {
      daily: assistantMetricValue(segment, "\u65e5"),
      weekly: assistantMetricValue(segment, "\u5468"),
      monthly: assistantMetricValue(segment, "\u6708"),
      total: assistantMetricValue(segment, "\u603b")
    };
    if (flexible.daily || flexible.weekly || flexible.monthly || flexible.total) {
      return flexible;
    }

    var pattern = new RegExp(
      escapeRegex(label) +
        "\\s*[:\\uff1a]?\\s*(?:" + day + "\\s*([^\\s]+)\\s*)?" +
        week + "\\s*([^\\s]+)\\s*" +
        month + "\\s*([^\\s]+)\\s*" +
        total + "\\s*([^\\s]+)"
    );
    var match = text.match(pattern);
    if (!match) {
      return null;
    }
    return {
      daily: cleanAssistantValue(match[1] || ""),
      weekly: cleanAssistantValue(match[2] || ""),
      monthly: cleanAssistantValue(match[3] || ""),
      total: cleanAssistantValue(match[4] || "")
    };
  }

  function parseAssistantInfoFromTextV2(text) {
    var normalized = normalizeSpace(text);
    var info = {};
    var labels = {
      sold: "\u9500\u91cf",
      sales: "\u9500\u552e\u989d",
      listedAt: "\u4e0a\u67b6\u65f6\u95f4",
      supplyPrice: "\u4f9b\u8d27\u4ef7",
      category: "\u54c1\u7c7b",
      remainingStock: "\u5269\u4f59\u5e93\u5b58",
      ratingReview: "\u8bc4\u5206/\u8bc4\u8bba\u6570",
      shopType: "\u5e97\u94fa\u7c7b\u578b",
      shopOpenedAt: "\u5f00\u5e97\u65f6\u95f4",
      product: "\u5546\u54c1",
      shop: "\u5e97\u94fa"
    };
    var nextProductLabels = [
      labels.sales,
      labels.listedAt,
      labels.supplyPrice,
      labels.category,
      labels.remainingStock,
      labels.ratingReview,
      labels.shop,
      labels.shopType,
      labels.shopOpenedAt
    ];
    var nextShopLabels = [
      labels.product,
      labels.sold,
      labels.sales,
      labels.listedAt,
      labels.supplyPrice,
      labels.category,
      labels.remainingStock,
      labels.ratingReview,
      labels.shopOpenedAt
    ];

    var sold = parseAssistantSeries(normalized, labels.sold, nextProductLabels);
    if (sold) {
      info.assistantDailySold = sold.daily;
      info.assistantWeekSold = sold.weekly;
      info.assistantMonthSold = sold.monthly;
      info.assistantTotalSold = sold.total;
    }

    var sales = parseAssistantSeries(normalized, labels.sales, nextProductLabels);
    if (sales) {
      info.assistantDailySales = sales.daily;
      info.assistantWeekSales = sales.weekly;
      info.assistantMonthSales = sales.monthly;
      info.assistantTotalSales = sales.total;
    }

    info.assistantListedAt = assistantFieldByLabel(normalized, labels.listedAt, nextProductLabels);
    info.assistantSupplyPrice = assistantFieldByLabel(normalized, labels.supplyPrice, nextProductLabels);
    info.assistantCategory = assistantFieldByLabel(normalized, labels.category, nextProductLabels);
    info.assistantRemainingStock = assistantFieldByLabel(normalized, labels.remainingStock, nextProductLabels);
    info.assistantShopType = assistantFieldByLabel(normalized, labels.shopType, nextShopLabels);
    info.assistantShopOpenedAt = assistantFieldByLabel(normalized, labels.shopOpenedAt, nextShopLabels);

    var ratingPattern = new RegExp(escapeRegex(labels.ratingReview) + "\\s*[:\\uff1a]?\\s*([\\d.]+)\\s*/\\s*([\\d,]+)");
    var ratingMatch = normalized.match(ratingPattern);
    if (ratingMatch) {
      info.assistantRating = cleanAssistantValue(ratingMatch[1]);
      info.assistantReviewCount = cleanAssistantValue(ratingMatch[2]);
    }

    Object.keys(info).forEach(function (key) {
      if (!info[key]) {
        delete info[key];
      }
    });
    return info;
  }

  function parseAssistantInfo(text) {
    var assistantText = text || "";
    var info = parseAssistantInfoFromText(assistantText);
    var improved = parseAssistantInfoFromTextV2(assistantText);
    Object.keys(improved).forEach(function (key) {
      info[key] = improved[key];
    });
    if (assistantText && !info.assistantRawText) {
      info.assistantRawText = normalizeSpace(assistantText).slice(0, 2000);
    }
    return info;
  }

  function extractAssistantInfo(card) {
    return parseAssistantInfo(findAssistantTextNearCard(card));
  }

  function mergeAssistantFields(target, source) {
    var changed = false;
    ASSISTANT_FIELDS.forEach(function (field) {
      if (source[field] && target[field] !== source[field]) {
        target[field] = source[field];
        changed = true;
      }
    });
    return changed;
  }

  function findListingById(id) {
    for (var i = 0; i < listings.length; i += 1) {
      if (listings[i].id === id) {
        return listings[i];
      }
    }
    return null;
  }

  function extractSalesText(card) {
    var saleTipNodes = Array.from(card.querySelectorAll('[data-type="saleTips"]'));
    for (var i = 0; i < saleTipNodes.length; i += 1) {
      var text = textFrom(saleTipNodes[i]).replace(/\s+/g, " ");
      var match = text.match(/\d+(?:\.\d+)?\s*[kKmM]?\+?\s*sold/i);
      if (match) {
        return match[0];
      }
    }
    return "";
  }

  function imageUrlFromSrcset(srcset) {
    var parts = String(srcset || "").split(",").map(function (part) {
      return normalizeSpace(part).split(/\s+/)[0];
    }).filter(Boolean);
    return parts.length ? parts[parts.length - 1] : "";
  }

  function extractImageInfo(card) {
    var image = card.querySelector("img");
    if (!image) {
      return {
        url: "",
        width: "",
        height: ""
      };
    }
    return {
      url: image.currentSrc ||
      image.src ||
      image.getAttribute("data-src") ||
      imageUrlFromSrcset(image.getAttribute("srcset")) ||
      "",
      width: image.naturalWidth || image.width || "",
      height: image.naturalHeight || image.height || ""
    };
  }

  function extractImageUrl(card) {
    return extractImageInfo(card).url;
  }

  function parseCard(card, fallbackRank) {
    var link = card.querySelector('a[href*="-g-"]');
    var url = link ? link.href : "";
    var id = extractIdFromUrl(url);
    if (!id) {
      var tooltipNode = card.querySelector('[data-tooltip*="goodContainer-"], [data-tooltip*="goodsImage-"], [data-tooltip*="goodName-"]');
      var tooltip = tooltipNode ? tooltipNode.getAttribute("data-tooltip") : "";
      var match = String(tooltip || "").match(/-(\d+)$/);
      id = match ? match[1] : "";
    }

    var title = card.getAttribute("aria-label") || textFrom(link ? link.querySelector("h2") : null);
    if (!id || !title) {
      return null;
    }

    var salesText = extractSalesText(card);

    var price = parsePrice(textFrom(card.querySelector('[data-type="price"]')));
    var originalPrice = extractOriginalPrice(card, price.value);
    var promo = extractPromoInfo(card);
    var imageInfo = extractImageInfo(card);
    var listing = {
      id: id,
      title: title.replace(/\s+/g, " ").trim(),
      url: url,
      pageUrl: window.location.href,
      searchKeyword: currentSearchKeyword(),
      sold: parseSold(salesText),
      salesText: salesText.replace(/\s+/g, " ").trim(),
      price: price.value,
      priceText: price.text,
      originalPrice: originalPrice.value,
      originalPriceText: originalPrice.text,
      discountRate: originalPrice.value > 0 && price.value > 0 ? 1 - (price.value / originalPrice.value) : 0,
      promoTags: promo.tags,
      savedText: promo.savedText,
      frontRemainingStock: promo.frontRemainingStock,
      hasMegaSale: promo.hasMegaSale,
      hasLastDay: promo.hasLastDay,
      hasStarStore: promo.hasStarStore,
      imageUrl: imageInfo.url,
      imageWidth: imageInfo.width,
      imageHeight: imageInfo.height,
      rank: fallbackRank,
      capturedAt: Date.now()
    };
    mergeAssistantFields(listing, extractAssistantInfo(card));
    return listing;
  }

  function scoreForSold(sold) {
    return Math.log((Number(sold) || 0) + 1);
  }

  function salesAmountForListing(listing) {
    return (Number(listing.sold) || 0) * (Number(listing.price) || 0);
  }

  function gmvProxyForListing(listing) {
    var assistantTotalSales = parseCompactNumber(listing.assistantTotalSales);
    return assistantTotalSales > 0 ? assistantTotalSales : salesAmountForListing(listing);
  }

  function revenueForListing(listing) {
    return Math.log(salesAmountForListing(listing) + 1);
  }

  function addListing(listing) {
    listings.push(listing);
    if (listings.length > MAX_LISTINGS) {
      listings = listings.slice(-MAX_LISTINGS);
      rebuildKeywordStats();
      return;
    }
    addListingToStats(listing);
  }

  function rebuildKeywordStats() {
    keywordStats = new Map();
    listings.forEach(addListingToStats);
  }

  function addListingToStats(listing) {
    var revenue = revenueForListing(listing);
    var terms = extractKeywords(listing.title);

    terms.forEach(function (term) {
      var row = keywordStats.get(term);
      if (!row) {
        row = {
          keyword: term,
          type: classifyKeyword(term),
          count: 0,
          revenue: 0,
          listingIds: new Set(),
          sources: []
        };
      }
      row.count += 1;
      row.revenue += revenue;
      row.listingIds.add(listing.id);
      if (row.sources.length < 8) {
        row.sources.push({
          id: listing.id,
          title: listing.title,
          sold: listing.sold,
          salesText: listing.salesText,
          price: listing.price,
          revenue: revenue
        });
      }
      keywordStats.set(term, row);
    });
  }

  function sortedKeywords(options) {
    var minCount = options && typeof options.minCount === "number" ? options.minCount : 1;
    var sortBy = options && options.sortBy ? options.sortBy : keywordSortMode;
    var hideCoveredSingles = !options || options.hideCoveredSingles !== false;
    var rows = Array.from(keywordStats.values());
    if (hideCoveredSingles) {
      rows = hideCorpusCoveredSingleWords(rows);
    }
    return rows
      .filter(function (row) {
        return row.count >= minCount;
      })
      .sort(function (a, b) {
        if (sortBy === "count") {
          if (b.count !== a.count) {
            return b.count - a.count;
          }
          if (b.revenue !== a.revenue) {
            return b.revenue - a.revenue;
          }
          return a.keyword.localeCompare(b.keyword);
        }

        if (sortBy === "revenue") {
          if (b.revenue !== a.revenue) {
            return b.revenue - a.revenue;
          }
          if (b.count !== a.count) {
            return b.count - a.count;
          }
          return a.keyword.localeCompare(b.keyword);
        }

        var scoreA = keywordScore(a);
        var scoreB = keywordScore(b);
        if (scoreB !== scoreA) {
          return scoreB - scoreA;
        }
        if (b.count !== a.count) {
          return b.count - a.count;
        }
        return a.keyword.localeCompare(b.keyword);
      });
  }

  function hideCorpusCoveredSingleWords(rows) {
    return rows.filter(function (row) {
      return !isCorpusCoveredSingleWord(row, rows);
    });
  }

  function isCorpusCoveredSingleWord(row, rows) {
    var keyword = row.keyword;
    if (!/^[a-z0-9]+$/.test(keyword)) {
      return false;
    }
    if (!row.listingIds || row.listingIds.size < 2) {
      return false;
    }

    return rows.some(function (candidate) {
      if (candidate === row || candidate.keyword.indexOf(" ") === -1) {
        return false;
      }
      if (candidate.count < row.count || !candidate.listingIds) {
        return false;
      }
      if (candidate.keyword.split(" ").indexOf(keyword) === -1) {
        return false;
      }
      return isSuperset(candidate.listingIds, row.listingIds);
    });
  }

  function isSuperset(maybeSuperset, subset) {
    var ok = true;
    subset.forEach(function (value) {
      if (!maybeSuperset.has(value)) {
        ok = false;
      }
    });
    return ok;
  }

  function formatScore(value) {
    return (Number(value) || 0).toFixed(2);
  }

  function keywordScore(row) {
    return row && row.count ? row.revenue / row.count : 0;
  }

  function keywordRate(row) {
    return row && listings.length ? (row.count / listings.length) * 100 : 0;
  }

  function formatInt(value) {
    return String(Math.round(Number(value) || 0)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function csvEscape(value) {
    var text = String(value == null ? "" : value);
    if (/[",\r\n]/.test(text)) {
      return '"' + text.replace(/"/g, '""') + '"';
    }
    return text;
  }

  function csvValue(value) {
    if (value == null) {
      return "";
    }
    if (typeof value === "object") {
      return JSON.stringify(value);
    }
    return value;
  }

  function hashText(value) {
    var text = String(value || "");
    var hash = 0;
    for (var i = 0; i < text.length; i += 1) {
      hash = ((hash << 5) - hash) + text.charCodeAt(i);
      hash |= 0;
    }
    return Math.abs(hash).toString(36);
  }

  function listingUid(listing) {
    if (listing.id) {
      return SOURCE_PLATFORM + ":" + listing.id;
    }
    return SOURCE_PLATFORM + ":rank-" + (listing.rank || "unknown") + ":" + hashText(listing.url || listing.title);
  }

  function inferTitleLanguage(title) {
    var text = String(title || "");
    var latinCount = (text.match(/[A-Za-z]/g) || []).length;
    var cjkCount = (text.match(/[\u4e00-\u9fff]/g) || []).length;
    if (latinCount > 0 && cjkCount === 0) {
      return "en";
    }
    if (cjkCount > 0 && latinCount === 0) {
      return "zh";
    }
    if (latinCount > 0 && cjkCount > 0) {
      return "mixed";
    }
    return "unknown";
  }

  function currencyFromText(value) {
    var text = String(value || "");
    if (text.indexOf("$") >= 0) {
      return "USD";
    }
    if (text.indexOf("\u00a5") >= 0 || text.indexOf("\uffe5") >= 0) {
      return "CNY";
    }
    if (text.indexOf("€") >= 0) {
      return "EUR";
    }
    if (text.indexOf("£") >= 0) {
      return "GBP";
    }
    return "";
  }

  function compactNumberOrBlank(value) {
    if (value == null || String(value).trim() === "") {
      return "";
    }
    return parseCompactNumber(value);
  }

  function decimalOrBlank(value) {
    if (value == null || String(value).trim() === "") {
      return "";
    }
    var match = String(value).replace(/,/g, "").match(/-?\d+(?:\.\d+)?/);
    if (!match) {
      return "";
    }
    var number = Number(match[0]);
    return Number.isFinite(number) ? number : "";
  }

  function parseAgeToDays(value) {
    var text = normalizeSpace(value);
    if (!text) {
      return "";
    }
    var numMatch = text.match(/(\d+(?:\.\d+)?)/);
    var number = numMatch ? Number(numMatch[1]) : 0;
    if (number > 0) {
      if (/\u5e74|year|yr/i.test(text)) {
        return Math.round(number * 365);
      }
      if (/\u6708|month|mo/i.test(text)) {
        return Math.round(number * 30);
      }
      if (/\u5468|week|wk/i.test(text)) {
        return Math.round(number * 7);
      }
      if (/\u5929|day/i.test(text)) {
        return Math.round(number);
      }
    }
    var parsed = Date.parse(text);
    if (Number.isFinite(parsed)) {
      return Math.max(0, Math.round((Date.now() - parsed) / 86400000));
    }
    return "";
  }

  function rawListingPayload(listing, competition) {
    return {
      id: listing.id || "",
      rank: listing.rank || "",
      title: listing.title || "",
      url: listing.url || "",
      pageUrl: listing.pageUrl || window.location.href,
      searchKeyword: listing.searchKeyword || currentSearchKeyword(),
      imageUrl: listing.imageUrl || "",
      imageWidth: listing.imageWidth || "",
      imageHeight: listing.imageHeight || "",
      sold: listing.sold || 0,
      salesText: listing.salesText || "",
      price: listing.price || 0,
      priceText: listing.priceText || "",
      originalPrice: listing.originalPrice || 0,
      originalPriceText: listing.originalPriceText || "",
      discountRate: listing.discountRate || 0,
      promoTags: listing.promoTags || "",
      savedText: listing.savedText || "",
      frontRemainingStock: listing.frontRemainingStock || "",
      hasMegaSale: Boolean(listing.hasMegaSale),
      hasLastDay: Boolean(listing.hasLastDay),
      hasStarStore: Boolean(listing.hasStarStore),
      assistant: {
        dailySold: listing.assistantDailySold || "",
        weeklySold: listing.assistantWeekSold || "",
        monthlySold: listing.assistantMonthSold || "",
        totalSold: listing.assistantTotalSold || "",
        dailySales: listing.assistantDailySales || "",
        weeklySales: listing.assistantWeekSales || "",
        monthlySales: listing.assistantMonthSales || "",
        totalSales: listing.assistantTotalSales || "",
        listedAt: listing.assistantListedAt || "",
        supplyPrice: listing.assistantSupplyPrice || "",
        category: listing.assistantCategory || "",
        remainingStock: listing.assistantRemainingStock || "",
        rating: listing.assistantRating || "",
        reviewCount: listing.assistantReviewCount || "",
        shopType: listing.assistantShopType || "",
        shopOpenedAt: listing.assistantShopOpenedAt || "",
        rawText: listing.assistantRawText || ""
      },
      pageCompetition: {
        resultCountCaptured: competition.resultCountCaptured,
        soldListingCount: competition.soldListingCount,
        pageTotalSold: competition.pageTotalSold,
        pageTop20Sold: competition.pageTop20Sold,
        pageTop50Sold: competition.pageTop50Sold,
        pageTotalGmv: competition.pageTotalGmv,
        pageTop20Gmv: competition.pageTop20Gmv,
        pageTop50Gmv: competition.pageTop50Gmv,
        pageTop3SoldShare: competition.pageTop3SoldShare,
        pageMedianPrice: competition.pageMedianPrice
      }
    };
  }

  function competitionLevelFor(sameProductCount, similarProductCount, relatedProductCount, lowPriceCompetitorCount) {
    if (sameProductCount >= 5 || similarProductCount >= 20 || relatedProductCount >= 40 || lowPriceCompetitorCount >= 12) {
      return "high";
    }
    if (sameProductCount >= 2 || similarProductCount >= 8 || relatedProductCount >= 15 || lowPriceCompetitorCount >= 5) {
      return "medium";
    }
    return "low";
  }

  function competitorCountProxy(sameProductCount, similarProductCount, relatedProductCount) {
    return Math.max(
      Number(sameProductCount) || 0,
      Number(similarProductCount) || 0,
      Number(relatedProductCount) || 0
    );
  }

  function lowCompetitionHighGmvScore(pageTotalGmv, competitorCount) {
    var gmv = Number(pageTotalGmv) || 0;
    var competitors = Number(competitorCount) || 0;
    if (!gmv) {
      return 0;
    }
    return Math.log(gmv + 1) / Math.log(competitors + 2);
  }

  function lowCompetitionHighGmvSignal(pageTotalGmv, competitorCount) {
    var gmv = Number(pageTotalGmv) || 0;
    var competitors = Number(competitorCount) || 0;
    if (!gmv) {
      return "unknown";
    }
    if (competitors <= 3 && gmv >= 10000) {
      return "strong";
    }
    if (competitors <= 8 && gmv >= 5000) {
      return "medium";
    }
    if (competitors <= 15 && gmv >= 10000) {
      return "watch";
    }
    return "";
  }

  function temuGapTypeFor(listing, competitionLevel) {
    var weeklySales = compactNumberOrBlank(listing.assistantWeekSold);
    var demand = weeklySales !== "" ? weeklySales : (Number(listing.sold) || 0);
    if (competitionLevel === "low" && demand > 0) {
      return "existing_demand_low_competition";
    }
    if (competitionLevel === "medium" && demand > 0) {
      return "existing_demand_testable_competition";
    }
    if (competitionLevel === "high" && demand > 0) {
      return "crowded_existing_demand";
    }
    if (competitionLevel === "low") {
      return "low_competition_need_more_demand_signal";
    }
    return "weak_signal_or_crowded";
  }

  function buildUnifiedRecord(listing, competition) {
    var capturedAt = new Date(listing.capturedAt).toISOString();
    var uid = listingUid(listing);
    var imageKey = normalizedImageKey(listing.imageUrl);
    var titleKey = normalizeTitle(listing.title);
    var category = listingCategory(listing);
    var imageCount = imageKey ? (competition.imageCounts.get(imageKey) || 1) : 1;
    var titleCount = titleKey ? (competition.titleCounts.get(titleKey) || 1) : 1;
    var sameProductCount = Math.max(imageCount, titleCount) - 1;
    var similarProductCount = competition.similarTitleCount(listing);
    var relatedProductCount = category ? Math.max((competition.categoryCounts.get(category) || 1) - 1, similarProductCount) : similarProductCount;
    var lowPriceCompetitorCount = competition.cheaperCompetitorCount(listing);
    var competitorCount = competitorCountProxy(sameProductCount, similarProductCount, relatedProductCount);
    var gmvDensityScore = lowCompetitionHighGmvScore(competition.pageTotalGmv, competitorCount);
    var gmvDensitySignal = lowCompetitionHighGmvSignal(competition.pageTotalGmv, competitorCount);
    var competitionLevel = competitionLevelFor(sameProductCount, similarProductCount, relatedProductCount, lowPriceCompetitorCount);
    var supplyRange = parsePriceRange(listing.assistantSupplyPrice);
    var dailySales = compactNumberOrBlank(listing.assistantDailySold);
    var weeklySales = compactNumberOrBlank(listing.assistantWeekSold);
    var monthlySales = compactNumberOrBlank(listing.assistantMonthSold);
    var totalSales = compactNumberOrBlank(listing.assistantTotalSold);
    var totalRevenue = compactNumberOrBlank(listing.assistantTotalSales);
    if (totalSales === "") {
      totalSales = Number(listing.sold) || 0;
    }
    if (totalRevenue === "") {
      totalRevenue = salesAmountForListing(listing);
    }

    return {
      schema_version: SCHEMA_VERSION,
      platform_listings: {
        listing_uid: uid,
        platform: SOURCE_PLATFORM,
        source_product_id: listing.id || "",
        source_url: listing.url || "",
        source_keyword: listing.searchKeyword || currentSearchKeyword(),
        search_rank: listing.rank || "",
        title: listing.title || "",
        title_original_language: inferTitleLanguage(listing.title),
        main_image_url: listing.imageUrl || "",
        image_urls: listing.imageUrl ? [listing.imageUrl] : [],
        video_url: "",
        category_text: listing.assistantCategory || "",
        brand: "",
        seller_id: "",
        seller_name: "",
        shop_type: listing.assistantShopType || "",
        captured_at: capturedAt,
        raw_payload: rawListingPayload(listing, competition)
      },
      listing_metrics: {
        listing_uid: uid,
        captured_at: capturedAt,
        price: Number(listing.price) || 0,
        original_price: Number(listing.originalPrice) || 0,
        currency: currencyFromText(listing.priceText || listing.originalPriceText),
        discount_rate: Number(listing.discountRate) || 0,
        front_sold_text: listing.salesText || "",
        front_sold_num: Number(listing.sold) || 0,
        daily_sales: dailySales,
        weekly_sales: weeklySales,
        monthly_sales: monthlySales,
        total_sales: totalSales,
        daily_revenue: compactNumberOrBlank(listing.assistantDailySales),
        weekly_revenue: compactNumberOrBlank(listing.assistantWeekSales),
        monthly_revenue: compactNumberOrBlank(listing.assistantMonthSales),
        total_revenue: totalRevenue,
        rating: decimalOrBlank(listing.assistantRating),
        review_count: compactNumberOrBlank(listing.assistantReviewCount),
        stock: compactNumberOrBlank(listing.assistantRemainingStock || listing.frontRemainingStock),
        listed_at: listing.assistantListedAt || "",
        listed_days: parseAgeToDays(listing.assistantListedAt),
        promo_tags: listing.promoTags || "",
        has_mega_sale: Boolean(listing.hasMegaSale),
        has_last_day: Boolean(listing.hasLastDay),
        has_star_store: Boolean(listing.hasStarStore),
        supply_price_min: supplyRange.min || "",
        supply_price_max: supplyRange.max || ""
      },
      listing_images: {
        listing_uid: uid,
        platform: SOURCE_PLATFORM,
        source_image_url: listing.imageUrl || "",
        original_image_path: "",
        processed_image_path: "",
        image_width: listing.imageWidth || "",
        image_height: listing.imageHeight || "",
        processed_size: "512x512",
        download_status: "pending_python_download",
        processed_status: "pending_python_processing",
        created_at: capturedAt
      },
      listing_embeddings: {
        listing_uid: uid,
        platform: SOURCE_PLATFORM,
        embedding_model: "pending_siglip_or_open_clip",
        image_embedding: "",
        title_embedding: "",
        combined_embedding: "",
        image_embedding_dim: "",
        title_embedding_dim: "",
        created_at: ""
      },
      temu_competition_features: {
        listing_uid: uid,
        source_platform: SOURCE_PLATFORM,
        temu_best_match_id: "",
        temu_best_image_similarity: "",
        temu_best_title_similarity: "",
        temu_best_combined_similarity: "",
        temu_same_product_count: sameProductCount,
        temu_similar_product_count: similarProductCount,
        temu_related_product_count: relatedProductCount,
        temu_top10_similarity_avg: "",
        temu_top20_similar_sales: competition.pageTop20Sold,
        temu_total_gmv_proxy: competition.pageTotalGmv,
        temu_top20_gmv_proxy: competition.pageTop20Gmv,
        temu_top50_gmv_proxy: competition.pageTop50Gmv,
        temu_top20_review_median: competition.pageTop20ReviewMedian,
        temu_top20_price_median: competition.pageTop20PriceMedian,
        temu_low_price_competitor_count: lowPriceCompetitorCount,
        temu_star_store_competitor_count: competition.starStoreCompetitorCount(listing),
        temu_old_listing_competitor_count: competition.oldListingCompetitorCount(listing),
        temu_competitor_count_proxy: competitorCount,
        low_competition_high_gmv_score: Number(gmvDensityScore.toFixed(4)),
        low_competition_high_gmv_signal: gmvDensitySignal,
        temu_top3_sales_share: competition.pageTop3SoldShare,
        competition_level: competitionLevel,
        temu_gap_type: temuGapTypeFor(listing, competitionLevel),
        computed_at: new Date().toISOString()
      }
    };
  }

  function buildUnifiedRecords() {
    var competition = buildCompetitionContext(listings);
    return listings.slice().sort(function (a, b) {
      return a.rank - b.rank;
    }).map(function (listing) {
      return buildUnifiedRecord(listing, competition);
    });
  }

  var UNIFIED_FLAT_COLUMNS = [
    "schema_version",
    "platform_listings.listing_uid",
    "platform_listings.platform",
    "platform_listings.source_product_id",
    "platform_listings.source_url",
    "platform_listings.source_keyword",
    "platform_listings.search_rank",
    "platform_listings.title",
    "platform_listings.title_original_language",
    "platform_listings.main_image_url",
    "platform_listings.image_urls",
    "platform_listings.video_url",
    "platform_listings.category_text",
    "platform_listings.brand",
    "platform_listings.seller_id",
    "platform_listings.seller_name",
    "platform_listings.shop_type",
    "platform_listings.captured_at",
    "platform_listings.raw_payload",
    "listing_metrics.listing_uid",
    "listing_metrics.captured_at",
    "listing_metrics.price",
    "listing_metrics.original_price",
    "listing_metrics.currency",
    "listing_metrics.discount_rate",
    "listing_metrics.front_sold_text",
    "listing_metrics.front_sold_num",
    "listing_metrics.daily_sales",
    "listing_metrics.weekly_sales",
    "listing_metrics.monthly_sales",
    "listing_metrics.total_sales",
    "listing_metrics.daily_revenue",
    "listing_metrics.weekly_revenue",
    "listing_metrics.monthly_revenue",
    "listing_metrics.total_revenue",
    "listing_metrics.rating",
    "listing_metrics.review_count",
    "listing_metrics.stock",
    "listing_metrics.listed_at",
    "listing_metrics.listed_days",
    "listing_metrics.promo_tags",
    "listing_metrics.has_mega_sale",
    "listing_metrics.has_last_day",
    "listing_metrics.has_star_store",
    "listing_metrics.supply_price_min",
    "listing_metrics.supply_price_max",
    "listing_images.listing_uid",
    "listing_images.platform",
    "listing_images.source_image_url",
    "listing_images.original_image_path",
    "listing_images.processed_image_path",
    "listing_images.image_width",
    "listing_images.image_height",
    "listing_images.processed_size",
    "listing_images.download_status",
    "listing_images.processed_status",
    "listing_images.created_at",
    "listing_embeddings.listing_uid",
    "listing_embeddings.platform",
    "listing_embeddings.embedding_model",
    "listing_embeddings.image_embedding",
    "listing_embeddings.title_embedding",
    "listing_embeddings.combined_embedding",
    "listing_embeddings.image_embedding_dim",
    "listing_embeddings.title_embedding_dim",
    "listing_embeddings.created_at",
    "temu_competition_features.listing_uid",
    "temu_competition_features.source_platform",
    "temu_competition_features.temu_best_match_id",
    "temu_competition_features.temu_best_image_similarity",
    "temu_competition_features.temu_best_title_similarity",
    "temu_competition_features.temu_best_combined_similarity",
    "temu_competition_features.temu_same_product_count",
    "temu_competition_features.temu_similar_product_count",
    "temu_competition_features.temu_related_product_count",
    "temu_competition_features.temu_top10_similarity_avg",
    "temu_competition_features.temu_top20_similar_sales",
    "temu_competition_features.temu_total_gmv_proxy",
    "temu_competition_features.temu_top20_gmv_proxy",
    "temu_competition_features.temu_top50_gmv_proxy",
    "temu_competition_features.temu_top20_review_median",
    "temu_competition_features.temu_top20_price_median",
    "temu_competition_features.temu_low_price_competitor_count",
    "temu_competition_features.temu_star_store_competitor_count",
    "temu_competition_features.temu_old_listing_competitor_count",
    "temu_competition_features.temu_competitor_count_proxy",
    "temu_competition_features.low_competition_high_gmv_score",
    "temu_competition_features.low_competition_high_gmv_signal",
    "temu_competition_features.temu_top3_sales_share",
    "temu_competition_features.competition_level",
    "temu_competition_features.temu_gap_type",
    "temu_competition_features.computed_at"
  ];

  function getNestedValue(record, path) {
    return path.split(".").reduce(function (current, key) {
      if (current == null) {
        return "";
      }
      return current[key];
    }, record);
  }

  function buildUnifiedCsv() {
    var rows = [UNIFIED_FLAT_COLUMNS];
    buildUnifiedRecords().forEach(function (record) {
      rows.push(UNIFIED_FLAT_COLUMNS.map(function (column) {
        return csvValue(getNestedValue(record, column));
      }));
    });
    return rows.map(function (row) {
      return row.map(csvEscape).join(",");
    }).join("\n");
  }

  function buildUnifiedJsonl() {
    return buildUnifiedRecords().map(function (record) {
      return JSON.stringify(record);
    }).join("\n");
  }

  function buildCsv() {
    var rows = [["keyword", "keywordType", "count", "countRate", "lnRevenue", "score"]];
    sortedKeywords({ minCount: 1, sortBy: keywordSortMode }).forEach(function (row) {
      rows.push([
        row.keyword,
        row.type || classifyKeyword(row.keyword),
        row.count,
        formatScore(keywordRate(row)) + "%",
        formatScore(row.revenue),
        formatScore(keywordScore(row))
      ]);
    });
    return rows.map(function (row) {
      return row.map(csvEscape).join(",");
    }).join("\n");
  }

  function median(values) {
    var sorted = values.map(Number).filter(Number.isFinite).sort(function (a, b) {
      return a - b;
    });
    if (!sorted.length) {
      return 0;
    }
    var mid = Math.floor(sorted.length / 2);
    if (sorted.length % 2) {
      return sorted[mid];
    }
    return (sorted[mid - 1] + sorted[mid]) / 2;
  }

  function normalizedImageKey(url) {
    if (!url) {
      return "";
    }
    try {
      var parsed = new URL(url, window.location.href);
      return parsed.origin + parsed.pathname;
    } catch (error) {
      return String(url || "").split("?")[0];
    }
  }

  function listingCategory(listing) {
    return normalizeSpace(listing.assistantCategory || "");
  }

  function titleTokenSet(title) {
    return new Set(extractKeywords(title).filter(function (term) {
      return term.indexOf(" ") === -1 && term.length > 2;
    }));
  }

  function jaccardSimilarity(left, right) {
    if (!left.size || !right.size) {
      return 0;
    }
    var intersection = 0;
    left.forEach(function (value) {
      if (right.has(value)) {
        intersection += 1;
      }
    });
    return intersection / (left.size + right.size - intersection);
  }

  function buildCompetitionContext(allListings) {
    var ordered = allListings.slice().sort(function (a, b) {
      return a.rank - b.rank;
    });
    var soldValues = ordered.map(function (listing) {
      return Number(listing.sold) || 0;
    });
    var totalSold = soldValues.reduce(function (sum, value) {
      return sum + value;
    }, 0);
    var top20Sold = ordered.slice(0, 20).reduce(function (sum, listing) {
      return sum + (Number(listing.sold) || 0);
    }, 0);
    var top50Sold = ordered.slice(0, 50).reduce(function (sum, listing) {
      return sum + (Number(listing.sold) || 0);
    }, 0);
    var totalGmv = ordered.reduce(function (sum, listing) {
      return sum + gmvProxyForListing(listing);
    }, 0);
    var top20Gmv = ordered.slice(0, 20).reduce(function (sum, listing) {
      return sum + gmvProxyForListing(listing);
    }, 0);
    var top50Gmv = ordered.slice(0, 50).reduce(function (sum, listing) {
      return sum + gmvProxyForListing(listing);
    }, 0);
    var top3Sold = ordered.slice().sort(function (a, b) {
      return (Number(b.sold) || 0) - (Number(a.sold) || 0);
    }).slice(0, 3).reduce(function (sum, listing) {
      return sum + (Number(listing.sold) || 0);
    }, 0);
    var prices = ordered.map(function (listing) {
      return Number(listing.price) || 0;
    }).filter(function (price) {
      return price > 0;
    });
    var top20Listings = ordered.slice(0, 20);
    var top20Prices = top20Listings.map(function (listing) {
      return Number(listing.price) || 0;
    }).filter(function (price) {
      return price > 0;
    });
    var top20Reviews = top20Listings.map(function (listing) {
      return compactNumberOrBlank(listing.assistantReviewCount);
    }).filter(function (value) {
      return value !== "";
    });
    var imageCounts = new Map();
    var titleCounts = new Map();
    var categoryCounts = new Map();
    var titleTokens = new Map();

    ordered.forEach(function (listing) {
      var imageKey = normalizedImageKey(listing.imageUrl);
      var titleKey = normalizeTitle(listing.title);
      var category = listingCategory(listing);
      if (imageKey) {
        imageCounts.set(imageKey, (imageCounts.get(imageKey) || 0) + 1);
      }
      if (titleKey) {
        titleCounts.set(titleKey, (titleCounts.get(titleKey) || 0) + 1);
      }
      if (category) {
        categoryCounts.set(category, (categoryCounts.get(category) || 0) + 1);
      }
      titleTokens.set(listing.id, titleTokenSet(listing.title));
    });

    return {
      resultCountCaptured: ordered.length,
      soldListingCount: ordered.filter(function (listing) {
        return (Number(listing.sold) || 0) > 0;
      }).length,
      pageTotalSold: totalSold,
      pageTop20Sold: top20Sold,
      pageTop50Sold: top50Sold,
      pageTotalGmv: totalGmv,
      pageTop20Gmv: top20Gmv,
      pageTop50Gmv: top50Gmv,
      pageTop3SoldShare: totalSold > 0 ? top3Sold / totalSold : 0,
      pageMedianPrice: median(prices),
      pageTop20PriceMedian: median(top20Prices),
      pageTop20ReviewMedian: median(top20Reviews),
      imageCounts: imageCounts,
      titleCounts: titleCounts,
      categoryCounts: categoryCounts,
      titleTokens: titleTokens,
      similarTitleCount: function (listing) {
        var base = titleTokens.get(listing.id) || new Set();
        var count = 0;
        ordered.forEach(function (candidate) {
          if (candidate.id === listing.id) {
            return;
          }
          if (jaccardSimilarity(base, titleTokens.get(candidate.id) || new Set()) >= 0.55) {
            count += 1;
          }
        });
        return count;
      },
      cheaperCompetitorCount: function (listing) {
        var price = Number(listing.price) || 0;
        if (!price) {
          return 0;
        }
        return ordered.filter(function (candidate) {
          return candidate.id !== listing.id && (Number(candidate.price) || 0) > 0 && Number(candidate.price) < price;
        }).length;
      },
      starStoreCompetitorCount: function (listing) {
        return ordered.filter(function (candidate) {
          return candidate.id !== listing.id && Boolean(candidate.hasStarStore);
        }).length;
      },
      oldListingCompetitorCount: function (listing) {
        return ordered.filter(function (candidate) {
          return candidate.id !== listing.id && (Number(parseAgeToDays(candidate.assistantListedAt)) || 0) >= 365;
        }).length;
      }
    };
  }

  function buildListingCsv() {
    var competition = buildCompetitionContext(listings);
    var rows = [[
      "searchKeyword",
      "pageUrl",
      "resultCountCaptured",
      "soldListingCount",
      "pageTotalSold",
      "pageTop20Sold",
      "pageTop50Sold",
      "pageTotalGmv",
      "pageTop20Gmv",
      "pageTop50Gmv",
      "pageTop3SoldShare",
      "pageMedianPrice",
      "rank",
      "id",
      "sold",
      "salesText",
      "price",
      "priceText",
      "originalPrice",
      "originalPriceText",
      "discountRate",
      "promoTags",
      "savedText",
      "hasMegaSale",
      "hasLastDay",
      "hasStarStore",
      "salesAmount",
      "lnRevenue",
      "sameImageCount",
      "sameExactTitleCount",
      "similarTitleCount",
      "sameAssistantCategoryCount",
      "cheaperCompetitorCount",
      "competitorCountProxy",
      "lowCompetitionHighGmvScore",
      "lowCompetitionHighGmvSignal",
      "assistantDailySold",
      "assistantWeekSold",
      "assistantMonthSold",
      "assistantTotalSold",
      "assistantDailySoldNum",
      "assistantWeekSoldNum",
      "assistantMonthSoldNum",
      "assistantTotalSoldNum",
      "assistantDailySales",
      "assistantWeekSales",
      "assistantMonthSales",
      "assistantTotalSales",
      "assistantDailySalesNum",
      "assistantWeekSalesNum",
      "assistantMonthSalesNum",
      "assistantTotalSalesNum",
      "listedAt",
      "supplyPrice",
      "supplyPriceMin",
      "supplyPriceMax",
      "category",
      "remainingStock",
      "remainingStockNum",
      "assistantRating",
      "assistantReviewCount",
      "shopType",
      "shopOpenedAt",
      "assistantCaptured",
      "title",
      "url",
      "imageUrl",
      "capturedAt",
      "assistantRawText"
    ]];
    listings.slice().sort(function (a, b) {
      return a.rank - b.rank;
    }).forEach(function (listing) {
      var salesAmount = salesAmountForListing(listing);
      var revenue = revenueForListing(listing);
      var imageKey = normalizedImageKey(listing.imageUrl);
      var titleKey = normalizeTitle(listing.title);
      var category = listingCategory(listing);
      var sameProductCount = Math.max(
        imageKey ? (competition.imageCounts.get(imageKey) || 1) : 1,
        titleKey ? (competition.titleCounts.get(titleKey) || 1) : 1
      ) - 1;
      var similarProductCount = competition.similarTitleCount(listing);
      var relatedProductCount = category ? Math.max((competition.categoryCounts.get(category) || 1) - 1, similarProductCount) : similarProductCount;
      var competitorCount = competitorCountProxy(sameProductCount, similarProductCount, relatedProductCount);
      var gmvDensityScore = lowCompetitionHighGmvScore(competition.pageTotalGmv, competitorCount);
      var supplyRange = parsePriceRange(listing.assistantSupplyPrice);
      rows.push([
        listing.searchKeyword || currentSearchKeyword(),
        listing.pageUrl || window.location.href,
        competition.resultCountCaptured,
        competition.soldListingCount,
        competition.pageTotalSold,
        competition.pageTop20Sold,
        competition.pageTop50Sold,
        formatScore(competition.pageTotalGmv),
        formatScore(competition.pageTop20Gmv),
        formatScore(competition.pageTop50Gmv),
        formatScore(competition.pageTop3SoldShare),
        formatScore(competition.pageMedianPrice),
        listing.rank,
        listing.id,
        listing.sold,
        listing.salesText || "",
        formatScore(listing.price),
        listing.priceText || "",
        formatScore(listing.originalPrice),
        listing.originalPriceText || "",
        formatScore(listing.discountRate),
        listing.promoTags || "",
        listing.savedText || "",
        listing.hasMegaSale ? "yes" : "",
        listing.hasLastDay ? "yes" : "",
        listing.hasStarStore ? "yes" : "",
        formatScore(salesAmount),
        formatScore(revenue),
        imageKey ? (competition.imageCounts.get(imageKey) || 1) : "",
        titleKey ? (competition.titleCounts.get(titleKey) || 1) : "",
        competition.similarTitleCount(listing),
        category ? (competition.categoryCounts.get(category) || 1) : "",
        competition.cheaperCompetitorCount(listing),
        competitorCount,
        Number(gmvDensityScore.toFixed(4)),
        lowCompetitionHighGmvSignal(competition.pageTotalGmv, competitorCount),
        listing.assistantDailySold || "",
        listing.assistantWeekSold || "",
        listing.assistantMonthSold || "",
        listing.assistantTotalSold || "",
        parseCompactNumber(listing.assistantDailySold),
        parseCompactNumber(listing.assistantWeekSold),
        parseCompactNumber(listing.assistantMonthSold),
        parseCompactNumber(listing.assistantTotalSold),
        listing.assistantDailySales || "",
        listing.assistantWeekSales || "",
        listing.assistantMonthSales || "",
        listing.assistantTotalSales || "",
        parseCompactNumber(listing.assistantDailySales),
        parseCompactNumber(listing.assistantWeekSales),
        parseCompactNumber(listing.assistantMonthSales),
        parseCompactNumber(listing.assistantTotalSales),
        listing.assistantListedAt || "",
        listing.assistantSupplyPrice || "",
        formatScore(supplyRange.min),
        formatScore(supplyRange.max),
        listing.assistantCategory || "",
        listing.assistantRemainingStock || "",
        parseCompactNumber(listing.assistantRemainingStock),
        listing.assistantRating || "",
        listing.assistantReviewCount || "",
        listing.assistantShopType || "",
        listing.assistantShopOpenedAt || "",
        assistantInfoHasData(listing) ? "yes" : "",
        listing.title,
        listing.url,
        listing.imageUrl || "",
        new Date(listing.capturedAt).toISOString(),
        listing.assistantRawText || ""
      ]);
    });
    return rows.map(function (row) {
      return row.map(csvEscape).join(",");
    }).join("\n");
  }

  function timestampForFile() {
    return new Date().toISOString().replace(/[:.]/g, "-");
  }

  function downloadText(filename, text, mimeType, withBom) {
    var blob = new Blob([withBom ? "\ufeff" + text : text], {
      type: mimeType || "text/plain;charset=utf-8"
    });
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(function () {
      URL.revokeObjectURL(url);
    }, 1000);
  }

  function downloadCsv(filename, csvText) {
    downloadText(filename, csvText, "text/csv;charset=utf-8", true);
  }

  function downloadJsonl(filename, jsonlText) {
    downloadText(filename, jsonlText, "application/x-ndjson;charset=utf-8", false);
  }

  function ensurePanel() {
    if (panel) {
      return;
    }

    panel = document.createElement("div");
    panel.id = "temu-keyword-counter-panel";
    panel.innerHTML = [
      '<div class="temu-kc-header">',
      '  <div class="temu-kc-title">Temu Frontend Collector</div>',
      '  <div class="temu-kc-actions">',
      '    <button class="temu-kc-icon-btn" type="button" data-action="minimize" title="最小化">-</button>',
      '    <button class="temu-kc-btn" type="button" data-action="copy-keywords">关键词CSV</button>',
      '    <button class="temu-kc-btn" type="button" data-action="copy-listings">Temu数据CSV</button>',
      '    <button class="temu-kc-btn" type="button" data-action="export-unified-csv">Unified CSV</button>',
      '    <button class="temu-kc-btn" type="button" data-action="export-unified-jsonl">Schema JSONL</button>',
      '    <button class="temu-kc-btn" type="button" data-action="reset">清除</button>',
      "  </div>",
      "</div>",
      '<div class="temu-kc-body">',
      '  <div class="temu-kc-stats">',
      '    <div class="temu-kc-stat"><div class="temu-kc-stat-label">Listing</div><div class="temu-kc-stat-value" data-stat="listings">0</div></div>',
      '    <div class="temu-kc-stat"><div class="temu-kc-stat-label">有销量</div><div class="temu-kc-stat-value" data-stat="sold">0</div></div>',
      '    <div class="temu-kc-stat"><div class="temu-kc-stat-label">助手</div><div class="temu-kc-stat-value" data-stat="assistant">0</div></div>',
      '    <div class="temu-kc-stat"><div class="temu-kc-stat-label">关键词</div><div class="temu-kc-stat-value" data-stat="keywords">0</div></div>',
      "  </div>",
      '  <div class="temu-kc-status" data-role="status">Waiting for listings...</div>',
      '  <div class="temu-kc-tabs">',
      '    <button class="temu-kc-tab temu-kc-tab-active" type="button" data-action="view" data-view="keywords">关键词</button>',
      '    <button class="temu-kc-tab" type="button" data-action="view" data-view="listings">Listing</button>',
      "  </div>",
      '  <div class="temu-kc-sortbar">',
      '    <span class="temu-kc-sort-label">排序</span>',
      '    <button class="temu-kc-sort temu-kc-sort-active" type="button" data-action="sort" data-sort="count">Count</button>',
      '    <button class="temu-kc-sort" type="button" data-action="sort" data-sort="score">权重</button>',
      '    <button class="temu-kc-sort" type="button" data-action="sort" data-sort="revenue">ln销售额</button>',
      "  </div>",
      '  <div class="temu-kc-table-wrap" data-view-panel="keywords">',
      '    <table class="temu-kc-table">',
      "      <thead><tr>",
      '        <th class="temu-kc-col-keyword">Keyword</th>',
      '        <th class="temu-kc-col-count">Count</th>',
      '        <th class="temu-kc-col-revenue">ln销售额</th>',
      '        <th class="temu-kc-col-weight">权重</th>',
      "      </tr></thead>",
      "      <tbody></tbody>",
      "    </table>",
      "  </div>",
      '  <div class="temu-kc-table-wrap temu-kc-hidden" data-view-panel="listings">',
      '    <table class="temu-kc-table temu-kc-listing-table">',
      "      <thead><tr>",
      '        <th class="temu-kc-col-rank">#</th>',
      '        <th class="temu-kc-col-listing-sold">Sold</th>',
      '        <th class="temu-kc-col-sales-text">Text</th>',
      '        <th class="temu-kc-col-title">Title</th>',
      "      </tr></thead>",
      "      <tbody></tbody>",
      "    </table>",
      "  </div>",
      "</div>"
    ].join("");

    document.documentElement.appendChild(panel);
    tableBody = panel.querySelector('[data-view-panel="keywords"] tbody');
    listingTableBody = panel.querySelector('[data-view-panel="listings"] tbody');
    statusEl = panel.querySelector('[data-role="status"]');
    statListingsEl = panel.querySelector('[data-stat="listings"]');
    statSoldEl = panel.querySelector('[data-stat="sold"]');
    statAssistantEl = panel.querySelector('[data-stat="assistant"]');
    statKeywordsEl = panel.querySelector('[data-stat="keywords"]');

    panel.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-action]");
      if (!button) {
        return;
      }

      var action = button.getAttribute("data-action");
      if (action === "reset") {
        resetState();
        scanListings();
        renderPanel();
      } else if (action === "copy-keywords") {
        downloadCsv("temu-keywords-" + timestampForFile() + ".csv", buildCsv());
        setStatus("关键词 CSV 已下载。");
      } else if (action === "copy-listings") {
        downloadCsv("temu-data-" + timestampForFile() + ".csv", buildListingCsv());
        setStatus("Temu 数据 CSV 已下载。");
      } else if (action === "export-unified-csv") {
        downloadCsv("temu-unified-flat-" + timestampForFile() + ".csv", buildUnifiedCsv());
        setStatus("Unified schema CSV downloaded.");
      } else if (action === "export-unified-jsonl") {
        downloadJsonl("temu-unified-schema-" + timestampForFile() + ".jsonl", buildUnifiedJsonl());
        setStatus("Unified schema JSONL downloaded.");
      } else if (action === "view") {
        activeView = button.getAttribute("data-view") || "keywords";
        renderPanel();
      } else if (action === "sort") {
        keywordSortMode = button.getAttribute("data-sort") || "count";
        renderPanel();
      } else if (action === "minimize") {
        panel.classList.toggle("temu-kc-minimized");
        button.textContent = panel.classList.contains("temu-kc-minimized") ? "+" : "-";
        button.title = panel.classList.contains("temu-kc-minimized") ? "展开" : "最小化";
      }
    });
  }

  function setStatus(text) {
    if (statusEl) {
      statusEl.textContent = text;
    }
  }

  function renderPanel() {
    ensurePanel();

    var allRows = sortedKeywords({ minCount: 1, sortBy: keywordSortMode });
    var rows = sortedKeywords({ minCount: MIN_KEYWORD_COUNT, sortBy: keywordSortMode });
    var topRows = rows.slice(0, TOP_LIMIT);
    var soldListings = listings.filter(function (listing) {
      return listing.sold > 0;
    }).length;
    var assistantListings = listings.filter(assistantInfoHasData).length;

    statListingsEl.textContent = formatInt(listings.length);
    statSoldEl.textContent = formatInt(soldListings);
    statAssistantEl.textContent = formatInt(assistantListings);
    statKeywordsEl.textContent = formatInt(allRows.length);
    updateActiveView();
    if (activeView === "listings") {
      setStatus("Listing debug: retaining latest " + MAX_LISTINGS + " rows.");
    } else {
      setStatus("Latest " + MAX_LISTINGS + " listings. ln销售额=ln(sold*price+1); 权重=ln销售额/count.");
    }

    if (!topRows.length) {
      tableBody.innerHTML = '<tr><td colspan="4"><div class="temu-kc-empty">No keywords yet.</div></td></tr>';
    } else {
      tableBody.innerHTML = topRows.map(function (row) {
        return [
          "<tr>",
          '  <td class="temu-kc-keyword">' + escapeHtml(row.keyword) + "</td>",
          '  <td class="temu-kc-num">' + formatInt(row.count) + "</td>",
          '  <td class="temu-kc-num">' + formatScore(row.revenue) + "</td>",
          '  <td class="temu-kc-num">' + formatScore(keywordScore(row)) + "</td>",
          "</tr>"
        ].join("");
      }).join("");
    }

    renderListingDebug();
  }

  function updateActiveView() {
    panel.querySelectorAll("[data-view-panel]").forEach(function (node) {
      node.classList.toggle("temu-kc-hidden", node.getAttribute("data-view-panel") !== activeView);
    });
    panel.querySelectorAll(".temu-kc-tab").forEach(function (button) {
      button.classList.toggle("temu-kc-tab-active", button.getAttribute("data-view") === activeView);
    });
    panel.querySelectorAll(".temu-kc-sort").forEach(function (button) {
      button.classList.toggle("temu-kc-sort-active", button.getAttribute("data-sort") === keywordSortMode);
    });
  }

  function assistantSummaryForListing(listing) {
    var parts = [];
    var soldParts = [];
    var salesParts = [];

    if (listing.assistantDailySold) {
      soldParts.push("日" + listing.assistantDailySold);
    }
    if (listing.assistantWeekSold) {
      soldParts.push("周" + listing.assistantWeekSold);
    }
    if (listing.assistantMonthSold) {
      soldParts.push("月" + listing.assistantMonthSold);
    }
    if (listing.assistantTotalSold) {
      soldParts.push("总" + listing.assistantTotalSold);
    }
    if (soldParts.length) {
      parts.push("销量 " + soldParts.join("/"));
    }

    if (listing.assistantDailySales) {
      salesParts.push("日" + listing.assistantDailySales);
    }
    if (listing.assistantWeekSales) {
      salesParts.push("周" + listing.assistantWeekSales);
    }
    if (listing.assistantMonthSales) {
      salesParts.push("月" + listing.assistantMonthSales);
    }
    if (listing.assistantTotalSales) {
      salesParts.push("总" + listing.assistantTotalSales);
    }
    if (salesParts.length) {
      parts.push("销售额 " + salesParts.join("/"));
    }

    if (listing.assistantListedAt) {
      parts.push("上架 " + listing.assistantListedAt);
    }
    if (listing.assistantSupplyPrice) {
      parts.push("供货 " + listing.assistantSupplyPrice);
    }
    if (listing.assistantCategory) {
      parts.push("品类 " + listing.assistantCategory);
    }
    if (listing.assistantRemainingStock) {
      parts.push("库存 " + listing.assistantRemainingStock);
    }
    if (listing.assistantRating || listing.assistantReviewCount) {
      parts.push("评分/评论 " + [listing.assistantRating, listing.assistantReviewCount].filter(Boolean).join("/"));
    }
    if (listing.assistantShopType) {
      parts.push("店铺 " + listing.assistantShopType);
    }
    if (listing.assistantShopOpenedAt) {
      parts.push("开店 " + listing.assistantShopOpenedAt);
    }

    return parts.join(" · ");
  }

  function renderListingDebug() {
    if (!listingTableBody) {
      return;
    }
    if (!listings.length) {
      listingTableBody.innerHTML = '<tr><td colspan="4"><div class="temu-kc-empty">No listings yet.</div></td></tr>';
      return;
    }

    listingTableBody.innerHTML = listings.slice().sort(function (a, b) {
      return a.rank - b.rank;
    }).map(function (listing) {
      var soldClass = listing.sold > 0 ? "temu-kc-num" : "temu-kc-num temu-kc-missing";
      var assistantSummary = assistantSummaryForListing(listing);
      var titleHtml = escapeHtml(listing.title);
      if (assistantSummary) {
        titleHtml += '<div class="temu-kc-assistant">' + escapeHtml(assistantSummary) + "</div>";
      }
      return [
        "<tr>",
        '  <td class="temu-kc-num">' + formatInt(listing.rank) + "</td>",
        '  <td class="' + soldClass + '">' + formatInt(listing.sold) + "</td>",
        '  <td class="temu-kc-sales-text">' + escapeHtml(listing.salesText || "-") + "</td>",
        '  <td class="temu-kc-listing-title" title="' + escapeHtml(listing.id) + '">' + titleHtml + "</td>",
        "</tr>"
      ].join("");
    }).join("");
  }

  function scanListings() {
    ensurePanel();
    assistantBlockCache = {
      at: 0,
      blocks: []
    };

    var cards = Array.from(document.querySelectorAll(CARD_SELECTOR));
    var added = 0;
    var updated = 0;
    cards.forEach(function (card, index) {
      var item = parseCard(card, index + 1);
      if (!item) {
        return;
      }
      if (seenGoodsIds.has(item.id)) {
        var existing = findListingById(item.id);
        if (existing && mergeAssistantFields(existing, item)) {
          updated += 1;
        }
        return;
      }
      seenGoodsIds.add(item.id);
      addListing(item);
      added += 1;
    });

    if (added > 0 || updated > 0 || !listings.length) {
      renderPanel();
    }
    if (added > 0) {
      setStatus("Added " + added + " listings. Assistant rows " + listings.filter(assistantInfoHasData).length + "/" + listings.length + ".");
    } else if (updated > 0) {
      setStatus("Updated assistant fields for " + updated + " listings.");
    }
  }

  function scheduleScan() {
    window.clearTimeout(scanTimer);
    scanTimer = window.setTimeout(scanListings, SCAN_DEBOUNCE_MS);
  }

  function resetState() {
    seenGoodsIds = new Set();
    listings = [];
    keywordStats = new Map();
    assistantBlockCache = {
      at: 0,
      blocks: []
    };
  }

  function getAssistantSamples(limit) {
    var samples = [];
    var maxSamples = limit || 20;
    var nodes = Array.from(document.querySelectorAll("body *"));
    for (var i = 0; i < nodes.length && samples.length < maxSamples; i += 1) {
      var text = assistantTextFromCandidate(nodes[i]);
      if (text && samples.indexOf(text) === -1) {
        samples.push(text);
      }
    }
    return samples;
  }

  function startObserver() {
    var observer = new MutationObserver(scheduleScan);
    observer.observe(document.documentElement, {
      childList: true,
      subtree: true
    });
  }

  ensurePanel();
  loadBlacklist().then(function () {
    scanListings();
    startObserver();
  });

  window.__temuKeywordCounterDebug = {
    parseSold: parseSold,
    parseAssistantInfo: parseAssistantInfo,
    extractKeywords: extractKeywords,
    scanListings: scanListings,
    getListings: function () {
      return listings.slice();
    },
    getKeywords: function () {
      return sortedKeywords({ minCount: 1 });
    },
    buildListingCsv: buildListingCsv,
    buildUnifiedCsv: buildUnifiedCsv,
    buildUnifiedJsonl: buildUnifiedJsonl,
    buildUnifiedRecords: buildUnifiedRecords,
    getCompetitionSummary: function () {
      var context = buildCompetitionContext(listings);
      return {
        resultCountCaptured: context.resultCountCaptured,
        soldListingCount: context.soldListingCount,
        pageTotalSold: context.pageTotalSold,
        pageTop20Sold: context.pageTop20Sold,
        pageTop50Sold: context.pageTop50Sold,
        pageTotalGmv: context.pageTotalGmv,
        pageTop20Gmv: context.pageTop20Gmv,
        pageTop50Gmv: context.pageTop50Gmv,
        pageTop3SoldShare: context.pageTop3SoldShare,
        pageMedianPrice: context.pageMedianPrice,
        pageTop20PriceMedian: context.pageTop20PriceMedian,
        pageTop20ReviewMedian: context.pageTop20ReviewMedian
      };
    },
    getKeywordSources: function (keyword) {
      var row = keywordStats.get(keyword);
      return row ? row.sources.slice() : [];
    },
    getAssistantSamples: getAssistantSamples,
    getAssistantBlocks: function () {
      return collectAssistantBlocks().map(function (block) {
        return {
          text: block.text,
          rect: {
            left: block.rect.left,
            top: block.rect.top,
            right: block.rect.right,
            bottom: block.rect.bottom,
            width: block.rect.width,
            height: block.rect.height
          }
        };
      });
    }
  };
})();
