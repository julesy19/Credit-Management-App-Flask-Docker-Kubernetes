import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from decimal import Decimal

from app import Transaction  # ton modèle

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ✅ SQLite dans instance/
SQLITE_PATH = os.path.join(BASE_DIR, "instance", "app.db")
SQLITE_URI = "sqlite:///" + SQLITE_PATH.replace("\\", "/")

# ✅ MySQL destination
MYSQL_URI  = "mysql+pymysql://suivi_user:2211@localhost/suivi_depenses?charset=utf8mb4"

def main():
    print("SQLite file =", SQLITE_PATH)

    # Source SQLite
    sqlite_engine = create_engine(SQLITE_URI)
    SrcSession = sessionmaker(bind=sqlite_engine)
    s_src = SrcSession()

    # Destination MySQL
    mysql_engine = create_engine(MYSQL_URI)
    DstSession = sessionmaker(bind=mysql_engine)
    s_dst = DstSession()

    # Créer la table sur MySQL
    Transaction.metadata.create_all(mysql_engine)

    # Vérifier tables SQLite
    with sqlite_engine.connect() as con:
        tables = con.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    print("Tables SQLite:", tables)

    # Lire les lignes
    src_rows = s_src.query(Transaction).order_by(Transaction.id.asc()).all()
    print("Lignes SQLite:", len(src_rows))

    inserted = 0
    for r in src_rows:
        # évite doublons si tu relances
        exists = s_dst.query(Transaction).filter(Transaction.id == r.id).first()
        if exists:
            continue

        new = Transaction(
            id=r.id,  # garde les mêmes IDs
            tdate=r.tdate,
            ttype=r.ttype,
            amount=r.amount if isinstance(r.amount, Decimal) else Decimal(str(r.amount)),
            category=r.category,
            card=r.card,
            card_name=r.card_name,
            note=r.note,
            created_at=r.created_at if r.created_at else datetime.utcnow(),
        )
        s_dst.add(new)
        inserted += 1

    s_dst.commit()
    print("✅ Insérées dans MySQL:", inserted)
    print("✅ Migration terminée.")

if __name__ == "__main__":
    main()
