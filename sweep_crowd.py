# -*- coding: utf-8 -*-
"""
sweep_crowd.py —— 全市场进场度扫描（解决"5000 只票看不过来"）

两级数据源（都无需 key）：
  快照：新浪 Market_Center 全量排行（5500+，含价格/涨幅/换手/市值/成交额）
  日K ：腾讯 fqkline（算 5日/20日累计换手、位置、量能比）

漏斗：
  1) 全市场快照 → 剔 ST/退/次新壳、流通市值≥30亿、成交额≥1亿
  2) 预筛：涨幅≥3% 或 换手≥8%，且涨幅>-5% → 约 120~150 只
  3) 逐只算进场度 → 只输出值得看的档位

用法：
    python sweep_crowd.py             # 全市场扫描
    python sweep_crowd.py --top 200   # 放宽预筛数量
"""
import concurrent.futures, json, subprocess, sys, time, urllib.request
# 取数并发：全市场分页与逐只日K 并行抓取，串行在慢网络下需半小时以上

sys.stdout.reconfigure(encoding="utf-8")

SINA = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
        "Market_Center.getHQNodeData?page={p}&num=100&sort=changepercent&asc=0&node=hs_a")


def _get(url, via_curl=True):
    """新浪对 python 指纹敏感走 curl；腾讯走 urllib 更稳"""
    if via_curl:
        for _ in range(3):
            p = subprocess.run(["curl", "-s", "--max-time", "20",
                                "-H", "Referer: https://finance.sina.com.cn/", url],
                               capture_output=True)
            if p.stdout and p.stdout[:1] in (b"[", b"{"):
                return p.stdout.decode("utf-8", "ignore")
            time.sleep(1.0)
        return ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    except Exception:
        return ""


def snapshot():
    def fetch(page):
        txt = _get(SINA.format(p=page), via_curl=True)
        if not txt:
            return page, []
        try:
            return page, json.loads(txt)
        except json.JSONDecodeError:
            return page, []
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=14) as ex:
        pages = dict(ex.map(fetch, range(1, 71)))
    for page in range(1, 71):
        arr = pages.get(page) or []
        if not arr:
            break
        for x in arr:
            try:
                rows.append(dict(
                    sym=x["symbol"], code=x["code"], name=x["name"],
                    price=float(x["trade"]), pct=float(x["changepercent"]),
                    turn=float(x["turnoverratio"] or 0),
                    amt=float(x["amount"] or 0) / 1e8,
                    nmc=float(x["nmc"] or 0) / 1e4,
                    pe=x.get("per"), pb=x.get("pb")))
            except (TypeError, ValueError, KeyError):
                continue
    return rows


def kline(sym, n=60):
    url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           f"CN_MarketData.getKLineData?symbol={sym}&scale=240&ma=no&datalen={n}")
    txt = _get(url, via_curl=True)
    if not txt:
        return []
    return [dict(d=x["day"], c=float(x["close"]), v=float(x["volume"])) for x in json.loads(txt)]


def judge(snap):
    ks = kline(snap["sym"])
    if len(ks) < 25:
        return None
    c = [k["c"] for k in ks]
    v = [k["v"] for k in ks]
    fs = snap["nmc"] * 1e8 / snap["price"]
    per = (snap["turn"] / 100 * fs) / v[-1] if v[-1] else 100
    unit = 100.0 if per > 50 else 1.0

    last = c[-1]
    p5, p20 = (last / c[-6] - 1) * 100, (last / c[-21] - 1) * 100
    t5 = sum(v[-5:]) * unit / fs * 100
    t20 = sum(v[-20:]) * unit / fs * 100
    ma20 = sum(c[-20:]) / 20
    hi, lo = max(c), min(c)
    pos = (last - lo) / (hi - lo) * 100 if hi > lo else 50
    vr = (sum(v[-3:]) / 3) / (sum(v[-20:]) / 20)
    vs20 = (last / ma20 - 1) * 100

    zone = "高位" if pos >= 70 else ("中位" if pos >= 30 else "低位")
    base = dict(snap, pos=pos, zone=zone, t5=t5, t20=t20, p5=p5, p20=p20,
                vrr=vr, vs20=vs20, lastday=ks[-1]["d"])
    if len(ks) < 55:
        return dict(base, state="⑨ 次新·样本不足")
    if t20 > 300:
        return dict(base, state="⑩ 换手过热（一月换 3 遍以上，纯博弈）")

    if zone == "高位" and p5 >= 20 and t5 < 10:
        st = "① 锁仓式上冲"
    elif zone == "高位" and t5 >= 25:
        st = "② 高位大换手"
    elif zone == "高位" and t5 < 10:
        st = "③ 慢推/机构型"
    elif zone == "低位" and t5 >= 15 and vr >= 1.0 and vs20 > -5:
        st = "④ 低位有量·站回均线"
    elif zone == "低位" and t5 >= 15 and vs20 < -5:
        st = "⑤ 低位放量·抢反弹"
    elif zone == "低位" and t5 < 10:
        st = "⑥ 无人问津"
    elif zone == "中位" and t5 >= 20:
        st = "⑦ 中位急换手"
    else:
        st = "⑧ 中性观察"
    return dict(base, state=st)


def main():
    cap = 150
    if "--top" in sys.argv:
        cap = int(sys.argv[sys.argv.index("--top") + 1])

    print("① 拉全市场快照 …", flush=True)
    allrows = snapshot()
    print(f"   有效 {len(allrows)} 只", flush=True)

    pool = [r for r in allrows
            if "ST" not in r["name"] and "退" not in r["name"]
            and r["name"][:1] not in ("N", "C")
            and r["nmc"] >= 30 and r["amt"] >= 1
            and (r["pct"] >= 3 or r["turn"] >= 8) and r["pct"] > -5]
    pool.sort(key=lambda x: -(x["turn"] + x["pct"] * 1.5))
    pool = pool[:cap]
    print(f"② 预筛后 {len(pool)} 只进入逐只体检 …", flush=True)

    res, bad = [], 0
    def _judge(r):
        try:
            return judge(r)
        except Exception:
            return "FAIL"
    with concurrent.futures.ThreadPoolExecutor(max_workers=15) as ex:
        for d in ex.map(_judge, pool):
            if d == "FAIL":
                bad += 1
            elif d:
                res.append(d)

    A = sorted([x for x in res if x["state"][:1] in "④⑦"], key=lambda x: -x["t5"])
    B = sorted([x for x in res if x["state"][:1] in "①②"], key=lambda x: -x["p5"])

    def show(title, rows, note, maxrows=15):
        print(f"\n【{title}】{note}（共 {len(rows)} 只，下列前 {min(maxrows, len(rows))}）")
        if not rows:
            print("  今日无。空仓也是漏斗的正常结果。")
            return
        print(f'  {"代码":<7}{"名称":<10}{"涨幅":>7}{"位置":>6}{"5日换手":>9}{"20日换手":>9}{"距MA20":>8}  状态')
        for x in rows[:maxrows]:
            print(f'  {x["code"]:<7}{x["name"]:<10}{x["pct"]:>6.1f}%{x["pos"]:>5.0f}%'
                  f'{x["t5"]:>8.1f}%{x["t20"]:>8.1f}%{x["vs20"]:>7.1f}%  {x["state"]}')

    print("\n" + "=" * 80)
    print(f"进场度扫描｜体检样本 {len(res)} 只")
    print("=" * 80)
    show("A 候选进池", A, "④低位有量站均线 / ⑦中位急换手 —— 次日看能否确认", maxrows=8)
    show("B 风险警示", B, "①锁仓上冲 / ②高位大换手 —— 在里面的人该想怎么走", maxrows=10)
    print(f"\n【C 已排除】{len(res) - len(A) - len(B)} 只落在 ③⑤⑥⑧ 档；取数失败 {bad} 只。")

    # —— 落数据文件，供看板使用 ——
    import os
    hold = []
    watch_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watchlist.txt")
    watch = [l.strip() for l in open(watch_file, encoding="utf-8") if l.strip() and not l.startswith("#")] if os.path.exists(watch_file) else ["600519", "000001"]
    for c6 in watch:
        m = next((r for r in allrows if r["code"] == c6), None)
        if m:
            try:
                h = judge(m)
                if h:
                    hold.append(h)
            except Exception:
                pass
            time.sleep(0.15)
    latest = max((x.get("lastday", "") for x in res), default="")
    payload = dict(
        trade_date=latest,
        generated_at=time.strftime("%Y-%m-%d %H:%M"),
        counts=dict(total=len(allrows), pool=len(pool), checked=len(res),
                    A=len(A), B=len(B),
                    C=len(res) - len(A) - len(B), fail=bad),
        A=A, B=B, holdings=hold,
        items=sorted(res, key=lambda x: -(x.get("t5") or 0)),
    )
    outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(outdir, exist_ok=True)
    fp = os.path.join(outdir, "latest.json")
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    print(f"\n数据已写入 {fp}")


if __name__ == "__main__":
    main()
