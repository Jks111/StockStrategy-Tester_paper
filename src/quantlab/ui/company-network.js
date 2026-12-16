'use strict';

const companyNetwork = (() => {
  const root = document.querySelector('#network');
  const stage = root.querySelector('#network-stage');
  const canvas = root.querySelector('#network-edges');
  const layer = root.querySelector('#network-nodes');
  const inspector = root.querySelector('#network-inspector');
  const search = root.querySelector('#network-search');
  const results = root.querySelector('#network-search-results');
  const shortcuts = root.querySelector('#network-companies');
  const status = root.querySelector('#network-summary');
  const refresh = root.querySelector('#network-refresh');
  const filters = [...root.querySelectorAll('[data-network-filter]')];
  const ctx = canvas.getContext('2d');
  const size = { width: 1000, height: 600 };
  const layout = {
    LMT: [320, 270], NOC: [586, 205], RTX: [639, 375],
    edgar: [364, 92], ownership: [538, 64], issuer: [815, 80],
    federal: [877, 396], govinfo: [431, 415], sam: [914, 258],
    usaspending: [806, 181], gleif: [265, 467], gao: [920, 333],
    finland: [888, 505], fmp: [751, 512],
    sikorsky: [130, 184], aeronautics: [138, 350], 'northrop-systems': [710, 145],
    'pratt-whitney': [554, 489], raytheon: [744, 466], collins: [859, 553], ITA: [461, 289],
  };
  const names = { company: 'Listed company', business: 'Business unit', source: 'Data source', benchmark: 'Benchmark' };
  const edgeColors = { evidence: '#9cace0', corporate: '#dfaa77', shared: '#81dab0', benchmark: '#6c9eab' };
  const money = new Intl.NumberFormat('en-US', {
    notation: 'compact', style: 'currency', currency: 'USD', maximumFractionDigits: 1,
  });
  const camera = { x: 0, y: 0, zoom: 1 };
  let viewport = { width: 0, height: 0, ratio: 1, fit: 1 };
  let graph = null;
  let nodes = new Map();
  let selected = null;
  let filter = 'all';
  let gesture = null;
  let loading = false;
  let frame = 0;

  function element(tag, className, text) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    if (text != null) item.textContent = text;
    return item;
  }

  function link(url, label, className, title) {
    const item = element('a', className, label);
    item.href = url;
    item.target = '_blank';
    item.rel = 'noopener noreferrer';
    if (title) item.setAttribute('aria-label', title);
    return item;
  }

  function visible(node) {
    if (filter === 'companies') return node.kind === 'company' || node.kind === 'business';
    if (filter === 'sources') return node.kind !== 'business';
    return true;
  }

  function changeFilter(value) {
    filter = value;
    filters.forEach(button => button.setAttribute('aria-pressed', button.dataset.networkFilter === filter));
    if (nodes.has(selected) && !visible(nodes.get(selected))) selected = null;
    showSelection();
  }

  function adjacent(id) {
    return graph.edges.filter(edge => edge.from === id || edge.to === id);
  }

  function select(id, reveal = false) {
    const node = nodes.get(id);
    if (!node) return;
    if (!visible(node)) changeFilter('all');
    selected = id;
    if (reveal) ensureOnscreen(node);
    showSelection();
  }

  function showSelection() {
    for (const button of shortcuts.children) {
      button.setAttribute('aria-pressed', button.dataset.company === selected);
    }
    renderInspector();
    redraw();
  }

  function metric(label, value, detail) {
    const block = element('div', 'network-fact');
    const total = element('dd', '', value);
    if (detail) total.append(element('small', '', detail));
    block.append(element('dt', '', label), total);
    return block;
  }

  function renderInspector() {
    inspector.replaceChildren();
    const node = nodes.get(selected);
    if (!node) {
      inspector.append(element('h2', '', 'Node details'),
        element('p', 'network-description', 'Select a company, business unit, or source to see its links.'));
      return;
    }
    inspector.append(element('p', 'network-inspector-kind', node.kind === 'company' ? node.id : names[node.kind]),
      element('h2', '', node.label));
    if (node.name !== node.label) inspector.append(element('p', 'network-description', node.name));
    if (node.url) inspector.append(link(node.url, 'Open original source ↗', 'network-original'));

    const { backlog_usd, backlog_period, profile_score, assessed_at } = node.facts || {};
    const facts = element('dl', 'network-facts');
    if (backlog_usd != null) facts.append(metric('Reported backlog', money.format(backlog_usd), backlog_period));
    if (profile_score != null) facts.append(metric('Profile score', `${profile_score}/10`, assessed_at?.slice(0, 10)));
    if (facts.childElementCount) inspector.append(facts);

    const connections = adjacent(selected).map(edge => ({ edge, other: nodes.get(edge.from === selected ? edge.to : edge.from) }));
    connections.sort((a, b) => ['shared', 'corporate', 'evidence', 'benchmark'].indexOf(a.edge.kind)
      - ['shared', 'corporate', 'evidence', 'benchmark'].indexOf(b.edge.kind));
    inspector.append(element('h3', '', `Connections (${connections.length})`));
    const list = element('ul', 'network-connections');
    for (const { edge, other } of connections) {
      const item = element('li', 'network-connection');
      const button = element('button', 'network-neighbor');
      button.type = 'button';
      const detail = edge.kind === 'evidence' ? `${edge.count} saved ${edge.count === 1 ? 'record' : 'records'}` : edge.label;
      button.append(element('strong', '', other.kind === 'company' ? `${other.id} · ${other.label}` : other.label),
        element('small', '', detail));
      button.addEventListener('click', () => select(other.id, true));
      item.append(button);
      if (edge.url) item.append(link(edge.url, '↗', '', `Open source for ${other.label}`));
      list.append(item);
    }
    inspector.append(list);
  }

  function point(node) {
    const scale = viewport.fit * camera.zoom;
    return [viewport.width / 2 + camera.x + (node.x - size.width / 2) * scale,
      viewport.height / 2 + camera.y + (node.y - size.height / 2) * scale];
  }

  function ensureOnscreen(node) {
    const [x, y] = point(node);
    const padding = 55;
    if (x < padding || x > viewport.width - padding) camera.x += viewport.width / 2 - x;
    if (y < padding || y > viewport.height - padding) camera.y += viewport.height / 2 - y;
  }

  function drawEdge(edge, left, right, strong) {
    const [x1, y1] = point(left);
    const [x2, y2] = point(right);
    const distance = Math.hypot(x2 - x1, y2 - y1);
    const curve = Math.min(45, distance * .16) * (edge.kind === 'shared' ? -1 : 1);
    const bendX = distance ? -(y2 - y1) / distance * curve : 0;
    const bendY = distance ? (x2 - x1) / distance * curve : 0;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.quadraticCurveTo((x1 + x2) / 2 + bendX, (y1 + y2) / 2 + bendY, x2, y2);
    ctx.strokeStyle = edgeColors[edge.kind];
    ctx.globalAlpha = strong ? .73 : edge.kind === 'shared' ? .7 : .37;
    ctx.lineWidth = strong || edge.kind === 'shared' ? 1.55 : 1;
    ctx.setLineDash(edge.kind === 'shared' ? [6, 4] : edge.kind === 'benchmark' ? [2, 4] : []);
    ctx.stroke();
  }

  function draw() {
    frame = 0;
    if (!graph || !viewport.width) return;
    ctx.setTransform(viewport.ratio, 0, 0, viewport.ratio, 0, 0);
    ctx.clearRect(0, 0, viewport.width, viewport.height);
    const neighbors = new Set(adjacent(selected).flatMap(edge => [edge.from, edge.to]));
    for (const edge of graph.edges) {
      const left = nodes.get(edge.from), right = nodes.get(edge.to);
      if (visible(left) && visible(right)) drawEdge(edge, left, right, edge.from === selected || edge.to === selected);
    }
    ctx.globalAlpha = 1;
    const minimum = viewport.width >= 680 ? .83 : .61;
    const buttonScale = Math.max(minimum, Math.min(1.10, viewport.fit * camera.zoom * 1.13));
    for (const node of nodes.values()) {
      const [x, y] = point(node);
      const button = node.button;
      button.hidden = !visible(node);
      button.style.left = `${x}px`;
      button.style.top = `${y}px`;
      button.style.transform = `translate(-50%, -50%) scale(${buttonScale})`;
      button.classList.toggle('is-muted', Boolean(selected) && !neighbors.has(node.id) && node.id !== selected);
      button.setAttribute('aria-pressed', node.id === selected);
    }
  }

  function redraw() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function resize() {
    const width = stage.clientWidth, height = stage.clientHeight;
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    viewport = { width, height, ratio, fit: Math.min(width / size.width, height / size.height) };
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    redraw();
  }

  function reset() {
    Object.assign(camera, { x: 0, y: 0, zoom: 1 });
    for (const node of nodes.values()) Object.assign(node, { x: node.home[0], y: node.home[1] });
    resize();
  }

  function zoom(factor, x = 0, y = 0) {
    const next = Math.max(.60, Math.min(3.5, camera.zoom * factor));
    const ratio = next / camera.zoom;
    camera.x = x - (x - camera.x) * ratio;
    camera.y = y - (y - camera.y) * ratio;
    camera.zoom = next;
    redraw();
  }

  function build(data) {
    graph = data;
    layer.replaceChildren();
    shortcuts.replaceChildren();
    nodes = new Map();
    for (const [index, value] of graph.nodes.entries()) {
      const home = layout[value.id] || [125 + (index % 5) * 175, 530];
      const button = element('button', 'network-node');
      button.type = 'button';
      button.dataset.kind = value.kind;
      button.dataset.node = value.id;
      button.setAttribute('aria-label', `${value.kind === 'company' ? `${value.id}, ` : ''}${value.label}`);
      if (value.kind === 'company') {
        button.append(element('strong', 'network-node-ticker', value.id), element('span', 'network-node-name', value.label));
        const shortcut = element('button', 'network-company-shortcut');
        shortcut.type = 'button';
        shortcut.dataset.company = value.id;
        shortcut.append(element('strong', '', value.id), element('span', '', value.label));
        shortcut.addEventListener('click', () => select(value.id, true));
        shortcuts.append(shortcut);
      } else {
        button.append(element('span', 'network-node-glyph'), element('span', '', value.label));
      }
      button.addEventListener('click', () => select(value.id));
      layer.append(button);
      nodes.set(value.id, { ...value, button, home, x: home[0], y: home[1] });
    }
    const sourceCount = graph.nodes.filter(node => node.kind === 'source').length;
    status.textContent = `${shortcuts.childElementCount} listed companies · ${sourceCount} data sources · ${graph.edges.length} connections`;
    if (!nodes.has(selected)) selected = graph.nodes.find(node => node.kind === 'company')?.id ?? null;
    reset();
    showSelection();
  }

  async function open(force = false) {
    if (loading) return;
    if (graph && !force) {
      resize();
      return;
    }
    loading = true;
    refresh.disabled = true;
    try {
      const response = await fetch('/api/company-network');
      if (!response.ok) throw new Error(response.status === 404
        ? 'Restart the QuantLab server to load the company network.' : 'Could not load saved relationships. Try reloading.');
      build(await response.json());
    } catch (error) {
      status.textContent = error.message;
    } finally {
      loading = false;
      refresh.disabled = false;
    }
  }

  function matches() {
    const value = search.value.trim().toLowerCase();
    if (!value) return [];
    return [...nodes.values()].filter(node => `${node.id} ${node.label} ${node.name}`.toLowerCase().includes(value)).slice(0, 7);
  }

  function finishSearch(node) {
    select(node.id, true);
    search.value = '';
    results.hidden = true;
    node.button.focus({ preventScroll: true });
  }

  search.addEventListener('input', () => {
    results.replaceChildren();
    results.hidden = !search.value.trim();
    if (results.hidden) return;
    const list = matches();
    for (const node of list) {
      const option = element('li');
      const button = element('button', '', node.kind === 'company' ? `${node.id} · ${node.label}` : node.label);
      button.type = 'button';
      button.addEventListener('click', () => finishSearch(node));
      option.append(button);
      results.append(option);
    }
    if (!list.length) results.append(element('li', '', 'No matching nodes'));
  });
  search.addEventListener('keydown', event => {
    if (event.key === 'Escape') results.hidden = true;
    if (event.key === 'Enter' && !results.hidden) {
      const node = matches()[0];
      if (node) finishSearch(node);
    }
  });
  document.addEventListener('pointerdown', event => {
    if (!results.parentElement.contains(event.target)) results.hidden = true;
  });
  filters.forEach(button => button.addEventListener('click', () => changeFilter(button.dataset.networkFilter)));
  refresh.addEventListener('click', () => open(true));
  root.querySelector('#network-zoom-in').addEventListener('click', () => zoom(1.22));
  root.querySelector('#network-zoom-out').addEventListener('click', () => zoom(1 / 1.22));
  root.querySelector('#network-fit').addEventListener('click', reset);
  stage.addEventListener('wheel', event => {
    if (!graph || event.target.closest('.network-camera')) return;
    event.preventDefault();
    const bounds = stage.getBoundingClientRect();
    zoom(Math.exp(-Math.max(-80, Math.min(80, event.deltaY)) * .004),
      event.clientX - bounds.left - viewport.width / 2, event.clientY - bounds.top - viewport.height / 2);
  }, { passive: false });
  stage.addEventListener('pointerdown', event => {
    if (!graph || gesture || event.button !== 0 || event.target.closest('.network-camera')) return;
    const node = nodes.get(event.target.closest('[data-node]')?.dataset.node);
    gesture = { id: event.pointerId, clientX: event.clientX, clientY: event.clientY,
      x: node?.x ?? camera.x, y: node?.y ?? camera.y, node, moved: false };
    if (!node) stage.setPointerCapture(event.pointerId);
  });
  stage.addEventListener('pointermove', event => {
    if (!gesture || gesture.id !== event.pointerId) return;
    const dx = event.clientX - gesture.clientX, dy = event.clientY - gesture.clientY;
    if (!gesture.moved) {
      if (Math.hypot(dx, dy) < 5) return;
      gesture.moved = true;
      stage.setPointerCapture(event.pointerId);
      stage.classList.add('is-dragging');
    }
    if (gesture.node) {
      const scale = viewport.fit * camera.zoom;
      gesture.node.x = gesture.x + dx / scale;
      gesture.node.y = gesture.y + dy / scale;
    } else {
      camera.x = gesture.x + dx;
      camera.y = gesture.y + dy;
    }
    redraw();
  });
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture', 'pointerleave']) {
    stage.addEventListener(event, pointer => {
      if (gesture?.id !== pointer.pointerId) return;
      if (event === 'pointerleave' && stage.hasPointerCapture(pointer.pointerId)) return;
      gesture = null;
      stage.classList.remove('is-dragging');
    });
  }
  new ResizeObserver(resize).observe(stage);

  return { open };
})();
