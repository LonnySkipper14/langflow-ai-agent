import os, re
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
url = os.environ.get("DATABASE_URL", "")
url = re.sub(r"[?&]pgbouncer=true", "", url, flags=re.IGNORECASE)
url = re.sub(r":6543/", ":5432/", url)
if url.startswith("postgres://"):
    url = url.replace("postgres://", "postgresql+psycopg2://", 1)
elif url.startswith("postgresql://") and "+psycopg2" not in url:
    url = url.replace("postgresql://", "postgresql+psycopg2://", 1)

engine = create_engine(url)
with engine.connect() as conn:
    total      = conn.execute(text("SELECT COUNT(*) FROM public.destinations")).scalar()
    total_cat  = conn.execute(text("SELECT COUNT(*) FROM public.destination_categories")).scalar()
    by_prov    = conn.execute(text("""
        SELECT province, COUNT(*) as cnt
        FROM public.destinations
        GROUP BY province ORDER BY cnt DESC LIMIT 5
    """)).fetchall()
    by_cat     = conn.execute(text("""
        SELECT category, COUNT(*) as cnt
        FROM public.destination_categories
        GROUP BY category ORDER BY cnt DESC
    """)).fetchall()
    sample     = conn.execute(text("""
        SELECT d.destination_id, d.destination_name, d.province, c.category, d.popularity
        FROM public.destinations d
        LEFT JOIN public.destination_categories c ON d.destination_id = c.destination_id
        ORDER BY d.destination_id LIMIT 5
    """)).fetchall()

print(f"Total destinations       : {total}")
print(f"Total destination_categories : {total_cat}")
print()
print("--- TOP 5 PROVINSI ---")
for row in by_prov:
    print(f"  {str(row[0]):<30} {row[1]}")
print()
print("--- DISTRIBUSI KATEGORI ---")
for row in by_cat:
    print(f"  {str(row[0]):<15} {row[1]}")
print()
print("--- SAMPLE DATA (5 baris pertama) ---")
print(f"{'ID':<6} {'Nama':<30} {'Provinsi':<22} {'Kategori':<12} Popularitas")
print("-" * 88)
for row in sample:
    print(f"{str(row[0]):<6} {str(row[1]):<30} {str(row[2]):<22} {str(row[3]):<12} {row[4]}")
