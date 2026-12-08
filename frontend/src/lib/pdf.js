// The agreement as a PDF file, made in the browser from what is on screen (nothing is
// uploaded). html2canvas draws the page; each A4 slice goes into the PDF as a JPEG.

const A4 = { w: 595, h: 842, margin: 28 };

const bytes = (text) => Uint8Array.from(text, (c) => c.charCodeAt(0) & 255);

function build(pages) {
  const chunks = [];
  const offsets = [];
  let size = 0;
  const push = (data) => { const b = typeof data === "string" ? bytes(data) : data; chunks.push(b); size += b.length; };
  const object = (id, head, stream) => {
    offsets[id] = size;
    push(`${id} 0 obj\n${head}\n`);
    if (stream) { push("stream\n"); push(stream); push("\nendstream\n"); }
    push("endobj\n");
  };
  const n = pages.length;
  push("%PDF-1.4\n");
  object(1, "<< /Type /Catalog /Pages 2 0 R >>");
  object(2, `<< /Type /Pages /Count ${n} /Kids [${pages.map((_, i) => `${3 + i * 3} 0 R`).join(" ")}] >>`);
  pages.forEach((p, i) => {
    const id = 3 + i * 3;
    const w = A4.w - 2 * A4.margin;
    const h = (p.height / p.width) * w;
    object(id, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${A4.w} ${A4.h}] /Contents ${id + 1} 0 R /Resources << /XObject << /Im ${id + 2} 0 R >> >> >>`);
    const draw = `q ${w} 0 0 ${h.toFixed(2)} ${A4.margin} ${(A4.h - A4.margin - h).toFixed(2)} cm /Im Do Q`;
    object(id + 1, `<< /Length ${draw.length} >>`, draw);
    object(id + 2, `<< /Type /XObject /Subtype /Image /Width ${p.width} /Height ${p.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${p.jpeg.length} >>`, p.jpeg);
  });
  const total = 3 + n * 3;
  const xref = size;
  push(`xref\n0 ${total}\n0000000000 65535 f \n`);
  for (let id = 1; id < total; id += 1) push(`${String(offsets[id]).padStart(10, "0")} 00000 n \n`);
  push(`trailer\n<< /Size ${total} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`);
  return new Blob(chunks, { type: "application/pdf" });
}

/** Draw `node` and return it as a PDF Blob, split over as many A4 pages as it needs. */
export async function nodeToPdf(node) {
  const { default: html2canvas } = await import("html2canvas");
  // Fonts must be ready before drawing, or the text is measured with fallback letter widths.
  await document.fonts.ready;
  await new Promise((ok) => setTimeout(ok, 150));
  const canvas = await html2canvas(node, {
    scale: 2, backgroundColor: "#ffffff", logging: false, width: node.offsetWidth, windowWidth: node.offsetWidth,
    scrollX: 0, scrollY: 0,
    onclone: (doc) => {
      // Draw the sheet in normal flow (it sits offscreen on the live page), and keep the browser's own
      // spacing so html2canvas doesn't place Hindi and Bengali letters one by one.
      doc.querySelectorAll("[data-pdf-wrap]").forEach((el) => { el.style.cssText = "position:static;width:794px"; });
      const css = doc.createElement("style");
      css.textContent = "*{letter-spacing:normal !important;word-spacing:normal !important;text-rendering:auto !important;font-kerning:normal}";
      doc.head.appendChild(css);
    },
  });
  const usable = A4.w - 2 * A4.margin;
  const slice = Math.floor(((A4.h - 2 * A4.margin) / usable) * canvas.width);
  const pages = [];
  for (let y = 0; y < canvas.height; y += slice) {
    const h = Math.min(slice, canvas.height - y);
    const part = document.createElement("canvas");
    part.width = canvas.width;
    part.height = h;
    const ctx = part.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, part.width, h);
    ctx.drawImage(canvas, 0, y, canvas.width, h, 0, 0, canvas.width, h);
    const b64 = part.toDataURL("image/jpeg", 0.92).split(",")[1];
    pages.push({ width: part.width, height: h, jpeg: Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)) });
  }
  return build(pages);
}
