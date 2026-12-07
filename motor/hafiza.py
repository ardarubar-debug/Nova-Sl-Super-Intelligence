"""Hafıza: her isteği, görev grafiğini ve sonuçları SQLite'a yazar; benzer geçmiş işleri geri çağırır."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time


class Hafiza:
    def __init__(self, yol: str = "hafiza.db"):
        os.makedirs(os.path.dirname(os.path.abspath(yol)), exist_ok=True)
        self.kilit = threading.Lock()
        self.db = sqlite3.connect(yol, check_same_thread=False, timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS is_kaydi(id INTEGER PRIMARY KEY, zaman REAL, istek TEXT, "
                        "plan TEXT, sonuc TEXT, durum TEXT)")
        try:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS is_ara USING fts5(istek, ozet, content='')")
            self.fts = True
        except sqlite3.OperationalError:      # FTS5 olmayan SQLite: arama basit LIKE ile
            self.fts = False
        self.db.commit()

    def kaydet(self, istek: str, plan: dict, sonuc: dict, durum: str) -> int:
        with self.kilit:
            return self._kaydet(istek, plan, sonuc, durum)

    def _kaydet(self, istek, plan, sonuc, durum):
        cur = self.db.execute("INSERT INTO is_kaydi(zaman,istek,plan,sonuc,durum) VALUES(?,?,?,?,?)",
                              (time.time(), istek, json.dumps(plan, ensure_ascii=False),
                               json.dumps(sonuc, ensure_ascii=False, default=str)[:20000], durum))
        ozet = " ".join(f"{g.get('yetenek', '')}:{str(g.get('istem', ''))[:80]}" for g in plan.get("gorevler", []))
        if self.fts:
            self.db.execute("INSERT INTO is_ara(rowid, istek, ozet) VALUES(?,?,?)", (cur.lastrowid, istek, ozet))
        self.db.commit()
        return cur.lastrowid

    def benzer(self, istek: str, n: int = 2) -> list[dict]:
        kelimeler = [k for k in "".join(c if c.isalnum() else " " for c in istek).split() if len(k) > 2]
        if not kelimeler:
            return []
        with self.kilit:
            if self.fts:
                sorgu = " OR ".join(f'"{k}"' for k in kelimeler[:12])
                satirlar = self.db.execute(
                    "SELECT k.istek, k.plan FROM is_ara a JOIN is_kaydi k ON k.id=a.rowid "
                    "WHERE is_ara MATCH ? AND k.durum='basarili' ORDER BY rank LIMIT ?", (sorgu, n)).fetchall()
            else:
                satirlar = self.db.execute("SELECT istek, plan FROM is_kaydi WHERE durum='basarili' AND istek LIKE ? "
                                           "ORDER BY id DESC LIMIT ?", (f"%{kelimeler[0]}%", n)).fetchall()
        return [{"istek": i, "plan": json.loads(p)} for i, p in satirlar]
