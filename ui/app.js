'use strict';

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const el = (tag, cls, value) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (value != null) node.textContent = value;
  return node;
};
const icons = {
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  plus:'M12 5v14M5 12h14',
  search:'M20 20l-4.5-4.5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
  settings:'M9 4l1-2h4l1 2 2 1 2.4-.2 2 3.4L20 10v4l1.4 1.8-2 3.4L17 19l-2 1-1 2h-4l-1-2-2-1-2.4.2-2-3.4L4 14v-4L2.6 8.2l2-3.4L7 5zM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  github:'M9 21v-3.5c-3.7 1.2-4.4-1.8-4.4-1.8-.7-1.3-1.7-1.5-1.7-1.5M15 21v-3.5c0-1-.2-1.7-.8-2.2 3.1-.4 6.3-1.4 6.3-7 0-1.5-.5-2.6-1.4-3.6.1-.4.6-2-.2-3.4 0 0-1.3-.4-4.1 1.4a15 15 0 0 0-6 0C6 .9 4.7 1.3 4.7 1.3c-.8 1.4-.3 3-.2 3.4a5.2 5.2 0 0 0-1.4 3.6c0 5.5 3.2 6.6 6.3 7-.5.4-.7 1.1-.7 2.2',
  panel:'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M9 4v16',
  monitor:'M5 4h14q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M12 17v4M8 21h8',
  clip:'M20 11 11 20a6 6 0 0 1-8-8l9-9a4.3 4.3 0 0 1 6 6l-9 9a2.2 2.2 0 0 1-3-3l8-8',
  arrow:'M4 12h16m-7-7 7 7-7 7',upRight:'M6 18 18 6M6 6h12v12',external:'M14 3h7v7m0-7L10 14m9 0v6H4V5h6',
  up:'m6 15 6-6 6 6',down:'m6 9 6 6 6-6',trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15m-8 4v7m4-7v7',
  zoom:'M20 20l-4.5-4.5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M7 10.5h7m-3.5-3.5v7',
  copy:'M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2M15 5V3H3v12h2',x:'m6 6 12 12M18 6 6 18',
  folder:'M3 6V4h6l2 3h10v12H3V6ZM3 10h18',dots:'M5 12h.1m6.9 0h.1m6.9 0h.1'
};
for (const i of $$('[data-icon]')) {
  i.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="' + icons[i.dataset.icon] + '"/></svg>';
}

let api, config, batch, current, tab = 'latex_code', busy = false;
let records = [], listing = 0, requested = 0, toastTimer, searchTimer;
let totalRecords = 0, listQuery = '', nextPage;
const t = (cn, en) => config.language === 'EN' ? en : cn;
const tableName = (n) => 'Table ' + String(n).padStart(2, '0');
const errorText = e => String(e?.message || e).split('Traceback')[0].trim().slice(0, 440);
function toast(text) {
  clearTimeout(toastTimer);
  $('#toast').textContent = text;
  $('#toast').hidden = false;
  toastTimer = setTimeout(() => $('#toast').hidden = true, 3200);
}

function translate() {
  document.documentElement.lang = t('zh-CN','en');
  for (const node of $$('[data-cn]')) {
    const value = t(node.dataset.cn, node.dataset.en);
    if (node.matches('input,textarea')) {
      node.placeholder = value;
      node.setAttribute('aria-label', value);
    } else if (node.classList.contains('icon')) {
      node.title = value;
      node.setAttribute('aria-label', value);
    } else node.textContent = value;
  }
  $('#lang').textContent = t('EN', '中文');
  $('#mode span').textContent = config.ai ? t('AI 辅助修复', 'AI repair on') : t('本地提取', 'Local extraction');
  $('#crumb').textContent = current ? current.arxiv_id : t('新建提取', 'New extraction');
  if (current) showInfo();
}

function highlight() {
  for (const button of $$('.entry')) button.classList.toggle('active', Number(button.dataset.id) === current?.id);
  const index = records.findIndex(r => r.id === current?.id);
  $('#prev').disabled = index <= 0;
  $('#next').disabled = index < 0 || index === records.length - 1;
}

async function library(append = false) {
  const version = ++listing;
  const query = $('#query').value;
  if (!append) $('#galleryButton').disabled = true;
  const result = await api.search(query, append ? records.length : 0);
  if (listing !== version) return;
  listQuery = query;
  totalRecords = result.total;
  $('#total').textContent = result.total;
  $('#galleryButton').disabled = busy || !result.total;
  const nav = $('#library');
  if (!append) { nav.replaceChildren(); records = []; }
  $('.more')?.remove();
  if (!result.total) nav.append(el('div', 'empty', query ? t('没有匹配的表格','No matches') : t('保存的表格会显示在这里','Saved tables appear here')));
  for (const row of result.rows) {
    const button = el('button','entry' + (['source','pdf'].includes(row.method) ? ' source' : ''));
    button.dataset.id = row.id;
    button.append(el('span','',row.arxiv_id + (row.ordinal ? '  ·  ' + tableName(row.ordinal) : '')),
      el('small','',row.note || row.caption || row.label || row.created_at?.slice(0,10)));
    button.title = row.caption || row.arxiv_id;
    button.onclick = () => detail(row.id);
    nav.append(button);
  }
  records.push(...result.rows);
  if (records.length < result.total) {
    const more = el('button', 'more', t('加载更多', 'Load more'));
    more.onclick = loadNextPage;
    nav.append(more);
  }
  highlight();
}

function loadNextPage() {
  if (!nextPage) nextPage = library(true).finally(() => { nextPage = null; });
  return nextPage;
}

function home() {
  if (busy) return;
  requested++;
  current = null;
  $('#detail').hidden = true;
  $('#home').hidden = false;
  $('#error').hidden = true;
  $('#crumb').textContent = t('新建提取', 'New extraction');
  highlight();
  $('#paper').focus();
  $('#paper').select();
}

function captionControls() {
  const title = $('#title'), expanded = title.classList.contains('expanded');
  const btn = $('#expand');
  btn.hidden = !expanded && title.scrollHeight <= title.clientHeight + 1;
  btn.textContent = expanded ? t('收起表注','Show less') : t('展开表注','Full caption');
  btn.setAttribute('aria-expanded',String(expanded));
}

function showInfo() {
  const methods = {
    local:t('本地编译','Local'), grid:t('仅编译表格主体','Grid only'),
    ai:t('AI 辅助修复','AI repair'), source:t('仅保存源码','Source only'),
    pdf:t('原文 PDF 截图','Original PDF crop')
  };
  const count = current.masked_cells;
  const maskInfo = count == null ? '' : (count ? t('已隐藏 ' + count + ' 格', count === 1 ? '1 cell masked' : count + ' cells masked')
    : t('未识别到可隐藏的数值','No numeric cells masked'));
  const info = [current.ordinal && tableName(current.ordinal), methods[current.method], maskInfo, current.created_at?.slice(0,10)];
  $('#byline').textContent = info.filter(Boolean).join('   ·   ');
  $('[data-tab=original]').textContent = count == null ? t('原始片段','Source') : t('脱敏片段','Masked source');
  $('#originalPage').hidden = !current.has_paper;
  $('#originalPage span').textContent = current.pdf_page
    ? t('原文第 ' + current.pdf_page + ' 页', 'PDF p. ' + current.pdf_page) : t('查看原文','Open PDF');
  $('#title').textContent = current.caption || current.label || current.arxiv_id;
  $('#title').title = $('#title').textContent;
  $('#viewer p').textContent = current.caption || '';
  captionControls();
  $('#missing').textContent = t('预览不可用，源码已保留。','Preview unavailable. Source retained.') + '\n' + (current.error || '');
  $('#diagnostic').hidden = current.method !== 'pdf';
  $('#diagnostic pre').textContent = current.error || '';
}

async function detail(id) {
  if (busy) return;
  const version = ++requested;
  const result = await api.detail(id);
  if (requested !== version) return;
  current = result;
  $('#title').classList.remove('expanded');
  $('#diagnostic').open = false;
  $('#home').hidden = true;
  $('#detail').hidden = false;
  $('#crumb').textContent = current.arxiv_id;
  showInfo();
  $('#image').hidden = $('#zoom').hidden = !current.image;
  $('#missing').hidden = !!current.image;
  if (current.image) $('#image').src = 'data:image/png;base64,' + current.image;
  else $('#image').removeAttribute('src');
  $('#note').value = current.note || '';
  $('[data-tab=original]').hidden = !current.original;
  switchTab('latex_code');
  highlight();
  $('.entry.active')?.scrollIntoView({block:'nearest'});
}

function switchTab(name) {
  tab = name;
  for (const btn of $$('[data-tab]')) btn.classList.toggle('active', btn.dataset.tab === tab);
  const notes = tab === 'note';
  $('#note').hidden = $('#save').hidden = !notes;
  $('#code').hidden = $('#copy').hidden = notes;
  if (notes) { $('#note').focus(); return; }
  let source = current[tab] || '';
  if (tab === 'packages') {
    const imports = current.latex_code.match(/^\\usepackage.*$/gm);
    source = imports ? imports.join('\n') : source.split(',').filter(Boolean).map(p => '\\usepackage{' + p + '}').join('\n');
  }
  $('#copy').disabled = !source;
  const pre = $('#code');
  pre.replaceChildren();
  if (!source) pre.textContent = t('无需额外宏包','No additional packages');
  else if (source.length > 80000) pre.textContent = source;
  else {
    const frag = document.createDocumentFragment();
    source.split(/(\\[a-zA-Z@]+)/g).forEach((str,i) => frag.append(i%2 ? el('em','',str) : str));
    pre.append(frag);
  }
  pre.scrollTop = pre.scrollLeft = 0;
}

function move(step) {
  const i = records.findIndex(r => r.id === current?.id);
  if (i >= 0 && records[i + step]) detail(records[i+step].id);
}

async function copy() {
  const text = $('#code').textContent;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const target = el('textarea');
    target.value = text;
    target.style.cssText = 'position:fixed;left:-9999px';
    document.body.append(target);
    target.select();
    const ok = document.execCommand('copy');
    target.remove();
    if (!ok) return toast(t('复制失败，请手动选择源码', 'Select the code and copy manually'));
  }
  toast(t('已复制到剪贴板','Copied to clipboard'));
}

function working(label) {
  busy = !!label;
  $('#galleryButton').disabled = busy || !totalRecords;
  document.body.classList.toggle('busy', busy);
  for (const btn of $$('#new,#settings,#mode,#lang,#paper,#import,#preview,#example,#mask,#query,#library button')) btn.disabled = busy;
  $('#status').hidden = !busy;
  $('#stop').disabled = false;
  $('#status span').textContent = label || '';
  $('#hint').hidden = busy || $('#mask').checked;
  $('#maskhint').hidden = busy || !$('#mask').checked;
  $('#error').hidden = true;
}

async function scan(value) {
  if (busy) return;
  if (value !== null && !value.trim()) { $('#paper').focus(); return; }
  working(value === null ? t('正在读取本地项目…','Reading project…') : t('正在获取并解析 arXiv 源码…','Reading arXiv source…'));
  let result;
  try {
    result = await api.scan(value);
    if ($('#stop').disabled) return;
    if (result && !result.cards.length) throw Error(t('未找到可提取的 LaTeX 表格。请检查主文件和引用路径。','No tables found. Check your main file and inputs.'));
  } catch (err) {
    if ($('#stop').disabled) return;
    const msg = errorText(err);
    if (/arXiv ID/.test(msg)) $('#error').textContent = t('请输入有效的 arXiv ID 或 abs 链接，例如 1706.03762。',msg);
    else if (/No LaTeX source|no TeX files|404 Client/.test(msg)) $('#error').textContent = t('未找到论文源码。请确认编号，或改用本地 .tex 文件。','Source unavailable. Check the ID or import a local .tex file.');
    else if (/timed out|connection|HTTPSConnectionPool/i.test(msg)) $('#error').textContent = t('连接 arXiv 失败。请检查网络后重试。','Could not reach arXiv. Please check your connection.');
    else $('#error').textContent = msg;
    result = false;
  } finally {
    working('');
    if (result === false) $('#error').hidden = false;
  }
  if (result) pick(result);
}

// Fast typographic previews are drawn entirely from cells. Never insert TeX as HTML.
function sketch(card) {
  const canvas = el('canvas');
  const ctx = canvas.getContext('2d');
  const rows = card.rows.length ? card.rows : [[card.label || card.env]];
  const cols = Math.max(...rows.map(r => r.length));
  canvas.width = 520;
  canvas.height = Math.min(258, rows.length * 27 + 26);
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const step = (canvas.height - 16) / rows.length;
  const width = 504 / cols;
  ctx.fillStyle = '#47443f';
  for (let i=0;i<rows.length;i++) {
    ctx.font = (i === 0 ? 'bold ' : '') + Math.min(20, step*.76) + 'px Georgia,serif';
    rows[i].forEach((cell,j) => ctx.fillText(cell.slice(0,27), 12 + j*width, 7 + (i+.78)*step, width-7));
  }
  for (const y of [5,8+step,canvas.height-6]) ctx.fillRect(5,y,510,1.6);
  return canvas;
}

function updateSelection() {
  const count = $$('.card input:checked').length, n = batch.cards.length;
  $('#all').checked = count === n;
  $('#all').indeterminate = count > 0 && count < n;
  $('#selected').textContent = t('已选 ' + count + ' / ' + n + ' 张', count + ' of ' + n + ' selected');
  $('#extract').disabled = count === 0;
}

async function pick(result) {
  batch = result;
  const cards = $('#cards');
  cards.replaceChildren();
  $('#summary').textContent = result.paper + '   ·   ' + t('共 ' + result.cards.length + ' 张表格', result.cards.length + ' tables');
  for (const card of result.cards) {
    const label = el('label','card');
    label.style.setProperty('--delay', Math.min(card.index,7)*24 + 'ms');
    const box = el('input');
    box.type = 'checkbox';
    box.value = card.index;
    box.checked = result.cards.length === 1;
    box.onchange = updateSelection;
    const line = el('div','cardline');
    line.append(box, el('strong','',tableName(card.index+1)), el('small','',card.rows.length === 12 ? t('速览 · 前 12 行','First 12 rows') : t('速览','Sketch')));
    const thumb = el('div','thumb');
    thumb.append(sketch(card));
    const caption = card.caption || card.label || card.env;
    label.title = caption;
    label.append(line, thumb, el('p','',caption));
    cards.append(label);
  }
  updateSelection();
  $('#shotstatus').textContent = t('正在匹配原文截图…','Looking for PDF previews…');
  $('#picker').showModal();
  cards.scrollTop = 0;
  const shots = result.shots || await api.previews(result.token).catch(() => ({}));
  if (batch !== result || !$('#picker').open) return;
  for (const [i,shot] of Object.entries(shots)) {
    const node = cards.children[Number(i)];
    const img = el('img');
    img.alt = tableName(Number(i)+1);
    img.src = 'data:image/jpeg;base64,' + shot.data;
    node.querySelector('.thumb').replaceChildren(img);
    node.querySelector('small').textContent = 'PDF · p. ' + shot.page;
  }
  $('#shotstatus').textContent = t('仅编译勾选的表格', 'Only selected tables will be compiled');
}

async function extract() {
  const indices = $$('.card input:checked').map(box => Number(box.value));
  if (!indices.length || busy) return;
  const {token} = batch;
  batch = null;
  $('#picker').close();
  const label = t('正在提取表格','Extracting tables');
  working(label + '  0 / ' + indices.length);
  const timer = setInterval(async () => {
    const state = await api.progress();
    if (busy && state.total && !$('#stop').disabled) $('#status span').textContent = label + '  ' + state.done + ' / ' + state.total;
  }, 260);
  let result;
  try {
    result = await api.extract(token, indices, $('#mask').checked);
  } catch (e) {
    $('#error').textContent = errorText(e);
  } finally {
    clearInterval(timer);
    working('');
    $('#query').value = '';
    await library();
  }
  if (!result) { $('#error').hidden = false; return; }
  const saved = result.ids.length, pdf = result.pdf_previews || 0, partial = saved - result.rendered - pdf;
  if (saved) await detail(result.ids[0]);
  let text = t('保存 ' + saved + ' 张表格', 'Saved ' + saved + ' tables');
  if (result.cancelled) text = t('已取消','Cancelled') + ' · ' + text;
  if (pdf) text += t(' · 原文截图 ' + pdf + ' 张',' · ' + pdf + ' PDF previews');
  if (partial) text += t(' · 仅源码 ' + partial + ' 张', ' · ' + partial + ' source only');
  toast(text);
}

const providers = {
  OpenAI:['https://api.openai.com/v1','gpt-4o-mini'],Google:['','gemini-2.5-flash'],
  DeepSeek:['https://api.deepseek.com','deepseek-chat'],Qwen:['https://dashscope.aliyuncs.com/compatible-mode/v1','qwen-plus']
};
function preferences() {
  $('#provider').value = config.provider;
  $('#assist').checked = config.ai;
  $('#fields').hidden = !config.ai;
  $('#key').value = '';
  $('#key').placeholder = config.has_key ? '••••••••' : '';
  $('#url').value = config.base_url;
  $('#model').value = config.model;
  $('#endpoint').hidden = config.provider === 'Google';
  $('#replacement').value = config.clean_char;
  $('#folder span').textContent = config.storage_path;
  $('#settingsError').textContent = '';
  $('#prefs').showModal();
}

async function applySettings() {
  const storage_path = $('#folder span').textContent, changed = storage_path !== config.storage_path;
  $('#apply').disabled = true;
  try {
    config = await api.configure({
      ai:$('#assist').checked, api_key:$('#key').value.trim(), base_url:$('#url').value.trim(),
      model:$('#model').value.trim(), provider:$('#provider').value, storage_path,
      clean_char:$('#replacement').value
    });
    $('#prefs').close();
    if (changed) { home(); $('#query').value = ''; await library(); }
    translate();
    toast(t('设置已保存','Settings saved'));
  } catch (err) {
    $('#settingsError').textContent = /AI repair requires/.test(errorText(err)) ? t('请填写 API Key、模型名称和服务地址。', errorText(err)) : errorText(err);
  } finally { $('#apply').disabled = false; }
}

$('#collapse').onclick = () => document.body.classList.toggle('fold');
const gallery = createGallery({
  records: () => records,
  hasMore: () => records.length < totalRecords,
  next: loadNextPage,
  images: (ids, large) => api.gallery_images(ids, large),
  select: detail,
});
$('#galleryButton').onclick = async () => {
  clearTimeout(searchTimer);
  if (listQuery !== $('#query').value) await library();
  if (busy || !records.length) return;
  requested++;
  $('#toast').hidden = true;
  const key = JSON.stringify([config.storage_path, listQuery, totalRecords, records[0].id]);
  gallery.open(key, current?.id);
};
$('#author').onclick = () => api.author();
$('#originalPage').onclick = () => api.open_paper(current.id);
$('#expand').onclick = () => {
  $('#title').classList.toggle('expanded');
  captionControls();
};
new ResizeObserver(() => { if (current) captionControls(); }).observe($('#title'));
$('#new').onclick = () => { $('#paper').value = ''; home(); };
$('#form').onsubmit = e => { e.preventDefault(); scan($('#paper').value); };
$('#example').onclick = () => { $('#paper').value = '1706.03762'; scan('1706.03762'); };
$('#import').onclick = () => scan(null);
$('#mask').onchange = () => working('');
$('#query').oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => library(),140); };
$('#stop').onclick = () => {
  $('#stop').disabled = true;
  $('#status span').textContent = t('正在取消…','Cancelling…');
  api.cancel();
};
$('#all').onchange = () => {
  for (const box of $$('.card input')) box.checked = $('#all').checked;
  updateSelection();
};
$('#invert').onclick = () => {
  for (const box of $$('.card input')) box.checked = !box.checked;
  updateSelection();
};
$('#extract').onclick = extract;
for (const btn of $$('.close')) btn.onclick = () => btn.closest('dialog').close();
$('#picker').onclose = () => {
  if (batch) { batch = null; api.cancel(); }
  $('#cards').replaceChildren();
};
for (const btn of $$('[data-tab]')) btn.onclick = () => switchTab(btn.dataset.tab);
$('#copy').onclick = copy;
$('#save').onclick = async () => {
  const row = current, value = $('#note').value;
  await api.note(row.id, value);
  row.note = value;
  await library();
  toast(t('备注已保存','Note saved'));
};
$('#prev').onclick = () => move(-1);
$('#next').onclick = () => move(1);
$('#trash').onclick = () => $('#confirm').showModal();
$('#remove').onclick = async () => {
  await api.delete(current.id);
  $('#confirm').close();
  home();
  await library();
  toast(t('已删除','Deleted'));
};
$('#image').onclick = $('#zoom').onclick = () => {
  $('#viewer img').classList.remove('actual');
  $('#viewer img').src = $('#image').src;
  $('#viewer img').title = t('点击切换原始尺寸和适应宽度','Click to toggle actual size and fit to width');
  $('#viewer').showModal();
  $('#viewer').scrollTo(0,0);
};
$('#viewer img').onclick = () => {
  if (!$('#viewer img').classList.toggle('actual')) $('#viewer').scrollTo(0,0);
};
$('#lang').onclick = async () => {
  config = await api.configure({language:t('EN','CN')});
  translate();
  await library();
};
$('#mode').onclick = $('#settings').onclick = preferences;
$('#assist').onchange = () => $('#fields').hidden = !$('#assist').checked;
$('#provider').onchange = () => {
  const provider = $('#provider').value;
  [$('#url').value,$('#model').value] = providers[provider];
  $('#endpoint').hidden = provider === 'Google';
  $('#key').value = $('#key').placeholder = '';
};
$('#folder').onclick = async () => {
  const value = await api.folder();
  if (value) $('#folder span').textContent = value;
};
$('#prefs').onclose = () => $('#key').value = '';
$('#apply').onclick = applySettings;
document.addEventListener('keydown', e => {
  if (busy || $('dialog[open]')) return;
  if (e.ctrlKey && e.key.toLowerCase() === 'n') { e.preventDefault(); $('#new').click(); }
  if (!current || e.target.matches('input,textarea,select')) return;
  if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); move(e.key === 'ArrowUp' ? -1 : 1); }
});
window.addEventListener('unhandledrejection', e => toast(errorText(e.reason)));
async function init() {
  if (api) return;
  api = window.pywebview.api;
  config = await api.settings();
  translate();
  await library();
}
window.addEventListener('pywebviewready',init);
if (window.pywebview?.api?.settings) init();
