import { api, ApiError } from './api.js';
import { formatDate, formatMoney, formatQuantity, initials, normalizeText, optionalNumber } from './formatters.js';

const byId = id => document.getElementById(id);
const app = byId('app');
const elements = {
  scenario: byId('scenarioSelect'), seller: byId('sellerSelect'), sellerField: byId('sellerField'), sellerFieldLabel: byId('sellerFieldLabel'),
  refresh: byId('refreshButton'), logout: byId('logoutButton'), search: byId('searchInput'), panel: byId('dataPanel'), actionNotice: byId('actionNotice'),
  loading: byId('loadingState'), error: byId('errorState'), errorMessage: byId('errorMessage'), retry: byId('retryButton'),
  empty: byId('emptyState'), emptyTitle: byId('emptyTitle'), emptyMessage: byId('emptyMessage'), emptyAction: byId('emptyAction'),
  tableWrap: byId('tableWrap'), rows: byId('tableRows'), context: byId('resultContext'), updated: byId('updatedAt'),
  sellerCount: byId('sellerCount'), clientCount: byId('clientCount'), quantity: byId('pendingQuantity'), value: byId('pendingValue'),
  metrics: byId('metrics'), sellerMetric: byId('sellerMetric'), sellerHeader: byId('sellerHeader'), sellerSummarySection: byId('sellerSummarySection'),
  sellerSummary: byId('sellerSummary'), showAllSellers: byId('showAllSellers'), filters: byId('adminFilters'), filterBody: byId('filterBody'),
  clearFilters: byId('clearFilters'), toggleFilters: byId('toggleFilters'), dateFrom: byId('dateFrom'), dateTo: byId('dateTo'),
  qtyMin: byId('qtyMin'), qtyMax: byId('qtyMax'), valueMin: byId('valueMin'), valueMax: byId('valueMax'),
  eyebrow: byId('eyebrow'), title: byId('pageTitle'), heroCopy: byId('heroCopy'),
};

const state = {
  role: app.dataset.userRole,
  mode: app.dataset.userRole === 'admin' ? 'admin' : 'seller',
  sellers: [], activeSeller: Number(app.dataset.sellerCode) || null, rows: [], summaries: [],
  sortKey: 'qty_pending', sortDirection: 'desc', status: 'loading', controller: null,
  sellerCache: new Map(), adminCache: new Map(),
};

const filterInputs = [elements.dateFrom, elements.dateTo, elements.qtyMin, elements.qtyMax, elements.valueMin, elements.valueMax];
const isAdminMode = () => state.mode === 'admin';
const cacheKey = (...parts) => parts.join(':');

function requiredNumber(value, field) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw new ApiError(`Campo obrigatório inválido: ${field}.`, { code: 'invalid_payload' });
  }
  return value;
}

function requiredText(value, field) {
  if (typeof value !== 'string' || !value.trim()) throw new ApiError(`Campo obrigatório inválido: ${field}.`, { code: 'invalid_payload' });
  return value.trim();
}

function optionalIsoDate(value, field) {
  if (value === null) return null;
  const parsed = typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? new Date(`${value}T00:00:00Z`)
    : null;
  if (!parsed || Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    throw new ApiError(`Campo opcional inválido: ${field}.`, { code: 'invalid_payload' });
  }
  return value;
}

function validatePayload(payload) {
  if (!payload || !Array.isArray(payload.items)) throw new ApiError('Formato de resposta inválido.', { code: 'invalid_payload' });
  const rows = payload.items.map((row, index) => {
    if (!row || typeof row !== 'object') throw new ApiError(`Item ${index + 1} inválido.`, { code: 'invalid_payload' });
    return {
      seller_code: requiredNumber(row.seller_code, 'seller_code'), seller_name: requiredText(row.seller_name, 'seller_name'),
      customer_code: requiredNumber(row.customer_code, 'customer_code'), customer_name: requiredText(row.customer_name, 'customer_name'),
      last_date: optionalIsoDate(row.last_date, 'last_date'),
      qty_invoiced: requiredNumber(row.qty_invoiced, 'qty_invoiced'), qty_sold: requiredNumber(row.qty_sold, 'qty_sold'), qty_returned: requiredNumber(row.qty_returned, 'qty_returned'),
      qty_pending: requiredNumber(row.qty_pending, 'qty_pending'), pending_value: requiredNumber(row.pending_value, 'pending_value'),
    };
  }).filter(row => row.qty_pending > 0);
  const summaries = Array.isArray(payload.sellers) ? payload.sellers.map(item => ({
    code: requiredNumber(item.code, 'seller.code'), name: requiredText(item.name, 'seller.name'), clients: requiredNumber(item.clients, 'seller.clients'),
    qty_pending: requiredNumber(item.qty_pending, 'seller.qty_pending'), pending_value: requiredNumber(item.pending_value, 'seller.pending_value'),
  })) : [];
  return { rows, summaries };
}

function setStatus(status, message = '') {
  state.status = status;
  const loading = status === 'loading';
  elements.panel.setAttribute('aria-busy', String(loading));
  elements.loading.hidden = !loading;
  elements.error.hidden = status !== 'error';
  elements.empty.hidden = true;
  elements.tableWrap.hidden = true;
  elements.refresh.disabled = loading || state.sellers.length === 0 || (!isAdminMode() && !state.activeSeller);
  elements.seller.disabled = loading || state.sellers.length === 0;
  elements.scenario.disabled = loading;
  document.querySelectorAll('[data-mode]').forEach(button => {
    button.disabled = loading && state.sellers.length === 0;
  });
  elements.refresh.classList.toggle('is-loading', loading);
  elements.refresh.querySelector('span:last-child').textContent = loading ? 'Atualizando…' : 'Atualizar';
  if (status !== 'ready') {
    elements.sellerSummary.replaceChildren();
    elements.sellerSummarySection.hidden = true;
  }
  if (loading) elements.context.textContent = 'Carregando os dados da demonstração…';
  if (status === 'error') {
    elements.context.textContent = 'A atualização falhou; nenhum resultado novo foi aplicado.';
    elements.errorMessage.textContent = message;
    elements.retry.textContent = elements.scenario.value === 'error' ? 'Voltar aos dados' : 'Tentar novamente';
  }
}

function showActionNotice(message = '') {
  elements.actionNotice.textContent = message;
  elements.actionNotice.hidden = !message;
}

function resetMetrics() {
  for (const metric of [elements.sellerCount, elements.clientCount, elements.quantity, elements.value]) metric.textContent = '—';
}

function updateMetrics(rows) {
  const sellers = new Set(rows.map(row => row.seller_code).filter(Boolean));
  elements.sellerCount.textContent = formatQuantity(sellers.size);
  elements.clientCount.textContent = formatQuantity(rows.length);
  elements.quantity.textContent = formatQuantity(rows.reduce((sum, row) => sum + row.qty_pending, 0));
  elements.value.textContent = formatMoney(rows.reduce((sum, row) => sum + row.pending_value, 0));
}

function resetFilters({ keepSeller = false } = {}) {
  elements.search.value = '';
  filterInputs.forEach(input => { input.value = ''; });
  if (isAdminMode() && !keepSeller) elements.seller.value = 'all';
}

function filteredRows() {
  const term = normalizeText(elements.search.value.trim());
  const selectedSeller = isAdminMode() && elements.seller.value !== 'all' ? Number(elements.seller.value) : null;
  const dateFrom = elements.dateFrom.value;
  const dateTo = elements.dateTo.value;
  const qtyMin = optionalNumber(elements.qtyMin); const qtyMax = optionalNumber(elements.qtyMax);
  const valueMin = optionalNumber(elements.valueMin); const valueMax = optionalNumber(elements.valueMax);
  return state.rows.filter(row => {
    if (selectedSeller && row.seller_code !== selectedSeller) return false;
    if (term && !normalizeText(`${row.customer_code} ${row.customer_name}`).includes(term)) return false;
    if (dateFrom && (!row.last_date || row.last_date < dateFrom)) return false;
    if (dateTo && (!row.last_date || row.last_date > dateTo)) return false;
    if (qtyMin !== null && row.qty_pending < qtyMin) return false;
    if (qtyMax !== null && row.qty_pending > qtyMax) return false;
    if (valueMin !== null && row.pending_value < valueMin) return false;
    if (valueMax !== null && row.pending_value > valueMax) return false;
    return true;
  });
}

function visibleRows() {
  const direction = state.sortDirection === 'asc' ? 1 : -1;
  return [...filteredRows()].sort((left, right) => {
    const leftValue = left[state.sortKey] ?? ''; const rightValue = right[state.sortKey] ?? '';
    if (typeof leftValue === 'number' && typeof rightValue === 'number') return (leftValue - rightValue) * direction;
    return String(leftValue).localeCompare(String(rightValue), 'pt-BR', { numeric: true }) * direction;
  });
}

function cell(text, className = '', label = '') {
  const item = document.createElement('td'); item.textContent = text; item.className = className; item.dataset.label = label; return item;
}

function renderRows(rows) {
  elements.rows.replaceChildren();
  for (const row of rows) {
    const tr = document.createElement('tr');
    if (isAdminMode()) {
      const sellerCell = cell('', 'seller-cell', 'Vendedor');
      const name = document.createElement('strong'); name.textContent = row.seller_name;
      const code = document.createElement('small'); code.textContent = `ID ${row.seller_code}`;
      sellerCell.append(name, code); tr.append(sellerCell);
    }
    const customerCell = cell('', 'customer-cell', 'Cliente');
    const customerName = document.createElement('strong'); customerName.textContent = row.customer_name; customerName.title = row.customer_name;
    const customerCode = document.createElement('small'); customerCode.textContent = `Código ${row.customer_code}`;
    customerCell.append(customerName, customerCode); tr.append(customerCell);
    tr.append(cell(formatDate(row.last_date), '', 'Último lote'));
    tr.append(cell(formatQuantity(row.qty_invoiced), 'numeric', 'Enviada'));
    tr.append(cell(formatQuantity(row.qty_sold), 'numeric', 'Vendida'));
    tr.append(cell(formatQuantity(row.qty_returned), 'numeric', 'Devolvida'));
    const pending = cell('', 'numeric pending-cell', 'Pendente'); const badge = document.createElement('span'); badge.className = 'pending-pill'; badge.textContent = formatQuantity(row.qty_pending); pending.append(badge); tr.append(pending);
    tr.append(cell(formatMoney(row.pending_value), 'numeric pending-cell', 'Valor pendente'));
    elements.rows.append(tr);
  }
}

function updateSortHeaders() {
  document.querySelectorAll('th[data-sort]').forEach(header => {
    const active = header.dataset.sort === state.sortKey;
    header.setAttribute('aria-sort', active ? (state.sortDirection === 'asc' ? 'ascending' : 'descending') : 'none');
    header.querySelector('span').textContent = active ? (state.sortDirection === 'asc' ? '↑' : '↓') : '↕';
  });
}

function renderSummary() {
  elements.sellerSummary.replaceChildren();
  const hasSummaries = isAdminMode() && state.summaries.length > 0;
  elements.sellerSummarySection.hidden = !hasSummaries;
  if (!hasSummaries) return;
  const selected = elements.seller.value === 'all' ? null : Number(elements.seller.value);
  for (const summary of state.summaries) {
    const button = document.createElement('button'); button.type = 'button'; button.className = `seller-summary-card${selected === summary.code ? ' active' : ''}`; button.dataset.sellerCode = String(summary.code); button.setAttribute('aria-pressed', String(selected === summary.code));
    const person = document.createElement('span'); person.className = 'summary-person';
    const avatar = document.createElement('span'); avatar.className = 'summary-avatar'; avatar.textContent = initials(summary.name);
    const personCopy = document.createElement('span'); const personName = document.createElement('strong'); personName.textContent = summary.name; const personCode = document.createElement('small'); personCode.textContent = `ID ${summary.code}`; personCopy.append(personName, personCode); person.append(avatar, personCopy);
    const numbers = document.createElement('span'); numbers.className = 'summary-numbers';
    const clients = document.createElement('span'); const clientsValue = document.createElement('b'); clientsValue.textContent = formatQuantity(summary.clients); const clientsLabel = document.createElement('small'); clientsLabel.textContent = summary.clients === 1 ? 'cliente' : 'clientes'; clients.append(clientsValue, clientsLabel);
    const value = document.createElement('span'); const valueAmount = document.createElement('b'); valueAmount.textContent = formatMoney(summary.pending_value); const valueLabel = document.createElement('small'); valueLabel.textContent = 'pendente'; value.append(valueAmount, valueLabel); numbers.append(clients, value);
    button.append(person, numbers); button.addEventListener('click', () => { elements.seller.value = String(summary.code); renderAll(); }); elements.sellerSummary.append(button);
  }
}

function renderAll() {
  if (state.status !== 'ready') return;
  const rows = visibleRows();
  updateMetrics(rows); updateSortHeaders(); renderSummary();
  if (state.rows.length === 0) {
    elements.tableWrap.hidden = true; elements.empty.hidden = false; elements.emptyTitle.textContent = 'Nenhuma pendência neste cenário'; elements.emptyMessage.textContent = 'O provedor mock retornou uma carteira sem saldos em aberto.'; elements.emptyAction.hidden = true; elements.context.textContent = 'Nenhum lote pendente nos dados carregados.'; return;
  }
  if (rows.length === 0) {
    elements.tableWrap.hidden = true; elements.empty.hidden = false; elements.emptyTitle.textContent = 'Nenhum resultado para os filtros'; elements.emptyMessage.textContent = 'Ajuste a busca, o vendedor ou os intervalos para ampliar o resultado.'; elements.emptyAction.hidden = false; elements.context.textContent = `0 de ${state.rows.length} clientes correspondem aos filtros.`; return;
  }
  elements.empty.hidden = true; elements.tableWrap.hidden = false; renderRows(rows);
  elements.context.textContent = `${rows.length} de ${state.rows.length} ${state.rows.length === 1 ? 'cliente pendente' : 'clientes pendentes'} nos dados carregados.`;
}

function applyPayload(payload) {
  const { rows, summaries } = validatePayload(payload); state.rows = rows; state.summaries = summaries; setStatus('ready'); elements.updated.textContent = `Atualizado às ${new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}`; renderAll();
}

function errorMessage(error) {
  if (error instanceof ApiError && error.code === 'timeout') return 'A simulação ultrapassou o tempo de espera. Tente atualizar novamente.';
  if (error instanceof ApiError && error.status === 401) { window.location.replace('/login'); return 'Sua sessão expirou.'; }
  if (error instanceof ApiError && ['invalid_payload', 'no_sellers'].includes(error.code)) return error.message;
  if (elements.scenario.value === 'error') return 'Este é o cenário de falha controlada. Selecione “Com dados” ou tente novamente.';
  return 'Verifique se o servidor local está ativo e tente novamente.';
}

async function loadDashboard({ force = false } = {}) {
  state.controller?.abort();
  const controller = new AbortController();
  state.controller = controller;
  showActionNotice();
  setStatus('loading');
  resetMetrics();
  const scenario = elements.scenario.value;
  try {
    let payload;
    if (isAdminMode()) {
      const key = cacheKey('admin', scenario);
      const cached = !force && state.adminCache.get(key);
      payload = cached || await api.getAdminDashboard(scenario, { signal: controller.signal });
      if (!cached) state.adminCache.set(key, payload);
    } else {
      const key = cacheKey('seller', state.activeSeller, scenario);
      const cached = !force && state.sellerCache.get(key);
      payload = cached || await api.getSellerDashboard(state.activeSeller, scenario, { signal: controller.signal });
      if (!cached) state.sellerCache.set(key, payload);
    }
    if (controller !== state.controller) return;
    applyPayload(payload);
  } catch (error) {
    if (controller !== state.controller || (error instanceof ApiError && error.code === 'cancelled')) return;
    state.rows = [];
    state.summaries = [];
    setStatus('error', errorMessage(error));
    elements.updated.textContent = 'Última atualização não concluída';
  }
}

function populateSellerSelect() {
  elements.seller.replaceChildren();
  if (isAdminMode()) { const all = document.createElement('option'); all.value = 'all'; all.textContent = 'Todos os vendedores'; elements.seller.append(all); }
  for (const seller of state.sellers) { const option = document.createElement('option'); option.value = String(seller.code); option.textContent = `${seller.name} · ${seller.code}`; elements.seller.append(option); }
  if (!isAdminMode() && state.activeSeller) elements.seller.value = String(state.activeSeller);
}

function configureMode(mode, { load = true } = {}) {
  state.mode = mode; const admin = isAdminMode();
  document.querySelectorAll('[data-mode]').forEach(button => { const active = button.dataset.mode === mode; button.classList.toggle('active', active); if (active) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current'); });
  elements.metrics.classList.toggle('admin', admin); elements.sellerMetric.hidden = !admin; elements.sellerHeader.hidden = !admin; elements.sellerSummarySection.hidden = !admin; elements.filters.hidden = !admin;
  elements.eyebrow.textContent = admin ? 'Visão administrativa' : 'Carteira individual'; elements.title.textContent = admin ? 'Panorama das carteiras' : 'Clientes da sua carteira'; elements.heroCopy.textContent = admin ? 'Priorize os lotes com maior saldo e acompanhe a operação em um só lugar.' : 'Acompanhe os lotes ainda em aberto e concentre os próximos acertos.'; elements.sellerFieldLabel.textContent = admin ? 'Filtrar vendedor' : 'Vendedor';
  if (!admin && state.sortKey === 'seller_name') { state.sortKey = 'qty_pending'; state.sortDirection = 'desc'; }
  if (!state.activeSeller) state.activeSeller = state.sellers[0]?.code || null; populateSellerSelect(); resetFilters(); if (load) loadDashboard();
}

async function initialize() {
  state.controller?.abort();
  const controller = new AbortController();
  state.controller = controller;
  showActionNotice();
  setStatus('loading');
  resetMetrics();
  try {
    const payload = await api.getSellers({ signal: controller.signal });
    if (controller !== state.controller) return;
    if (!Array.isArray(payload)) throw new ApiError('Lista de vendedores inválida.', { code: 'invalid_payload' });
    state.sellers = payload.map(item => ({
      code: requiredNumber(item.code, 'seller.code'),
      name: requiredText(item.name, 'seller.name'),
    })).filter(item => item.code > 0);
    if (state.sellers.length === 0) throw new ApiError('Nenhuma carteira de demonstração está disponível.', { code: 'no_sellers' });
    if (!state.sellers.some(item => item.code === state.activeSeller)) state.activeSeller = state.sellers[0].code;
    configureMode(state.mode, { load: false }); await loadDashboard();
  } catch (error) {
    if (controller !== state.controller || (error instanceof ApiError && error.code === 'cancelled')) return;
    setStatus('error', errorMessage(error));
    resetMetrics();
  }
}

elements.search.addEventListener('input', renderAll); filterInputs.forEach(input => input.addEventListener('input', renderAll));
elements.seller.addEventListener('change', () => { if (isAdminMode()) renderAll(); else { state.activeSeller = Number(elements.seller.value); loadDashboard(); } });
elements.scenario.addEventListener('change', () => { if (state.sellers.length === 0) initialize(); else loadDashboard({ force: true }); }); elements.refresh.addEventListener('click', () => loadDashboard({ force: true })); elements.retry.addEventListener('click', () => {
  if (elements.scenario.value === 'error') elements.scenario.value = 'data';
  if (state.sellers.length === 0) initialize(); else loadDashboard({ force: true });
});
elements.showAllSellers.addEventListener('click', () => { elements.seller.value = 'all'; renderAll(); }); elements.clearFilters.addEventListener('click', () => { resetFilters(); renderAll(); }); elements.emptyAction.addEventListener('click', () => { resetFilters(); renderAll(); });
elements.toggleFilters.addEventListener('click', () => { const expanded = elements.toggleFilters.getAttribute('aria-expanded') === 'true'; elements.toggleFilters.setAttribute('aria-expanded', String(!expanded)); elements.filterBody.hidden = expanded; elements.toggleFilters.firstChild.textContent = expanded ? 'Expandir ' : 'Recolher '; elements.toggleFilters.querySelector('span').textContent = expanded ? '⌄' : '⌃'; });
document.querySelectorAll('[data-mode]').forEach(button => button.addEventListener('click', () => {
  if (state.sellers.length === 0) {
    state.mode = button.dataset.mode;
    initialize();
    return;
  }
  configureMode(button.dataset.mode);
}));
document.querySelectorAll('th[data-sort]').forEach(header => header.querySelector('button').addEventListener('click', () => { const key = header.dataset.sort; if (state.sortKey === key) state.sortDirection = state.sortDirection === 'asc' ? 'desc' : 'asc'; else { state.sortKey = key; state.sortDirection = ['customer_name', 'seller_name'].includes(key) ? 'asc' : 'desc'; } renderAll(); }));
elements.logout.addEventListener('click', async () => { elements.logout.disabled = true; elements.logout.textContent = 'Saindo…'; showActionNotice(); try { await api.logout(); window.location.replace('/login'); } catch { elements.logout.disabled = false; elements.logout.textContent = 'Sair'; showActionNotice('Não foi possível encerrar a sessão. Tente novamente.'); } });

initialize();
