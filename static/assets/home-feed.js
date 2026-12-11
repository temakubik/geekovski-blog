(() => {
  // Бесконечная подгрузка ленты на главной: рендерит оставшиеся статьи порциями по 12
  // при приближении к концу списка (IntersectionObserver) или по кнопке «Показать ещё».
  const grid = document.querySelector('[data-feed-grid]');
  const loader = document.querySelector('[data-feed-loader]');
  if (!grid || !loader) return;

  const src = grid.dataset.feedSrc;
  const total = Number(grid.dataset.feedTotal || 0);
  const initialCount = Number(grid.dataset.feedInitial || 12);
  if (!src) return;

  const status = loader.querySelector('[data-feed-status]');
  const btn = loader.querySelector('[data-feed-more]');
  const sentinel = loader.querySelector('[data-feed-sentinel]');
  const BATCH = 12;

  const plural = new Intl.PluralRules('ru-RU');
  const words = { one: 'материал', few: 'материала', many: 'материалов' };
  const fmtCount = (n) => `${n}\u00a0${words[plural.select(n)] || words.many}`;

  let items = null;
  let cursor = 0;
  let loading = false;
  let observer = null;

  // Ступени ширины — те же, что в build.py (IMG_WIDTHS), и совпадают с лестницей
  // ресайза ONREZA, поэтому edge отдаёт готовый кэш вместо пересчёта.
  const IMG_WIDTHS = [384, 512, 832, 1024, 1280];
  const CARD_SIZES = '(max-width: 700px) 92vw, (max-width: 1100px) 45vw, 340px';
  function imgSrcset(path) {
    const q = encodeURIComponent(path);
    return IMG_WIDTHS.map((w) => `/_onreza/image?url=${q}&w=${w}&q=75 ${w}w`).join(', ');
  }

  function buildCard(it) {
    const article = document.createElement('article');
    article.className = `card card-- cat-${it.c}`;

    if (it.img) {
      const cover = document.createElement('div');
      cover.className = 'card__cover';
      const img = document.createElement('img');
      img.src = it.webp || it.img;
      img.alt = '';
      if (it.w && it.h) {
        img.width = it.w;
        img.height = it.h;
      }
      img.loading = 'lazy';
      img.decoding = 'async';
      if (it.webp) {
        img.srcset = imgSrcset(it.webp);
        img.sizes = CARD_SIZES;
      }
      cover.append(img);
      article.append(cover);
    }

    const body = document.createElement('div');
    body.className = 'card__body';

    const meta = document.createElement('div');
    meta.className = 'card__meta';
    const chip = document.createElement('a');
    chip.className = `chip cat-${it.c}`;
    chip.href = `/${it.c}/`;
    chip.textContent = it.cn;
    const time = document.createElement('time');
    time.dateTime = it.iso;
    time.textContent = it.rel || it.d;
    meta.append(chip, time);

    const h3 = document.createElement('h3');
    h3.className = 'card__title';
    const link = document.createElement('a');
    link.href = `/${it.s}.html`;
    link.textContent = it.t;
    h3.append(link);

    body.append(meta, h3);
    article.append(body);
    return article;
  }

  function updateStatus() {
    const shown = Math.min(initialCount + cursor, total);
    if (status) {
      status.textContent = shown >= total
        ? `Показаны все ${fmtCount(total)}`
        : `Показано ${shown} из ${total}`;
    }
    const done = items !== null && cursor >= items.length;
    if (btn) btn.hidden = done;
    if (done && observer) {
      observer.disconnect();
      observer = null;
    }
  }

  function appendBatch() {
    if (!items || cursor >= items.length) {
      updateStatus();
      return;
    }
    const frag = document.createDocumentFragment();
    const end = Math.min(cursor + BATCH, items.length);
    for (let i = cursor; i < end; i++) {
      frag.append(buildCard(items[i]));
    }
    cursor = end;
    grid.append(frag);
    updateStatus();
  }

  async function loadMore() {
    if (loading) return;
    if (items !== null) {
      appendBatch();
      return;
    }
    loading = true;
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Загружаем…';
    }
    try {
      const res = await fetch(src, { credentials: 'same-origin' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      items = await res.json();
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Показать ещё';
      }
      appendBatch();
    } catch (_err) {
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Повторить загрузку';
      }
      if (status) status.textContent = 'Не удалось подгрузить ленту — откройте архив по месяцам.';
    } finally {
      loading = false;
    }
  }

  loader.hidden = false;
  updateStatus();

  if (btn) btn.addEventListener('click', loadMore);

  if ('IntersectionObserver' in window && sentinel) {
    observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) loadMore();
      },
      { rootMargin: '600px 0px' }
    );
    observer.observe(sentinel);
  }
})();
