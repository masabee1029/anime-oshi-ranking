#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作品ごとの「日本でどこで観られるか」を JustWatch から取って watch.json にためる。
build.py が書き出す titles_index.json の作品が対象。30 日以内に取ったものは飛ばす。
"""
import json, os, re, subprocess, time, datetime, hashlib, sys

HERE = os.path.dirname(os.path.abspath(__file__))
IDX = os.path.join(HERE, "titles_index.json")
OUT = os.path.join(HERE, "watch.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/126 Safari/537.36"
TODAY = datetime.date.today()
MAX_PER_RUN = 600
Q = """query($q:String!){popularTitles(country:JP,first:4,filter:{searchQuery:$q}){edges{node{objectType
content(country:JP,language:"ja"){title originalTitle originalReleaseYear}
offers(country:JP,platform:WEB){monetizationType standardWebURL package{clearName}}}}}}"""

def norm(t):
    return re.sub(r"[\s　:：・!！?？\-－~～「」『』()（）]", "", (t or "")).lower()
def strip_extra(t):
    t = re.sub(r"[【\[（(「『].*?[】\]）)」』]", " ", t or "")
    t = re.sub(r"(第\s*\d+\s*(期|章|クール|シーズン)|\d+(st|nd|rd|th)\s*Season|Season\s*\d+|全\s*\d+\s*章|劇場版)", " ", t)
    return t.strip(" 　")

def series_name(t):
    t = re.sub(r"^(新劇場版|劇場版|映画)\s*", "", t or "")
    t = re.sub(r"[「」【】『』]", "", t)
    m = re.split(r"[ 　’'。.\-－～~（(〈]|第|Season|SEASON|The Final|FINAL|THE FINAL|[ⅡⅢⅣ]|II|\d+(st|nd|rd|th)", t)
    base = (m[0] or "").strip()
    base = re.sub(r"\s*[0-9０-９]{1,2}$", "", base).strip()   # 「エッジランナーズ2」のような末尾の数字の続編（2026-11-07）
    if re.fullmatch(r"[\x00-\x7f]+", base) and len(base) < 4: return None   # THE / 86 など短い英数字は誤一致しやすい
    return base if len(base) >= 2 else None

def pkg_name(n):
    if n.startswith("Netflix"): return "Netflix"
    if n.startswith("Amazon Prime Video"): return "Prime Video"
    if n == "Amazon Video": return "Amazon"
    if "d Anime" in n or "dアニメ" in n: return "dアニメストア"
    if n.endswith("Amazon Channel"): return "Prime Video チャンネル"
    if n == "Disney Plus": return "Disney+"
    if n.startswith("Apple TV"): return "Apple TV"
    if n.startswith("Google Play"): return "Google Play"
    if "U-NEXT" in n or "U-Next" in n: return "U-NEXT"
    return n

def query(q):
    body = json.dumps({"query": Q, "variables": {"q": q}})
    for _ in range(3):
        r = subprocess.run(["curl", "-s", "-m", "30", "-H", "Content-Type: application/json", "-A", UA, "-d", body,
                            "https://apis.justwatch.com/graphql"], capture_output=True, text=True)
        try:
            d = json.loads(r.stdout)
            return d["data"]["popularTitles"]["edges"]
        except Exception:
            time.sleep(5)
    global NET_FAIL
    NET_FAIL = True   # 3 回とも答えが返らなかった（「見つからない」とは別。前回の記録を消さない）
    return []
NET_FAIL = False

def pick(edges, names, year):
    want = {norm(n) for n in names if n} | {norm(strip_extra(n)) for n in names if n}
    want.discard("")
    best = near = None
    for e in edges:
        c = e["node"]["content"]
        cand = {norm(c.get("title")), norm(c.get("originalTitle"))}
        y = c.get("originalReleaseYear")
        exact = bool(cand & want)
        yok = (not year) or (y and abs(int(y) - int(year)) <= 1)
        if exact and yok and (not year or (y and int(y) == int(year))): return e["node"]   # 年まで同じものを最優先（2026-11-10 SAKAMOTO DAYS が 2026 年の別エントリに結びついた）
        if exact and yok and near is None: near = e["node"]
        if exact and best is None: best = e["node"]
    if near: return near
    if best: return best
    # 完全一致が無ければ、年が合う先頭の結果を部分一致で採用
    for e in edges[:1]:
        c = e["node"]["content"]; y = c.get("originalReleaseYear")
        t = norm(c.get("title"))
        if year and y and abs(int(y) - int(year)) <= 1 and any(w and (w in t or t in w) for w in want):
            return e["node"]
    return None

idx = json.load(open(IDX, encoding="utf-8"))
cache = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
todo = []
FORCE = "--all" in sys.argv   # 毎月の配信ボタン確認では全作品を取り直す（2026-11-07）
ONLY = {a.split("=", 1)[1] for a in sys.argv if a.startswith("--key=")}   # --key=<key> で指定した作品だけ取り直す（2026-11-10）
# JustWatch で別作品（実写映画など）にしか結びつかない作品。空の記録にしてボタンを出さない（2026-11-09 Spider-Man → 実写映画）
# ブレス（2024 年の実写映画）・ひらやすみ（2025 年の実写ドラマ）= 2027 年のアニメが始まったらここから外す（2027-01-02）
NO_MATCH = {"Spider-Man", "アイドル", "ブレス", "ひらやすみ"}   # アイドル = 2023 年の MV（動画工房）。JustWatch の 2018 年の同名作品に結びつく（2026-12-16）
# 同じ名前の別の版があり、検索の順番しだいで結びつく先が変わる作品。JustWatch の年を固定する（2026-12-17 ドラえもんが 1979 年版に入れ替わった）
YEAR_FIX = {"ecea120417": 2005, "9882956e09": 2025}   # SAKAMOTO DAYS 第2期 → 2026 年の実写映画に結びつくのを防ぐ（2027-01-02）
# JustWatch 側の作品名が変わり、サイトの題名・別名と一致しなくなった作品（2027-01-02 俺だけレベルアップな件 → 「俺レベ2期」）
JW_ALIAS = {"a09e0504f0": ["俺レベ2期"]}
for it in idx:
    c = cache.get(it["key"])
    if ONLY and it["key"] not in ONLY: continue
    if c and not FORCE and not ONLY and (TODAY - datetime.date.fromisoformat(c["date"])).days < 30 and (c.get("jw_title") or c.get("series_tried")) and ("urls" in c or not c.get("jw_title")): continue
    todo.append(it)
print("titles", len(idx), "to fetch", len(todo[:MAX_PER_RUN]))
for n, it in enumerate(todo[:MAX_PER_RUN], 1):
    names = [it["title"]] + it.get("alts", []) + JW_ALIAS.get(it["key"], [])
    node = None
    NET_FAIL = False
    if it["title"] in NO_MATCH:
        cache[it["key"]] = {"date": TODAY.isoformat(), "flatrate": [], "free": [], "rent_buy": [], "series_tried": True, "urls": {}, "no_match": True}; continue
    for q in dict.fromkeys([strip_extra(it["title"]) or it["title"]] + [a for a in it.get("alts", []) if a][:1]):
        node = pick(query(q), names, YEAR_FIX.get(it["key"]) or it.get("year"))
        time.sleep(0.4)
        if node: break
    series = None
    if not node:
        # 続編・劇場版はシリーズ名で探し直す（JustWatch はシーズンを 1 作品にまとめているため）
        seq = re.sub(r"\s*[0-9０-９]{1,2}$", "", strip_extra(it["title"]) or it["title"]).strip()
        # シリーズ名で探し、無ければ末尾の数字を外した名前（「サイバーパンク: エッジランナーズ2」→「…エッジランナーズ」）で探す（2026-11-07）
        for base in dict.fromkeys([series_name(it["title"]), seq if len(norm(seq)) >= 4 else None]):
            if not base or norm(base) == norm(it["title"]): continue
            node = pick(query(base), [base], None)
            time.sleep(0.4)
            if node: series = base; break
    rec = {"date": TODAY.isoformat(), "flatrate": [], "free": [], "rent_buy": [], "series_tried": True, "urls": {}}
    if series: rec["series"] = series
    if node:
        rec["jw_title"] = node["content"]["title"]; rec["jw_year"] = node["content"].get("originalReleaseYear")
        for o in node.get("offers") or []:
            nm = pkg_name(o["package"]["clearName"]); mt = o["monetizationType"]
            slot = "flatrate" if mt == "FLATRATE" else ("free" if mt in ("FREE", "ADS") else ("rent_buy" if mt in ("RENT", "BUY") else None))
            if slot and nm not in rec[slot]: rec[slot].append(nm)
            if slot and o.get("standardWebURL"):
                rec.setdefault("urls", {}).setdefault(nm, o["standardWebURL"])   # サービスの作品ページ（ボタンの行き先。2026-11-07）
        # 見放題にあるものは無料・レンタル側から外す
        rec["free"] = [x for x in rec["free"] if x not in rec["flatrate"]]
        rec["rent_buy"] = [x for x in rec["rent_buy"] if x not in rec["flatrate"]]
    if NET_FAIL and not node and cache.get(it["key"], {}).get("jw_title"):
        print("  通信の失敗のため前回の記録を残す:", it["title"]); continue
    cache[it["key"]] = rec
    if n % 20 == 0:
        json.dump(cache, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("  ", n)
json.dump(cache, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
found = sum(1 for v in cache.values() if v.get("jw_title"))
print("done", len(cache), "matched", found)
