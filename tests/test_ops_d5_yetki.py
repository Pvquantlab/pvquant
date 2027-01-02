"""16.12.2026 — D5 SQL'in pvq_ops yetki sınırı (statik sözleşme): d5.sql yalnız rol dosyasında SELECT verilen tablolara dokunur;
FORCE RLS'li tablolar ops politikası taşır. §33 bulgusu: konformal_qhat `plants` okuyordu → en az yetkiyle yeniden yazıldı."""
from __future__ import annotations

import re
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
SISTEM = {"pg_policies", "alembic_version", "now", "unnest", "jsonb_each", "jsonb_each_text", "LATERAL"}   # JOIN LATERAL anahtar sözcüğü tablo değil


def _tablolar(sql: str) -> set[str]:
    return {t for t in re.findall(r"\b(?:FROM|JOIN)\s+([a-z_]+)", sql, flags=re.I)} - SISTEM


def _rol_grants(rol: str) -> set[str]:
    out: set[str] = set()
    for m in re.finditer(r"GRANT SELECT(?:\s*\([^)]*\))?\s+ON\s+([a-z_,\s]+?)\s+TO pvq_ops", rol, flags=re.I):
        out |= {x.strip() for x in m.group(1).split(",") if x.strip()}
    return out


def test_d5_sql_yalniz_ops_yetkili_tablolar():
    d5 = KOK.joinpath("ops/kontrol/d5.sql").read_text(encoding="utf-8")
    rol = KOK.joinpath("ops/sql/pvq_ops_rol.sql").read_text(encoding="utf-8")
    kullanilan = _tablolar(d5); verilen = _rol_grants(rol)
    assert kullanilan <= verilen, f"yetkisiz tablo: {sorted(kullanilan - verilen)}"
    assert "plants" not in kullanilan                                   # §33: santral adı/kapasite için plants okunmaz
    assert "konformal_ayar" in verilen and "GRANT SELECT (plant_id, q_hat_json, aktif, hesap_zamani) ON konformal_ayar" in rol   # sütun düzeyi


def test_rls_tablolari_ops_politikasi_tasir():
    rol = KOK.joinpath("ops/sql/pvq_ops_rol.sql").read_text(encoding="utf-8")
    for t in ("mod_c_aktivasyon", "forecast_runs", "ml_models", "konformal_ayar"):
        assert re.search(rf"CREATE POLICY p_{t}_ops ON {t} FOR SELECT TO pvq_ops USING \((true|aktif)\)", rol), t
    assert "USING (aktif)" in rol and "DROP POLICY IF EXISTS p_konformal_ayar_ops" in rol   # dar politika + belgeli geri dönüş
    assert "BYPASSRLS" in rol and "NOBYPASSRLS" in rol
