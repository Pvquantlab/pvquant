/** T4.4 test yardımcısı: GERÇEK src/api/client.ts modülünü Node'da (tür sıyırma) yükler.
 *  (1) uzantısız göreli içe aktarmalara `.ts` ekler (ts-cozucu.mjs ile aynı kural); (2) yalnız api/client.ts içinde Vite'ın derleme anında
 *  yerine koyduğu `import.meta.env.VITE_API_URL` ifadesini sabit "." yapar (gerçek ağ kipi; ürün kodunun başka hiçbir satırı değişmez). */
export async function resolve(spec, ctx, next) {
  try { return await next(spec, ctx); }
  catch (e) {
    if (e && e.code === "ERR_MODULE_NOT_FOUND" && (spec.startsWith("./") || spec.startsWith("../")) && !/\.[a-z]+$/i.test(spec)) return next(spec + ".ts", ctx);
    throw e;
  }
}
export async function load(url, ctx, next) {
  const s = await next(url, ctx);
  if (!url.endsWith("/src/api/client.ts")) return s;
  const kaynak = String(s.source);
  if (!kaynak.includes("import.meta.env.VITE_API_URL")) throw new Error("t4-4-yukleyici: VITE_API_URL ifadesi bulunamadı");
  return { ...s, source: kaynak.replaceAll("import.meta.env.VITE_API_URL", '"."') };
}
