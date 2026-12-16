'use strict';

const researchCatalog = (() => {
  const get = id => document.getElementById(id);
  const form = get('research-filters');
  const detail = get('research-detail');
  const clean = get('research-clean');
  const job = get('research-job');
  const number = new Intl.NumberFormat();
  const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 });
  const labels = { fmp: 'FMP', sec: 'SEC', cik: 'CIK', lei: 'LEI', usd: 'USD', utc: 'UTC', id: 'ID', url: 'URL' };
  let page = 1, request = 0, debounce, lastTask, starting = false;

  function el(tag, value, className) {
    const node = document.createElement(tag);
    if (value != null) node.textContent = value;
    if (className) node.className = className;
    return node;
  }

  function label(value) {
    const words = value.split('_').map(word => labels[word] || word).join(' ');
    return words.charAt(0).toUpperCase() + words.slice(1);
  }

  function fact(list, name, value) {
    if (value == null || value === '') return;
    const item = el('div');
    item.append(el('dt', name), el('dd', String(value)));
    list.append(item);
  }

  function show(row) {
    get('research-detail-title').textContent = row.title;
    const body = get('research-detail-body');
    body.replaceChildren(el('p', [row.ticker, row.source, label(row.kind)].filter(Boolean).join(' · '), 'research-record-type'));
    if (row.summary) body.append(el('p', row.summary));
    const info = el('dl', null, 'research-details');
    const item = row.details;
    fact(info, 'Company or recipient', row.party);
    fact(info, row.date_label, row.date);
    fact(info, row.amount_label, row.amount_usd == null ? null : money.format(row.amount_usd));
    fact(info, 'Published (UTC)', item.published_at_utc);
    fact(info, 'Publication date', item.publication_date);
    fact(info, 'SEC acceptance (UTC)', item.accepted_at_utc);
    fact(info, 'Posted time as reported', item.posted_at_source);
    fact(info, 'First observed (UTC)', item.first_observed_at_utc);
    fact(info, 'Saved record', `${item.raw_file} · line ${item.raw_line}`);
    body.append(info);
    if (item.source_url?.startsWith('https://')) {
      const source = el('a', 'Open original source ↗', 'button');
      source.href = item.source_url;
      source.target = '_blank';
      source.rel = 'noopener noreferrer';
      body.append(source);
    }
    const fields = el('details');
    fields.append(el('summary', 'All reported fields'));
    const values = el('dl', null, 'research-details');
    for (const [key, value] of Object.entries(item.source_fields)) {
      if (value != null && typeof value === 'object') continue;
      fact(values, label(key), value);
    }
    fields.append(values);
    const structured = Object.entries(item.source_fields).filter(([, value]) => value && typeof value === 'object');
    if (structured.length) {
      const more = el('details');
      more.append(el('summary', 'Tables and nested fields'), el('pre', JSON.stringify(Object.fromEntries(structured), null, 2)));
      fields.append(more);
    }
    body.append(fields);
    detail.showModal();
  }

  function render(data) {
    page = data.page;
    for (const [key, items] of Object.entries(data.facets)) {
      const input = form.elements.namedItem(key);
      const selected = input.value;
      input.replaceChildren(input.options[0], ...items.map(value => new Option(key === 'kind' ? label(value) : value, value)));
      if (items.includes(selected)) input.value = selected;
    }
    const meta = data.metadata;
    const stats = get('research-stats');
    stats.hidden = !meta;
    if (meta) {
      get('research-updated').textContent = `Last cleaned ${new Date(meta.cleaned_at_utc).toLocaleString('en-GB', { timeZone: 'Europe/Helsinki', dateStyle: 'medium', timeStyle: 'short' })} Helsinki`;
      stats.replaceChildren(...[[meta.records, 'Clean records'], [meta.duplicates, 'Duplicate records merged'], [meta.skipped, 'Unreadable rows skipped']].map(([value, name]) => {
        const card = el('div');
        card.append(el('strong', number.format(value)), el('span', name));
        return card;
      }));
    }
    get('research-status').textContent = !meta ? 'Select Clean saved data to index the files already collected.'
      : !meta.records ? 'No saved research records yet. Use Refresh research sources on the Worker page.'
        : !data.total ? 'No matches. Try a different search or clear the filters.' : '';
    get('research-table-wrap').hidden = !data.rows.length;
    get('research-pagination').hidden = !data.rows.length;
    get('research-rows').replaceChildren(...data.rows.map(row => {
      const tr = el('tr');
      const lead = el('td');
      const button = el('button', row.title, 'research-record-link');
      button.type = 'button';
      button.onclick = () => show(row);
      lead.append(button, el('small', label(row.kind), 'research-record-type'));
      const company = el('td', row.ticker || '—');
      if (row.party && row.ticker !== row.party) company.append(el('small', row.party));
      const date = el('td', row.date || '—');
      if (row.date_label) date.append(el('small', row.date_label));
      const amount = el('td', row.amount_usd == null ? '—' : money.format(row.amount_usd));
      if (row.amount_label) amount.append(el('small', row.amount_label));
      tr.append(lead, company, el('td', row.source), date, amount);
      return tr;
    }));
    const offset = (page - 1) * data.page_size;
    get('research-count').textContent = `${number.format(offset + 1)}–${number.format(offset + data.rows.length)} of ${number.format(data.total)}`;
    get('research-prev').disabled = page === 1;
    get('research-next').disabled = offset + data.rows.length >= data.total;
  }

  async function load() {
    const current = ++request;
    const params = new URLSearchParams(new FormData(form));
    params.set('page', page);
    try {
      const response = await api(`research-data?${params}`);
      if (current === request) render(response);
    } catch (error) {
      if (current === request) get('research-status').textContent = error.message;
    }
  }

  async function updateJob() {
    try {
      const task = await api('research-refresh');
      const active = ['queued', 'running'].includes(task?.status);
      clean.disabled = starting || active;
      job.textContent = active ? `Working · ${task.progress.processed} of ${task.progress.total} steps`
        : task?.status === 'failed' ? task.error : '';
      if (active) lastTask = 'pending';
      if (task?.status === 'complete' && task.id !== lastTask) {
        const wasTracking = lastTask != null;
        lastTask = task.id;
        if (wasTracking) await load();
      }
    } catch (error) {
      job.textContent = error.message;
    }
  }

  clean.onclick = async () => {
    starting = clean.disabled = true;
    try {
      await api('research-data/clean', {});
      lastTask = 'pending';
    } catch (error) {
      job.textContent = error.message;
      clean.disabled = false;
      return;
    } finally {
      starting = false;
    }
    await updateJob();
  };
  const resetPage = () => { page = 1; load(); };
  form.onsubmit = event => { event.preventDefault(); resetPage(); };
  form.onchange = resetPage;
  form.onreset = () => setTimeout(resetPage);
  form.elements.namedItem('q').oninput = () => {
    clearTimeout(debounce);
    debounce = setTimeout(resetPage, 180);
  };
  get('research-prev').onclick = () => { --page; load(); };
  get('research-next').onclick = () => { ++page; load(); };
  return { open() { load(); updateJob(); }, updateJob };
})();
