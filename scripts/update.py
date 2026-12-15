#!/usr/bin/env python3
"""拉上游 TVBox 多仓名单，测活、去重、剔除成人向条目，生成订阅。

产物:
  subscriptions/vod.json  点播多仓订阅 {"urls":[{name,url}]}
  subscriptions/live.json 直播 {"lives":[...]}
  subscriptions/report.json 本次测活报告（响应时间为运行环境视角，非用户家宽带）
所有 jsDelivr 地址统一改写为 gcore.jsdelivr.net（国内直连更稳）。
"""
import concurrent.futures, json, os, re, time, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 9; TV) AppleWebKit/537.36"}
UPSTREAM_VOD = "https://gcore.jsdelivr.net/gh/lhw828/tvbox-sources@main/subscriptions/tvbox.json"
UPSTREAM_LIVE = "https://gcore.jsdelivr.net/gh/lhw828/tvbox-sources@main/subscriptions/iptv_own.json"
ADULT = re.compile(r"🈲|成人|18禁|sex|18sex|ðŸˆ²", re.I)
KEYWORDS = {"瓜子": r"瓜子", "荐片": r"荐片", "Bilibili": r"bilibili|哔哩|B站|bili"}

def rewrite(u): return u.replace("cdn.jsdelivr.net", "gcore.jsdelivr.net")

def fetch(url, timeout=8):
    t0 = time.time()
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read(2_000_000)
        return r.status, time.time() - t0, body

def probe(entry):
    name, url = entry["name"], rewrite(entry["url"])
    try:
        status, dt, body = fetch(url)
        text = body.decode("utf-8", "ignore")
        hits = [k for k, pat in KEYWORDS.items() if re.search(pat, text, re.I)]
        ok = status == 200 and len(body) > 50
        return {"name": name, "url": url, "ok": ok, "ms": round(dt * 1000), "hits": hits}
    except Exception as e:
        return {"name": name, "url": url, "ok": False, "ms": None, "hits": [], "err": str(e)[:80]}

def main():
    _, _, body = fetch(UPSTREAM_VOD, 30)
    urls = json.loads(body)["urls"]
    seen, clean = set(), []
    for u in urls:
        key = rewrite(u["url"]).rstrip("/")
        if key in seen or ADULT.search(u["name"]) or ADULT.search(u["url"]):
            continue
        seen.add(key); clean.append(u)
    with concurrent.futures.ThreadPoolExecutor(24) as ex:
        results = list(ex.map(probe, clean))
    alive = [r for r in results if r["ok"]]
    # 含必备站点的排前面，其余按响应时间
    alive.sort(key=lambda r: (0 if r["hits"] else 1, r["ms"]))
    vod = {"urls": [{"name": r["name"], "url": r["url"]} for r in alive]}
    _, _, lbody = fetch(UPSTREAM_LIVE, 30)
    live = json.loads(rewrite(lbody.decode("utf-8", "ignore")))
    # 港台组：从上游各频道列表里提取港台频道，生成独立列表
    hktw_pat = re.compile(r"香港|台湾|鳳凰|凤凰|TVB|翡翠|明珠|中天|東森|东森|民視|民视|台視|台视|華視|华视|三立|年代|壹電視|公視|客家|原民|大愛|人間|緯來|纬来|八大|非凡|寰宇|RTHK|HOY|ViuTV|now新闻|now财经|港台", re.I)
    seen_ch, hktw = set(), []
    for grp in live["lives"]:
        try:
            _, _, b = fetch(grp["url"], 20)
        except Exception:
            continue
        for line in b.decode("utf-8", "ignore").splitlines():
            if "," in line and hktw_pat.search(line.split(",", 1)[0]) and line not in seen_ch:
                seen_ch.add(line); hktw.append(line.strip())
    with open(os.path.join(ROOT, "subscriptions", "live_hktw.txt"), "w", encoding="utf-8") as f:
        f.write("港台,#genre#\n" + "\n".join(hktw) + "\n")
    live["lives"].append({"name": "港台", "type": 0, "group": "港台",
        "url": "https://gcore.jsdelivr.net/gh/sandy6675/tv-sources@main/subscriptions/live_hktw.txt",
        "playerType": 1, "epg": "https://epg.112114.xyz/?ch={name}&date={date}",
        "logo": "https://live.fanmingming.cn/tv/{name}.png"})
    os.makedirs(os.path.join(ROOT, "subscriptions"), exist_ok=True)
    for fn, data in [("vod.json", vod), ("live.json", live)]:
        with open(os.path.join(ROOT, "subscriptions", fn), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    report = {"total": len(clean), "alive": len(alive),
              "keyword_coverage": {k: [r["name"] for r in alive if k in r["hits"]] for k in KEYWORDS},
              "fastest": alive[:10], "dead": [r["name"] for r in results if not r["ok"]]}
    with open(os.path.join(ROOT, "subscriptions", "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
