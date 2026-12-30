#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""次に来るアニメ予想の、毎週の確認と記録（毎週土曜。定期作業 tver-button-daily から動かす）。
  python3 forecast_weekly.py                 … 今週の数字を記録して、順位と先週からの動きを出す
  python3 forecast_weekly.py publish 2027-春 … たまった毎週の記録から予想を作り、forecast.json に固定する（公開は build.py）
決まり:
- 公開した予想（forecast.json の items）は、あとから書き換えない。足すのは result だけ
- 本人の指示（2026-12-30）「来季以降の予想は毎週ランキングを確認してから」: 毎週の記録が 4 回未満の季節は publish を断る
- ebookjapan は AI 系の自動収集を断っている（robots.txt）ので、自動では読まない
"""
import datetime, html, json, os, re, sys, threading, time, unicodedata, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, n)
UA = "knowledge-os-anime-fetch/1.0 (curl-compatible)"
COUR = {1: ("冬", "WINTER"), 4: ("春", "SPRING"), 7: ("夏", "SUMMER"), 10: ("秋", "FALL")}
MIN_WEEKS, TOP, W_HEART = 4, 10, 0.2
today = datetime.date.today()

def load(n, d): return json.load(open(P(n), encoding="utf-8")) if os.path.exists(P(n)) else d
def save(n, o):
    with open(P(n) + ".tmp", "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False, indent=1)
    os.replace(P(n) + ".tmp", P(n))

def http(url, body=None, headers=None):
    h = {"User-Agent": UA}; h.update(headers or {})
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=30) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < 3: time.sleep(int(e.headers.get("Retry-After", "60")) + 1); continue
            raise

def anilist(query, var):
    r = json.loads(http("https://graphql.anilist.co", json.dumps({"query": query, "variables": var}).encode(),
                        {"Content-Type": "application/json", "Accept": "application/json"}))
    time.sleep(1)
    return r["data"]["Page"]["media"]
F = "id title{native} popularity format startDate{year month day} coverImage{medium}"
def by_ids(ids):
    out = {}
    for i in range(0, len(ids), 50):
        for m in anilist("query($i:[Int]){Page(perPage:50){media(id_in:$i){%s}}}" % F, {"i": ids[i:i + 50]}): out[m["id"]] = m
    return out

def norm(t): return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", t or "")).lower()
def base(t):
    """続編の印や副題を外した、原作を探すための名前"""
    t = unicodedata.normalize("NFKC", t)
    t = re.split(r"\s*(?:第\s*[0-9一二三四五]+\s*(?:期|幕|クール|章)|[0-9]+(?:st|nd|rd|th)\s*[Ss]eason|[0-9]+(?:st|nd|rd|th)シーズン|[Ss]eason\s*[0-9]+|シーズン\s*[0-9]+|第?\s*I+クール|\(TV\))", t, flags=re.I)[0]
    t = re.split(r"[~～〜―]", t)[0] or t
    return t.strip(" -　")

def same(q, t):
    """原作の名前が合うか。英字だけの短い名前は、途中に含まれるだけでは別の作品のことがあるので、先頭で合わせる"""
    return norm(t).startswith(norm(q)) if norm(q).isascii() else norm(q) in norm(t)
def pic_hearts(pid):
    m = re.search(r'class="PCM-like">(.*?)</p>', http("https://piccoma.com/web/product/%s" % pid), re.S)
    time.sleep(0.5)
    n = re.sub(r"\D", "", re.sub(r"<[^>]+>", "", m.group(1))) if m else ""
    return int(n) if n else None
def pic_find(q):
    j = json.loads(http("https://piccoma.com/web/search/result_ajax/list?tab_type=T&page=1&word=" + urllib.parse.quote(q[:30]),
                        headers={"X-Requested-With": "XMLHttpRequest"}))
    time.sleep(0.5); best = None
    for x in [x for x in j["data"].get("products") or [] if same(q, x["title"]) and not (x["is_novel"] or x["is_audio"] or x["is_anime"])][:4]:
        n = pic_hearts(x["id"])
        if n and (not best or n > best[2]): best = (x["id"], x["title"], n)
    return best
def nico_find(q, cid=None):
    d = http("https://manga.nicovideo.jp/search?q=" + urllib.parse.quote(q[:30])); time.sleep(0.5); best = None
    for b in d.split('<div class="search_result__item__info">')[1:]:
        a = re.search(r'href="/comic/(\d+)[^"]*">\s*(.*?)\s*</a>', b, re.S); f = re.search(r'others-favorited">\s*([\d,]+)', b)
        if not a or not f: continue
        t, n = html.unescape(a.group(2)), int(f.group(1).replace(",", ""))
        if (a.group(1) == str(cid)) if cid else same(q, t):
            if not best or n > best[2]: best = (a.group(1), t, n)
    return best

def scores(rows, w=W_HEART):
    """rows: {id: {"p": 登録人数, "pic": ハート, "nico": お気に入り, "ebj": 評価件数}} → [(id, 点)]（小さいほど上）"""
    ids = sorted(rows, key=lambda k: -rows[k]["p"]); n = len(ids); pr = {k: i for i, k in enumerate(ids, 1)}
    sub = {k: [] for k in ids}
    for s in ("pic", "nico", "ebj"):
        has = sorted([k for k in ids if rows[k].get(s)], key=lambda k: -rows[k][s])
        if len(has) < 2: continue
        for i, k in enumerate(has): sub[k].append(1 + i * (n - 1) / (len(has) - 1))
    sc = {k: (1 - w) * pr[k] + w * sum(sub[k]) / len(sub[k]) if sub[k] else pr[k] for k in ids}
    return sorted(sc.items(), key=lambda x: (x[1], pr[x[0]]))

def next_season(fc):
    done = {s["key"] for s in fc["seasons"]}
    y, m = today.year, (today.month - 1) // 3 * 3 + 1
    while True:
        m += 3
        if m > 12: y, m = y + 1, 1
        key = "%d-%s" % (y, COUR[m][0])
        if key not in done: return key, y, m

def weekly():
    fc, log, mp = load("forecast.json", {"seasons": []}), load("forecast_log.json", {}), load("forecast_map.json", {})
    day = today.isoformat()
    for s in fc["seasons"]:                                  # 公開ずみの予想: その後の順位
        if s.get("result"): continue
        got = by_ids([x["id"] for x in s["items"]])
        rows = {str(i): m["popularity"] for i, m in got.items()}
        if len(rows) < len(s["items"]) * 0.9: print("!! %s は %d/%d 作品しか取れなかったので記録しない" % (s["key"], len(rows), len(s["items"]))); continue
        log.setdefault("after:" + s["key"], {})[day] = rows
        rk = sorted(rows, key=lambda k: -rows[k]); top = set(rk[:TOP]); mine = [str(x["id"]) for x in s["items"][:TOP]]
        hit = [k for k in mine if k in top]
        print("\n■ %s の予想のその後: いまの上位%dとの一致 %d 作品" % (s["key"], TOP, len(hit)))
        nm = {str(x["id"]): x["title"] for x in s["items"]}
        for i, k in enumerate(rk[:TOP], 1): print("  %d位 %s %s人 %s" % (i, nm[k], format(rows[k], ","), "（予想%d位）" % (mine.index(k) + 1) if k in mine else "（予想の外）"))
        if day >= s["final"]:
            s["result"] = {"date": day, "hit": len(hit), "rank": {k: i for i, k in enumerate(rk, 1)}}
            r0 = {str(x["id"]): x for x in s["items"]}
            for w in (0, W_HEART):
                t = [k for k, _ in scores({k: {"p": v["p"], "pic": v.get("pic"), "nico": v.get("nico"), "ebj": v.get("ebj")} for k, v in r0.items()}, w)[:TOP]]
                s["result"]["hit_w%d" % (w * 100)] = len(top & set(t))
            print("  → 答え合わせを確定しました", {k: v for k, v in s["result"].items() if k != "rank"})
    key, y, m = next_season(fc)                               # 次の季節: 登録人数とハート数の毎週の記録
    ms = anilist("query($s:MediaSeason,$y:Int){Page(perPage:50){media(season:$s,seasonYear:$y,type:ANIME,sort:POPULARITY_DESC,isAdult:false){%s}}}" % F, {"s": COUR[m][1], "y": y})
    ms = [x for x in ms if x["format"] in ("TV", "ONA") and x["startDate"]["year"] == y and x["startDate"]["month"] in (None, m, m + 1, m + 2)]
    rows, new, bad = {}, [], []
    for x in ms:
        k = str(x["id"]); t = x["title"]["native"]
        rows[k] = {"p": x["popularity"], "t": t, "s": [x["startDate"]["month"], x["startDate"]["day"]], "c": x["coverImage"]["medium"], "pic": None, "nico": None}
        if k not in mp: mp[k] = {"title": t, "q": base(t)}
    def run(svc, find, again):
        """1 つのサービスには 1 件ずつ順番に聞く（相手に負担をかけない）。サービスどうしは同時に動かす"""
        for k in rows:
            e = mp[k]
            try:
                if svc not in e:
                    a = find(e["q"]); e[svc], e[svc + "_t"] = (a[0], a[1]) if a else (None, None); new.append(k); rows[k][svc] = a and a[2]
                elif e[svc]: rows[k][svc] = again(e)
            except Exception as ex: bad.append("%s（%s）: %s" % (e["title"], svc, type(ex).__name__))
    ts = [threading.Thread(target=run, args=a) for a in (("pic", pic_find, lambda e: pic_hearts(e["pic"])), ("nico", nico_find, lambda e: (nico_find(e["q"], e["nico"]) or (0, 0, None))[2]))]
    for t_ in ts: t_.start()
    for t_ in ts: t_.join()
    if bad: print("!! 読めなかった:", " / ".join(bad))
    new = [k for k in rows if k in new]
    weeks = log.setdefault("before:" + key, {}); prev = [d for d in sorted(weeks) if d < day]
    weeks[day] = rows
    pr = {k: i for i, (k, _) in enumerate(scores(weeks[prev[-1]]), 1)} if prev else {}
    print("\n■ %s のいまの順位（毎週の記録 %d 回目・%d 作品・まだ予想ではない）" % (key, len(weeks), len(rows)))
    for i, (k, sc) in enumerate(scores(rows)[:20], 1):
        r = rows[k]; mv = "" if not pr else ("NEW" if k not in pr else ("→" if pr[k] == i else ("↑%d" % (pr[k] - i) if pr[k] > i else "↓%d" % (i - pr[k]))))
        print("  %2d %-4s %s | 登録 %s | ピッコマ %s | ニコニコ %s" % (i, mv, r["t"], format(r["p"], ","), format(r.get("pic") or 0, ","), format(r.get("nico") or 0, ",")))
    if new:
        print("\n■ 新しく結びつけた原作（別の作品なら forecast_map.json の pic / nico を null か正しい番号に直して、もう一度動かす）")
        for k in new: print("  %s %s → ピッコマ: %s / ニコニコ: %s" % (k, mp[k]["title"], mp[k].get("pic_t"), mp[k].get("nico_t")))
    save("forecast_log.json", log); save("forecast_map.json", mp); save("forecast.json", fc)

def publish(key):
    fc, log = load("forecast.json", {"seasons": []}), load("forecast_log.json", {})
    if any(s["key"] == key for s in fc["seasons"]): sys.exit("公開ずみの予想は書き換えない: " + key)
    weeks = log.get("before:" + key, {})
    if len(weeks) < MIN_WEEKS: sys.exit("毎週の記録が %d 回しかない（%d 回以上で予想する）" % (len(weeks), MIN_WEEKS))
    last = max(weeks)
    if last != today.isoformat(): sys.exit("先に今日の記録をとる（引数なしで動かす）")
    y, c = key.split("-"); m = {v[0]: k for k, v in COUR.items()}[c]; start = datetime.date(int(y), m, 1)
    if not (start - datetime.timedelta(days=10) <= today < start): sys.exit("予想を出すのは季節が始まる前の 10 日間だけ")
    done = [s for s in fc["seasons"] if s.get("result")]      # 前の答え合わせで、ハート数を混ぜたほうが悪ければ混ぜない
    w = W_HEART if not done or done[-1]["result"]["hit_w20"] >= done[-1]["result"]["hit_w0"] else 0
    rows = weeks[last]; order = [k for k, _ in scores(rows, w)]
    pop = {k: i for i, k in enumerate(sorted(rows, key=lambda k: -rows[k]["p"]), 1)}
    items = [dict(id=int(k), title=rows[k]["t"], shop=base(rows[k]["t"]), p=rows[k]["p"], popr=pop[k], pic=rows[k].get("pic"), nico=rows[k].get("nico"), cover=rows[k]["c"], start=rows[k]["s"]) for k in order]
    ds = [datetime.date(int(y), x["start"][0], x["start"][1]) for x in items[:TOP] if x["start"][0] and x["start"][1]]
    f = max(ds + [start + datetime.timedelta(days=14)]) + datetime.timedelta(days=28); f += datetime.timedelta(days=(5 - f.weekday()) % 7)
    fc["seasons"].append({"key": key, "fixed": last, "final": f.isoformat(), "weeks": len(weeks), "w": w, "services": ["ピッコマのハート数", "ニコニコ漫画のお気に入り数"], "items": items})
    save("forecast.json", fc)
    print("固定しました: %s（毎週の記録 %d 回・答え合わせ %s・ハートの重み %s）" % (key, len(weeks), f, w))
    for i, x in enumerate(items[:TOP], 1): print(i, x["title"])

if __name__ == "__main__":
    (publish(sys.argv[2])) if len(sys.argv) > 2 and sys.argv[1] == "publish" else weekly()
