/*
 * Adapted from LCD-bitmap-IDE commit 1ebb0a322194c1bd742213be700730f796cca388.
 * src/renderer/utils/render.ts and src/renderer/components/LCDCanvas.tsx.
 * Copyright (c) 2026 Vlad Myahlov. See LCD-bitmap-IDE.LICENSE.
 */

export function createFrameBuffer(width = 128, height = 64) {
  return Array.from({ length: height }, () => Array.from({ length: width }, () => false));
}

export function setPixel(frameBuffer, x, y, value = true) {
  if (y < 0 || y >= frameBuffer.length || x < 0 || x >= frameBuffer[y].length) return;
  frameBuffer[y][x] = value;
}

export function unpackBytesToFrameBuffer(bytes, width = 128, height = 64) {
  const frameBuffer = createFrameBuffer(width, height);
  const pages = Math.ceil(height / 8);
  for (let page = 0; page < pages; page += 1) {
    for (let x = 0; x < width; x += 1) {
      const byte = bytes[page * width + x] ?? 0;
      for (let bit = 0; bit < 8; bit += 1) {
        setPixel(frameBuffer, x, page * 8 + bit, (byte & (1 << bit)) !== 0);
      }
    }
  }
  return frameBuffer;
}

export function paintLcd(canvas, frameBuffer, active = '#233524', inactive = '#b7cc8b') {
  const ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = inactive;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = active;
  for (let y = 0; y < frameBuffer.length; y += 1) {
    for (let x = 0; x < frameBuffer[y].length; x += 1) {
      if (frameBuffer[y][x]) ctx.fillRect(x, y, 1, 1);
    }
  }
}
