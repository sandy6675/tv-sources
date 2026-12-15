#!/usr/bin/env python3
"""拉上游 TVBox 多仓名单，测活、去重、剔除成人向条目，生成订阅。

产物:
  subscriptions/vod.json  点播多仓固定输入池（不每日更新）
  subscriptions/live.json 直播 {"lives":[...]}
  subscriptions/vod_single.json 精选单仓（去重站点合并为一条线路）
  subscriptions/report.json 本次测活报告（响应时间为运行环境视角，非用户家宽带）
所有 jsDelivr 地址统一改写为 gcore.jsdelivr.net（国内直连更稳）。
"""
import concurrent.futures, json, os, re, time, urllib.request, urllib.error, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 9; TV) AppleWebKit/537.36"}
UPSTREAM_VOD = "https://gcore.jsdelivr.net/gh/lhw828/tvbox-sources@main/subscriptions/tvbox.json"
UPSTREAM_LIVE = "https://gcore.jsdelivr.net/gh/lhw828/tvbox-sources@main/subscriptions/iptv_own.json"
ADULT = re.compile(r"🈲|成人|18禁|sex|18sex|ðŸˆ²", re.I)
# 广告站点过滤（Huang 2026-12-15 要求）：引流/公众号/免费获取类伪站点，后续同类自动剔除，在此追加特征即可
AD = re.compile(r"关注微信公众号|微信公众号|公众号|机缘巧盒|本机文件|接口完全免费|免费获取|扫码关注|加微信|加群|QQ群|TG群|电报群|推广|广告位", re.I)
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

def norm_name(n):
    n = re.sub(r"^[0-9]+[.、]\s*", "", n)
    return re.sub(r"[\s\W_]+", "", n, flags=re.U).lower()

def abs_url(base, u):
    if not isinstance(u, str): return u
    u = rewrite(u)
    if u.startswith("./") or u.startswith("../"):
        return rewrite(urllib.parse.urljoin(base, u))
    return u

def build_single(alive, live):
    """从各线路拆站点，去重测活，合并为精选单仓。返回 (config, stats)。"""
    def load(entry):
        try:
            _, dt, body = fetch(entry["url"], 15)
            d = json.loads(body.decode("utf-8-sig", "ignore"))
            if not isinstance(d.get("sites"), list): raise ValueError("no sites")
            return entry, d, round(dt*1000)
        except Exception:
            return entry, None, None
    with concurrent.futures.ThreadPoolExecutor(24) as ex:
        loaded = list(ex.map(load, alive))
    parsed = [(e, d, ms) for e, d, ms in loaded if d]
    unparsed = len(loaded) - len(parsed)
    # 主 spider：spider.jar 系（饭太硬家族）中站点最多的配置
    jar_configs = [(e, d, ms) for e, d, ms in parsed
                   if "spider.jar" in str(d.get("spider", ""))]
    base_e, base_d, _ = max(jar_configs or parsed, key=lambda x: len(x[1]["sites"]))
    base_spider = abs_url(base_e["url"], base_d.get("spider", ""))
    base_classes = {s.get("api") for s in base_d["sites"]
                    if str(s.get("api", "")).startswith("csp_")}
    # 同家族其他配置的 csp 类也视为兼容
    for e, d, ms in jar_configs:
        base_classes |= {s.get("api") for s in d["sites"]
                         if str(s.get("api", "")).startswith("csp_")}
    candidates, dropped_jar = {}, []
    for e, d, ms in parsed:
        for site in d["sites"]:
            name = str(site.get("name", "")).strip()
            api = str(site.get("api", ""))
            if not name or ADULT.search(name) or ADULT.search(api) or AD.search(name):
                continue
            typ = site.get("type")
            s = dict(site)
            if typ in (0, 1) and api.startswith("http"):
                pass  # 采集站，jar 无关
            elif typ == 3 and api.endswith(".js"):
                s["api"] = abs_url(e["url"], api)  # drpy 自包含
            elif typ == 3 and api.startswith("csp_") and api in base_classes:
                pass  # 主 jar 兼容
            else:
                dropped_jar.append(name); continue
            if isinstance(s.get("ext"), str):
                s["ext"] = abs_url(e["url"], s["ext"])
            if "jar" in s: s.pop("jar")
            key = norm_name(name)
            kw = any(re.search(p, name, re.I) for p in KEYWORDS.values())
            prev = candidates.get(key)
            if prev is None or (ms or 9999) < prev[1]:
                candidates[key] = (s, ms or 9999, kw, e["name"])
    # 测活：采集站测 api，drpy 测 ext，csp 用来源线路响应
    def check(item):
        s, ms, kw, src = item
        url = s["api"] if s.get("type") in (0, 1) else (
            s.get("ext") if str(s.get("api", "")).endswith(".js") else None)
        if not url or not str(url).startswith("http"):
            return item, True, ms
        try:
            status, dt, _ = fetch(str(url), 8)
            return item, status < 500, round(dt * 1000)
        except Exception:
            return item, False, None
    items = list(candidates.values())
    with concurrent.futures.ThreadPoolExecutor(32) as ex:
        checked = list(ex.map(check, items))
    kept = [(it, ms) for it, ok, ms in checked if ok]
    kept.sort(key=lambda x: (0 if x[0][2] else 1, x[1] or 9999))
    kept = kept[:120]
    sites, seen_key = [], set()
    for (s, _, kw, src), ms in kept:
        k = s.get("key") or norm_name(s["name"])
        if k in seen_key: k = k + "_" + str(len(sites))
        seen_key.add(k); s["key"] = k; sites.append(s)
    parses, seen_p = [], set()
    for e, d, ms in parsed:
        for pa in d.get("parses", []) or []:
            u = rewrite(str(pa.get("url", "")))
            if u.startswith("http") and u not in seen_p and not ADULT.search(str(pa.get("name",""))):
                seen_p.add(u); pa = dict(pa); pa["url"] = u; parses.append(pa)
    config = {"spider": base_spider, "sites": sites,
              "lives": live.get("lives", []), "parses": parses[:30]}
    stats = {"single_sites": len(sites), "single_base": base_e["name"],
             "unparsed_lines": unparsed, "dropped_jar_sites": len(dropped_jar),
             "dropped_examples": dropped_jar[:10],
             "single_keywords": {k: [s["name"] for s in sites
                 if re.search(p, s["name"], re.I)] for k, p in KEYWORDS.items()}}
    return config, stats

def main():
    # 维护策略（2026-12-15 Huang 定）：多仓 vod.json 为固定输入池，不再每日重新拉上游生成；
    # 每日只从池中线路拆站点、去重、测活，更新精选单仓 vod_single.json（直播顺带刷新）。
    with open(os.path.join(ROOT, "subscriptions", "vod.json"), encoding="utf-8") as f:
        pool = json.load(f)["urls"]
    with concurrent.futures.ThreadPoolExecutor(24) as ex:
        results = list(ex.map(probe, pool))
    alive = [r for r in results if r["ok"]]
    alive.sort(key=lambda r: (0 if r["hits"] else 1, r["ms"]))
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
    single, single_stats = build_single(alive, live)
    for fn, data in [("live.json", live), ("vod_single.json", single)]:  # vod.json 固定池，不覆盖
        with open(os.path.join(ROOT, "subscriptions", fn), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    report = {"total": len(pool), "alive": len(alive),
              "keyword_coverage": {k: [r["name"] for r in alive if k in r["hits"]] for k in KEYWORDS},
              "fastest": alive[:10], **single_stats, "dead": [r["name"] for r in results if not r["ok"]]}
    with open(os.path.join(ROOT, "subscriptions", "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
