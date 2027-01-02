/** T5-I test yardımcısı: GERÇEK .tsx bileşenini Node'da (tarayıcı ve jsdom olmadan) sunucu tarafında çizebilmek için yükleyici.
 *  (1) uzantısız göreli içe aktarmalara sırayla `.ts`, `.tsx` dener (ts-cozucu.mjs kuralının .tsx'li hâli);
 *  (2) .tsx dosyasını projenin KENDİ derleyicisiyle (Vite'ın getirdiği dönüştürücü; yeni bağımlılık yok) JS'e çevirir. Ürün kodu değişmez. */
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

export async function resolve(spec, ctx, next) {
  try { return await next(spec, ctx); }
  catch (e) {
    if (e && e.code === "ERR_MODULE_NOT_FOUND" && (spec.startsWith("./") || spec.startsWith("../")) && !/\.[a-z]+$/i.test(spec)) {
      try { return await next(spec + ".ts", ctx); } catch { return next(spec + ".tsx", ctx); }
    }
    throw e;
  }
}

let donustur;
export async function load(url, ctx, next) {
  if (!url.endsWith(".tsx")) return next(url, ctx);
  donustur ??= (await import("vite")).transformWithOxc;
  const yol = fileURLToPath(url);
  const r = await donustur(await readFile(yol, "utf8"), yol, { jsx: { runtime: "automatic" } });
  return { format: "module", source: r.code, shortCircuit: true };
}
