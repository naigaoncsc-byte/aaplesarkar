"""One-off Mongo -> MySQL SQL dump generator for SHREE SAMARTH CRM.

Reads every collection in DB_NAME and emits a single .sql file with
CREATE TABLE (columns = union of top-level keys, nested = JSON string)
and INSERT statements. Compatible with MySQL 5.7+ / 8.x / MariaDB 10.3+.
"""
import json, os, re, sys
from datetime import datetime, date
from pymongo import MongoClient

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME   = os.environ.get("DB_NAME", "shreesamarth_crm")
OUT_PATH  = sys.argv[1] if len(sys.argv) > 1 else "/app/db_backup/shreesamarth_crm.sql"

client = MongoClient(MONGO_URL)
db = client[DB_NAME]

def esc(v):
    if v is None: return "NULL"
    if isinstance(v, bool): return "1" if v else "0"
    if isinstance(v, (int, float)): return str(v)
    if isinstance(v, (datetime, date)): v = v.isoformat()
    if isinstance(v, (dict, list)):
        v = json.dumps(v, default=str, ensure_ascii=False)
    s = str(v).replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")
    return "'" + s + "'"

def col_type(values):
    seen = {type(v) for v in values if v is not None}
    if seen == {bool}: return "TINYINT(1)"
    if seen <= {int}: return "BIGINT"
    if seen <= {int, float} and float in seen: return "DOUBLE"
    if seen == {int, bool}: return "TINYINT(1)"
    # dates as strings, text otherwise
    return "TEXT"

def clean_col(name):
    # MySQL identifier: replace non-alnum with _
    return re.sub(r"\W+", "_", name).strip("_") or "col"

collections = sorted(db.list_collection_names())
print(f"Found {len(collections)} collections: {collections}")

with open(OUT_PATH, "w", encoding="utf-8") as f:
    f.write("-- SHREE SAMARTH CONSULTANCY — MongoDB export as SQL\n")
    f.write(f"-- Generated: {datetime.utcnow().isoformat()}Z  •  Source DB: {DB_NAME}\n")
    f.write("-- Compatible with MySQL 5.7+ / 8.x / MariaDB 10.3+\n")
    f.write("-- Nested objects/arrays are stored as JSON-encoded TEXT.\n")
    f.write("-- Passwords in `users` are bcrypt hashes.\n\n")
    f.write("SET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS=0;\n\n")

    for coll in collections:
        docs = list(db[coll].find({}))
        if not docs:
            f.write(f"-- (collection {coll} is empty, skipped)\n\n"); continue

        # Union of all top-level keys
        keys = []
        seen_keys = set()
        for d in docs:
            for k in d.keys():
                if k == "_id":  # keep our uuid `id` field, drop Mongo's ObjectId
                    continue
                if k not in seen_keys:
                    seen_keys.add(k); keys.append(k)

        # Sample values per column for type inference
        col_types = {k: col_type([d.get(k) for d in docs]) for k in keys}
        cols_sql = ["  `{}` {}".format(clean_col(k), col_types[k]) for k in keys]
        table = clean_col(coll)

        f.write(f"-- ---------- {coll} ({len(docs)} rows) ----------\n")
        f.write(f"DROP TABLE IF EXISTS `{table}`;\n")
        f.write(f"CREATE TABLE `{table}` (\n" + ",\n".join(cols_sql) + "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n\n")

        col_names_sql = ", ".join(f"`{clean_col(k)}`" for k in keys)
        for d in docs:
            vals = ", ".join(esc(d.get(k)) for k in keys)
            f.write(f"INSERT INTO `{table}` ({col_names_sql}) VALUES ({vals});\n")
        f.write("\n")

    f.write("SET FOREIGN_KEY_CHECKS=1;\n")

print(f"Wrote {OUT_PATH}")
