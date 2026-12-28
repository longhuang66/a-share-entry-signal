# -*- coding: utf-8 -*-
"""
check_crowd.py —— 进场度体检（看"有多少人已经进场、他们现在赚着还是被套着"）

数据源：腾讯行情 + 腾讯日K（https://web.ifzq.gtimg.cn），无 key、无限流，比东财 push2 稳。

用法：
    python check_crowd.py                 # 跑内置观察名单
    python check_crowd.py 000567 300528   # 跑指定代码（自动判断沪深/科创）
    python check_crowd.py --all 000567    # 额外打印 60 日原始数据摘要

指标说明：
    5日累计换手  = 最近 5 个交易日换手率之和 —— 代理"这一周有多少筹码换了主人"
    20日累计换手 = 最近 20 个交易日换手率之和 —— "筹码整体换过几遍"
    位置        = 现价在 60 日区间里的百分位 —— 决定高换手的性质（低位收筹 / 高位换棒）
    量能比      = 近 3 日均量 / 近 20 日均量 —— 还有没有新钱进来
    距MA20      = 现价相对 20 日均线偏离 —— 站上=有承接，站不上=反抽即抛压
"""
import json, sys, time, urllib.request

sys.stdout.reconfigure(encoding="utf-8")

WATCH = [
    ("600519", "贵州茅台"), ("000001", "平安银行"), ("300750", "宁德时代"),
]


def _get(url, gbk=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=15).read()
    return raw.decode("gbk", "ignore") if gbk else raw.decode()


def _code6(code):
    code = str(code).strip()
    if code[:2] in ("sh", "sz"):
        return code, code[2:]
    if code.startswith(("60", "68", "51", "58", "11")):
        return "sh" + code, code
    return "sz" + code, code


def quote(code):
    f = _get(f"http://qt.gtimg.cn/q={code}", gbk=True).split('"')[1].split("~")
    return dict(name=f[1], price=float(f[3]), fmv=float(f[44]),
                turn=float(f[38]) if f[38] else 0.0,
                pe=f[39] if len(f) > 39 else "", pb=f[46] if len(f) > 46 else "")


def kline(code, n=60):
    d = json.loads(_get(
        f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={code},day,,,{n},qfq"))["data"][code]
    rows = d.get("qfqday") or d.get("day")
    return [dict(d=r[0], c=float(r[2]), h=float(r[3]), l=float(r[4]), v=float(r[5])) for r in rows]


def check(code, name=None):
    code, raw6 = _code6(code)
    q = quote(code)
    ks = kline(code)
    if len(ks) < 25 or q["price"] == 0:
        return None
    fs = q["fmv"] * 1e8 / q["price"]                     # 流通股数
    per = (q["turn"] / 100 * fs) / ks[-1]["v"]            # 每个成交量单位 = ? 股
    unit = 100.0 if per > 50 else 1.0                     # 主板报"手"，科创板报"股"

    c = [k["c"] for k in ks]
    v = [x["v"] for x in ks]
    last = c[-1]

    def pct(n):
        return (last / c[-1 - n] - 1) * 100

    def turn(n):
        return sum(v[-n:]) * unit / fs * 100

    ma20, ma5 = sum(c[-20:]) / 20, sum(c[-5:]) / 5
    hi, lo = max(c), min(c)
    pos = (last - lo) / (hi - lo) * 100 if hi > lo else 50
    vr = (sum(v[-3:]) / 3) / (sum(v[-20:]) / 20)
    t5, t20, p5, p20 = turn(5), turn(20), pct(5), pct(20)
    vs20 = (last / ma20 - 1) * 100

    zone = "高位" if pos >= 70 else ("中位" if pos >= 30 else "低位")
    if zone == "高位" and p5 >= 20 and t5 < 10:
        st, jd = "① 锁仓式上冲", "涨得猛但没人换手：少量资金锁死筹码。开板必天量，没通道排队=接最后一棒"
    elif zone == "高位" and t5 >= 25:
        st, jd = "② 高位大换手", "筹码在换人。量缩=换得差不多（派发接近完成）；量增=还有人抢（风险最高）"
    elif zone == "高位" and t5 < 10:
        st, jd = "③ 慢推/机构型", "低换手创新高：配置盘在挪仓不是炒作。涨得慢跌得也慢，压舱石属性"
    elif zone == "低位" and t5 >= 15 and vr >= 1.0 and vs20 > -5:
        st, jd = "④ 低位有量·站回均线", "低位放量且站回 MA20：有人在收。是候选不是买点，等次日确认"
    elif zone == "低位" and t5 >= 15 and vs20 < -5:
        st, jd = "⑤ 低位放量·抢反弹", "低位放量但仍在 MA20 下方：抢反弹的人多，反抽到均线就是抛压"
    elif zone == "低位" and t5 < 10:
        st, jd = "⑥ 无人问津", "缩量阴跌：没人卖也没人买，靠惯性往下漂。最磨人也最没信息"
    elif zone == "中位" and t5 >= 20:
        st, jd = "⑦ 中位急换手", "多空都在真刀真枪交易，分歧最大。只跟节奏不跟故事"
    else:
        st, jd = "⑧ 中性观察", "结构不清，等它自己选方向"

    return dict(name=name or q["name"], code=raw6, close=last, pos=pos, zone=zone,
                t5=t5, t20=t20, p5=p5, p20=p20, vr=vr, vs20=vs20,
                pe=q["pe"], pb=q["pb"], state=st, judge=jd)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    todo = [(a, None) for a in args] if args else WATCH
    rows, fail = [], []
    for code, name in todo:
        try:
            r = check(code, name)
            rows.append(r) if r else fail.append(code)
        except Exception as e:
            fail.append(f"{code}({type(e).__name__})")
        time.sleep(0.3)

    print(f'{"名称":<9}{"收盘":>7}{"位置":>7}{"5日换手":>9}{"20日换手":>9}{"5日涨":>8}{"20日涨":>8}{"量能比":>7}{"距MA20":>8}')
    print("-" * 92)
    for r in sorted(rows, key=lambda x: -x["t5"]):
        print(f'{r["name"]:<9}{r["close"]:>7.2f}{r["pos"]:>6.0f}%{r["t5"]:>8.1f}%{r["t20"]:>8.1f}%'
              f'{r["p5"]:>7.1f}%{r["p20"]:>7.1f}%{r["vr"]:>7.2f}{r["vs20"]:>7.1f}%')

    print("\n=== 分档 ===")
    for r in sorted(rows, key=lambda x: x["state"]):
        print(f'{r["state"]}｜{r["name"]}：{r["judge"]}')

    if fail:
        print("\n未取到：", "、".join(fail))


if __name__ == "__main__":
    main()
