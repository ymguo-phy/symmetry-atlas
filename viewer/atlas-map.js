// Hermann–Mauguin typesetting for Canvas: -n → n̄ (combining overline), _x → _{x} subscript, ' → ′.
function formatGroupSymbol(value) {
  return String(value)
    .replace(/-([1-6])/g, "$1\u0305")
    .replace(/_([0-9a-zA-Z])/g, "_{$1}")
    .replace(/'/g, "′");
}

// Schoenflies typesetting for Canvas: C∞v → C_{∞v}, D6h → D_{6h}, Oh → O_{h}.
function formatSchoenflies(value) {
  return String(value).replace(/^([CDSTO])([0-9∞]+[dhivs]*|[dhivs]+)$/, "$1_{$2}");
}

// Plain Unicode string for ARIA labels, search normalization, and fallback text.
function plainGroupSymbol(value) {
  return String(value)
    .replace(/-([1-6])/g, "$1\u0305")
    .replace(/_([0-9])/g, (_, digit) => String.fromCharCode(0x2080 + Number(digit)))
    .replace(/'/g, "′");
}

// Build a DocumentFragment with publication-grade overbars and HTML <sub> subscripts.
function renderRichSymbol(value, kind = "hm") {
  const frag = document.createDocumentFragment();
  const formatted = kind === "schoenflies" ? formatSchoenflies(value) : formatGroupSymbol(value);
  const pattern = /([1-6]\u0305|_\{[^}]+\})/g;
  let last = 0;
  for (const match of formatted.matchAll(pattern)) {
    if (match.index > last) frag.append(formatted.slice(last, match.index));
    const token = match[0];
    if (token.startsWith("_{")) {
      const sub = document.createElement("sub");
      sub.textContent = token.slice(2, -1);
      frag.append(sub);
    } else {
      const bar = document.createElement("span");
      bar.className = "hm-bar";
      bar.textContent = token[0];
      frag.append(bar);
    }
    last = match.index + token.length;
  }
  if (last < formatted.length) frag.append(formatted.slice(last));
  return frag;
}

const ATLAS_SYMBOL_FONT = "Cambria,'STIX Two Text',Georgia,'Times New Roman',serif";
const ATLAS_SANS_FONT = "'Segoe UI',system-ui,-apple-system,Roboto,'Helvetica Neue',Arial,sans-serif";
const ATLAS_MONO_FONT = "ui-monospace,'Cascadia Mono','JetBrains Mono',Consolas,monospace";

function operationChangeLabel(change, gaining) {
  const [scope, operations] = change;
  const sign = gaining ? "+" : "−";
  if (scope === "T") return sign + "(" + operations + ")";
  return sign + "{" + operations + "}";
}

function updateAtlasBubble(region) {
  if (!region.dirty) return;
  const corners = region.nodes.flatMap(({x, y, width, height}) => {
    const halfHeight = height / 2;
    return [[x - width / 2, y - halfHeight], [x + width / 2, y - halfHeight],
      [x + width / 2, y + halfHeight], [x - width / 2, y + halfHeight]];
  }).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const turn = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  const chain = points => {
    const hull = [];
    for (const point of points) {
      while (hull.length > 1 && turn(hull.at(-2), hull.at(-1), point) <= 0) hull.pop();
      hull.push(point);
    }
    return hull.slice(0, -1);
  };
  // The convex hull keeps every symbol box inside the outline.
  const hull = [...chain(corners), ...chain(corners.toReversed())];
  const top = Math.min(...hull.map(point => point[1]));
  const roof = hull.filter(point => point[1] === top);
  const padding = region.padding;
  region.hull = hull;
  region.bounds = [corners[0][0] - padding, corners.at(-1)[0] + padding,
    top - padding, Math.max(...hull.map(point => point[1])) + padding];
  region.labelX = (roof[0][0] + roof.at(-1)[0]) / 2;
  region.labelY = top - padding / 2;
  region.dirty = false;
}

function atlasBubbleContains(region, {x, y}) {
  updateAtlasBubble(region);
  const [left, right, top, bottom] = region.bounds;
  if (x < left || x > right || y < top || y > bottom) return false;
  let inside = true;
  for (let i = 0; i < region.hull.length; i++) {
    const [ax, ay] = region.hull[i];
    const [bx, by] = region.hull[(i + 1) % region.hull.length];
    const dx = bx - ax, dy = by - ay, px = x - ax, py = y - ay;
    if (dx * py - dy * px < 0) inside = false;
    const along = Math.max(0, Math.min(1, (px * dx + py * dy) / (dx * dx + dy * dy)));
    if ((px - along * dx) ** 2 + (py - along * dy) ** 2 <= region.padding ** 2) return true;
  }
  return inside;
}

function createAtlasMap(canvas, onSelect, onRelations) {
  const context = canvas.getContext("2d");
  const theme = window.matchMedia("(prefers-color-scheme: dark)");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const colors = [
    ["#52647a", "#9cb1c9"], ["#b35619", "#f0a165"], ["#6a4ca3", "#b896f2"],
    ["#1d689c", "#74bef0"], ["#94680d", "#e8c662"], ["#1a7657", "#6ad0a0"], ["#b33944", "#f28f98"]
  ];
  const names = ["Triclinic", "Monoclinic", "Orthorhombic", "Tetragonal", "Trigonal", "Hexagonal", "Cubic"];
  const camera = { x: 0, y: 0, scale: 1, fit: 1 };
  let view = { nodes: [], edges: [], regions: [] };
  let frame = 0, width = 1, height = 1, ratio = 1, firstFit = true, drag = null;
  let highlighted = "", neighbors = new Set(), activeEdges = [];
  let reciprocalNeighbors = new Set();
  let highlightedFamily = null;
  let settleTimer = 0, moving = false;
  let cameraFlight = null, pulseAt = null, hovered = "";
  let rebound = null;
  const isDark = () => {
    const manual = document.documentElement.dataset.theme;
    return manual ? manual === "dark" : theme.matches;
  };
  const color = family => colors[family ?? 0][Number(isDark())];
  const formatter = new Intl.NumberFormat("en-US");
  const graphColors = () => {
    const style = getComputedStyle(canvas);
    return ["--foreground", "--card", "--muted-foreground", "--graph-cross", "--secondary",
      "--graph-supergroup", "--graph-subgroup", "--border", "--background"].map(name =>
      style.getPropertyValue(name).trim());
  };
  let palette = graphColors();

  function fit(animate = false) {
    settleRebound();
    if (!view.nodes.length) return;
    const [left, right, top, bottom] = view.bounds();
    const scale = Math.min((width - 26) / (right - left), (height - 26) / (bottom - top), 1.4);
    camera.fit = scale;
    moveCamera({scale, x:(width - scale * (left + right)) / 2, y:(height - scale * (top + bottom)) / 2}, animate);
    firstFit = true;
  }

  function moveCamera(target, animate) {
    cameraFlight = null;
    if (animate && !reducedMotion.matches) {
      cameraFlight = {from:{...camera}, to:target, start:performance.now()};
    } else Object.assign(camera, target);
    schedule();
  }

  function schedule() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function scheduleMovement() {
    if (view.edges.length > 2000) {
      moving = true;
      clearTimeout(settleTimer);
      settleTimer = setTimeout(() => { moving = false; schedule(); }, 120);
    }
    schedule();
  }

  function resize() {
    settleRebound();
    const bounds = canvas.getBoundingClientRect();
    const center = world(width / 2, height / 2);
    width = bounds.width;
    height = bounds.height;
    cameraFlight = null;
    ratio = Math.min(window.devicePixelRatio || 1, 2);
    const pixelWidth = Math.round(width * ratio), pixelHeight = Math.round(height * ratio);
    if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
    if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
    if (firstFit) fit();
    else {
      camera.x = width / 2 - center.x * camera.scale;
      camera.y = height / 2 - center.y * camera.scale;
      schedule();
    }
  }

  function world(x, y) {
    return { x: (x - camera.x) / camera.scale, y: (y - camera.y) / camera.scale };
  }

  function zoom(factor, x = width / 2, y = height / 2, interactive = false) {
    settleRebound();
    const base = !interactive && cameraFlight ? cameraFlight.to : camera;
    const scale = Math.max(camera.fit * .55, Math.min(9, base.scale * factor));
    const delta = scale / base.scale;
    moveCamera({scale, x:x - (x - base.x) * delta, y:y - (y - base.y) * delta}, !interactive);
    firstFit = false;
    if (interactive) scheduleMovement();
    else schedule();
  }

  function select(key, center = false) {
    settleRebound();
    const changed = key !== highlighted;
    highlighted = key;
    neighbors = new Set(key ? [key] : []);
    const connections = new Map();
    for (const edge of view.adjacency.get(key) ?? []) {
      if (edge.from === edge.to) continue;
      const pair = edge.from.key + " → " + edge.to.key;
      if (!connections.has(pair)) connections.set(pair, {...edge, details:new Set()});
      let change = edge.change;
      if (change?.[0] === "U∥R" && change[1].length > 28) {
        change = [change[0], change[1].split(", ", 2).join(", ") + ", …"];
      }
      const detail = change ? operationChangeLabel(change, edge.to.key === key) : edge.detail;
      if (detail) connections.get(pair).details.add(detail);
    }
    activeEdges = [...connections.values()].map(edge => ({
      ...edge,
      caption: edge.change ? [...edge.details].join(" / ") : [
        edge.from.label + " → " + edge.to.label,
        [...edge.details].sort().join(" / ")
      ].filter(Boolean).join(" · ")
    }));
    if (changed) pulseAt = key && !reducedMotion.matches && activeEdges.length <= 24 ? performance.now() : null;
    const supergroups = new Set();
    const subgroups = new Set();
    for (const edge of activeEdges) {
      neighbors.add(edge.from.key);
      neighbors.add(edge.to.key);
      if (edge.cross) continue;
      if (edge.to.key === key) supergroups.add(edge.from.key);
      else subgroups.add(edge.to.key);
    }
    reciprocalNeighbors = supergroups.intersection(subgroups);
    if (center) {
      const node = view.byKey.get(key);
      if (node) {
        const scale = Math.max(camera.scale, Math.min(2.2, Math.max(1.05, camera.fit * 1.35)));
        moveCamera({scale, x:width / 2 - node.x * scale, y:height / 2 - node.y * scale}, true);
        firstFit = false;
      }
    }
    schedule();
  }

  function measureRichTextWidth(text) {
    if (!text.includes("\u0305") && !text.includes("_{")) return context.measureText(text).width;
    const baseFont = context.font;
    const sizeMatch = baseFont.match(/(\d+(?:\.\d+)?)px/);
    const baseSize = sizeMatch ? Number(sizeMatch[1]) : 12;
    const subFont = baseFont.replace(/(\d+(?:\.\d+)?)px/, (baseSize * .72).toFixed(2) + "px");
    let total = 0, last = 0;
    for (const match of text.matchAll(/([1-6]\u0305|_\{[^}]+\})/g)) {
      if (match.index > last) {
        context.font = baseFont;
        total += context.measureText(text.slice(last, match.index)).width;
      }
      const token = match[0];
      if (token.startsWith("_{")) {
        context.font = subFont;
        total += context.measureText(token.slice(2, -1)).width;
      } else {
        context.font = baseFont;
        total += context.measureText(token[0]).width;
      }
      last = match.index + token.length;
    }
    if (last < text.length) {
      context.font = baseFont;
      total += context.measureText(text.slice(last)).width;
    }
    context.font = baseFont;
    return total;
  }

  function drawGraphText(text, x, y, maxWidth = Infinity, top = -Infinity) {
    if (!text.includes("\u0305") && !text.includes("_{")) {
      if (maxWidth === Infinity) context.fillText(text, x, y);
      else context.fillText(text, x, y, maxWidth);
      return;
    }

    // Draw overbars above digits and lowered subscripts, independent of font fallback.
    context.save();
    context.textAlign = "left";
    const baseFont = context.font;
    const sizeMatch = baseFont.match(/(\d+(?:\.\d+)?)px/);
    const baseSize = sizeMatch ? Number(sizeMatch[1]) : 12;
    const subFont = baseFont.replace(/(\d+(?:\.\d+)?)px/, (baseSize * .72).toFixed(2) + "px");
    const tokens = [];
    let totalWidth = 0, last = 0;
    for (const match of text.matchAll(/([1-6]\u0305|_\{[^}]+\})/g)) {
      if (match.index > last) {
        const run = text.slice(last, match.index);
        context.font = baseFont;
        const w = context.measureText(run).width;
        tokens.push({ kind: "text", text: run, w });
        totalWidth += w;
      }
      const token = match[0];
      if (token.startsWith("_{")) {
        const inner = token.slice(2, -1);
        context.font = subFont;
        const w = context.measureText(inner).width;
        tokens.push({ kind: "sub", text: inner, w });
        totalWidth += w;
      } else {
        const digit = token[0];
        context.font = baseFont;
        const m = context.measureText(digit);
        const inkWidth = m.actualBoundingBoxLeft + m.actualBoundingBoxRight;
        const centerOffset = (m.actualBoundingBoxRight - m.actualBoundingBoxLeft) / 2;
        const barWidth = Math.max(m.width * .74, inkWidth + .8 / camera.scale);
        const gap = Math.max(.5 / camera.scale, m.actualBoundingBoxAscent * .16);
        const thickness = Math.max(.95 / camera.scale, m.actualBoundingBoxAscent * .13);
        const rise = m.actualBoundingBoxAscent + gap + thickness;
        y = Math.max(y, top + rise);
        tokens.push({ kind: "bar", text: digit, w: m.width, centerOffset, barWidth, rise, thickness });
        totalWidth += m.width;
      }
      last = match.index + token.length;
    }
    if (last < text.length) {
      const run = text.slice(last);
      context.font = baseFont;
      const w = context.measureText(run).width;
      tokens.push({ kind: "text", text: run, w });
      totalWidth += w;
    }
    context.translate(x, y);
    context.scale(Math.min(1, maxWidth / Math.max(1, totalWidth)), 1);
    let cursor = -totalWidth / 2;
    for (const token of tokens) {
      if (token.kind === "sub") {
        context.font = subFont;
        context.fillText(token.text, cursor, baseSize * .24);
      } else {
        context.font = baseFont;
        context.fillText(token.text, cursor, 0);
        if (token.kind === "bar") {
          context.fillRect(cursor + token.centerOffset - token.barWidth / 2, -token.rise, token.barWidth, token.thickness);
        }
      }
      cursor += token.w;
    }
    context.restore();
  }

  function curvePoint([x0, y0], [x1, y1, x2, y2, x3, y3], t) {
    const u = 1 - t;
    const a = u ** 3, b = 3 * u * u * t, c = 3 * u * t * t, d = t ** 3;
    return [a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3];
  }

  function positionRebound(progress) {
    const factor = Math.sin(2.4 * Math.PI * progress) * (1 - progress) ** 2;
    rebound.view.move(rebound.region, rebound.nodes,
      rebound.x * (factor - rebound.factor), rebound.y * (factor - rebound.factor), false);
    rebound.factor = factor;
  }

  function settleRebound() {
    if (!rebound) return;
    positionRebound(1);
    rebound = null;
  }

  function draw(now) {
    frame = 0;
    if (rebound) {
      const progress = Math.min(1, Math.max(0, (now - rebound.start) / 280));
      if (progress === 1 || reducedMotion.matches) settleRebound();
      else positionRebound(progress);
    }
    if (cameraFlight) {
      const {from, to, start} = cameraFlight;
      const progress = reducedMotion.matches ? 1 : Math.min(1, Math.max(0, (now - start) / 300));
      const ease = 1 - (1 - progress) ** 3;
      for (const key of ["x", "y", "scale"]) camera[key] = from[key] + (to[key] - from[key]) * ease;
      if (progress === 1) cameraFlight = null;
    }
    const pulse = pulseAt === null || reducedMotion.matches ? 1 : Math.min(1, Math.max(0, (now - pulseAt) / 520));
    if (pulse === 1) pulseAt = null;
    const flash = (1 - pulse) ** 2;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    context.translate(camera.x, camera.y);
    context.scale(camera.scale, camera.scale);
    const dark = isDark();
    const [ink, nodeFill, edgeInk, crossInk, activeFill, superInk, subInk, borderInk, bgInk] = palette;
    const corner = world(0, 0), opposite = world(width, height);
    const scale = camera.scale;
    const pointStyle = view.style === "point";
    const focus = view.byKey?.get(hovered || highlighted);
    const carried = drag?.moved ? drag : rebound;
    context.setLineDash([]);
    for (const region of view.regions) {
      updateAtlasBubble(region);
      const [left, right, top, bottom] = region.bounds;
      if (right < corner.x || left > opposite.x || bottom < corner.y || top > opposite.y) continue;
      const tint = color(region.family);
      const familyFocused = highlightedFamily === region.family;
      const familyMuted = highlightedFamily !== null && !familyFocused;
      context.beginPath();
      for (let i = 0; i < region.hull.length; i++) {
        const [x, y] = region.hull[i];
        const [px, py] = region.hull[(i + region.hull.length - 1) % region.hull.length];
        const [nx, ny] = region.hull[(i + 1) % region.hull.length];
        // Join the outward normals of adjacent hull edges with a rounded corner.
        context.arc(x, y, region.padding, Math.atan2(px - x, y - py), Math.atan2(x - nx, ny - y));
      }
      context.closePath();
      context.fillStyle = context.strokeStyle = tint;
      context.globalAlpha = familyMuted ? (dark ? .04 : .03) : (dark ? .11 : .075);
      context.fill();
      const lifted = carried?.region === region && !carried.node;
      if (lifted) {
        context.save();
        context.fillStyle = nodeFill;
        context.shadowColor = dark ? "rgba(0,0,0,.46)" : "rgba(15,23,42,.18)";
        context.shadowBlur = 10 * ratio;
        context.shadowOffsetY = 4 * ratio;
        context.globalAlpha = .72;
        context.fill();
        context.restore();
        context.globalAlpha = dark ? .19 : .12;
        context.fill();
      }
      if (familyFocused || region === carried?.region || (focus && !focus.extra && focus.family === region.family)) {
        context.globalAlpha = (dark ? .08 : .04) + .08 * flash;
        context.fill();
      }
      context.globalAlpha = familyMuted ? .12 : (dark ? .34 : .26);
      context.lineWidth = (familyFocused ? 1.5 : 1) / scale;
      context.stroke();
      if (scale >= (pointStyle ? .34 : .13)) {
        context.globalAlpha = familyMuted ? .35 : .95;
        context.textAlign = "center";
        context.textBaseline = "middle";
        context.font = "600 " + Math.max(16, 11 / scale) + "px " + ATLAS_SANS_FONT;
        context.fillText(names[region.family], region.labelX, region.labelY);
      }
    }
    const overviewOpacity = view.style === "spoint" && view.edges.length > 2000 ? .035 :
      view.edges.length > 300 ? .20 : .42;
    const captions = [];
    const drawEdge = (edge, active) => {
      const { from, to, cross } = edge;
      const isSideways = cross || Math.abs(to.y - from.y) < 2;
      const reachX = Math.max(from.width, to.width) / 2 + 28;
      const reachY = Math.max(from.height, to.height) / 2 + (isSideways ? 75 : 0) + 2 / scale;
      if (Math.max(from.x, to.x) + reachX < corner.x || Math.min(from.x, to.x) - reachX > opposite.x ||
          Math.max(from.y, to.y) + reachY < corner.y || Math.min(from.y, to.y) - reachY > opposite.y) return;
      const toSubgroup = from.key === highlighted;
      const otherKey = toSubgroup ? to.key : from.key;
      // Distinct embeddings can connect the same two types in opposite directions.
      const offset = active && !cross && reciprocalNeighbors.has(otherKey) ?
        Math.min(4 / scale, from.width / 4, to.width / 4) * (toSubgroup ? 1 : -1) : 0;
      const fromX = from.x + offset, toX = to.x + offset;
      context.globalAlpha = active ? .72 + .26 * pulse : overviewOpacity;
      context.strokeStyle = cross ? crossInk : (active ? (toSubgroup ? subInk : superInk) : edgeInk);
      context.lineWidth = (active ? 1.9 : .9) / scale;
      context.setLineDash(cross ? [4 / scale, 4 / scale] : []);
      context.beginPath();
      const targetIsRight = to.x > from.x;
      let arrow;
      let start, curve;
      if (from === to) {
        const x = from.x + from.width / 2;
        start = [x, from.y - 4];
        curve = [x + 26, from.y - 25, x + 28, from.y + 23, x, from.y + 6];
      } else if (cross) {
        const sign = targetIsRight ? 1 : -1;
        const x = from.x + sign * from.width / 2;
        const end = to.x - sign * to.width / 2;
        const middle = (x + end) / 2;
        start = [x, from.y];
        curve = [middle, from.y, middle, to.y, end, to.y];
      } else if (isSideways) {
        const y = from.y - from.height / 2;
        const end = to.y - to.height / 2 - 2 / scale;
        const bend = Math.min(75, Math.abs(from.x - to.x) * .25 + 10);
        start = [fromX, y];
        curve = [fromX, y - bend, toX, end - bend, toX, end];
        arrow = { x: toX, y: end, sign: 1 };
      } else {
        const sign = to.y > from.y ? 1 : -1;
        const y = from.y + sign * from.height / 2;
        const end = to.y - sign * (to.height / 2 + 2 / scale);
        const middle = (y + end) / 2;
        start = [fromX, y];
        curve = [fromX, middle, toX, middle, toX, end];
        arrow = { x: toX, y: end, sign };
      }
      context.moveTo(...start);
      context.bezierCurveTo(...curve);
      context.stroke();
      if (active) captions.push({text:edge.caption, color:context.strokeStyle, start, curve,
        nearHover:from.key === hovered || to.key === hovered});
      if (active && !cross && pulseAt !== null && !drag && !moving) {
        const [x, y] = curvePoint(start, curve, pulse);
        const brightness = Math.sin(pulse * Math.PI);
        context.fillStyle = context.strokeStyle;
        context.beginPath();
        context.arc(x, y, 2 / scale, 0, Math.PI * 2);
        context.globalAlpha = .82 * brightness;
        context.fill();
        context.globalAlpha = .72 + .26 * pulse;
      }
      if (active && arrow) {
        context.fillStyle = context.strokeStyle;
        context.beginPath();
        context.moveTo(arrow.x, arrow.y);
        context.lineTo(arrow.x - 3.5 / scale, arrow.y - arrow.sign * 6 / scale);
        context.lineTo(arrow.x + 3.5 / scale, arrow.y - arrow.sign * 6 / scale);
        context.closePath();
        context.fill();
      }
    };
    if (!highlighted && !moving && (!cameraFlight || view.edges.length <= 2000)) {
      for (const edge of view.edges) drawEdge(edge, false);
    }
    for (const edge of activeEdges) drawEdge(edge, true);
    context.setLineDash([]);
    context.textAlign = "center";
    context.textBaseline = "middle";
    const labelFont = Math.max(15, 9.5 / scale) + "px " + ATLAS_SYMBOL_FONT;
    const numberFont = Math.max(10.5, 7.5 / scale) + "px " + ATLAS_SANS_FONT;
    const occupied = [];
    for (const node of view.nodes) {
      const left = node.x - node.width / 2, top = node.y - node.height / 2;
      if (left + node.width < corner.x || left > opposite.x ||
          top + node.height < corner.y || top > opposite.y) continue;
      if (captions.length) occupied.push([left, top, left + node.width, top + node.height]);
      const selected = node.key === highlighted;
      const tint = node.extra ? crossInk : color(node.family);
      const over = node.key === hovered;
      const lifted = carried?.node === node;
      context.strokeStyle = tint;
      if (lifted) {
        const shadow = 3 / scale;
        context.beginPath();
        context.roundRect(left, top + shadow, node.width, node.height, 7);
        context.fillStyle = ink;
        context.globalAlpha = dark ? .12 : .15;
        context.fill();
      }
      if (selected && flash > 0) {
        const pad = (1 + 3 * pulse) / scale;
        context.beginPath();
        context.roundRect(left - pad, top - pad, node.width + 2 * pad, node.height + 2 * pad, 7 + pad);
        context.lineWidth = 1 / scale;
        context.globalAlpha = .40 * flash;
        context.stroke();
      }
      const familyDim = highlightedFamily !== null && !node.extra && node.family !== highlightedFamily;
      const opacity = familyDim ? .28 : (highlighted && !neighbors.has(node.key) && !over ? .64 : 1);
      context.beginPath();
      context.roundRect(left, top, node.width, node.height, 6);
      context.globalAlpha = 1;
      context.fillStyle = selected || over || lifted ? activeFill : nodeFill;
      context.fill();
      // Subtle crystal-system accent stripe along the left edge of each plate.
      context.save();
      context.clip();
      context.fillStyle = tint;
      context.globalAlpha = (selected || over || lifted ? .92 : .55) * opacity;
      context.fillRect(left, top, 3.2, node.height);
      context.restore();
      context.beginPath();
      context.roundRect(left, top, node.width, node.height, 6);
      context.globalAlpha = (selected || over || lifted ? 1 : .68) * opacity;
      context.lineWidth = Math.min(3, (selected || over || lifted ? 1.5 : .85) / scale);
      context.stroke();
      if (node.height * scale >= 14) {
        context.globalAlpha = opacity;
        context.font = (selected ? "700 " : "600 ") + labelFont;
        context.fillStyle = ink;
        drawGraphText(node.label, node.x + 1, node.y - Math.max(7, 3.5 / scale), node.width - 12, top + 1 / scale);
        context.font = numberFont;
        context.fillStyle = edgeInk;
        drawGraphText(node.subtitle, node.x + 1, node.y + Math.max(8, 3.8 / scale), node.width - 12);
      }
    }
    context.globalAlpha = 1;
    context.font = "600 " + 11 / scale + "px " + ATLAS_SYMBOL_FONT;
    captions.sort((a, b) => Number(b.nearHover) - Number(a.nearHover));
    const halfHeight = 9.5 / scale;
    const labelPositions = [
      [.5, 0, 0], [.34, 0, 0], [.66, 0, 0], [.23, 0, 0], [.77, 0, 0],
      [.5, 0, -1], [.5, 0, 1], [.5, 1, 0], [.5, -1, 0],
      [.34, 1, -1], [.66, -1, 1], [.34, -1, -1], [.66, 1, 1],
      [.5, -1, -2], [.5, -1, 2], [.5, 1, -2], [.5, 1, 2],
    ];
    for (const {text, color, start, curve} of captions) {
      const halfWidth = measureRichTextWidth(text) / 2 + 7 / scale;
      for (const [t, dx, dy] of labelPositions) {
        const [anchorX, anchorY] = curvePoint(start, curve, t);
        const x = anchorX + dx * (halfWidth + 7 / scale);
        const y = anchorY + dy * (halfHeight + 7 / scale);
        const left = x - halfWidth, top = y - halfHeight, right = x + halfWidth, bottom = y + halfHeight;
        if (left < corner.x || right > opposite.x || top < corner.y || bottom > opposite.y ||
            occupied.some(([l, t, r, b]) => left < r && right > l && top < b && bottom > t)) continue;
        if (dx || dy) {
          context.beginPath();
          context.moveTo(anchorX, anchorY);
          context.lineTo(x, y);
          context.strokeStyle = color;
          context.globalAlpha = .65;
          context.lineWidth = 1 / scale;
          context.stroke();
        }
        context.beginPath();
        context.roundRect(left, top, 2 * halfWidth, 2 * halfHeight, 4.5 / scale);
        context.globalAlpha = .96;
        context.fillStyle = nodeFill;
        context.fill();
        context.globalAlpha = .24;
        context.strokeStyle = edgeInk;
        context.lineWidth = .85 / scale;
        context.stroke();
        context.globalAlpha = 1;
        context.fillStyle = color;
        drawGraphText(text, x, y);
        occupied.push([left, top, right, bottom]);
        break;
      }
    }
    if (cameraFlight || pulseAt !== null || rebound) schedule();
  }

  function preview(key) {
    if (hovered === key) return;
    hovered = key;
    schedule();
  }

  function pointerPosition(event) {
    const rect = canvas.getBoundingClientRect();
    return world(event.clientX - rect.left, event.clientY - rect.top);
  }

  function hit(event) {
    const point = pointerPosition(event);
    const padding = 2 / camera.scale;
    let closest = null, distance = Infinity;
    for (const node of view.nodes) {
      const horizontal = Math.abs(node.x - point.x);
      const vertical = Math.abs(node.y - point.y);
      const nodeDistance = horizontal ** 2 + vertical ** 2;
      if (horizontal <= node.width / 2 + padding && vertical <= node.height / 2 + padding &&
          nodeDistance < distance) {
        closest = node;
        distance = nodeDistance;
      }
    }
    return closest;
  }

  canvas.addEventListener("pointerdown", event => {
    if (event.button !== 0 || drag || event.ctrlKey) return;
    settleRebound();
    cameraFlight = null;
    const node = view.regions.length ? hit(event) : null;
    const region = node ? view.regions.find(item => !node.extra && item.family === node.family) :
      view.regions.findLast(item => atlasBubbleContains(item, pointerPosition(event)));
    canvas.setPointerCapture(event.pointerId);
    drag = {id:event.pointerId, startX:event.clientX, startY:event.clientY, lastX:0, lastY:0,
      x:camera.x, y:camera.y, moved:false, region, node,
      nodes:region ? (node ? [node] : region.nodes) : [], speedX:0, speedY:0, sampleAt:performance.now()};
    schedule();
  });
  canvas.addEventListener("pointermove", event => {
    if (!drag) {
      const key = hit(event)?.key ?? "";
      canvas.toggleAttribute("data-node-hover", Boolean(key));
      preview(key);
    }
    if (!drag || drag.id !== event.pointerId) return;
    const x = event.clientX - drag.startX, y = event.clientY - drag.startY;
    if (Math.hypot(x, y) > 4) drag.moved = true;
    if (drag.moved) {
      if (drag.region) {
        const dx = x - drag.lastX, dy = y - drag.lastY;
        const now = performance.now();
        const elapsed = Math.max(8, now - drag.sampleAt);
        drag.speedX = .3 * drag.speedX + .7 * dx / elapsed;
        drag.speedY = .3 * drag.speedY + .7 * dy / elapsed;
        drag.sampleAt = now;
        view.move(drag.region, drag.nodes, dx / camera.scale, dy / camera.scale);
        drag.lastX = x;
        drag.lastY = y;
      } else {
        camera.x = drag.x + x;
        camera.y = drag.y + y;
      }
      firstFit = false;
      scheduleMovement();
    }
  });
  canvas.addEventListener("pointerleave", () => {
    canvas.removeAttribute("data-node-hover");
    preview("");
  });
  canvas.addEventListener("pointerup", event => {
    if (!drag || drag.id !== event.pointerId) return;
    const node = !drag.moved && hit(event);
    if (drag.moved && drag.region && !reducedMotion.matches) {
      const now = performance.now();
      const speed = Math.hypot(drag.speedX, drag.speedY);
      const distance = Math.min(9, 24 * speed) * Math.max(0, 1 - (now - drag.sampleAt) / 100);
      if (distance > 1) {
        const scale = distance / (speed * camera.scale);
        rebound = {view, region:drag.region, nodes:drag.nodes, node:drag.node,
          x:scale * drag.speedX, y:scale * drag.speedY, start:now, factor:0};
      }
    }
    drag = null;
    schedule();
    if (node) onSelect(node, event);
  });
  const cancelDrag = event => {
    if (drag?.id !== event.pointerId) return;
    drag = null;
    schedule();
  };
  canvas.addEventListener("pointercancel", cancelDrag);
  canvas.addEventListener("lostpointercapture", cancelDrag);
  canvas.addEventListener("contextmenu", event => {
    const pointer = event.button === 2 || event.ctrlKey;
    const node = pointer ? hit(event) : view.byKey.get(highlighted);
    if (!node) return;
    event.preventDefault();
    onRelations(node, pointer ? event : null);
  });
  canvas.addEventListener("wheel", event => {
    event.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const factor = Math.exp(-Math.max(-240, Math.min(240, event.deltaY * (event.deltaMode ? 16 : 1))) * .0025);
    zoom(factor, event.clientX - rect.left, event.clientY - rect.top, true);
  }, { passive: false });
  canvas.addEventListener("keydown", event => {
    const movement = { ArrowLeft: [55, 0], ArrowRight: [-55, 0], ArrowUp: [0, 55], ArrowDown: [0, -55] }[event.key];
    if (movement) {
      cameraFlight = null;
      camera.x += movement[0];
      camera.y += movement[1];
      firstFit = false;
      schedule();
    } else if (event.key === "+" || event.key === "=") zoom(1.25);
    else if (event.key === "-") zoom(.8);
    else if (event.key === "Home") fit(true);
    else return;
    event.preventDefault();
  });
  function refreshTheme() {
    palette = graphColors();
    schedule();
  }

  function highlightFamily(index) {
    if (highlightedFamily === index) return;
    highlightedFamily = index;
    schedule();
  }

  function exportPNG(filename = "crystal-symmetry-atlas.png") {
    const out = document.createElement("canvas");
    out.width = canvas.width;
    out.height = canvas.height;
    const ctx = out.getContext("2d");
    const bg = getComputedStyle(canvas).getPropertyValue("--background").trim() || (isDark() ? "#111419" : "#fbfaf7");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, out.width, out.height);
    ctx.drawImage(canvas, 0, 0);
    const link = document.createElement("a");
    link.download = filename;
    link.href = out.toDataURL("image/png");
    link.click();
  }

  new ResizeObserver(resize).observe(canvas);
  theme.addEventListener("change", refreshTheme);
  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches) settleRebound();
    for (const animation of canvas.getAnimations()) animation.cancel();
    schedule();
  });

  return {
    names, color, theme, isDark, formatter, fit, zoom, select, preview,
    refreshTheme, highlightFamily, exportPNG,
    setView(next, selected = "") {
      settleRebound();
      drag = null;
      const change = view.nodes.length && view.viewKey !== next.viewKey;
      clearTimeout(settleTimer);
      moving = false;
      hovered = "";
      canvas.removeAttribute("data-node-hover");
      view = next;
      firstFit = true;
      resize();
      select(selected);
      if (change && !reducedMotion.matches) {
        for (const animation of canvas.getAnimations()) animation.cancel();
        canvas.animate([{opacity:.66}, {opacity:1}], {duration:230, easing:"ease-out"});
      }
    }
  };
}

function atlasNetwork(data, lookups, spinRows) {
  const families = [
    ["1", "-1"], ["2", "m", "2/m"], ["222", "mm2", "mmm"], ["4", "-4", "4/m", "422", "4mm", "-42m", "4/mmm"],
    ["3", "-3", "32", "3m", "-3m"], ["6", "-6", "6/m", "622", "6mm", "-6m2", "6/mmm"], ["23", "m-3", "432", "-43m", "m-3m"]
  ];
  // Parent point-group numbers used by Bilbao's SPGENPOS catalog.
  const pointNumbers = new Map(families.flat().map((symbol, index) => [symbol, index + 1]));
  const family = symbol => families.findIndex(group => group.includes(symbol));
  const compare = new Intl.Collator("en", { numeric: true }).compare;
  // Starting positions from the reference point-group diagram.
  const pointPositions = {
    "1":[.5,0], "-1":[4,1.5], "2":[0,1.5], m:[-3,1.5], "3":[14,3], "2/m":[2,3.5], "222":[-2,4.5], mm2:[-5,4.5],
    "4":[-7,5.5], "-4":[-9,5.5], "6":[20,5.5], "-6":[18,5.5], "32":[16,5.5], "3m":[12,5.5], "-3":[10,5.5],
    "4/m":[-6,7], "422":[-4,7], "4mm":[-8,7], "-42m":[-10,7], mmm:[0,7], "6/m":[19,8], "622":[17,8],
    "-6m2":[15,8], "6mm":[13,8], "-3m":[8,8.5], "23":[2,9], "4/mmm":[-7,10], "m-3":[5,10],
    "-43m":[-1,10], "432":[2,10], "6/mmm":[16,10.5], "m-3m":[0,12],
  };
  const positions = new Map();
  const pointOrder = new Map(data.point.nodes.map(row => [row[0], Number(row[1])]));
  const magneticOrder = new Map([["1.1.1", 1]]);
  let updated = true;
  while (updated) {
    updated = false;
    for (const [parent, child, index] of data.mpoint.edges) {
      if (!magneticOrder.has(parent) && magneticOrder.has(child)) {
        magneticOrder.set(parent, magneticOrder.get(child) * Number(index));
        updated = true;
      }
    }
  }
  const spinFamilies = data.spinFamilies;
  const plotNode = (mode, row, extra = false) => {
    let symbol, level, label, subtitle, nodeWidth;
    if (mode === "point") {
      symbol = row[0]; level = pointOrder.get(symbol); label = formatGroupSymbol(symbol);
      subtitle = "PG " + pointNumbers.get(symbol); nodeWidth = 73;
    } else if (mode === "mpoint") {
      symbol = row[2]; level = magneticOrder.get(row[0]); label = formatGroupSymbol(row[1]);
      subtitle = row[0]; nodeWidth = 90;
    } else if (mode === "space" || mode === "spin-family") {
      symbol = row[2]; level = pointOrder.get(symbol); label = formatGroupSymbol(row[1]);
      subtitle = mode === "space" ? "ITA " + row[0] : "G₀ " + row[0] + " · " + spinFamilies[row[0]][0];
      nodeWidth = mode === "space" ? 88 : 103;
    } else if (mode === "mag") {
      symbol = lookups.mpoint.get(row[3])[2]; level = magneticOrder.get(row[3]); label = formatGroupSymbol(row[1]);
      subtitle = "BNS " + row[0]; nodeWidth = 101;
    } else if (mode === "spoint") {
      symbol = row[2]; level = pointOrder.get(symbol); label = formatSchoenflies(row[1]);
      subtitle = "SPG " + row[0] + " · " + formatGroupSymbol(symbol); nodeWidth = 114;
    } else {
      symbol = lookups.space.get(row[2])[2]; level = pointOrder.get(symbol); label = row[0];
      subtitle = "L₀ " + row[2]; nodeWidth = 145;
    }
    return {key:mode + ":" + row[0], id:row[0], mode, label, subtitle, width:nodeWidth, height:34,
      extra, level, family:family(symbol)};
  };

  function layout(nodes, options) {
    const layers = new Map();
    for (const node of nodes) {
      if (!layers.has(node.level)) layers.set(node.level, []);
      layers.get(node.level).push(node);
    }
    let height = 0, worldWidth = 0;
    for (const [, layer] of [...layers.entries()].sort((left, right) => right[0] - left[0])) {
      layer.sort((left, right) => left.family - right.family || compare(left.id, right.id));
      const columns = Math.min(options.columns, Math.max(1, Math.ceil(Math.sqrt(layer.length * options.density))));
      for (let start = 0; start < layer.length; start += columns) {
        const tier = layer.slice(start, start + columns);
        tier.forEach((node, index) => {
          node.x = (index - (tier.length - 1) / 2) * options.x;
          node.y = height;
        });
        worldWidth = Math.max(worldWidth, tier.length * options.x);
        height += options.y;
      }
      height += options.gap;
    }
    return { width: worldWidth, height };
  }

  function layoutPointGroups(nodes) {
    const unit = 55;
    const vertical = y => (12 - y) * unit;
    for (const node of nodes) {
      const [x, y] = pointPositions[node.id];
      node.x = x * unit;
      node.y = vertical(y);
    }
  }

  function layoutFamilyPanels(nodes, options) {
    const gap = 32, padding = 22, header = 40;
    const byFamily = families.map((_, family) => nodes.filter(node => node.family === family));
    let width = 0, height = 0;
    for (const row of [[3, 6, 5], [2, 1, 0, 4]]) {
      const panels = row.map(family => {
        const members = byFamily[family];
        const bounds = layout(members, {...options, density:1.5, gap:14});
        return {members, width:bounds.width + padding * 2, height:bounds.height + header + padding};
      });
      const rowWidth = panels.reduce((sum, panel) => sum + panel.width, gap * (panels.length - 1));
      const rowHeight = Math.max(...panels.map(panel => panel.height));
      let x = -rowWidth / 2;
      for (const panel of panels) {
        for (const node of panel.members) {
          node.x += x + panel.width / 2;
          node.y += height + header + 12;
        }
        x += panel.width + gap;
      }
      width = Math.max(width, rowWidth);
      height += rowHeight + gap;
    }
    return {width, height:height - gap};
  }

  // The focused diagram shows the incident covers. Keep the entire catalog
  // available to search, independent of this neighborhood.
  function layoutSpinPoint(nodes, focus, upper) {
    const center = nodes.find(node => node.id === focus);
    const above = nodes.filter(node => upper.has(node.id));
    const below = nodes.filter(node => node !== center && !upper.has(node.id));
    const columns = Math.max(3, Math.ceil(Math.sqrt(Math.max(above.length, below.length) * 1.7)));
    const height = Math.max(1, Math.ceil(above.length / columns)) * 63 + 64;
    center.x = 0;
    center.y = height;
    for (const [tier, sign] of [[above, -1], [below, 1]]) {
      tier.sort((a, b) => a.family - b.family || compare(a.id, b.id));
      tier.forEach((node, i) => {
        const col = i % columns, row = Math.floor(i / columns);
        const length = Math.min(columns, tier.length - row * columns);
        node.x = (col - (length - 1) / 2) * 134;
        node.y = height + sign * (104 + row * 63);
      });
    }
    return {width:columns * 134, height:height + 128 + Math.ceil(below.length / columns) * 63};
  }

  function build(mode, { spinFamily, cross, kind, focus }) {
    const detail = mode === "spin" && spinFamily;
    const groupMode = mode === "spin" && !detail ? "spin-family" : mode;
    const edgeRows = mode === "spin" ? (detail ? data.spin.within[spinFamily] ?? [] : data.spin.clusters) :
      data[mode].edges.filter(edge => (!focus || edge[0] === focus || edge[1] === focus) &&
        (mode !== "space" || !kind || kind === edge[3]));
    const visible = focus && new Set([focus, ...edgeRows.flatMap(edge => edge.slice(0, 2))]);
    const rows = focus ? data.spoint.nodes.filter(row => visible.has(row[0])) :
      mode !== "spin" ? data[mode].nodes : (detail ? spinRows(spinFamily) : data.space.nodes);
    const nodes = rows.map(row => plotNode(groupMode, row));
    const byKey = new Map(nodes.map(node => [node.key, node]));
    const options = {
      mpoint: { columns: 17, density: 11, x: 112, y: 39, gap: 49 },
      space: { columns: 21, density: 14, x: 101, y: 39, gap: 47 },
      mag: { columns: 40, density: 16, x: 113, y: 38, gap: 66 },
      spoint: { columns: 28, density: 15, x: 126, y: 41, gap: 58 },
      "spin-family": { columns: 20, density: 13, x: 115, y: 43, gap: 47 },
      spin: { columns: 45, density: 17, x: 155, y: 43, gap: 66 },
    }[groupMode];
    const grouped = !focus && ["point", "space", "mpoint", "spoint"].includes(mode);
    const bounds = focus ? layoutSpinPoint(nodes, focus, new Set(edgeRows.filter(e => e[1] === focus).map(e => e[0]))) :
      mode === "point" ? null : (grouped ? layoutFamilyPanels(nodes, options) : layout(nodes, options));
    if (mode === "point") layoutPointGroups(nodes);
    for (const node of nodes) {
      const position = !focus && positions.get(node.key);
      if (position) [node.x, node.y] = position;
    }
    const regions = grouped ? families.map((_, family) => ({
      family, nodes:nodes.filter(node => node.family === family), padding:mode === "point" ? 27 : 34, dirty:true,
    })) : [];
    const edges = edgeRows.map(edge => ({
      from: byKey.get(groupMode + ":" + edge[0]), to: byKey.get(groupMode + ":" + edge[1]), cross: false,
      change: edge[4]
    }));
    const edgeCount = edges.length;
    if (cross && bounds) {
      const lanes = [new Map(), new Map()];
      const targets = row => {
        if (mode === "space") return [[0, "point", row[2], "point group"]];
        if (mode === "mpoint") return [[0, "point", row[2], "spatial projection"]];
        if (mode === "spoint") return [[0, "point", row[2], "spatial point group"]];
        if (mode === "mag") return [[0, "mpoint", row[3], "magnetic point group"], [1, "space", row[4], "family space group"]];
        if (mode !== "spin") return [];
        return detail ? [[0, "space", row[1], "G₀"], [1, "space", row[2], "L₀"],
          [2, "spoint", row[5], "spin point group"]] : [[0, "space", row[0], "G₀"]];
      };
      lanes.push(new Map());
      rows.forEach((row, index) => {
        for (const [lane, targetMode, id, detail] of targets(row)) {
          if (!id) continue;
          if (!lanes[lane].has(id)) {
            const target = plotNode(targetMode, lookups[targetMode].get(id), true);
            target.key += ":lane" + lane;
            lanes[lane].set(id, { target, totalY: 0, count: 0 });
          }
          const entry = lanes[lane].get(id);
          const from = nodes[index];
          entry.totalY += from.y;
          entry.count += 1;
          edges.push({ from, to: entry.target, cross: true, detail });
        }
      });
      lanes.forEach((lane, side) => {
        const targets = [...lane.values()].sort((left, right) => left.totalY / left.count - right.totalY / right.count);
        if (!targets.length) return;
        const columns = Math.max(1, Math.ceil(targets.length / Math.max(1, Math.floor(bounds.height / 35))));
        const tiers = Math.ceil(targets.length / columns);
        targets.forEach(({target}, index) => {
          const direction = side === 1 ? 1 : -1;
          target.x = direction * (bounds.width / 2 + 102 + Math.floor(index / tiers) * 125 + (side === 2 ? 185 : 0));
          target.y = (index % tiers) * (tiers > 1 ? Math.max(35, (bounds.height - 50) / (tiers - 1)) : 0) + (tiers === 1 ? bounds.height / 2 : 0);
          nodes.push(target);
          byKey.set(target.key, target);
        });
      });
    }
    const adjacency = new Map();
    for (const edge of edges) {
      for (const key of edge.from === edge.to ? [edge.from.key] : [edge.from.key, edge.to.key]) {
        if (!adjacency.has(key)) adjacency.set(key, []);
        adjacency.get(key).push(edge);
      }
    }
    return {
      nodes, edges, byKey, adjacency, regions, edgeCount, style:mode, viewKey:groupMode + ":" + (focus || spinFamily || ""),
      crossCount:edges.length - edgeCount,
      bounds() {
        const extents = [Infinity, -Infinity, Infinity, -Infinity];
        for (const {x, y, width, height} of nodes) {
          extents[0] = Math.min(extents[0], x - width / 2);
          extents[1] = Math.max(extents[1], x + width / 2);
          extents[2] = Math.min(extents[2], y - height / 2);
          extents[3] = Math.max(extents[3], y + height / 2);
        }
        for (const region of regions) {
          updateAtlasBubble(region);
          const [left, right, top, bottom] = region.bounds;
          extents[0] = Math.min(extents[0], left);
          extents[1] = Math.max(extents[1], right);
          extents[2] = Math.min(extents[2], top);
          extents[3] = Math.max(extents[3], bottom);
        }
        return extents;
      },
      move(region, moved, dx, dy, remember = true) {
        for (const node of moved) {
          node.x += dx;
          node.y += dy;
          if (remember) positions.set(node.key, [node.x, node.y]);
        }
        region.dirty = true;
      },
    };
  }

  return {
    build,
    pointNumbers,
    pointOrder,
    magneticOrder,
    family,
    resetPositions(mode) {
      for (const key of positions.keys()) {
        if (key.startsWith(mode + ":")) positions.delete(key);
      }
    },
  };
}
