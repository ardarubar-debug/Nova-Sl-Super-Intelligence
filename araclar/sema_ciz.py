"""SÜPERZEKA yapı şemasını çizer: python araclar/sema_ciz.py -> superzeka_semasi.png"""
import math
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle

fig, ax = plt.subplots(figsize=(11, 16), dpi=150); ax.set_xlim(-0.2, 11.3); ax.set_ylim(0, 16); ax.axis("off")
fig.patch.set_facecolor("#0f1420")
B, A = "white", "#c9d6f0"

def kutu(x, y, w, h, renk, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.3", fc=renk, ec=B, lw=1.6, ls=ls))
def ok(x1, y1, x2, y2, renk="#9fb3d9", iki=False):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="<|-|>" if iki else "-|>", color=renk, lw=2, mutation_scale=18))

ax.text(5.5, 15.5, "SÜPERZEKA · TEK YAPI", ha="center", fontsize=20, weight="bold", color=B)
ax.text(5.5, 15.1, "motor paketi içinde: odacık (izole) · çark (lokal AI) · motor · hafıza", ha="center", fontsize=10, color="#9fb3d9")

# motor kabuğu (tek yapı)
kutu(0.4, 1.9, 10.2, 12.8, "#141b2b", ls="--")
ax.text(0.7, 14.35, "motor/  (tek paket)", fontsize=10, color="#9fb3d9")

# ODACIK
kutu(1.2, 9.6, 8.6, 4.6, "#2a1f4a")
ax.text(1.5, 13.8, "ODACIK  ·  izole alt süreç", fontsize=12, weight="bold", color=B)
ax.text(1.5, 13.1, "motoru göremez\nsadece JSON alır/verir", fontsize=8.5, color="#c4b5fd")
cx, cy, r = 5.7, 11.75, 1.6
for i in range(12):
    a = math.pi / 2 - i * 2 * math.pi / 12
    x, y = cx + r * math.cos(a), cy + r * math.sin(a)
    ax.plot([cx, x], [cy, y], color="#7c6bd6", lw=1.2, zorder=1)
    ax.add_patch(Circle((x, y), 0.37, fc="#1d4ed8", ec=B, lw=1.2, zorder=2))
    ax.text(x, y, f"H{i + 1}", ha="center", va="center", fontsize=9, weight="bold", color=B, zorder=3)
ax.add_patch(Circle((cx, cy), 0.75, fc="#b45309", ec=B, lw=1.6, zorder=2))
ax.text(cx, cy + 0.12, "ŞEF", ha="center", va="center", fontsize=13, weight="bold", color=B, zorder=3)
ax.text(cx, cy - 0.25, "araştır · böl\nsırala · değerlendir", ha="center", va="center", fontsize=6.5, color="#fde9d0", zorder=3)
ax.text(8.25, 10.0, "her slota istediğin\nmodel (API) atanır\nhavariler aynı anda çözer", fontsize=8.5, color=A, ha="center")

# ÇARK
ok(5.2, 8.7, 5.2, 9.6); ok(5.8, 9.6, 5.8, 8.7)
ax.text(1.3, 9.05, "② rapor  ·  ④ tamamlama raporu", fontsize=8.5, color=A); ax.text(6.0, 9.05, "① sıralı kuyruk: 12 görev + çözüm  ·  ③ eksikler", fontsize=8.5, color=A)
kutu(2.4, 7.0, 5.6, 1.7, "#b45309")
ax.text(5.2, 8.1, "ÇARK  ·  LOKAL AI", ha="center", fontsize=14, weight="bold", color=B)
ax.text(5.2, 7.45, "kuyruğu motorla TEK TEK yapar\nmotoru yöneten tek parça", ha="center", fontsize=8.5, color="#fde9d0")
kutu(8.6, 7.1, 1.8, 1.5, "#6d28d9")
ax.text(9.5, 8.05, "HAFIZA", ha="center", fontsize=10, weight="bold", color=B)
ax.text(9.5, 7.5, "SQLite", ha="center", fontsize=8, color="#e8ecf5")
ok(8.0, 7.85, 8.6, 7.85, iki=True)

# MOTOR
ok(5.5, 7.0, 5.5, 6.25)
ax.text(5.7, 6.5, "plan (kapalı JSON şeması, doğrulama)", fontsize=8.5, color=A)
kutu(1.2, 2.5, 8.6, 3.7, "#166534")
ax.text(5.5, 5.75, "MOTOR", ha="center", fontsize=15, weight="bold", color=B)
kutu(3.4, 3.0, 4.2, 2.2, "#14532d")
ax.text(5.5, 4.75, "ÇEKİRDEK", ha="center", fontsize=11, weight="bold", color=B)
ax.text(5.5, 3.75, "33 düğüm · paralel DAG · eklentiler\nkapı (makine koruması) · sandbox\nyol hapsi · denetim günlüğü", ha="center", fontsize=8.3, color="#dcfce7")
ax.text(1.5, 2.75, "Linux ✓   sırada: macOS · Windows · Android · iOS", fontsize=8, color=A)

# CİHAZ
kutu(4.1, 0.2, 2.8, 0.9, "#334155")
ax.text(5.5, 0.65, "CİHAZ / KULLANICI", ha="center", va="center", fontsize=10, weight="bold", color=B)
ax.plot([6.9, 10.85, 10.85], [0.65, 0.65, 11.9], color="#fbbf24", lw=2); ok(10.85, 11.9, 9.8, 11.9, "#fbbf24")
ax.text(10.95, 6.0, "prompt → ŞEF", rotation=90, fontsize=9, color="#fbbf24", va="center")
ax.plot([1.2, 0.15, 0.15, 4.1], [12.6, 12.6, 0.5, 0.5], color="#34d399", lw=2); ok(0.15, 0.5, 4.1, 0.5, "#34d399")
ax.text(0.4, 6.0, "ŞEF → geri bildirim", rotation=90, fontsize=9, color="#34d399", va="center")
plt.savefig("superzeka_semasi.png", facecolor=fig.get_facecolor(), bbox_inches="tight")
