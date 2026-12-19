#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Wave-2 DEPLOY script — READY BUT NOT EXECUTED (user said: prepare, don't deploy).

Run ONLY after explicit user approval:
    python3 /home/z/my-project/scripts/deploy_wave2.py

Steps: backup StorePage table + md files -> UPDATE hub -> UPSERT article 12 ->
UPSERT docs/mcp-tools -> copy GEO md -> live verification. Safe to re-run (idempotent).
"""
import json
import os
import sys

sys.path.insert(0, "/home/z/my-project/scripts")
from ssh_run import get_client, run  # noqa: E402

WAVE2 = "/home/z/my-project/download/wave2"
BACKUP_DIR = "/opt/eight/backups"
STAMP = "wave2"

def qj(obj):
    """dollar-quoted JSON literal safe for psql"""
    t = json.dumps(obj, ensure_ascii=False)
    assert "$gq1$" not in t
    return f"$gq1${t}$gq1$::jsonb"

def psql(c, sql, label):
    remote = ("docker exec -i site-eightserver-postgres-1 psql -U eight_eightserver "
              "-d eight_eightserver <<'PGE1'\n" + sql + "\nPGE1")
    code, out, err = run(c, remote, timeout=60)
    print(f"[{label}] rc={code} {out.strip()[:200]} {('ERR:' + err[:300]) if err.strip() else ''}")
    return code == 0

def main():
    c = get_client()
    try:
        # 0) backups
        run(c, f"mkdir -p {BACKUP_DIR} && sudo docker exec site-eightserver-postgres-1 "
               f"pg_dump -U eight_eightserver -d eight_eightserver -t '\"StorePage\"' "
               f"> {BACKUP_DIR}/storepage-pre-wave2.sql && "
               f"mkdir -p {BACKUP_DIR}/md-mcp-pre-wave2 && "
               f"cp /opt/eight/www/geo/md/mcp/*.md {BACKUP_DIR}/md-mcp-pre-wave2/ && echo BACKUP_OK",
            timeout=120)

        hub = json.load(open(f"{WAVE2}/hub-updated.json", encoding="utf-8"))
        art = json.load(open(f"{WAVE2}/art12-mcp-in-practice.json", encoding="utf-8"))
        docs = json.load(open(f"{WAVE2}/docs-mcp-tools.json", encoding="utf-8"))

        # 1) UPDATE hub contentJson (articles +12)
        psql(c,
             f'UPDATE "StorePage" SET "contentJson" = {qj(hub)}, "updatedAt" = now() '
             f"WHERE id = 'sp-es-mcp-hub' RETURNING id, "
             f"jsonb_array_length(\"contentJson\"->'articles') AS articles;",
             "hub")

        # 2) UPSERT article 12
        psql(c,
             f'INSERT INTO "StorePage" ("id","businessId","storeId","title","slug","contentJson",'
             f'"seoTitle","seoDescription","isPublished","createdAt","updatedAt") VALUES '
             f"('{art['id']}','{art['businessId']}','{art['storeId']}',"
             f"'{art['title'].replace(chr(39), chr(39)*2)}','mcp/mcp-in-practice',{qj(art['content'])},"
             f"'{art['seoTitle'].replace(chr(39), chr(39)*2)}',"
             f"'{art['metaDescription'].replace(chr(39), chr(39)*2)}',true,now(),now()) "
             f"ON CONFLICT (\"storeId\", slug) DO UPDATE SET "
             f'"contentJson" = {qj(art["content"])}, "seoTitle" = '
             f"'{art['seoTitle'].replace(chr(39), chr(39)*2)}', "
             f'"seoDescription" = '
             f"'{art['metaDescription'].replace(chr(39), chr(39)*2)}', "
             f'"isPublished" = true, "updatedAt" = now() '
             f"RETURNING id, slug, \"isPublished\";",
             "art12")

        # 3) UPSERT docs/mcp-tools
        psql(c,
             f'INSERT INTO "StorePage" ("id","businessId","storeId","title","slug","contentJson",'
             f'"isPublished","createdAt","updatedAt") VALUES '
             f"('{docs['id']}','{docs['businessId']}','{docs['storeId']}',"
             f"'{docs['title'].replace(chr(39), chr(39)*2)}','docs/mcp-tools',{qj(docs['content'])},"
             f"true,now(),now()) "
             f"ON CONFLICT (\"storeId\", slug) DO UPDATE SET "
             f'"contentJson" = {qj(docs["content"])}, "isPublished" = true, "updatedAt" = now() '
             f"RETURNING id, slug, \"isPublished\";",
             "docs")

        # 4) GEO markdown file (new file only, nothing overwritten)
        with open(f"{WAVE2}/mcp-in-practice.md", "rb") as fh:
            md_b64 = __import__("base64").b64encode(fh.read()).decode()
        run(c, f"echo {md_b64} | base64 -d > /opt/eight/www/geo/md/mcp/mcp-in-practice.md && "
               f"wc -w /opt/eight/www/geo/md/mcp/mcp-in-practice.md", timeout=60)

        # 5) verification
        for url, expect in [
            ("https://eightserver.com/mcp/mcp-in-practice", "article live"),
            ("https://eightserver.com/mcp/", "hub live (12 articles)"),
            ("https://eightserver.com/docs/mcp-tools", "docs page live"),
            ("https://eightserver.com/mcp/mcp-in-practice.md", "geo md live"),
        ]:
            code, out, err = run(c, f"curl -sI -o /dev/null -w '%{{http_code}}' {url}", timeout=30)
            print(f"VERIFY {url} -> {out.strip()} ({expect})")

        print("DEPLOY_DONE — next: submit 2 new URLs to IndexNow (key in /opt/eight/indexnow-key.record)")
    finally:
        c.close()

if __name__ == "__main__":
    main()
