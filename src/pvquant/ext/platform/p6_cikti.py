"""P6 V2 — ortak belge çıktısı (6.3, 6.4): aynı içerikten JSON, XLSX ve PDF. XLSX'te gizli sayfa, tanımlı ad ya da not yoktur; yalnız verilen satırlar yazılır.
PDF, depoda zaten bulunan weasyprint ile üretilir; Türkçe karakterler ve uzun tablolar sayfa taşmadan bölünür."""
from __future__ import annotations

import html
import io
from datetime import datetime


def xlsx(sayfalar: list[dict], baslik: str) -> bytes:
    """sayfalar: [{"ad", "ust": [satır metinleri], "basliklar": [...], "satirlar": [[...]]}]. Sayılar sayı, metinler metin olarak yazılır; boş değer boş hücredir."""
    import xlsxwriter
    tampon = io.BytesIO()
    wb = xlsxwriter.Workbook(tampon, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
    wb.set_properties({"title": baslik, "created": datetime(2000, 1, 1)})
    kalin = wb.add_format({"bold": True}); para = wb.add_format({"num_format": "#,##0.00"})
    for s in sayfalar:
        ws = wb.add_worksheet(s["ad"][:31])
        i = 0
        for hat in s.get("ust") or []:
            ws.write_string(i, 0, str(hat), kalin if i == 0 else None); i += 1
        if s.get("basliklar"):
            i += 1 if i else 0
            for j, b in enumerate(s["basliklar"]):
                ws.write_string(i, j, str(b), kalin)
            i += 1
        for r in s.get("satirlar") or []:
            for j, v in enumerate(r):
                if v is None or v == "":
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    ws.write_number(i, j, float(v), para)
                else:
                    ws.write_string(i, j, str(v))
            i += 1
        ws.set_column(0, 0, 34); ws.set_column(1, 12, 18)
    wb.close()
    return tampon.getvalue()


def pdf(baslik: str, ust: list[str], bolumler: list[dict], alt: list[str] | None = None) -> bytes:
    """bolumler: [{"baslik", "paragraflar": [...], "basliklar": [...], "satirlar": [[...]]}]. Bütün metinler kaçışlanır (içerik HTML olarak yorumlanmaz)."""
    import weasyprint
    k = html.escape
    p = ["<html><head><meta charset='utf-8'><style>@page{size:A4;margin:18mm 15mm}body{font-family:'DejaVu Sans',sans-serif;font-size:9.5pt;color:#111}"
         "h1{font-size:14pt;margin:0 0 4pt}h2{font-size:11pt;margin:12pt 0 4pt}p{margin:2pt 0}table{border-collapse:collapse;width:100%;margin:4pt 0}"
         "th,td{border:0.4pt solid #888;padding:2.5pt 4pt;text-align:left;vertical-align:top;word-break:break-word}thead{display:table-header-group}tr{page-break-inside:avoid}"
         ".ust{color:#333}.alt{margin-top:10pt;font-size:8pt;color:#444}</style></head><body>", f"<h1>{k(baslik)}</h1>"]
    p += [f"<p class='ust'>{k(str(h))}</p>" for h in ust]
    for b in bolumler:
        p.append(f"<h2>{k(b['baslik'])}</h2>")
        p += [f"<p>{k(str(x))}</p>" for x in b.get("paragraflar") or []]
        if b.get("basliklar"):
            p.append("<table><thead><tr>" + "".join(f"<th>{k(str(x))}</th>" for x in b["basliklar"]) + "</tr></thead><tbody>")
            for r in b.get("satirlar") or []:
                p.append("<tr>" + "".join(f"<td>{k('' if x is None else str(x))}</td>" for x in r) + "</tr>")
            p.append("</tbody></table>")
    p += [f"<p class='alt'>{k(str(h))}</p>" for h in alt or []]
    p.append("</body></html>")
    return weasyprint.HTML(string="".join(p)).write_pdf()
