/* kk7trackmap web tool
 * - Dark hillshade basemap from Terrarium DEM tiles
 * - kk7 skyways tracks (TMS) recolored on canvas
 * - Print frame overlay + PNG/PDF export
 */
(() => {
  'use strict';

  const DEFAULT_CENTER = [46.55, 9.9]; // Alps (Annecy..Schladming incl. Tolmin)
  const DEFAULT_ZOOM = 8;

  const FORMATS = {
    A1: { w: 841, h: 594 },
    A2: { w: 594, h: 420 },
    A3: { w: 420, h: 297 },
    A4: { w: 297, h: 210 },
  };

  const PALETTES = {
    A: { name: 'Alpenglühen', stops: [[0, [110,20,10]], [0.12,[180,40,10]], [0.30,[235,85,15]], [0.55,[255,140,25]], [0.78,[255,190,70]], [1,[255,250,245]]] },
    B: { name: 'Gletscher',   stops: [[0, [8,28,70]], [0.18,[20,60,140]], [0.38,[40,110,210]], [0.60,[90,170,255]], [0.80,[170,215,255]], [1,[245,250,255]]] },
    D: { name: 'Aurora',      stops: [[0, [90,10,70]], [0.15,[194,24,150]], [0.32,[209,75,210]], [0.50,[138,124,236]], [0.68,[95,183,240]], [0.84,[134,234,223]], [1,[233,255,248]]] },
  };
  PALETTES.C = PALETTES.A; // backward compat for old configs

  const state = {
    palette: 'A',
    trackIntensity: 1.0,
    minDensity: 0.10,
    showTerrain: true,
    showTracks: true,
    showFrame: true,
  };

  function $(id) { return document.getElementById(id); }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  function getFormatMm() {
    const fmt = $('format').value;
    let wmm, hmm;
    if (fmt === 'custom') {
      wmm = parseFloat($('customW').value) || 297;
      hmm = parseFloat($('customH').value) || 210;
    } else {
      const f = FORMATS[fmt] || FORMATS.A4;
      wmm = f.w; hmm = f.h;
    }
    const orient = $('orientation').value;
    if (orient === 'portrait') {
      if (wmm > hmm) [wmm, hmm] = [hmm, wmm];
    } else {
      if (wmm < hmm) [wmm, hmm] = [hmm, wmm];
    }
    return { fmt, wmm, hmm, orient };
  }

  function getDpi() { return parseInt($('dpi').value, 10) || 150; }

  function targetPixels() {
    const { wmm, hmm } = getFormatMm();
    const dpi = getDpi();
    const w = Math.round(wmm / 25.4 * dpi);
    const h = Math.round(hmm / 25.4 * dpi);
    return { w, h, wmm, hmm, dpi };
  }

  function updateUi() {
    const custom = $('format').value === 'custom';
    $('customSizeRow').classList.toggle('show', custom);
    const { w, h, wmm, hmm, dpi } = targetPixels();
    $('pxHint').textContent = `${w} × ${h} px`;
    $('frameLabel').textContent = `${$('format').value.toUpperCase()} ${$('orientation').value === 'landscape' ? 'quer' : 'hoch'} · ${dpi} dpi · ${Math.round(wmm)}×${Math.round(hmm)} mm`;

    const frame = document.querySelector('.frame-border');
    const panelW = window.innerWidth <= 900 ? 0 : 360;
    const availW = window.innerWidth - panelW - 80;
    const availH = window.innerHeight - (window.innerWidth <= 900 ? 0.42 * window.innerHeight + 80 : 80);
    const aspect = w / h;
    let fw = Math.min(availW, availH * aspect);
    let fh = fw / aspect;
    if (fh > availH) { fh = availH; fw = fh * aspect; }
    frame.style.width = Math.max(100, fw) + 'px';
    frame.style.height = Math.max(100, fh) + 'px';

    $('metaInfo').textContent = `Ausschnitt = sichtbarer Rahmen.\nZiel: ${w}×${h}px (${dpi} dpi).`;
  }

  function setStatus(msg) { $('status').textContent = msg; }
  function setProgress(p, show=true) {
    $('progressWrap').classList.toggle('show', show);
    $('progressBar').style.width = clamp(p,0,100) + '%';
  }

  // ---------------- Map ----------------
  const map = L.map('map', {
    zoomControl: true,
    preferCanvas: true,
  }).setView(DEFAULT_CENTER, DEFAULT_ZOOM);

  L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png', {
    subdomains: 'abcd', maxZoom: 20, opacity: 0.35,
    attribution: '&copy; OpenStreetMap contributors &copy; CARTO'
  }).addTo(map);

  // Hillshade terrain (Terrarium DEM -> canvas)
  const HillshadeLayer = L.GridLayer.extend({
    createTile: function(coords, done) {
      const tile = L.DomUtil.create('canvas', 'leaflet-tile');
      const size = this.getTileSize();
      tile.width = size.x; tile.height = size.y;
      const ctx = tile.getContext('2d');
      const z = coords.z;
      const url = `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${z}/${coords.x}/${coords.y}.png`;
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => {
        try { renderHillshadeTile(img, ctx, size.x, size.y); }
        catch (e) { /* leave blank */ }
        done(null, tile);
      };
      img.onerror = () => { done(null, tile); };
      img.src = url;
      return tile;
    }
  });

  function renderHillshadeTile(source, ctx, w, h) {
    // source: Image or Canvas (already drawn). Computes hillshade over the FULL source (no per-tile seams).
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d');
    g.drawImage(source, 0, 0, w, h);
    const data = g.getImageData(0, 0, w, h);
    const d = data.data;
    const elev = new Float32Array(w * h);
    for (let i = 0, p = 0; i < d.length; i += 4, p++) {
      // nodata (missing tile / transparent / black) -> sea level to avoid cliffs
      if (d[i+3] < 10 && d[i] === 0 && d[i+1] === 0 && d[i+2] === 0) {
        elev[p] = 0;
      } else {
        elev[p] = (d[i] * 256 + d[i+1] + d[i+2] / 256) - 32768;
      }
    }
    const out = g.createImageData(w, h);
    const od = out.data;
    const az = 315 * Math.PI/180;
    const alt = 45 * Math.PI/180;
    const sinAlt = Math.sin(alt), cosAlt = Math.cos(alt);
    const cell = 30;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const xm = x > 0 ? x-1 : x;
        const xp = x < w-1 ? x+1 : x;
        const ym = y > 0 ? y-1 : y;
        const yp = y < h-1 ? y+1 : y;
        const dzdx = ((elev[y*w + xp] - elev[y*w + xm]) / ((xp - xm) * cell));
        const dzdy = ((elev[yp*w + x] - elev[ym*w + x]) / ((yp - ym) * cell));
        const slope = Math.atan(Math.hypot(dzdx, dzdy) * 1.25);
        const aspect = Math.atan2(-dzdx, dzdy);
        let hs = sinAlt * Math.cos(slope) + cosAlt * Math.sin(slope) * Math.cos(az - aspect);
        hs = clamp(hs, 0, 1);
        const e = elev[y*w + x];
        const t = clamp((e + 200) / 4400, 0, 1);
        let r,gc,b;
        if (t < 0.18) { const k=t/0.18; r=18+(28-18)*k; gc=24+(38-24)*k; b=28+(40-28)*k; }
        else if (t < 0.35) { const k=(t-0.18)/0.17; r=28+(52-28)*k; gc=38+(54-38)*k; b=40+(56-40)*k; }
        else if (t < 0.55) { const k=(t-0.35)/0.20; r=52+(88-52)*k; gc=54+(86-54)*k; b=56+(84-56)*k; }
        else if (t < 0.75) { const k=(t-0.55)/0.20; r=88+(130-88)*k; gc=86+(130-86)*k; b=84+(132-84)*k; }
        else { const k=(t-0.75)/0.25; r=130+(200-130)*k; gc=130+(205-130)*k; b=132+(212-132)*k; }
        const ambient = 0.55;
        const shade = ambient + (1-ambient)*hs;
        const o = (y*w + x) * 4;
        od[o] = clamp(r * shade, 0, 255);
        od[o+1] = clamp(gc * shade, 0, 255);
        od[o+2] = clamp(b * shade + (1-hs)*8, 0, 255);
        od[o+3] = 255;
      }
    }
    ctx.putImageData(out, 0, 0);
  }

  const hillLayer = new HillshadeLayer({ opacity: 1.0, maxNativeZoom: 12, maxZoom: 19 }).addTo(map);

  // kk7 skyways (TMS) with recolor
  function kk7Urls(z, x, tmsY) {
    // Prefer local mirrored tiles (works on GitHub Pages without kk7 CORS/down), then direct kk7, then proxy.
    const base = `tiles/skyways_all_all/${z}/${x}/${tmsY}.png`;
    const remote = `thermal.kk7.ch/tiles/skyways_all_all/${z}/${x}/${tmsY}.png`;
    return [
      base,
      `https://${remote}?src=kk7trackmap`,
      `https://images.weserv.nl/?url=${encodeURIComponent(remote)}&n=-1&default=1`,
    ];
  }

  let trackLoaded = 0, trackErrors = 0;
  function noteTrackTile(ok) {
    if (ok) {
      trackLoaded++;
      if (trackErrors > 0 && trackLoaded >= 3 && !$('exportPng').disabled) {
        trackErrors = 0; trackLoaded = 0;
        setStatus('Bereit. Ausschnitt wählen, dann PNG oder PDF exportieren.');
      }
    } else {
      trackErrors++;
      if (!$('exportPng').disabled && trackErrors >= 3 && trackLoaded === 0) {
        setStatus('Hinweis: kk7-Spuren konnten nicht geladen werden (Server blockiert/unerreichbar). Bitte später erneut versuchen.');
      }
    }
  }

  const SkywaysLayer = L.Layer.extend({
    onAdd(map) {
      this._map = map;
      this._canvas = L.DomUtil.create('canvas', 'leaflet-zoom-animated');
      this._canvas.style.pointerEvents = 'none';
      this._canvas.style.opacity = String(this.options.opacity ?? 1);
      map.getPanes().overlayPane.appendChild(this._canvas);
      this._renderToken = 0;
      this._reposition = () => {
        if (this._canvas && this._map) L.DomUtil.setPosition(this._canvas, this._map.containerPointToLayerPoint([0, 0]));
      };
      this._redraw = () => this.redraw();
      map.on('move', this._reposition);
      map.on('moveend zoomend resize', this._redraw);
      this.redraw();
    },
    onRemove(map) {
      map.off('move', this._reposition);
      map.off('moveend zoomend resize', this._redraw);
      if (this._canvas && this._canvas.parentNode) this._canvas.parentNode.removeChild(this._canvas);
      this._canvas = null;
    },
    setOpacity(v) {
      if (this._canvas) this._canvas.style.opacity = String(v);
    },
    redraw() {
      if (!this._map || !this._canvas) return;
      const token = ++this._renderToken;
      (async () => {
        const map = this._map;
        const canvas = this._canvas;
        const size = map.getSize();
        const topLeft = map.containerPointToLayerPoint([0, 0]);
        L.DomUtil.setPosition(canvas, topLeft);
        if (canvas.width !== size.x || canvas.height !== size.y) {
          canvas.width = size.x; canvas.height = size.y;
        }
        const ctx = canvas.getContext('2d');
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        const z = Math.min(map.getZoom(), this.options.maxNativeZoom || 13);
        const tileSize = 256;
        const scale = Math.pow(2, map.getZoom() - z);
        const bounds = map.getPixelBounds();
        const minTileX = Math.floor(bounds.min.x / scale / tileSize);
        const maxTileX = Math.floor(bounds.max.x / scale / tileSize);
        const minTileY = Math.floor(bounds.min.y / scale / tileSize);
        const maxTileY = Math.floor(bounds.max.y / scale / tileSize);
        const maxIndex = Math.pow(2, z) - 1;

        // stitch raw kk7 tiles for the whole viewport
        let any = false;
        let okCount = 0;
        for (let ty = minTileY; ty <= maxTileY; ty++) {
          for (let tx = minTileX; tx <= maxTileX; tx++) {
            const wrappedX = ((tx % (maxIndex + 1)) + (maxIndex + 1)) % (maxIndex + 1);
            if (ty < 0 || ty > maxIndex) continue;
            const tmsY = maxIndex - ty;
            const img = await fetchImageWithFallback(kk7Urls(z, wrappedX, tmsY), 9000);
            if (token !== this._renderToken) return; // superseded
            if (!img) continue;
            any = true; okCount++;
            const dx = tx * tileSize * scale - bounds.min.x;
            const dy = ty * tileSize * scale - bounds.min.y;
            const dSize = tileSize * scale;
            ctx.imageSmoothingEnabled = false;
            ctx.drawImage(img, dx, dy, dSize, dSize);
          }
        }
        if (token !== this._renderToken) return;
        if (any) {
          const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
          // Whole-viewport dynamic heatmap (same as export) => no seams, full spectrum
          recolorImageData(imageData, state.palette, state.trackIntensity, state.minDensity, true);
          ctx.putImageData(imageData, 0, 0);
        }
        for (let i = 0; i < okCount; i++) noteTrackTile(true);
        const failed = Math.max(0, (maxTileX - minTileX + 1) * (maxTileY - minTileY + 1) - okCount);
        for (let i = 0; i < failed; i++) noteTrackTile(false);
      })();
    }
  });

  function paletteColor(stops, t) {
    t = clamp(t, 0, 1);
    for (let i = 0; i < stops.length - 1; i++) {
      const a = stops[i], b = stops[i+1];
      if (t >= a[0] && t <= b[0]) {
        const f = (t - a[0]) / Math.max(1e-6, (b[0]-a[0]));
        return [
          a[1][0] + (b[1][0]-a[1][0])*f,
          a[1][1] + (b[1][1]-a[1][1])*f,
          a[1][2] + (b[1][2]-a[1][2])*f,
        ];
      }
    }
    return stops[stops.length-1][1];
  }

  function recolorTrackTile(img, ctx, w, h, paletteKey, intensity, minDensity) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0, w, h);
    const data = g.getImageData(0, 0, w, h);
    // Preview tiles: use global (tile-independent) curve to avoid visible tile seams.
    recolorImageData(data, paletteKey, intensity, minDensity, false);
    ctx.putImageData(data, 0, 0);
  }

  function buildLocalDensity(d, w, h) {
    // Downscale density to approximate local overlap (dynamic heatmap threshold)
    const sw = Math.max(8, Math.round(w / 8));
    const sh = Math.max(8, Math.round(h / 8));
    const small = new Float32Array(sw * sh);
    const counts = new Uint16Array(sw * sh);
    for (let y = 0; y < h; y++) {
      const sy = Math.min(sh - 1, Math.floor(y * sh / h));
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4;
        const a = d[i+3] / 255;
        if (a <= 0.001) continue;
        const lum = (0.2126*d[i] + 0.7152*d[i+1] + 0.0722*d[i+2]) / 255;
        const raw = Math.max(a, lum);
        const si = sy * sw + Math.min(sw - 1, Math.floor(x * sw / w));
        small[si] += raw;
        counts[si]++;
      }
    }
    for (let i = 0; i < small.length; i++) small[i] = counts[i] ? (small[i] / counts[i]) : 0;
    // box blur passes for smooth local field
    const blur = (src) => {
      const out = new Float32Array(src.length);
      const r = 1;
      for (let y = 0; y < sh; y++) {
        for (let x = 0; x < sw; x++) {
          let sum = 0, n = 0;
          for (let dy = -r; dy <= r; dy++) {
            const yy = y + dy; if (yy < 0 || yy >= sh) continue;
            for (let dx = -r; dx <= r; dx++) {
              const xx = x + dx; if (xx < 0 || xx >= sw) continue;
              sum += src[yy * sw + xx]; n++;
            }
          }
          out[y * sw + x] = n ? sum / n : 0;
        }
      }
      return out;
    };
    let blurred = blur(small); blurred = blur(blurred);
    // compute global reference (95th percentile of non-zero)
    const vals = [];
    for (let i = 0; i < blurred.length; i++) if (blurred[i] > 0.001) vals.push(blurred[i]);
    vals.sort((a,b)=>a-b);
    const p95 = vals.length ? vals[Math.floor(vals.length * 0.95)] : 0.2;
    return { sw, sh, field: blurred, p95: Math.max(0.08, p95) };
  }

  function sampleLocal(local, x, y, w, h) {
    const fx = (x / Math.max(1, w - 1)) * (local.sw - 1);
    const fy = (y / Math.max(1, h - 1)) * (local.sh - 1);
    const x0 = Math.floor(fx), y0 = Math.floor(fy);
    const x1 = Math.min(local.sw - 1, x0 + 1), y1 = Math.min(local.sh - 1, y0 + 1);
    const tx = fx - x0, ty = fy - y0;
    const f = local.field;
    const a = f[y0*local.sw + x0], b = f[y0*local.sw + x1];
    const c = f[y1*local.sw + x0], dd = f[y1*local.sw + x1];
    return a*(1-tx)*(1-ty) + b*tx*(1-ty) + c*(1-tx)*ty + dd*tx*ty;
  }

  function recolorImageData(data, paletteKey, intensity, minDensity, dynamicLocal = true) {
    const d = data.data;
    const w = data.width, h = data.height;
    const stops = (PALETTES[paletteKey] || PALETTES.A).stops;
    const minD = clamp(minDensity || 0, 0, 1);
    const local = dynamicLocal ? buildLocalDensity(d, w, h) : null;
    const p95 = local ? local.p95 : 0.2;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const i = (y * w + x) * 4;
        const a = d[i+3] / 255;
        if (a <= 0.001) { d[i+3] = 0; continue; }
        const lum = (0.2126*d[i] + 0.7152*d[i+1] + 0.0722*d[i+2]) / 255;
        // density from source: preserve the sharp line shape (alpha) like kk7
        const raw = Math.max(a, lum);
        if (raw < minD) { d[i] = d[i+1] = d[i+2] = d[i+3] = 0; continue; }
        const s = clamp(raw * intensity, 0, 1);
        let t;
        if (dynamicLocal && local) {
          // Normalize by local overlap density so dense areas don't all go white
          const loc = sampleLocal(local, x, y, w, h);
          const norm = Math.max(0.15, p95 * 0.70 + loc * 0.75);
          const adaptive = clamp(s / (norm + 0.22), 0, 1);
          t = Math.pow(adaptive, 0.92); // spread full spectrum; white only at true local peaks
        } else {
          // Fallback global curve (tile-independent)
          t = Math.pow(clamp(s, 0, 1), 1.25);
          t = t / (t + 0.45) * 1.45;
          t = clamp(t, 0, 1);
        }
        const col = paletteColor(stops, t);
        d[i] = col[0];
        d[i+1] = col[1];
        d[i+2] = col[2];
        // Keep alpha close to original for crisp, sharp edges; only slight boost for very dense spots
        d[i+3] = clamp(a * (0.80 + 0.28 * t) * 255, 0, 255);
      }
    }
    return data;
  }

  const tracksLayer = new SkywaysLayer({
    opacity: 1.0,
    maxNativeZoom: 13,
    attribution: 'Tracks: <a href="https://thermal.kk7.ch/" target="_blank">thermal.kk7.ch</a> (CC BY-NC-SA 4.0) | Terrain: AWS Terrarium / SRTM'
  }).addTo(map);

  let refreshTimer = null;
  function refreshTracks() {
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => tracksLayer.redraw(), 60);
  }

  function updateFrameVisibility() {
    $('print-frame').classList.toggle('hidden', !$('showFrame').checked);
  }

  // ---------------- Export ----------------
  function getExportBounds() {
    const frame = document.querySelector('.frame-border');
    const frameWrap = document.getElementById('print-frame');
    const wasHidden = frameWrap.classList.contains('hidden');
    if (wasHidden) { frameWrap.style.visibility = 'hidden'; frameWrap.classList.remove('hidden'); }
    const rect = frame.getBoundingClientRect();
    if (wasHidden) { frameWrap.classList.add('hidden'); frameWrap.style.visibility = ''; }
    const mapRect = map.getContainer().getBoundingClientRect();
    const p1 = L.point(rect.left - mapRect.left, rect.top - mapRect.top);
    const p2 = L.point(rect.right - mapRect.left, rect.bottom - mapRect.top);
    const nw = map.containerPointToLatLng(p1);
    const se = map.containerPointToLatLng(p2);
    return { nw, se, p1, p2, pixelWidth: rect.width, pixelHeight: rect.height };
  }

  async function fetchImage(url, timeoutMs = 9000) {
    return new Promise((resolve) => {
      const img = new Image();
      let finished = false;
      const finish = (ok) => {
        if (finished) return;
        finished = true;
        clearTimeout(timer);
        img.onload = img.onerror = null;
        resolve(ok ? img : null);
      };
      const timer = setTimeout(() => finish(false), timeoutMs);
      img.crossOrigin = 'anonymous';
      img.onload = () => finish(true);
      img.onerror = () => finish(false);
      img.src = url;
    });
  }

  async function fetchImageWithFallback(urls, timeoutMs = 9000) {
    for (const url of urls) {
      const img = await fetchImage(url, timeoutMs);
      if (img) return img;
    }
    return null;
  }

  function lonLatToMercPx(lon, lat, zoom) {
    const n = Math.pow(2, zoom) * 256;
    const x = (lon + 180) / 360 * n;
    const latR = lat * Math.PI / 180;
    const y = (1 - Math.log(Math.tan(latR) + 1/Math.cos(latR)) / Math.PI) / 2 * n;
    return [x, y];
  }

  async function exportImage(kind) {
    $('exportPng').disabled = true; $('exportPdf').disabled = true;
    let outW, outH, wmm, hmm, dpi, bounds, nw, se;
    try {
      ({ w: outW, h: outH, wmm, hmm, dpi } = targetPixels());
      bounds = getExportBounds();
      ({ nw, se } = bounds);
    } catch (err) {
      console.error(err);
      setStatus('Export fehlgeschlagen: ' + (err && err.message ? err.message : String(err)));
      $('exportPng').disabled = false; $('exportPdf').disabled = false;
      return;
    }

    const maxPx = 16000000; // browser guard (~16MP)
    if (outW * outH > maxPx && !confirm(`Das Exportbild wird sehr groß (${outW}×${outH}px). Das kann im Browser fehlschlagen.\n\nTipp: Für große Formate nutze den lokalen Python-Renderer (Config kopieren). Fortfahren?`)) {
      $('exportPng').disabled = false; $('exportPdf').disabled = false;
      return;
    }

    // Pick a sharp source zoom based on TARGET size (not current map zoom) to avoid blurry upscaling.
    // Choose the LOWEST zoom that is sharp enough (>= 90% of target) to avoid excessive tile counts.
    function zoomForWidth(targetW, minZ, maxZ) {
      for (let z = minZ; z <= maxZ; z++) {
        const [xw] = lonLatToMercPx(nw.lng, nw.lat, z);
        const [xe] = lonLatToMercPx(se.lng, nw.lat, z);
        if ((xe - xw) >= targetW * 0.9) return z;
      }
      return maxZ;
    }
    // kk7 skyways max native is 13. Cap at 12 for browser memory/fetch sanity.
    const trackZoom = clamp(zoomForWidth(outW, 5, 12), 5, 12);
    // Terrain hillshade is stitched into one canvas (seam-free). Cap lower for memory; it upscales smoothly.
    const terrainZoom = clamp(zoomForWidth(Math.min(outW, 4500), 5, 10), 5, 10);
    setStatus(`Export startet… (terrain z${terrainZoom}, tracks z${trackZoom}, ${outW}×${outH}px)`);
    setProgress(2, true);
    $('exportPng').disabled = true; $('exportPdf').disabled = true;

    try {
      const [xWestT, yNorthT] = lonLatToMercPx(nw.lng, nw.lat, terrainZoom);
      const [xEastT, ySouthT] = lonLatToMercPx(se.lng, se.lat, terrainZoom);
      const srcW = xEastT - xWestT;
      const srcH = ySouthT - yNorthT;

      const out = document.createElement('canvas');
      out.width = outW; out.height = outH;
      const octx = out.getContext('2d');
      octx.imageSmoothingEnabled = true;
      octx.imageSmoothingQuality = 'high';
      octx.fillStyle = '#14171a';
      octx.fillRect(0,0,outW,outH);

      const wantTerrain = $('showTerrain').checked;
      const wantTracks = $('showTracks').checked;

      // ---- Terrain: stitch DEM tiles, compute hillshade ONCE (no tile seams) ----
      if (wantTerrain) {
        const ttx0 = Math.floor(xWestT / 256);
        const ttx1 = Math.floor((xEastT - 1) / 256);
        const tty0 = Math.floor(yNorthT / 256);
        const tty1 = Math.floor((ySouthT - 1) / 256);
        const tTotal = (ttx1 - ttx0 + 1) * (tty1 - tty0 + 1);
        let tDone = 0;
        setStatus(`Lade Terrain-Tiles… (${tTotal} Kacheln, z${terrainZoom})`);

        const demW = (ttx1 - ttx0 + 1) * 256;
        const demH = (tty1 - tty0 + 1) * 256;
        const demCanvas = document.createElement('canvas');
        demCanvas.width = demW; demCanvas.height = demH;
        const demCtx = demCanvas.getContext('2d');
        // Fill with sea-level Terrarium color (R=128,G=0,B=0 => elevation 0m) to avoid nodata cliffs at missing tiles/edges
        demCtx.fillStyle = 'rgb(128,0,0)';
        demCtx.fillRect(0, 0, demW, demH);

        const tTasks = [];
        for (let ty = tty0; ty <= tty1; ty++) for (let tx = ttx0; tx <= ttx1; tx++) tTasks.push({tx,ty});
        let tidx = 0, tErrors = 0;
        const tWorkers = Array.from({length: 4}, async () => {
          while (tidx < tTasks.length) {
            const t = tTasks[tidx++];
            const url = `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${terrainZoom}/${t.tx}/${t.ty}.png`;
            const img = await fetchImage(url);
            if (img) demCtx.drawImage(img, (t.tx - ttx0) * 256, (t.ty - tty0) * 256);
            else {
              tErrors++;
              if (tErrors >= 4 && tDone <= tTotal * 0.25) throw new Error('Terrain-Server (AWS Terrarium) nicht erreichbar.');
            }
            tDone++;
            setProgress(5 + 40 * (tDone / Math.max(1, tTotal)), true);
          }
        });
        await Promise.all(tWorkers);

        setStatus('Berechne Relief/Hillshade…');
        const terrCanvas = document.createElement('canvas');
        terrCanvas.width = demW; terrCanvas.height = demH;
        const terrCtx = terrCanvas.getContext('2d');
        renderHillshadeTile(demCanvas, terrCtx, demW, demH);

        // crop to exact export bounds and scale to output
        const sx = xWestT - ttx0 * 256;
        const sy = yNorthT - tty0 * 256;
        octx.drawImage(terrCanvas, sx, sy, srcW, srcH, 0, 0, outW, outH);
      }

      // ---- Tracks: stitch raw kk7 tiles, then recolor once with dynamic local heatmap ----
      if (wantTracks) {
        const [xWestK, yNorthK] = lonLatToMercPx(nw.lng, nw.lat, trackZoom);
        const [xEastK, ySouthK] = lonLatToMercPx(se.lng, se.lat, trackZoom);
        const srcWk = xEastK - xWestK;
        const srcHk = ySouthK - yNorthK;
        const ktx0 = Math.floor(xWestK / 256);
        const ktx1 = Math.floor((xEastK - 1) / 256);
        const kty0 = Math.floor(yNorthK / 256);
        const kty1 = Math.floor((ySouthK - 1) / 256);
        const kTotal = (ktx1 - ktx0 + 1) * (kty1 - kty0 + 1);
        let kDone = 0;
        setStatus(`Lade Track-Tiles… (${kTotal} Kacheln, z${trackZoom})`);

        const rawCanvas = document.createElement('canvas');
        rawCanvas.width = (ktx1 - ktx0 + 1) * 256;
        rawCanvas.height = (kty1 - kty0 + 1) * 256;
        const rctx = rawCanvas.getContext('2d');
        const kTasks = [];
        for (let ty = kty0; ty <= kty1; ty++) for (let tx = ktx0; tx <= ktx1; tx++) kTasks.push({tx,ty});
        let kidx = 0, kErrors = 0, abortTracks = false;
        const kWorkers = Array.from({length: 4}, async () => {
          while (kidx < kTasks.length && !abortTracks) {
            const t = kTasks[kidx++];
            const tmsY = (Math.pow(2, trackZoom) - 1) - t.ty;
            const urls = kk7Urls(trackZoom, t.tx, tmsY);
            const img = await fetchImageWithFallback(urls, 9000);
            if (img) {
              rctx.drawImage(img, (t.tx - ktx0) * 256, (t.ty - kty0) * 256);
            } else {
              kErrors++;
              if (kErrors >= 4 && kDone <= kTotal * 0.25) {
                abortTracks = true;
                const err = new Error('kk7-Spuren (lokal oder thermal.kk7.ch) nicht erreichbar – bitte später erneut versuchen.');
                err.code = 'KK7_UNAVAILABLE';
                throw err;
              }
            }
            kDone++;
            setProgress(50 + 40 * (kDone / Math.max(1, kTotal)), true);
          }
        });
        await Promise.all(kWorkers);

        setStatus('Berechne dynamische Heatmap…');
        const sx = xWestK - ktx0 * 256;
        const sy = yNorthK - kty0 * 256;
        const trackCanvas = document.createElement('canvas');
        trackCanvas.width = outW; trackCanvas.height = outH;
        const tctx = trackCanvas.getContext('2d');
        tctx.imageSmoothingEnabled = true;
        tctx.imageSmoothingQuality = 'high';
        tctx.drawImage(rawCanvas, sx, sy, srcWk, srcHk, 0, 0, outW, outH);
        const imgData = tctx.getImageData(0, 0, outW, outH);
        recolorImageData(imgData, state.palette, state.trackIntensity, state.minDensity);
        tctx.putImageData(imgData, 0, 0);
        octx.drawImage(trackCanvas, 0, 0);
      }

      setProgress(96, true);
      const stamp = new Date().toISOString().slice(0,10);
      const baseName = `kk7trackmap_alps_${$('format').value}_${dpi}dpi_${stamp}`;

      if (kind === 'png') {
        const blob = await new Promise(res => out.toBlob(res, 'image/png'));
        downloadBlob(blob, baseName + '.png');
        setStatus(`PNG exportiert: ${outW}×${outH}px`);
      } else {
        const jpegDataUrl = out.toDataURL('image/jpeg', 0.95);
        const pdfBlob = buildSimplePdf(jpegDataUrl, outW, outH, wmm, hmm);
        downloadBlob(pdfBlob, baseName + '.pdf');
        setStatus(`PDF exportiert: ${Math.round(wmm)}×${Math.round(hmm)} mm (${outW}×${outH}px)`);
      }
    } catch (err) {
      console.error(err);
      setStatus('Export fehlgeschlagen: ' + (err && err.message ? err.message : String(err)) + '\nTipp: Lokalen Python-Renderer nutzen.');
    } finally {
      $('exportPng').disabled = false; $('exportPdf').disabled = false;
      setTimeout(()=>setProgress(0,false), 1200);
    }
  }

  function downloadBlob(blob, filename) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  // Minimal single-image PDF builder (no deps). Embeds JPEG.
  function buildSimplePdf(jpegDataUrl, pxW, pxH, mmW, mmH) {
    const jpegBytes = base64ToUint8(jpegDataUrl.split(',')[1]);
    const wPt = mmW * 72 / 25.4;
    const hPt = mmH * 72 / 25.4;

    const objects = [];
    function addObj(str) { objects.push(str); return objects.length; }
    function addStream(dict, streamBytes) {
      objects.push({ header: `<< ${dict} /Length ${streamBytes.length} >>\nstream\n`, streamBytes, footer: `\nendstream` });
      return objects.length;
    }

    const imgObj = addStream(`/Type /XObject /Subtype /Image /Width ${pxW} /Height ${pxH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode`, jpegBytes);
    const content = `q ${wPt.toFixed(2)} 0 0 ${hPt.toFixed(2)} 0 0 cm /Im0 Do Q`;
    const contentBytes = new TextEncoder().encode(content);
    const contentObj = addStream(``, contentBytes); // header rebuilt below
    objects[contentObj-1] = { header: `<< /Length ${contentBytes.length} >>\nstream\n`, streamBytes: contentBytes, footer: `\nendstream` };

    const resourcesObj = addObj(`<< /ProcSet [/PDF /ImageC] /XObject << /Im0 ${imgObj} 0 R >> >>`);
    const pageObj = addObj(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${wPt.toFixed(2)} ${hPt.toFixed(2)}] /Resources ${resourcesObj} 0 R /Contents ${contentObj} 0 R >>`);
    const pagesObj = addObj(`<< /Type /Pages /Kids [${pageObj} 0 R] /Count 1 >>`);
    objects[pageObj-1] = `<< /Type /Page /Parent ${pagesObj} 0 R /MediaBox [0 0 ${wPt.toFixed(2)} ${hPt.toFixed(2)}] /Resources ${resourcesObj} 0 R /Contents ${contentObj} 0 R >>`;
    const catalogObj = addObj(`<< /Type /Catalog /Pages ${pagesObj} 0 R >>`);

    const enc = new TextEncoder();
    const chunks = [enc.encode('%PDF-1.4\n%\xFF\xFF\xFF\xFF\n')];
    let offset = chunks[0].length;
    const xref = [0];
    for (let i = 0; i < objects.length; i++) {
      xref.push(offset);
      const obj = objects[i];
      if (typeof obj === 'string') {
        const b = enc.encode(`${i+1} 0 obj\n${obj}\nendobj\n`); chunks.push(b); offset += b.length;
      } else {
        const head = enc.encode(`${i+1} 0 obj\n${obj.header}`);
        const tail = enc.encode(`${obj.footer}\nendobj\n`);
        chunks.push(head); offset += head.length;
        chunks.push(obj.streamBytes); offset += obj.streamBytes.length;
        chunks.push(tail); offset += tail.length;
      }
    }
    const xrefOffset = offset;
    let xrefStr = `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
    for (let i = 1; i < xref.length; i++) xrefStr += String(xref[i]).padStart(10,'0') + ' 00000 n \n';
    xrefStr += `trailer\n<< /Size ${objects.length + 1} /Root ${catalogObj} 0 R >>\nstartxref\n${xrefOffset}\n%%EOF`;
    chunks.push(enc.encode(xrefStr));
    const total = chunks.reduce((s,c)=>s+c.length,0);
    const out = new Uint8Array(total);
    let pos = 0; for (const c of chunks) { out.set(c,pos); pos+=c.length; }
    return new Blob([out], {type: 'application/pdf'});
  }

  function base64ToUint8(b64) {
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  // ---------------- Config export ----------------
  function buildConfig() {
    const { fmt, wmm, hmm, orient } = getFormatMm();
    const { nw, se } = getExportBounds();
    const bbox = [nw.lng, se.lat, se.lng, nw.lat]; // W,S,E,N
    return {
      bbox,
      format: fmt.toUpperCase(),
      orientation: orient,
      width_mm: wmm,
      height_mm: hmm,
      dpi: getDpi(),
      palette: state.palette,
      min_density: state.minDensity,
      zoom: Math.min(Math.max(map.getZoom() + 2, 9), 12),
    };
  }

  async function copyConfig() {
    const cfg = buildConfig();
    const text = JSON.stringify(cfg, null, 2);
    try {
      await navigator.clipboard.writeText(text);
      setStatus('Render-Config kopiert (JSON). In Datei speichern und mit Python-Renderer nutzen.');
    } catch (e) {
      const ta = document.createElement('textarea');
      ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
      setStatus('Render-Config kopiert (JSON). In Datei speichern und mit Python-Renderer nutzen.');
    }
  }

  // ---------------- Wiring ----------------
  function bindUi() {
    $('format').addEventListener('change', () => { updateUi(); });
    $('orientation').addEventListener('change', updateUi);
    $('customW').addEventListener('input', updateUi);
    $('customH').addEventListener('input', updateUi);
    $('dpi').addEventListener('change', updateUi);

    document.querySelectorAll('.palette').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.palette').forEach(b=>b.classList.remove('active'));
        btn.classList.add('active');
        state.palette = btn.dataset.palette;
        refreshTracks();
      });
    });

    $('trackIntensity').addEventListener('input', (e) => {
      state.trackIntensity = parseInt(e.target.value,10) / 100;
      refreshTracks();
    });

    $('minDensity').addEventListener('input', (e) => {
      state.minDensity = parseInt(e.target.value,10) / 100;
      refreshTracks();
    });

    $('showTerrain').addEventListener('change', e => { e.target.checked ? map.addLayer(hillLayer) : map.removeLayer(hillLayer); });
    $('showTracks').addEventListener('change', e => { e.target.checked ? map.addLayer(tracksLayer) : map.removeLayer(tracksLayer); });
    $('showFrame').addEventListener('change', updateFrameVisibility);

    $('exportPng').addEventListener('click', () => exportImage('png'));
    $('exportPdf').addEventListener('click', () => exportImage('pdf'));
    $('copyConfig').addEventListener('click', copyConfig);

    window.addEventListener('resize', updateUi);
  }

  bindUi();
  updateUi();
  updateFrameVisibility();
  setStatus('Bereit. Ausschnitt wählen, dann PNG oder PDF exportieren.');
})();












