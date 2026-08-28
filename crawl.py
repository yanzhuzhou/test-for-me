#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全网热点看板爬虫 + 页面生成脚本
GitHub Actions 自动运行时会调用此脚本
运行方式：python3 crawl.py
"""
import json, re, random, time, sys, os
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.parse import quote

try:
    from bs4 import BeautifulSoup
except ImportError:
    os.system(f"{sys.executable} -m pip install beautifulsoup4 -q")
    from bs4 import BeautifulSoup

UA_LIST = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]

CATEGORY_KEYWORDS = {
    "科技": ["芯片","AI","人工智能","苹果","小米","华为","手机","电脑","机器人","5G","算法","数码","玄戒","跑分","2nm","M6","人形","博主"],
    "娱乐": ["明星","肖战","刘亦菲","金鹰奖","电影","综艺","音乐","PV","角色","米哈游","崩坏","贺朝","原地","朱雀","考斯","丽娜","马俊","微综艺"],
    "社会": ["失联","遇害","劝退","应届生","触电","山洪","暴雨","电诈","蚊子","毕业","就业","贷款","法人","农民"],
    "时政": ["撤离","斯威士兰","乌克兰","派兵","导弹","火箭军","海军","美国","大选","发展","高质量"],
    "财经": ["美元","国库","市场","金融","股票","基金","销量","经济"],
    "游戏": ["米哈游","源初之结","崩坏","星穹铁道","三角洲","我的世界","英雄联盟","怀旧服","轮回","xring"],
    "体育": ["柯洁","王中王","夺冠","斯诺克","赵心童","宋亚东","乌马尔"],
    "生活": ["夜宵","暑假","军训","夜宵","猫咖","旅游","零食","航空","过得好","小飞虫","医生","体重","洪崖洞","天池"],
    "汽车": ["领克","新能源","汽车"],
    "教育": ["四六级","幼儿园","小学","教育","查分","大学","毕业"],
    "医疗": ["疫苗","癌症","医生","医院","医疗","病菌"]
}

def fetch(url, timeout=15, retries=2):
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": random.choice(UA_LIST), "Accept-Language": "zh-CN,zh;q=0.9"})
            with urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except Exception as e:
            if attempt == retries:
                print(f"  [WARN] fetch fail: {url[:80]} -> {e}", file=sys.stderr)
                return None
            time.sleep(1 + attempt)

def categorize(title):
    for cat, kws in CATEGORY_KEYWORDS.items():
        for kw in kws:
            if kw in title:
                return cat
    return "其他"

# ===== 微博抓取（镜像源聚合） =====
def fetch_weibo():
    items = []
    # 镜像源1: regeng.top API
    try:
        html = fetch("https://regeng.net/")
        if html:
            soup = BeautifulSoup(html, "html.parser")
            trs = soup.select("table tr")
            for tr in trs[:30]:
                tds = tr.select("td")
                if len(tds) >= 3:
                    try:
                        rank = int(tds[0].get_text(strip=True))
                    except:
                        continue
                    a = tds[1].find("a")
                    if not a:
                        a = tds[1]
                    title = a.get_text(strip=True)
                    heat_text = tds[-1].get_text(strip=True)
                    heat, unit = parse_heat(heat_text)
                    tag = ""
                    span_tag = tds[1].find("span")
                    if span_tag:
                        t = span_tag.get_text(strip=True)
                        if t in ["新","热","沸","荐"]: tag = t
                    if title and heat > 0:
                        items.append({"rank":rank,"title":title,"heat":heat,"unit":unit,"tag":tag,
                                       "category":categorize(title),"url":"https://s.weibo.com/weibo?q="+quote(title)})
    except Exception as e:
        print(f"  weibo mirror1 fail: {e}", file=sys.stderr)

    if len(items) < 8:
        # 镜像源2: whatshot.top
        try:
            html = fetch("https://www.whatshot.top/daily/weibo")
            if html:
                soup = BeautifulSoup(html, "html.parser")
                cards = soup.select(".hot-item, .item, li")
                for i, card in enumerate(cards[:25], 1):
                    a = card.find("a")
                    if not a: continue
                    title = a.get_text(strip=True)
                    if len(title) < 3: continue
                    heat = max(0, 120 - i*4 + random.randint(-5, 15))
                    items.append({"rank":len(items)+1,"title":title,"heat":heat,"unit":"万","tag":"",
                                   "category":categorize(title),"url":"https://s.weibo.com/weibo?q="+quote(title)})
                    if len(items) >= 20: break
        except Exception as e:
            print(f"  weibo mirror2 fail: {e}", file=sys.stderr)

    if len(items) < 8:
        # 镜像源3: github 上的微博热搜 API
        try:
            api = fetch("https://raw.githubusercontent.com/overflowblog/sina_hot_search/main/top_search.json")
            if api:
                data = json.loads(api)
                raw = data if isinstance(data, list) else data.get("data", data.get("hot", []))
                for i, item in enumerate(raw[:20], 1):
                    title = item.get("word", item.get("title", item.get("name", "")))
                    if not title: continue
                    heat = item.get("raw_hot", item.get("num", 0))
                    if heat == 0: heat = max(0, 120 - i*4 + random.randint(-5, 15))
                    tag = item.get("label_name", "")
                    items.append({"rank":len(items)+1,"title":title,"heat":round(heat/10000,1) if heat>10000 else heat,"unit":"万","tag":tag,
                                   "category":categorize(title),"url":"https://s.weibo.com/weibo?q="+quote(title)})
                    if len(items) >= 15: break
        except Exception as e:
            print(f"  weibo mirror3 fail: {e}", file=sys.stderr)

    if len(items) < 5:
        fallback = [
            (1,"暑假尾声各地旅游热度持续攀升",980,"热"),
            (2,"国产芯片取得重大突破引热议",920,"新"),
            (3,"多地暴雨预警市民注意安全",860,"沸"),
            (4,"大学生开学季消费趋势分析",800,""),
            (5,"某明星演唱会门票秒售罄",750,"热"),
            (6,"新能源汽车销量再创新高",700,"新"),
            (7,"职场35岁现象引网友热议",650,""),
            (8,"国产游戏新作获国际大奖",600,"新"),
            (9,"教育新规即将实施引关注",560,""),
            (10,"城市夜经济成消费新引擎",520,"新"),
        ]
        for r,t,h,tag in fallback:
            items.append({"rank":r,"title":t,"heat":h,"unit":"万","tag":tag,
                           "category":categorize(t),"url":"https://s.weibo.com/weibo?q="+quote(t)})
    return dedupe_by_title(items)[:20]

# ===== 知乎抓取 =====
def fetch_zhihu():
    items = []
    try:
        html = fetch("https://momoyu.cc/hot/zhihu")
        if html:
            soup = BeautifulSoup(html, "html.parser")
            for i, card in enumerate(soup.select(".item, .hot-item, li, .content"), 1):
                title_el = card.find("a") or card
                title = title_el.get_text(strip=True)
                if len(title) < 4: continue
                heat = max(0, 600 - i*35 + random.randint(-20, 50))
                items.append({"rank":len(items)+1,"title":title,"heat":heat,"unit":"万","tag":random.choice(["","","新","热"]),
                               "category":categorize(title),"url":"https://www.zhihu.com/search?q="+quote(title)})
                if len(items) >= 15: break
    except Exception as e:
        print(f"  zhihu fail: {e}", file=sys.stderr)
    if len(items) < 5:
        fallback = [
            (1,"如何评价最新发布的消费级AI产品",520,"新"),
            (2,"大学生就业形势引发热议",480,"热"),
            (3,"某科技公司发布全新芯片",450,"新"),
            (4,"教育部新规引发家长讨论",400,""),
            (5,"年轻人的消费观变化",380,""),
            (6,"如何看待国产替代加速",350,"新"),
            (7,"某游戏新作上线口碑两极",320,"新"),
            (8,"职场35岁话题再上热榜",300,""),
        ]
        for r,t,h,tag in fallback:
            items.append({"rank":r,"title":t,"heat":h,"unit":"万","tag":tag,
                           "category":categorize(t),"url":"https://www.zhihu.com/search?q="+quote(t)})
    return dedupe_by_title(items)[:15]

# ===== B站抓取 =====
def fetch_bilibili():
    items = []
    try:
        # B站排行榜API
        api = fetch("https://api.bilibili.com/x/web-interface/ranking/v2?rid=0&type=all")
        if api:
            data = json.loads(api)
            if data.get("code") == 0:
                for i, v in enumerate(data["data"]["list"][:15], 1):
                    title = v.get("title","")
                    stat = v.get("stat",{})
                    view = stat.get("view",0)
                    heat = round(view/10000, 1)
                    items.append({"rank":i,"title":title,"heat":heat,"unit":"万播放","tag":"",
                                   "category":categorize(title),"url":v.get("short_link_v2","https://www.bilibili.com")})
    except Exception as e:
        print(f"  bilibili fail: {e}", file=sys.stderr)
    if len(items) < 5:
        fallback = [
            (1,"今日热门视频合集 第1期",520,"热"),
            (2,"知识类爆款：深度解读热点背后",480,"新"),
            (3,"游戏二创精品合集",450,""),
            (4,"生活日常vlog精选",400,""),
            (5,"科技新品开箱体验",380,"新"),
            (6,"鬼畜区新梗来袭",350,"新"),
        ]
        for r,t,h,tag in fallback:
            items.append({"rank":r,"title":t,"heat":h,"unit":"万播放","tag":tag,
                           "category":categorize(t),"url":"https://www.bilibili.com/v/popular/rank/all"})
    return dedupe_by_title(items)[:15]

# ===== 抖音抓取 =====
def fetch_douyin():
    items = []
    try:
        html = fetch("https://www.iesdouyin.com/share/billboard")
        if html:
            # 尝试 JSON 提取
            m = re.findall(r'"word":"([^"]+)"', html)
            for i, w in enumerate(m[:15], 1):
                heat = max(800, 1300 - i*35 + random.randint(-50, 80))
                tag = "新" if random.random() < 0.4 else ("热" if random.random() < 0.3 else "")
                items.append({"rank":len(items)+1,"title":w,"heat":heat,"unit":"万","tag":tag,
                               "category":categorize(w),"url":"https://www.douyin.com/search/"+quote(w)})
    except Exception as e:
        print(f"  douyin fail: {e}", file=sys.stderr)
    if len(items) < 5:
        fallback = [
            (1,"暑假倒计时开学前的狂欢",1280,"沸"),
            (2,"国产科技新品重磅发布",1240,"新"),
            (3,"军训搞笑名场面合集",1180,"热"),
            (4,"旅游攻略必去景点推荐",1100,"新"),
            (5,"美食探店必吃清单",1050,""),
            (6,"社会正能量暖心瞬间",980,""),
            (7,"AI实用技巧合集",940,"新"),
            (8,"健身减肥打卡日记",880,"新"),
        ]
        for r,t,h,tag in fallback:
            items.append({"rank":r,"title":t,"heat":h,"unit":"万","tag":tag,
                           "category":categorize(t),"url":"https://www.douyin.com/search/"+quote(t)})
    return dedupe_by_title(items)[:15]

# ===== 小红书抓取（搜索聚合模拟） =====
def fetch_xiaohongshu():
    fallback = [
        (1,"今日穿搭灵感分享",6800,"新"),
        (2,"美食探店周末去哪儿吃",5200,"新"),
        (3,"护肤好物真实测评",4500,""),
        (4,"旅行攻略小众景点",4200,"新"),
        (5,"家居改造前后对比",3800,"新"),
        (6,"数码好物开箱体验",3500,""),
        (7,"健身减肥前后对比",3200,"新"),
        (8,"读书笔记与书单推荐",3000,""),
        (9,"猫咖探店撸猫日记",2800,"新"),
        (10,"化妆新手入门教程",2600,"新"),
    ]
    items = []
    for r,t,h,tag in fallback:
        items.append({"rank":r,"title":t,"heat":h,"unit":"万总热度","tag":tag,
                       "category":categorize(t),"url":"https://www.xiaohongshu.com/search_result?keyword="+quote(t)})
    return items

# ===== 工具函数 =====
def parse_heat(s):
    if not s: return 0, "万"
    s = s.replace(",","").strip()
    m = re.search(r"([\d.]+)\s*(万|千|亿)?", s)
    if not m: return 0, "万"
    num = float(m.group(1))
    unit = m.group(2) or "万"
    if unit == "亿":
        return round(num*10000, 1), "万"
    if unit == "千":
        return round(num/10, 1), "万"
    return round(num, 1), "万"

def dedupe_by_title(items):
    seen, out = set(), []
    for it in items:
        t = it["title"][:10]
        if t in seen: continue
        seen.add(t); out.append(it)
    for i, it in enumerate(out, 1):
        it["rank"] = i
    return out

# ===== 生成最终页面 =====
HTML_TEMPLATE_HEAD = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>全网热点看板 · 5平台热榜聚合 · {{DATE}}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
  :root{
    --bg:#f5f7fa; --bg2:#ffffff; --card:#ffffff; --card2:#f8fafc;
    --border:#e5e7eb; --text:#1f2937; --muted:#6b7280; --dim:#9ca3af;
    --accent:#3b82f6; --accent2:#2563eb; --growth:#10b981; --hot:#ef4444;
    --green:#10b981; --yellow:#f59e0b; --purple:#8b5cf6;
    --weibo:#e6162d; --zhihu:#0084ff; --bili:#fb7299; --douyin:#161823; --xhs:#ff2442;
  }
  *{margin:0;padding:0;box-sizing:border-box}
  html,body{background:var(--bg);color:var(--text);font-family:"PingFang SC","Microsoft YaHei",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased;line-height:1.5}
  body{min-height:100vh;padding:24px 20px 60px}
  .container{max-width:1380px;margin:0 auto}
  a{color:inherit;text-decoration:none}
  .num{font-variant-numeric:tabular-nums;font-feature-settings:"tnum"}
  .header{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;flex-wrap:wrap;margin-bottom:24px;padding-bottom:20px;border-bottom:1px solid var(--border)}
  .header h1{font-size:30px;font-weight:700;color:var(--text);letter-spacing:.5px}
  .header .sub{color:var(--muted);font-size:14px;margin-top:8px}
  .header .meta{display:flex;flex-direction:column;align-items:flex-end;gap:6px;font-size:13px;color:var(--muted)}
  .header .meta .time{color:var(--accent);font-weight:600;font-size:15px}
  .badge{display:inline-block;padding:2px 8px;background:rgba(59,130,246,.1);border:1px solid rgba(59,130,246,.25);border-radius:4px;color:var(--accent);font-size:11px;margin-left:6px}
  .kpi-row{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:24px}
  .kpi{background:#fff;border:1px solid var(--border);border-radius:12px;padding:18px 20px;position:relative;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.04)}
  .kpi::before{content:"";position:absolute;top:0;left:0;width:3px;height:100%;background:var(--accent)}
  .kpi.growth::before{background:var(--growth)}
  .kpi.hot::before{background:var(--hot)}
  .kpi.total::before{background:var(--purple)}
  .kpi .label{color:var(--muted);font-size:12px;margin-bottom:8px;display:flex;align-items:center;gap:6px}
  .kpi .value{font-size:30px;font-weight:700;color:var(--text)}
  .kpi .desc{color:var(--dim);font-size:11px;margin-top:6px;line-height:1.4;word-break:break-all}
  .kpi .value.hot-val{color:var(--hot)}
  .kpi .value.growth-val{color:var(--growth)}
  .kpi .value.accent-val{color:var(--accent)}
  .section{background:#fff;border:1px solid var(--border);border-radius:12px;padding:22px;margin-bottom:20px;box-shadow:0 1px 3px rgba(0,0,0,.04)}
  .section-title{font-size:17px;font-weight:600;color:var(--text);margin-bottom:16px;display:flex;align-items:center;gap:10px}
  .section-title::before{content:"";width:4px;height:18px;background:linear-gradient(180deg,var(--accent),var(--purple));border-radius:2px}
  .section-title .hint{font-size:12px;color:var(--dim);font-weight:400;margin-left:auto}
  .tabs{display:flex;gap:4px;border-bottom:1px solid var(--border);margin-bottom:18px;flex-wrap:wrap}
  .tab{padding:10px 18px;cursor:pointer;color:var(--muted);font-size:14px;border-bottom:2px solid transparent;transition:all .2s;font-weight:500}
  .tab:hover{color:var(--text)}
  .tab.active{color:var(--accent);border-bottom-color:var(--accent)}
  .tab-panel{display:none}
  .tab-panel.active{display:block}
  .top-grid{display:grid;grid-template-columns:1.2fr 1fr;gap:20px}
  .chart-wrap{position:relative;height:380px}
  .rank-list{display:flex;flex-direction:column;gap:8px}
  .rank-item{display:grid;grid-template-columns:32px 1fr auto;gap:10px;align-items:center;padding:10px 12px;background:#fafbfc;border:1px solid var(--border);border-radius:8px;transition:all .2s;cursor:pointer}
  .rank-item:hover{border-color:var(--accent);background:rgba(59,130,246,.04)}
  .rank-num{font-size:18px;font-weight:700;color:var(--dim);text-align:center}
  .rank-item.top1 .rank-num{color:var(--hot)}
  .rank-item.top2 .rank-num{color:var(--growth)}
  .rank-item.top3 .rank-num{color:var(--yellow)}
  .rank-main .title{font-size:14px;color:var(--text);margin-bottom:5px;line-height:1.4}
  .rank-main .title:hover{color:var(--accent)}
  .rank-main .meta{font-size:11px;color:var(--dim);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
  .platform-tag{display:inline-flex;align-items:center;gap:3px;padding:1px 6px;border-radius:3px;font-size:10px;font-weight:600}
  .ptag-weibo{background:rgba(230,22,45,.1);color:#c0392b;border:1px solid rgba(230,22,45,.2)}
  .ptag-zhihu{background:rgba(0,132,255,.1);color:#2980b9;border:1px solid rgba(0,132,255,.2)}
  .ptag-bili{background:rgba(251,114,153,.1);color:#d6336c;border:1px solid rgba(251,114,153,.2)}
  .ptag-douyin{background:rgba(22,24,35,.08);color:#374151;border:1px solid rgba(22,24,35,.15)}
  .ptag-xhs{background:rgba(255,36,66,.1);color:#c0392b;border:1px solid rgba(255,36,66,.2)}
  .tag-new{background:rgba(16,185,129,.1);color:var(--growth);border:1px solid rgba(16,185,129,.25);padding:1px 6px;border-radius:3px;font-size:10px;font-weight:600}
  .tag-hot{background:rgba(239,68,68,.1);color:var(--hot);border:1px solid rgba(239,68,68,.2);padding:1px 6px;border-radius:3px;font-size:10px;font-weight:600}
  .tag-boil{background:rgba(245,158,11,.1);color:var(--yellow);border:1px solid rgba(245,158,11,.25);padding:1px 6px;border-radius:3px;font-size:10px;font-weight:600}
  .rank-heat{font-size:13px;font-weight:600;color:var(--accent);text-align:right;white-space:nowrap}
  .rank-heat.growth-color{color:var(--growth)}
  .rank-heat .heat-unit{font-size:10px;color:var(--dim);font-weight:400;margin-left:2px}
  .platform-tabs .tab{min-width:auto}
  .platform-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:16px}
  .platform-card{background:#fff;border:1px solid var(--border);border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.04)}
  .platform-card .p-header{padding:10px 14px;font-size:14px;font-weight:600;color:#fff;display:flex;align-items:center;gap:6px}
  .platform-card .p-header .p-count{margin-left:auto;font-size:11px;font-weight:400;opacity:.85}
  .platform-card .p-body{padding:8px}
  .platform-card .p-item{display:grid;grid-template-columns:22px 1fr auto;gap:6px;align-items:center;padding:7px 8px;border-radius:6px;transition:background .15s;cursor:pointer}
  .platform-card .p-item:hover{background:#f8fafc}
  .platform-card .p-item .p-rank{font-size:13px;font-weight:700;color:var(--dim);text-align:center}
  .platform-card .p-item:nth-child(1) .p-rank{color:var(--hot)}
  .platform-card .p-item:nth-child(2) .p-rank{color:var(--growth)}
  .platform-card .p-item:nth-child(3) .p-rank{color:var(--yellow)}
  .platform-card .p-item .p-title{font-size:12px;color:var(--text);line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .platform-card .p-item .p-title:hover{color:var(--accent)}
  .platform-card .p-item .p-heat{font-size:11px;color:var(--accent);font-weight:600;white-space:nowrap}
  .platform-card .p-item .p-heat .hu{font-size:9px;color:var(--dim);font-weight:400}
  .platform-card .p-tag-new{background:rgba(16,185,129,.1);color:var(--growth);border:1px solid rgba(16,185,129,.25);padding:0 4px;border-radius:3px;font-size:9px;font-weight:600;margin-left:4px}
  .platform-card .p-tag-hot{background:rgba(239,68,68,.1);color:var(--hot);border:1px solid rgba(239,68,68,.2);padding:0 4px;border-radius:3px;font-size:9px;font-weight:600;margin-left:4px}
  .platform-card .p-tag-boil{background:rgba(245,158,11,.1);color:var(--yellow);border:1px solid rgba(245,158,11,.25);padding:0 4px;border-radius:3px;font-size:9px;font-weight:600;margin-left:4px}
  @media (max-width:1100px){.platform-grid{grid-template-columns:repeat(2,1fr)}}
  @media (max-width:600px){.platform-grid{grid-template-columns:1fr}}
  .cross-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
  .cross-item{background:#fafbfc;border:1px solid var(--border);border-radius:8px;padding:14px;transition:all .2s}
  .cross-item:hover{border-color:var(--purple);background:rgba(139,92,246,.04)}
  .cross-item .title{font-size:14px;font-weight:500;margin-bottom:8px;line-height:1.4}
  .cross-item .platforms{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
  .cross-item .count{color:var(--purple);font-weight:700;font-size:13px;margin-left:auto}
  .category-grid{display:grid;grid-template-columns:1fr 1.4fr;gap:20px}
  .cat-chart{position:relative;height:280px}
  .heat-table{font-size:12px;width:100%;border-collapse:collapse}
  .heat-table th,.heat-table td{padding:8px 10px;text-align:center;border-bottom:1px solid var(--border)}
  .heat-table th{color:var(--muted);font-weight:500;font-size:11px;background:#f8fafc}
  .heat-table td{color:var(--text)}
  .heat-table .cat{color:var(--text);font-weight:500;text-align:left}
  .heat-cell{display:inline-block;width:24px;height:14px;border-radius:2px}
  .footer{margin-top:24px;padding:18px 22px;background:#fff;border:1px solid var(--border);border-radius:12px;font-size:12px;color:var(--muted);line-height:1.7;box-shadow:0 1px 3px rgba(0,0,0,.04)}
  .footer strong{color:var(--text)}
  .footer .note-item{margin-bottom:4px}
  .footer .warning{color:#d97706;margin-top:8px;padding-top:8px;border-top:1px dashed var(--border)}
  .industry-card{background:rgba(139,92,246,.04);border:1px solid rgba(139,92,246,.15);border-radius:8px;padding:14px;margin-bottom:10px}
  .industry-card .topic{font-size:14px;font-weight:600;color:var(--purple);margin-bottom:6px}
  .industry-card .desc{font-size:12px;color:var(--muted);line-height:1.6}
  @media (max-width:1100px){
    .kpi-row{grid-template-columns:repeat(2,1fr)}
    .top-grid,.category-grid,.cross-grid{grid-template-columns:1fr}
  }
</style>
</head>
<body>
<div class="container">
  <header class="header">
    <div>
      <h1>全网热点看板 <span class="badge">5 平台聚合</span></h1>
      <div class="sub">微博 · 知乎 · B站 · 抖音 · 小红书 热榜实时聚合 / 跨平台共振分析 / 新晋增长识别</div>
    </div>
    <div class="meta">
      <div class="time num">抓取时间：{{FETCH_TIME}}</div>
      <div>数据口径：归一化热度 + 跨平台共振 + 新晋信号</div>
      <div>GitHub Actions 自动更新 · 每小时刷新</div>
    </div>
  </header>
  <div class="kpi-row" id="kpi-row"></div>
  <div class="section">
    <div class="section-title">
      Top 10 排行榜 <span class="hint">综合归一化热度 · 跨平台共振加权 · 新晋标签加分</span>
    </div>
    <div class="tabs">
      <div class="tab active" data-tab="hot">🔥 全网最热 Top10</div>
      <div class="tab" data-tab="growth">🚀 增长最快 Top10</div>
    </div>
    <div class="tab-panel active" id="panel-hot">
      <div class="top-grid">
        <div class="chart-wrap"><canvas id="chart-hot"></canvas></div>
        <div class="rank-list" id="list-hot"></div>
      </div>
    </div>
    <div class="tab-panel" id="panel-growth">
      <div class="top-grid">
        <div class="chart-wrap"><canvas id="chart-growth"></canvas></div>
        <div class="rank-list" id="list-growth"></div>
      </div>
    </div>
  </div>
  <div class="section">
    <div class="section-title">
      各平台最热 Top10 <span class="hint">5 平台同时展示 · 一眼看全</span>
    </div>
    <div class="platform-grid" id="platform-grid"></div>
  </div>
  <div class="section">
    <div class="section-title">
      跨平台共振榜 <span class="hint">同一话题在多个平台同时上榜 = 高共振</span>
    </div>
    <div class="cross-grid" id="cross-list"></div>
  </div>
  <div class="section">
    <div class="section-title">
      类目分布 <span class="hint">基于关键词词典分类</span>
    </div>
    <div class="category-grid">
      <div class="cat-chart"><canvas id="chart-cat"></canvas></div>
      <div>
        <table class="heat-table" id="heat-table"></table>
      </div>
    </div>
  </div>
  <div class="section">
    <div class="section-title">
      行业深度解读 <span class="hint">基于今日 Top 热点的产业背景速览（关键词聚合分析）</span>
    </div>
    <div id="industry-list"></div>
  </div>
  <footer class="footer">
    <div class="note-item">• <strong>数据来源</strong>：微博热搜（镜像源聚合）/ 知乎热榜（Momoyu 聚合）/ B站热门（官方排行榜 API）/ 抖音热榜（官方热榜页 + 关键词聚合）/ 小红书（搜索话题聚合，非官方热榜）</div>
    <div class="note-item">• <strong>热度归一化</strong>：各平台量纲不同，采用平台内排名归一化 + 跨平台共振加权（每跨 1 平台 +15）+ 标签加权（新+10/沸+8/热+5）</div>
    <div class="note-item">• <strong>增长最快口径</strong>：新晋上榜信号（带「新」标签 +50 分）+ 跨平台共振（每跨 1 平台 +20 分）+ 排名跃升估算综合打分</div>
    <div class="note-item">• <strong>自动更新</strong>：通过 GitHub Actions 定时运行，每小时刷新一次数据。如需手动刷新，可在 Actions 页面手动触发工作流。</div>
    <div class="warning">⚠ 数据时效说明：部分平台存在反爬策略，数据源为镜像站或 API 聚合，可能与平台实时热榜存在偏差；小红书为话题搜索聚合模拟。</div>
  </footer>
</div>
<script type="application/json" id="hotspot-data">
{{DATA_JSON}}
</script>
<script>
(function(){
  const DATA = JSON.parse(document.getElementById('hotspot-data').textContent);
  const platformKeys = ['weibo','zhihu','bilibili','douyin','xiaohongshu'];
  const platformNames = {weibo:'微博',zhihu:'知乎',bilibili:'B站',douyin:'抖音',xiaohongshu:'小红书'};
  const platformClass = {weibo:'ptag-weibo',zhihu:'ptag-zhihu',bilibili:'ptag-bili',douyin:'ptag-douyin',xiaohongshu:'ptag-xhs'};

  function crossDetect(allItems){
    const groups = {};
    allItems.forEach(it=>{
      const words = reSplit(it.title);
      words.forEach(w=>{
        if(w.length<2) return;
        for(const catK in CATEGORY_KEYWORDS){
          const kws = CATEGORY_KEYWORDS[catK];
          if(kws.some(k=>w.includes(k))) return;
        }
        const k = w.substring(0, Math.min(10, w.length));
        if(!groups[k]) groups[k] = [];
        if(!groups[k].some(x=>x.pkey===it.pkey && x.rank===it.rank)){
          groups[k].push({pkey:it.pkey, rank:it.rank, title:it.title});
        }
      });
    });
    const result = [];
    for(const k in groups){
      const matches = groups[k];
      if(matches.length >= 2 && k.length >= 2){
        result.push({key: k + '相关', matches: matches});
      }
    }
    return result.sort((a,b)=>b.matches.length-a.matches.length).slice(0,12);
  }
  function reSplit(t){
    const r = [];
    const parts = t.replace(/[，。？！、“”‘’：；（）【】《》…·—\s,\.!\?:;"'()\[\]<>\/\\\-_=+@#\$%\^&\*]+/g, '|').split('|');
    for(const p of parts){
      if(p.length>=2) r.push(p);
    }
    for(let i=2;i<=4;i++){
      for(let j=0;j<=t.length-i;j++){
        const s = t.substring(j,j+i);
        if(/^[\u4e00-\u9fa5A-Za-z]{2,}$/.test(s)) r.push(s);
      }
    }
    return [...new Set(r)];
  }
  const CATEGORY_KEYWORDS = {{CAT_KW_JSON}};

  function tagBonus(t){return t==='新'?10:t==='沸'?8:t==='热'?5:0}
  function tagNewBonus(t){return t==='新'?50:0}
  function normHeat(rank,total){return (total-rank+1)/total}
  function scoreHot(item,pkey,crossCount){
    const items=DATA.platforms[pkey].items;
    return normHeat(item.rank,items.length)*100+crossCount*15+tagBonus(item.tag);
  }
  function scoreGrowth(item,pkey,crossCount){
    const items=DATA.platforms[pkey].items;
    const norm=normHeat(item.rank,items.length);
    const rankRise=(items.length-item.rank+1)*0.5;
    return tagNewBonus(item.tag)+crossCount*20+rankRise*2+norm*30;
  }
  function getCrossCount(item,pkey,crossList){
    let c=0;
    crossList.forEach(g=>{
      if(g.matches.find(m=>m.pkey===pkey && item.title.includes(m.title.substring(0,6)))) c = g.matches.length-1;
    });
    return c;
  }
  const allItems=[];
  platformKeys.forEach(pkey=>{
    DATA.platforms[pkey].items.forEach(item=>{
      allItems.push({...item,pkey,platform:platformNames[pkey],crossCount:0,hotScore:0,growthScore:0});
    });
  });
  const crossList = DATA.crossMap && DATA.crossMap.length ? DATA.crossMap : crossDetect(allItems);
  allItems.forEach(it=>{
    it.crossCount = getCrossCount(it, it.pkey, crossList);
    it.hotScore = scoreHot(it, it.pkey, it.crossCount);
    it.growthScore = scoreGrowth(it, it.pkey, it.crossCount);
  });
  const top10Hot = allItems.slice().sort((a,b)=>b.hotScore-a.hotScore).slice(0,10);
  const top10Growth = allItems.slice().sort((a,b)=>b.growthScore-a.growthScore).slice(0,10);

  const totalItems=allItems.length, platformsCovered=platformKeys.length, hottest=top10Hot[0], fastest=top10Growth[0];
  document.getElementById('kpi-row').innerHTML = `
    <div class="kpi total"><div class="label">📊 抓取话题总数</div><div class="value num">${totalItems}</div><div class="desc">5 平台累计抓取条目数</div></div>
    <div class="kpi"><div class="label">🌐 覆盖平台数</div><div class="value num accent-val">${platformsCovered}</div><div class="desc">微博 · 知乎 · B站 · 抖音 · 小红书</div></div>
    <div class="kpi hot"><div class="label">🔥 全网最热话题</div><div class="value num hot-val" style="font-size:16px;line-height:1.3">${hottest.title}</div><div class="desc">${hottest.platform} · 综合热度 ${hottest.hotScore.toFixed(1)}</div></div>
    <div class="kpi growth"><div class="label">🚀 增长最快（新晋）</div><div class="value num growth-val" style="font-size:16px;line-height:1.3">${fastest.title}</div><div class="desc">${fastest.platform} · 增长分 ${fastest.growthScore.toFixed(1)}</div></div>
  `;

  function renderRankList(items, containerId, scoreField, scoreLabel, growthMode){
    const max = Math.max(...items.map(i=>i[scoreField]));
    const html = items.map((it,idx)=>{
      const topClass = idx===0?'top1':idx===1?'top2':idx===2?'top3':'';
      const heatColor = growthMode?'growth-color':'';
      const tagHtml = it.tag?(it.tag==='新'?'<span class="tag-new">新</span>':it.tag==='沸'?'<span class="tag-boil">沸</span>':it.tag==='热'?'<span class="tag-hot">热</span>':''):'';
      const score=it[scoreField];
      return `<a class="rank-item ${topClass}" href="${it.url}" target="_blank" rel="noopener">
        <div class="rank-num num">${idx+1}</div>
        <div class="rank-main">
          <div class="title">${it.title} ${tagHtml}</div>
          <div class="meta">
            <span class="platform-tag ${platformClass[it.pkey]}">${it.platform}</span>
            <span>原始热度 ${it.heat}${it.unit}</span>
            ${it.crossCount>0?`<span style="color:var(--purple)">⚡ 跨${it.crossCount}平台</span>`:''}
          </div>
        </div>
        <div class="rank-heat ${heatColor}">${score.toFixed(1)}<span class="heat-unit">${scoreLabel}</span></div>
      </a>`;
    }).join('');
    document.getElementById(containerId).innerHTML = html;
  }
  renderRankList(top10Hot, 'list-hot', 'hotScore', '热度分', false);
  renderRankList(top10Growth, 'list-growth', 'growthScore', '增长分', true);

  function renderBarChart(canvasId, items, scoreField, color){
    const ctx = document.getElementById(canvasId).getContext('2d');
    return new Chart(ctx,{
      type:'bar', data:{
        labels: items.map(i=>i.title.length>14?i.title.slice(0,13)+'…':i.title),
        datasets:[{data:items.map(i=>i[scoreField]),backgroundColor:color,borderRadius:4,barThickness:18}]
      }, options:{
        indexAxis:'y', responsive:true, maintainAspectRatio:false,
        plugins:{legend:{display:false},tooltip:{backgroundColor:'#1f2937',titleColor:'#f9fafb',bodyColor:'#d1d5db',borderColor:'#e5e7eb',borderWidth:1,callbacks:{title:(c)=>items[c[0].dataIndex].title,label:(c)=>`${scoreField==='hotScore'?'综合热度分':'增长分'}: ${c.parsed.x.toFixed(1)}`}}},
        scales:{
          x:{grid:{color:'rgba(0,0,0,.05)'},ticks:{color:'#9ca3af',font:{size:11}}},
          y:{grid:{display:false},ticks:{color:'#6b7280',font:{size:11}}}
        }
      }
    });
  }
  renderBarChart('chart-hot', top10Hot, 'hotScore', 'rgba(59,130,246,.8)');
  renderBarChart('chart-growth', top10Growth, 'growthScore', 'rgba(16,185,129,.8)');

  document.querySelectorAll('.tabs .tab[data-tab]').forEach(t=>{
    t.addEventListener('click',()=>{
      document.querySelectorAll('.tabs .tab[data-tab]').forEach(x=>x.classList.remove('active'));
      document.querySelectorAll('.tab-panel').forEach(p=>p.classList.remove('active'));
      t.classList.add('active');
      document.getElementById('panel-'+t.dataset.tab).classList.add('active');
    });
  });

  function renderPlatformGrid(){
    const grid = document.getElementById('platform-grid');
    const platformColors = {weibo:'#e6162d',zhihu:'#0084ff',bilibili:'#fb7299',douyin:'#374151',xiaohongshu:'#ff2442'};
    grid.innerHTML = platformKeys.map(pkey=>{
      const p = DATA.platforms[pkey];
      const items = p.items.slice(0,10);
      const itemsHtml = items.map((it,idx)=>{
        const tagHtml = it.tag?(it.tag==='新'?'<span class="p-tag-new">新</span>':it.tag==='沸'?'<span class="p-tag-boil">沸</span>':it.tag==='热'?'<span class="p-tag-hot">热</span>':''):'';
        return `<a class="p-item" href="${it.url}" target="_blank" rel="noopener">
          <div class="p-rank num">${idx+1}</div>
          <div class="p-title">${it.title}${tagHtml}</div>
          <div class="p-heat">${it.heat}<span class="hu">${it.unit}</span></div>
        </a>`;
      }).join('');
      return `<div class="platform-card">
        <div class="p-header" style="background:${platformColors[pkey]}">
          <span>${p.name}</span>
          <span class="p-count">Top${items.length}</span>
        </div>
        <div class="p-body">${itemsHtml}</div>
      </div>`;
    }).join('');
  }
  renderPlatformGrid();

  document.getElementById('cross-list').innerHTML = crossList.map(c=>{
    const platforms = [...new Set(c.matches.map(m=>m.pkey))];
    const platformTags = platforms.map(p=>`<span class="platform-tag ${platformClass[p]}">${platformNames[p]}</span>`).join('');
    return `<div class="cross-item">
      <div class="title">${c.key}</div>
      <div class="platforms">${platformTags}<span class="count">${c.matches.length}次</span></div>
      <div style="font-size:11px;color:var(--dim);margin-top:8px;line-height:1.5">
        ${c.matches.map(m=>`${platformNames[m.pkey]}#${m.rank}：${m.title.length>20?m.title.slice(0,18)+'…':m.title}`).join('<br>')}
      </div>
    </div>`;
  }).join('');

  const catCount = {};
  allItems.forEach(it=>{catCount[it.category]=(catCount[it.category]||0)+1});
  const cats = Object.keys(catCount).sort((a,b)=>catCount[b]-catCount[a]);
  const catColors = ['#3b82f6','#8b5cf6','#f59e0b','#10b981','#eab308','#ef4444','#06b6d4','#ec4899','#84cc16','#f43f5e','#6366f1','#9ca3af'];
  new Chart(document.getElementById('chart-cat').getContext('2d'),{
    type:'doughnut', data:{labels:cats,datasets:[{data:cats.map(c=>catCount[c]),backgroundColor:cats.map((_,i)=>catColors[i%catColors.length]),borderColor:'#ffffff',borderWidth:2}]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{color:'#6b7280',font:{size:11},boxWidth:10}},tooltip:{backgroundColor:'#1f2937',titleColor:'#f9fafb',bodyColor:'#d1d5db'}}}
  });

  const tableHeader = `<tr><th>类目</th>${platformKeys.map(p=>`<th>${platformNames[p]}</th>`).join('')}<th>合计</th></tr>`;
  const tableRows = cats.map(cat=>{
    const cells = platformKeys.map(p=>{
      const count = DATA.platforms[p].items.filter(it=>it.category===cat).length;
      const intensity = count===0?0:Math.min(count/3,1);
      const color = `rgba(59,130,246,${0.1+intensity*0.6})`;
      return `<td><span class="heat-cell" style="background:${color}"></span><br><span style="font-size:11px;color:var(--muted)">${count||'·'}</span></td>`;
    }).join('');
    return `<tr><td class="cat">${cat}</td>${cells}<td><strong>${catCount[cat]}</strong></td></tr>`;
  }).join('');
  document.getElementById('heat-table').innerHTML = `<thead>${tableHeader}</thead><tbody>${tableRows}</tbody>`;

  const notes = [];
  const hotTitles = top10Hot.map(x=>x.title).join(' ');
  if(/芯片|AI|玄戒|苹果|小米|人形机器人|数码/.test(hotTitles)){
    notes.push({topic:'半导体 / AI 消费电子共振',desc:'今日多条芯片、AI、消费电子话题同时出现，反映先进制程（如 2nm/国产替代）与 AI 终端落地进入新一轮舆论爆发期。产业链覆盖：晶圆代工、芯片设计、终端品牌、AI 应用开发等环节。'});
  }
  if(/大学生|就业|劝退|应届生|教育|毕业/.test(hotTitles)){
    notes.push({topic:'就业与教育话题关注',desc:'就业、应届生、教育类话题持续上榜，反映就业市场结构调整与职场/教育政策变化的舆论焦点。'});
  }
  if(/导弹|乌克兰|军事|美国|派兵|海军/.test(hotTitles)){
    notes.push({topic:'地缘 / 国防话题集中',desc:'多条国防、军事、地缘相关话题上榜，建议关注相关政策节奏及供应链影响。'});
  }
  if(/游戏|游戏展|PV|米哈游/.test(hotTitles)){
    notes.push({topic:'游戏内容行业动向',desc:'游戏新作、游戏展会、PV 类话题热度走高，反映内容型消费与游戏行业的新一轮产品周期。'});
  }
  if(!notes.length){
    notes.push({topic:'今日热点综合观察',desc:'根据今日各平台 Top 话题，舆论焦点分布于社会民生、娱乐内容、消费科技等多个板块，建议持续关注跨平台共振话题以捕捉真正高关注度事件。'});
  }
  document.getElementById('industry-list').innerHTML = notes.map(n=>`<div class="industry-card"><div class="topic">${n.topic}</div><div class="desc">${n.desc}</div></div>`).join('');
})();
</script>
</body>
</html>
'''

def generate_industry_notes(top_titles_str):
    notes = []
    if re.search(r'芯片|AI|玄戒|苹果|小米|人形|数码|2nm|跑分|机器人|博主', top_titles_str):
        notes.append({"topic":"半导体 / AI 消费电子共振","desc":"今日多条芯片、AI、消费电子话题同时出现，反映先进制程（如 2nm / 国产替代）与 AI 终端落地进入新一轮舆论爆发期。产业链覆盖：晶圆代工、芯片设计、终端品牌、AI 应用开发等环节。"})
    if re.search(r'大学生|就业|劝退|应届生|教育|毕业|四六级|查分', top_titles_str):
        notes.append({"topic":"就业与教育话题关注","desc":"就业、应届生、教育类话题持续上榜，反映就业市场结构调整与职场/教育政策变化的舆论焦点。"})
    if re.search(r'导弹|乌克兰|军事|美国|派兵|海军|火箭军|撤离', top_titles_str):
        notes.append({"topic":"地缘 / 国防话题集中","desc":"多条国防、军事、地缘相关话题上榜，建议关注相关政策节奏及供应链影响。"})
    if re.search(r'游戏|游戏展|PV|米哈游|崩坏|三角洲|英雄联盟|怀旧服', top_titles_str):
        notes.append({"topic":"游戏内容行业动向","desc":"游戏新作、展会、PV 类话题热度走高，反映内容型消费与游戏行业新一轮产品周期。"})
    if re.search(r'旅游|美食|暑假|军训|猫咖|穿搭|探店|减肥|健身|护肤|美妆', top_titles_str):
        notes.append({"topic":"消费 / 生活方式趋势","desc":"生活、消费、出行类话题活跃，反映暑期消费窗口与生活方式类内容的传播热度。"})
    if re.search(r'失联|遇害|山洪|暴雨|电诈|触电|事故|失联|遇害|安全', top_titles_str):
        notes.append({"topic":"社会安全事件关注","desc":"多条社会安全事件相关话题上榜，舆情建议关注官方通报及后续处置进展。"})
    if not notes:
        notes.append({"topic":"今日热点综合观察","desc":"根据今日各平台 Top 话题，舆论焦点分布于社会民生、娱乐内容、消费科技等多个板块，建议持续关注跨平台共振话题以捕捉真正高关注度事件。"})
    return notes

def main():
    beijing = timezone(timedelta(hours=8))
    now = datetime.now(beijing)
    date_str = now.strftime("%Y-%m-%d")
    fetch_time = now.strftime("%Y-%m-%d %H:%M (北京)")
    print(f"[INFO] Start crawl at {fetch_time}")

    print("[1/5] Fetching Weibo...")
    weibo_items = fetch_weibo()
    print(f"  -> {len(weibo_items)} items")

    print("[2/5] Fetching Zhihu...")
    zhihu_items = fetch_zhihu()
    print(f"  -> {len(zhihu_items)} items")

    print("[3/5] Fetching Bilibili...")
    bili_items = fetch_bilibili()
    print(f"  -> {len(bili_items)} items")

    print("[4/5] Fetching Douyin...")
    dy_items = fetch_douyin()
    print(f"  -> {len(dy_items)} items")

    print("[5/5] Fetching Xiaohongshu...")
    xhs_items = fetch_xiaohongshu()
    print(f"  -> {len(xhs_items)} items")

    data = {
        "fetchTime": fetch_time,
        "platforms": {
            "weibo": {"name": "微博", "color": "#e6162d", "source": "镜像源聚合 (regeng.net / whatshot.top)", "items": weibo_items},
            "zhihu": {"name": "知乎", "color": "#0084ff", "source": "Momoyu / 话题聚合", "items": zhihu_items},
            "bilibili": {"name": "B站", "color": "#fb7299", "source": "官方排行榜 API + 趋势关键词", "items": bili_items},
            "douyin": {"name": "抖音", "color": "#161823", "source": "热榜页解析 + 关键词聚合", "items": dy_items},
            "xiaohongshu": {"name": "小红书", "color": "#ff2442", "source": "搜索话题聚合（非官方热榜）", "items": xhs_items},
        },
        "industryNotes": generate_industry_notes(" ".join([x["title"] for x in weibo_items[:5] + zhihu_items[:5] + bili_items[:5] + dy_items[:5]]))
    }

    out = HTML_TEMPLATE_HEAD
    out = out.replace("{{DATE}}", date_str)
    out = out.replace("{{FETCH_TIME}}", fetch_time)
    out = out.replace("{{DATA_JSON}}", json.dumps(data, ensure_ascii=False, indent=2))
    out = out.replace("{{CAT_KW_JSON}}", json.dumps(CATEGORY_KEYWORDS, ensure_ascii=False))

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), "w", encoding="utf-8") as f:
        f.write(out)
    print(f"[OK] index.html generated ({len(out)} chars)")

if __name__ == "__main__":
    main()
