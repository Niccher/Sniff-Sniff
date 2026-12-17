(() => {
  "use strict";

  /**
   * Minimal, self-contained ISO/IEC 18004 QR Code SVG generator (Versions 1–4, ECC Level L, Byte mode).
   * Supports up to 78 UTF-8 bytes—ideal for offline LAN URLs like `http://192.168.100.80:8765`.
   * Produces a pure SVG DOM node via createElementNS (zero innerHTML, zero external dependencies).
   */

  // Version configs (ECC Level L): [version, size, totalDataCodewords, eccCodewords, alignCenters]
  const VERSIONS = [
    [1, 21, 19, 7, []],
    [2, 25, 34, 10, [6, 18]],
    [3, 29, 55, 15, [6, 22]],
    [4, 33, 80, 20, [6, 26]],
  ];

  // GF(256) lookup tables (primitive polynomial 0x11D)
  const GF_EXP = new Uint8Array(512);
  const GF_LOG = new Uint8Array(256);
  (() => {
    let x = 1;
    for (let i = 0; i < 255; i++) {
      GF_EXP[i] = x;
      GF_LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11d;
    }
    for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255];
  })();

  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return GF_EXP[GF_LOG[a] + GF_LOG[b]];
  }

  function rsGeneratorPoly(degree) {
    let poly = [1];
    for (let i = 0; i < degree; i++) {
      const next = new Array(poly.length + 1).fill(0);
      const factor = GF_EXP[i];
      for (let j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], factor);
      }
      poly = next;
    }
    return poly;
  }

  function rsComputeEcc(data, eccLen) {
    const gen = rsGeneratorPoly(eccLen);
    const buf = new Uint8Array(data.length + eccLen);
    buf.set(data);
    for (let i = 0; i < data.length; i++) {
      const coef = buf[i];
      if (coef !== 0) {
        for (let j = 1; j < gen.length; j++) {
          buf[i + j] ^= gfMul(gen[j], coef);
        }
      }
    }
    return buf.slice(data.length);
  }

  function encodeDataBits(bytes, totalDataCodewords) {
    const bits = [];
    const pushBits = (val, len) => {
      for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
    };
    pushBits(0b0100, 4); // Byte mode indicator
    pushBits(bytes.length, 8); // Character count (8-bit for versions 1-9)
    for (const b of bytes) pushBits(b, 8);

    const maxBits = totalDataCodewords * 8;
    const termLen = Math.min(4, maxBits - bits.length);
    for (let i = 0; i < termLen; i++) bits.push(0);
    while (bits.length % 8 !== 0) bits.push(0);

    const codewords = [];
    for (let i = 0; i < bits.length; i += 8) {
      let byte = 0;
      for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
      codewords.push(byte);
    }

    const pads = [0xec, 0x11];
    let padIdx = 0;
    while (codewords.length < totalDataCodewords) {
      codewords.push(pads[padIdx++ & 1]);
    }
    return new Uint8Array(codewords);
  }

  function formatBits(mask) {
    // ECC Level L = 01 (binary)
    const data = (0b01 << 3) | (mask & 0b111);
    let rem = data << 10;
    for (let i = 14; i >= 10; i--) {
      if ((rem >> i) & 1) rem ^= 0x537 << (i - 10);
    }
    return ((data << 10) | rem) ^ 0x5412;
  }

  function buildQrMatrix(text) {
    const bytes = new TextEncoder().encode(text);
    const verSpec = VERSIONS.find((v) => bytes.length <= v[2] - 2);
    if (!verSpec) return null;

    const [, size, dataCw, eccCw, alignCenters] = verSpec;
    const data = encodeDataBits(bytes, dataCw);
    const ecc = rsComputeEcc(data, eccCw);
    const full = new Uint8Array(dataCw + eccCw);
    full.set(data);
    full.set(ecc, dataCw);

    // 0 = light, 1 = dark; isFunc marks reserved function modules
    const mat = Array.from({ length: size }, () => new Uint8Array(size));
    const isFunc = Array.from({ length: size }, () => new Uint8Array(size));

    const setFunc = (r, c, dark) => {
      if (r >= 0 && r < size && c >= 0 && c < size) {
        mat[r][c] = dark ? 1 : 0;
        isFunc[r][c] = 1;
      }
    };

    // Finder patterns + separators
    const drawFinder = (top, left) => {
      for (let dr = -1; dr <= 7; dr++) {
        for (let dc = -1; dc <= 7; dc++) {
          const r = top + dr;
          const c = left + dc;
          if (r < 0 || r >= size || c < 0 || c >= size) continue;
          const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
          const dark =
            inOuter &&
            (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
          setFunc(r, c, dark);
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(0, size - 7);
    drawFinder(size - 7, 0);

    // Alignment patterns (versions 2–4)
    for (const rCenter of alignCenters) {
      for (const cCenter of alignCenters) {
        if (isFunc[rCenter][cCenter]) continue;
        for (let dr = -2; dr <= 2; dr++) {
          for (let dc = -2; dc <= 2; dc++) {
            const dark = Math.max(Math.abs(dr), Math.abs(dc)) !== 1;
            setFunc(rCenter + dr, cCenter + dc, dark);
          }
        }
      }
    }

    // Timing patterns
    for (let i = 8; i < size - 8; i++) {
      if (!isFunc[6][i]) setFunc(6, i, i % 2 === 0);
      if (!isFunc[i][6]) setFunc(i, 6, i % 2 === 0);
    }

    // Reserve format info areas + dark module
    for (let i = 0; i <= 8; i++) {
      if (!isFunc[8][i]) setFunc(8, i, false);
      if (!isFunc[i][8]) setFunc(i, 8, false);
    }
    for (let i = size - 8; i < size; i++) {
      setFunc(8, i, false);
      setFunc(i, 8, false);
    }
    setFunc(size - 8, 8, true);

    // Place data + ECC bits in standard upward/downward zigzag columns
    let bitIdx = 0;
    const totalBits = full.length * 8;
    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      const upward = ((right + 1) & 2) === 0;
      for (let step = 0; step < size; step++) {
        const r = upward ? size - 1 - step : step;
        for (let dx = 0; dx < 2; dx++) {
          const c = right - dx;
          if (isFunc[r][c]) continue;
          let dark = 0;
          if (bitIdx < totalBits) {
            dark = (full[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1;
            bitIdx++;
          }
          // Apply Mask 0 ((r + c) % 2 === 0) for uniform balance
          if ((r + c) % 2 === 0) dark ^= 1;
          mat[r][c] = dark;
        }
      }
    }

    // Write format info for ECC-L + Mask 0
    const fmt = formatBits(0);
    const fmtBit = (idx) => ((fmt >> idx) & 1) === 1;
    const coords1 = [
      [8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8],
      [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8],
    ];
    for (let i = 0; i < 15; i++) {
      const [r, c] = coords1[i];
      mat[r][c] = fmtBit(14 - i) ? 1 : 0;
    }
    for (let i = 0; i < 8; i++) {
      mat[8][size - 1 - i] = fmtBit(i) ? 1 : 0;
    }
    for (let i = 0; i < 7; i++) {
      mat[size - 7 + i][8] = fmtBit(14 - i) ? 1 : 0;
    }

    return mat;
  }

  function createSvgElement(text, pixelSize = 180) {
    const ns = "http://www.w3.org/2000/svg";
    const mat = buildQrMatrix(text);
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("width", String(pixelSize));
    svg.setAttribute("height", String(pixelSize));
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `QR code for ${text}`);

    if (!mat) {
      svg.setAttribute("viewBox", "0 0 100 100");
      return svg;
    }

    const quiet = 3;
    const total = mat.length + quiet * 2;
    svg.setAttribute("viewBox", `0 0 ${total} ${total}`);

    const bg = document.createElementNS(ns, "rect");
    bg.setAttribute("width", String(total));
    bg.setAttribute("height", String(total));
    bg.setAttribute("fill", "#ffffff");
    bg.setAttribute("rx", "2");
    svg.appendChild(bg);

    const pathParts = [];
    for (let r = 0; r < mat.length; r++) {
      for (let c = 0; c < mat.length; c++) {
        if (mat[r][c]) {
          pathParts.push(`M${c + quiet},${r + quiet}h1v1h-1z`);
        }
      }
    }
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", pathParts.join(""));
    path.setAttribute("fill", "#0b1120");
    svg.appendChild(path);
    return svg;
  }

  window.SniffQR = { buildQrMatrix, createSvgElement };
})();
