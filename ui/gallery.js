'use strict';

// Keep the sidebar's ordering and selection logic. This view never loads the
// full inspector record until a tile is chosen.
function createGallery({records, hasMore, next, images, select}) {
  const dialog = $('#gallery'), scroll = $('#galleryScroll'), grid = $('#galleryGrid');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const nearby = new Set(), pending = new Set();
  let key, position = 0, generation = 0, loadingPage = false;
  let observer, active, candidate, hoverTimer, scrollTimer, scrolling = false;
  let frame = 0, target = 0, previous = 0, wheelTop = 0, inFlight = 0;

  function unzoom() {
    clearTimeout(hoverTimer);
    candidate = null;
    if (!active) return;
    const tile = active;
    active = null;
    tile.classList.remove('zoomed');
    // Keep the shrinking frame above the grid until its transition ends.
    setTimeout(() => {
      if (tile !== active) {
        tile.style.zIndex = '';
        tile.querySelector('.original')?.remove();
      }
    }, 190);
  }

  async function zoom(tile) {
    if (!dialog.open || !tile.isConnected || candidate !== tile || scrolling) return;
    const box = tile.getBoundingClientRect();
    const media = tile.querySelector('.gallery-media');
    const thumb = media.firstElementChild;
    const ratio = thumb?.naturalWidth / thumb?.naturalHeight || box.width / box.height;
    const maxW = Math.min(scroll.clientWidth - 80, box.width * 2.35, 1200);
    const maxH = Math.min(scroll.clientHeight - 40, 980);
    // Size the floating frame to the image, with space for its identifier.
    // The underlying button never resizes, so adjacent tiles stay put.
    const width = Math.min(maxW, Math.max(box.width * 1.12, (maxH - 64) * ratio + 34));
    const height = Math.min(maxH, Math.max(box.height * 1.1, (width - 34) / ratio + 64));
    const place = (start, size, enlarged, viewport) =>
      Math.max(20, Math.min(start + (size - enlarged)/2, viewport - enlarged - 20)) - start;
    tile.style.setProperty('--w',width + 'px');
    tile.style.setProperty('--h',height + 'px');
    tile.style.setProperty('--dx',place(box.left, box.width, width, dialog.clientWidth - 28) + 'px');
    tile.style.setProperty('--dy',place(box.top, box.height, height, dialog.clientHeight) + 'px');
    tile.style.zIndex = '3';
    tile.classList.add('zoomed');
    active = tile;
    if (tile.classList.contains('sketch') || media.querySelector('.original')) return;
    const id = Number(tile.dataset.id);
    try {
      const result = await images([id], true);
      if (active !== tile || !result[id]?.image) return;
      const image = el('img','original');
      image.alt = '';
      image.src = 'data:image/png;base64,' + result[id].image;
      await image.decode();
      if (active === tile && !media.querySelector('.original')) media.append(image);
    } catch { /* A thumbnail remains usable if the original was moved. */ }
  }

  function aim(e) {
    const tile = e.currentTarget;
    if (e.pointerType !== 'mouse' || active === tile || candidate === tile) return;
    unzoom();
    candidate = tile;
    hoverTimer = setTimeout(() => zoom(tile), 145);
  }

  function append() {
    const items = records(), start = grid.childElementCount;
    const fragment = document.createDocumentFragment();
    for (let i = start; i < items.length; i++) {
      const row = items[i], tile = el('button','gallery-tile');
      tile.dataset.id = row.id;
      const face = el('span','gallery-face'), number = el('span','gallery-id');
      number.append(el('span','',row.arxiv_id), el('strong','',row.ordinal ? tableName(row.ordinal) : '#' + row.id));
      face.append(number, el('span','gallery-media'));
      tile.append(face);
      tile.onpointermove = aim;
      tile.onpointerleave = () => { if (candidate === tile || active === tile) unzoom(); };
      tile.onclick = () => {
        dialog.close();
        select(row.id);
      };
      fragment.append(tile);
      observer.observe(tile);
    }
    grid.append(fragment);
  }

  async function more() {
    if (loadingPage || !hasMore() || !nearby.has(grid.lastElementChild)) return;
    const version = generation;
    loadingPage = true;
    try {
      await next();
      if (version === generation && dialog.open) append();
    } finally {
      if (version === generation) loadingPage = false;
    }
  }

  function showTile(tile, data) {
    const media = tile.querySelector('.gallery-media');
    if (data?.image) {
      const image = el('img');
      image.alt = '';
      image.decoding = 'async';
      image.src = 'data:image/png;base64,' + data.image;
      media.prepend(image);
    } else {
      tile.classList.add('sketch');
      media.append(data?.rows?.length ? sketch(data) : el('span','missing',t('无预览','No preview')));
    }
  }

  // Request the nearest tiles first. Unmount decoded images outside the buffer
  // so a long session does not keep the whole library in WebView memory.
  async function pump() {
    if (!dialog.open || !pending.size || inFlight >= 2) return;
    const version = generation;
    const center = scroll.clientHeight / 2;
    const distance = tile => Math.abs(tile.getBoundingClientRect().top + tile.offsetHeight/2 - center);
    const tiles = [...pending].sort((a,b) => distance(a)-distance(b)).slice(0,5);
    for (const tile of tiles) {
      pending.delete(tile);
      tile.dataset.loading = '1';
    }
    inFlight++;
    if (pending.size) pump();
    let data = {};
    try {
      data = await images(tiles.map(tile => Number(tile.dataset.id)),false);
    } catch { /* Keep the other previews navigable. */ }
    if (version !== generation) return;
    inFlight--;
    for (const tile of tiles) {
      delete tile.dataset.loading;
      if (nearby.has(tile)) showTile(tile,data[tile.dataset.id]);
    }
    pump();
  }

  function observe(entries) {
    for (const {target:tile, isIntersecting} of entries) {
      if (!tile.isConnected) continue;
      const media = tile.querySelector('.gallery-media');
      if (isIntersecting) {
        nearby.add(tile);
        if (!media.childElementCount && !tile.dataset.loading) pending.add(tile);
      } else {
        nearby.delete(tile);
        pending.delete(tile);
        media.replaceChildren();
      }
    }
    pump();
    more();
  }

  // WebView2 can defer IntersectionObserver until its next visible paint.
  // Start the visible row requests immediately, including on a restored scroll.
  function primeViewport() {
    const style = getComputedStyle(grid);
    const columns = style.gridTemplateColumns.split(' ').length;
    const stride = grid.firstElementChild.offsetHeight + parseFloat(style.rowGap);
    const start = Math.max(0, Math.floor((position - parseFloat(style.paddingTop)) / stride));
    const end = Math.ceil((position + scroll.clientHeight) / stride);
    const visible = [];
    for (let i=start*columns; i < end*columns && i < grid.childElementCount; i++) {
      visible.push({target:grid.children[i],isIntersecting:true});
    }
    observe(visible);
  }

  function pauseHover() {
    scrolling = true;
    unzoom();
    clearTimeout(scrollTimer);
    scrollTimer = setTimeout(() => { scrolling = false; }, 95);
  }

  function step(now) {
    // A jump via scrollbar, keyboard or focus navigation supersedes wheel inertia.
    if (scroll.scrollTop !== wheelTop) { frame = 0; return; }
    const fraction = 1 - Math.exp(-Math.max(1,now-previous)/58);
    previous = now;
    const remaining = target - scroll.scrollTop;
    if (Math.abs(remaining) <= 1 || !dialog.open) {
      scroll.scrollTop = target;
      frame = 0;
      return;
    }
    const start = scroll.scrollTop;
    scroll.scrollTop += Math.sign(remaining) * Math.max(1, Math.abs(remaining) * fraction);
    if (start === scroll.scrollTop) { frame = 0; return; }
    wheelTop = scroll.scrollTop;
    frame = requestAnimationFrame(step);
  }

  function stopWheel() {
    cancelAnimationFrame(frame);
    frame = 0;
  }

  scroll.addEventListener('wheel', e => {
    if (e.ctrlKey || !e.deltaY || reduced.matches) return;
    e.preventDefault();
    pauseHover();
    const unit = e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? scroll.clientHeight : 1;
    const continuing = frame && wheelTop === scroll.scrollTop && (target - scroll.scrollTop) * e.deltaY > 0;
    wheelTop = scroll.scrollTop;
    target = Math.max(0, Math.min(scroll.scrollHeight - scroll.clientHeight,
      (continuing ? target : scroll.scrollTop) + e.deltaY * unit));
    if (!frame) {
      previous = performance.now();
      frame = requestAnimationFrame(step);
    }
  }, {passive:false});

  scroll.onscroll = () => {
    if (dialog.open) {
      position = scroll.scrollTop;
      pauseHover();
    }
  };
  scroll.onpointerdown = e => { if (e.target === scroll) stopWheel(); };
  dialog.onkeydown = () => { stopWheel(); unzoom(); };
  window.addEventListener('resize', () => { if (dialog.open) { stopWheel(); unzoom(); } });

  dialog.onclose = () => {
    generation++;
    stopWheel();
    unzoom();
    observer.disconnect();
    clearTimeout(scrollTimer);
    nearby.clear();
    pending.clear();
    grid.replaceChildren();
    inFlight = 0;
    loadingPage = scrolling = false;
  };

  function open(newKey, currentId) {
    if (dialog.open) return;
    observer = new IntersectionObserver(observe, {root:scroll, rootMargin:'580px 0px'});
    append();
    dialog.showModal();
    scroll.focus({preventScroll:true});
    const index = records().findIndex(row => row.id === currentId);
    if (key === newKey) scroll.scrollTop = position;
    else {
      scroll.scrollTop = 0;
      if (index >= 0) grid.children[index].scrollIntoView({block:'nearest'});
    }
    key = newKey;
    position = scroll.scrollTop;
    primeViewport();
  }
  return {open};
}
