/* J.E.T.S Framework 前端逻辑（纯本地 API，无外部请求） */
'use strict';

const state = {
  tab: 'library',
  libraryImage: localStorage.getItem('jets.libraryImage') || 'large',
  albums: [],
  album: null,
  scan: null,
  backups: [],
  plugins: [],
  settings: null,
  logs: [],
};

function $(id) { return document.getElementById(id); }

function esc(value) {
  return String(value === undefined || value === null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

let toastTimer = null;
function toast(message, isError) {
  const node = $('toast');
  if (!node) return;
  node.textContent = message;
  node.className = 'toast' + (isError ? ' error' : '');
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, isError ? 5200 : 2600);
}

async function api(path, options) {
  const opts = Object.assign({ headers: {} }, options || {});
  if (opts.body !== undefined && typeof opts.body !== 'string') {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch (err) {
    throw new Error('无法连接本地服务：' + (err && err.message ? err.message : err));
  }
  let data;
  try {
    data = await res.json();
  } catch (err) {
    throw new Error('服务器返回异常（HTTP ' + res.status + '）');
  }
  if (!res.ok || data.ok === false) {
    const detail = data.error || (Array.isArray(data.errors) ? data.errors.join('；') : '') || ('请求失败（HTTP ' + res.status + '）');
    throw new Error(detail);
  }
  return data;
}

/* ------------------------------------------------------------ 页签 */
function switchTab(tab) {
  state.tab = tab;
  document.querySelectorAll('#tabs .tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tab);
  });
  document.querySelectorAll('#tab-content .panel').forEach((panel) => {
    panel.classList.toggle('active', panel.dataset.panel === tab);
  });
  if (tab === 'library') loadLibrary();
  else if (tab === 'tree') loadTree();
  else if (tab === 'plugin') loadPlugins();
  else if (tab === 'settings') loadSettings();
  else if (tab === 'logs') loadLogs();
}

/* ------------------------------------------------------------ 状态与库 */
async function loadStatus() {
  try {
    const data = await api('/api/status');
    state.status = data;
    $('versionTag').textContent = 'v' + (data.version || '');
    $('libraryPath').textContent = data.library_dir || '—';
    $('libraryPath').title = '本地库目录：' + (data.library_dir || '');
    if (data.library_image && data.library_image !== state.libraryImage) {
      state.libraryImage = data.library_image;
      localStorage.setItem('jets.libraryImage', state.libraryImage);
    }
    $('libraryImage').value = state.libraryImage;
  } catch (err) {
    toast(err.message, true);
  }
}

async function loadLibrary() {
  try {
    const data = await api('/api/library');
    state.albums = data.albums || [];
    $('libraryPath').textContent = data.library_dir || '—';
    $('libraryPath').title = '本地库目录：' + (data.library_dir || '');
    $('libraryMeta').textContent = data.exists
      ? ('共 ' + data.count + ' 个本子 / 文件夹')
      : '库目录不存在';
    renderLibrary();
  } catch (err) {
    toast(err.message, true);
  }
}

function renderLibrary() {
  const grid = $('libraryGrid');
  const albums = state.albums || [];
  const mode = state.libraryImage || 'large';
  grid.className = 'grid' + (mode === 'large' ? '' : ' rows');
  if (!albums.length) {
    grid.innerHTML = '';
    $('libraryEmpty').hidden = false;
    return;
  }
  $('libraryEmpty').hidden = true;
  const html = albums.map((album) => {
    const cover = album.cover ? '/api/thumb?rel=' + encodeURIComponent(album.cover) + '&w=360' : '';
    const count = album.images + ' 图'
      + (album.videos ? ' · ' + album.videos + ' 视频' : '')
      + (album.other ? ' · ' + album.other + ' 其他' : '');
    const body = '<div class="body"><div class="name">' + esc(album.name) + '</div>'
      + '<div class="sub">' + esc(count) + ' · ' + esc(album.size_human || '') + '</div></div>';
    if (mode === 'large') {
      return '<article class="album" data-rel="' + esc(album.rel) + '" tabindex="0">'
        + '<div class="cover">' + (cover ? '<img loading="lazy" src="' + esc(cover) + '" alt="">' : '<span class="noimg">无封面</span>') + '</div>'
        + '<div class="hover"><span>点击查看</span></div>'
        + body + '</article>';
    }
    if (mode === 'thumb') {
      return '<article class="album row" data-rel="' + esc(album.rel) + '" tabindex="0">'
        + '<div class="cover thumb">' + (cover ? '<img loading="lazy" src="' + esc(cover) + '" alt="">' : '<span class="noimg">无</span>') + '</div>'
        + body + '</article>';
    }
    return '<article class="album row" data-rel="' + esc(album.rel) + '" tabindex="0">' + body + '</article>';
  }).join('');
  grid.innerHTML = html;
}

async function setLibraryImage(mode) {
  const next = ['large', 'thumb', 'none'].indexOf(mode) >= 0 ? mode : 'large';
  state.libraryImage = next;
  localStorage.setItem('jets.libraryImage', next);
  $('libraryImage').value = next;
  $('setLibraryImage').value = next;
  renderLibrary();
  try {
    await api('/api/prefs', { method: 'POST', body: { library_image: next } });
  } catch (err) {
    toast('显示方式已切换，但保存失败：' + err.message, true);
  }
}

async function openAlbum(rel) {
  try {
    const data = await api('/api/library/album?rel=' + encodeURIComponent(rel));
    state.album = data;
    $('albumTitle').textContent = data.name || rel;
    $('albumMeta').textContent = (data.rel || '') + ' · ' + (data.count || 0) + ' 个文件';
    const html = (data.items || []).map((item) => {
      const name = esc(item.name);
      if (item.kind === 'image') {
        const src = '/api/thumb?rel=' + encodeURIComponent(item.rel) + '&w=320';
        return '<div class="album-item" title="' + name + '"><img loading="lazy" src="' + esc(src) + '" alt="' + name + '"><div class="cap">' + name + '</div></div>';
      }
      if (item.kind === 'video') {
        const src = '/api/media?rel=' + encodeURIComponent(item.rel);
        return '<div class="album-item" title="' + name + '"><video controls preload="metadata" src="' + esc(src) + '"></video><div class="cap">' + name + '</div></div>';
      }
      return '<div class="album-item" title="' + name + '"><div class="file">' + name + '<br>' + esc(item.size_human || '') + '</div></div>';
    }).join('');
    $('albumGrid').innerHTML = html || '<div class="empty">这个文件夹里没有可显示的文件。</div>';
    $('albumModal').hidden = false;
  } catch (err) {
    toast(err.message, true);
  }
}

function closeAlbum() {
  $('albumModal').hidden = true;
  state.album = null;
}

/* ------------------------------------------------------------ 文件树 */
async function loadTree() {
  await scanTree();
  await loadBackups();
}

async function scanTree() {
  $('treeMeta').textContent = '扫描中…';
  try {
    const data = await api('/api/tree/scan');
    state.scan = data.scan;
    $('treeMeta').textContent = '扫描于 ' + (data.scan.scanned_at || '');
    renderTreeScan();
  } catch (err) {
    $('treeMeta').textContent = '扫描失败';
    toast(err.message, true);
  }
}

function renderTreeScan() {
  const scan = state.scan;
  if (!scan) return;
  const stats = scan.stats || {};
  $('treeSummary').textContent = '文件 ' + (stats.files || 0)
    + ' · 重复组 ' + (stats.dup_groups || 0)
    + ' · 可清理 ' + (stats.dup_files || 0) + ' 个（' + (stats.dup_bytes_human || '0 B') + '）'
    + ' · 空目录 ' + (stats.empty_dirs || 0);
  $('btnTreeFix').disabled = !((stats.actions || 0) > 0);
  const parts = [];
  (scan.duplicate_groups || []).forEach((group) => {
    const dupes = (group.dupes || []).map((d) => '<span class="mono dim">' + esc(d) + '</span>').join(' ');
    parts.push('<div class="line"><span class="tag">重复</span><span class="mono">' + esc(group.keep) + '</span>'
      + dupes + '<span class="meta">' + esc(group.size != null ? group.size : '') + ' 字节 × ' + (group.count || 0) + '</span></div>');
  });
  (scan.empty_dirs || []).forEach((dir) => {
    parts.push('<div class="line"><span class="tag warn">空目录</span><span class="mono">' + esc(dir) + '</span></div>');
  });
  $('treeScanList').innerHTML = parts.length
    ? parts.join('')
    : '<div class="empty">未发现重复文件或空目录，文件树很干净。</div>';
}

async function runTreeFix() {
  const btn = $('btnTreeFix');
  btn.disabled = true;
  try {
    const data = await api('/api/tree/fix', { method: 'POST', body: {} });
    if (data.applied) {
      const report = data.report || {};
      toast('整理完成：移走 ' + (report.moved || 0) + ' 个重复文件，清理 ' + (report.empty_removed || 0) + ' 个空目录；备份 ' + (data.backup || ''));
    } else {
      toast(data.message || '没有需要整理的内容');
    }
    await scanTree();
    await loadBackups();
    await loadLibrary();
  } catch (err) {
    toast('整理失败：' + err.message, true);
  }
  renderTreeScan();
}

async function loadBackups() {
  try {
    const data = await api('/api/tree/backups');
    state.backups = data.backups || [];
    renderBackups();
  } catch (err) {
    toast(err.message, true);
  }
}

function renderBackups() {
  const rows = state.backups || [];
  $('treeBackupMeta').textContent = rows.length ? ('共 ' + rows.length + ' 个备份') : '';
  if (!rows.length) {
    $('treeBackups').innerHTML = '<div class="empty">暂无备份。整理文件树后会自动生成备份。</div>';
    return;
  }
  $('treeBackups').innerHTML = rows.map((backup) => {
    const sub = (backup.created_at || '时间未知') + ' · ' + (backup.actions || 0) + ' 个动作 · '
      + (backup.size_human || '') + (backup.rollbackable ? '' : ' · 无清单，仅可删除');
    const rollback = backup.rollbackable
      ? '<button class="btn small" type="button" data-act="rollback" data-name="' + esc(backup.name) + '">回滚</button>'
      : '';
    return '<div class="backup-row"><div class="info"><div class="bname">' + esc(backup.name) + '</div>'
      + '<div class="bsub">' + esc(sub) + '</div></div><div class="ops">' + rollback
      + '<button class="btn small danger" type="button" data-act="delete" data-name="' + esc(backup.name) + '">删除</button></div></div>';
  }).join('');
}

async function rollbackBackup(name) {
  if (!window.confirm('确定回滚备份 ' + name + '？将恢复被移动的文件并删除该备份。')) return;
  try {
    const data = await api('/api/tree/rollback', { method: 'POST', body: { name } });
    toast('已回滚 ' + name + '：恢复 ' + (data.restored || 0) + ' 项' + (data.removed ? '，备份已移除' : ''));
    await loadBackups();
    await scanTree();
    await loadLibrary();
  } catch (err) {
    toast('回滚失败：' + err.message, true);
    await loadBackups();
  }
}

async function deleteBackup(name) {
  if (!window.confirm('确定删除备份 ' + name + '？删除后无法再回滚。')) return;
  try {
    await api('/api/tree/backup-delete', { method: 'POST', body: { name } });
    toast('已删除备份 ' + name);
    await loadBackups();
  } catch (err) {
    toast('删除失败：' + err.message, true);
  }
}

/* ------------------------------------------------------------ 插件搜索 */
async function loadPlugins() {
  try {
    const data = await api('/api/plugins');
    state.plugins = data.plugins || [];
    const select = $('pluginSelect');
    const current = select.value;
    select.innerHTML = state.plugins.map((plugin) => {
      return '<option value="' + esc(plugin.id) + '"' + (plugin.ok ? '' : ' disabled') + '>'
        + esc(plugin.name) + (plugin.ok ? '' : '（不可用）') + '</option>';
    }).join('');
    if (current && state.plugins.some((plugin) => plugin.id === current && plugin.ok)) {
      select.value = current;
    }
    const bad = state.plugins.filter((plugin) => !plugin.ok);
    $('pluginMeta').textContent = state.plugins.length
      ? ('已加载 ' + state.plugins.length + ' 个插件' + (bad.length ? '，' + bad.length + ' 个不可用' : ''))
      : 'plugins/ 目录下没有插件';
    if (bad.length) {
      $('pluginMeta').title = bad.map((plugin) => plugin.id + '：' + plugin.error).join('\n');
    }
  } catch (err) {
    toast(err.message, true);
  }
}

async function runPluginSearch() {
  const plugin = $('pluginSelect').value;
  const query = $('pluginQuery').value.trim();
  if (!plugin) { toast('没有可用的插件', true); return; }
  if (!query) { toast('请输入搜索关键词', true); return; }
  $('pluginMeta').textContent = '搜索中…';
  try {
    const data = await api('/api/plugins/search', { method: 'POST', body: { plugin: plugin, query: query, limit: 30 } });
    renderPluginResults(data);
    $('pluginMeta').textContent = '插件 ' + data.plugin + '：找到 ' + (data.count || 0) + ' 条结果';
  } catch (err) {
    $('pluginResults').innerHTML = '';
    $('pluginMeta').textContent = '搜索失败';
    toast('搜索失败：' + err.message, true);
  }
}

function renderPluginResults(data) {
  const rows = data.results || [];
  if (!rows.length) {
    $('pluginResults').innerHTML = '<div class="empty">没有找到匹配项。</div>';
    return;
  }
  $('pluginResults').innerHTML = rows.map((row) => {
    const sub = (row.subtitle || '') + (row.path ? ' · ' + row.path : '');
    return '<div class="line"><span class="tag">结果</span><div class="pbody"><div class="ptitle">'
      + esc(row.title) + '</div><div class="psub">' + esc(sub) + '</div></div></div>';
  }).join('');
}

/* ------------------------------------------------------------ 设置 */
async function loadSettings() {
  try {
    const data = await api('/api/prefs');
    state.settings = data.settings;
    $('setLibraryDir').value = data.settings.library_dir || '';
    $('setLibraryImage').value = data.settings.library_image || 'large';
    $('setTreeAuto').checked = data.settings.tree_auto !== false;
    $('setLogLevel').value = data.settings.log_level || 'INFO';
    $('settingsMeta').textContent = '配置文件：.jets/prefs.json';
  } catch (err) {
    toast(err.message, true);
  }
}

async function saveSettings() {
  const btn = $('btnSaveSettings');
  btn.disabled = true;
  try {
    const data = await api('/api/prefs', {
      method: 'POST',
      body: {
        library_dir: $('setLibraryDir').value.trim(),
        library_image: $('setLibraryImage').value,
        tree_auto: $('setTreeAuto').checked,
        log_level: $('setLogLevel').value,
      },
    });
    state.settings = data.settings;
    state.libraryImage = data.settings.library_image || state.libraryImage;
    localStorage.setItem('jets.libraryImage', state.libraryImage);
    $('libraryImage').value = state.libraryImage;
    $('settingsMsg').textContent = '已保存 ' + new Date().toLocaleTimeString();
    toast('配置已保存');
    await loadStatus();
    await loadLibrary();
  } catch (err) {
    $('settingsMsg').textContent = '保存失败';
    toast('保存失败：' + err.message, true);
  } finally {
    btn.disabled = false;
  }
}

/* ------------------------------------------------------------ 日志 */
async function loadLogs() {
  try {
    const data = await api('/api/logs?limit=200');
    state.logs = data.logs || [];
    const html = state.logs.map((entry) => {
      const level = esc(entry.level || 'INFO');
      return '<div class="log-line"><span class="log-time">' + esc(entry.time || '') + '</span> '
        + '<span class="log-level ' + level + '">' + level + '</span> ' + esc(entry.text || '') + '</div>';
    }).join('');
    $('logList').innerHTML = html || '<div class="empty">暂无日志。</div>';
    $('logMeta').textContent = '共 ' + state.logs.length + ' 条';
  } catch (err) {
    toast(err.message, true);
  }
}

/* ------------------------------------------------------------ 刷新与绑定 */
async function refreshAll() {
  await loadStatus();
  if (state.tab === 'library') await loadLibrary();
  else if (state.tab === 'tree') await loadTree();
  else if (state.tab === 'plugin') await loadPlugins();
  else if (state.tab === 'settings') await loadSettings();
  else if (state.tab === 'logs') await loadLogs();
}

function bindEvents() {
  $('tabs').addEventListener('click', (event) => {
    const btn = event.target.closest('.tab');
    if (btn && btn.dataset.tab) switchTab(btn.dataset.tab);
  });
  $('btnGlobalRefresh').addEventListener('click', refreshAll);

  $('libraryImage').addEventListener('change', (event) => setLibraryImage(event.target.value));
  $('libraryRefresh').addEventListener('click', loadLibrary);
  $('libraryGrid').addEventListener('click', (event) => {
    const card = event.target.closest('.album');
    if (card && card.dataset.rel) openAlbum(card.dataset.rel);
  });
  $('libraryGrid').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const card = event.target.closest('.album');
    if (card && card.dataset.rel) { event.preventDefault(); openAlbum(card.dataset.rel); }
  });

  $('albumClose').addEventListener('click', closeAlbum);
  $('albumModal').addEventListener('click', (event) => {
    if (event.target === $('albumModal')) closeAlbum();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeAlbum();
  });

  $('btnTreeScan').addEventListener('click', scanTree);
  $('btnTreeFix').addEventListener('click', runTreeFix);
  $('btnTreeBackupsRefresh').addEventListener('click', loadBackups);
  $('treeBackups').addEventListener('click', (event) => {
    const btn = event.target.closest('button[data-act]');
    if (!btn) return;
    const name = btn.dataset.name;
    if (btn.dataset.act === 'rollback') rollbackBackup(name);
    else if (btn.dataset.act === 'delete') deleteBackup(name);
  });

  $('btnPluginSearch').addEventListener('click', runPluginSearch);
  $('pluginQuery').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') runPluginSearch();
  });
  $('pluginSelect').addEventListener('change', () => {
    $('pluginResults').innerHTML = '';
    $('pluginMeta').textContent = '';
  });

  $('btnSaveSettings').addEventListener('click', saveSettings);
  $('btnLogsRefresh').addEventListener('click', loadLogs);
}

function init() {
  bindEvents();
  loadStatus();
  loadLibrary();
  loadPlugins();
  loadLogs();
  setInterval(() => {
    if (state.tab === 'logs') loadLogs();
  }, 6000);
}

init();
