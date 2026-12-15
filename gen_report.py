"""生成HTML格式的抓取结果预览报告"""
import asyncio
import datetime
import sys

sys.path.insert(0, '.')

from spiders import SPIDER_MAP
from utils.http_client import HttpClient

SOURCES = [
    ('jin10', '金十数据', {}),
    ('cls', '财联社', {}),
    ('eastmoney', '东方财富', {}),
    ('gelonghui', '格隆汇', {'channels': ['popular']}),
    ('ths', '同花顺', {}),
    ('stcn', '证券时报', {}),
]


def clean_tag(t):
    if isinstance(t, dict):
        return t.get('name', '')
    elif isinstance(t, str):
        return t
    return ''


async def main():
    results = []

    for src_id, src_name, extra_cfg in SOURCES:
        spider_cls = SPIDER_MAP[src_id]
        http = HttpClient(timeout=10, max_retries=2)
        # 各源默认配置，再用 extra_cfg 覆盖
        cfg = {'channels': ['telegraph', 'live', 'flash', 'news_flash', 'kuaixun']}
        cfg.update(extra_cfg)
        spider = spider_cls(config=cfg, http=http)
        try:
            items = await spider.fetch()
            item_list = []
            for item in items[:8]:
                tags = [clean_tag(t) for t in (item.tags or [])[:5]]
                tags = [t for t in tags if t and len(t) < 20]
                item_list.append({
                    'time': item.publish_datetime.strftime('%m-%d %H:%M') if item.publish_time else '',
                    'importance': item.importance,
                    'title': item.title or (item.content or '')[:80],
                    'content': (item.content or '')[:150],
                    'stocks': item.related_stocks[:5],
                    'tags': tags,
                    'url': item.url,
                })
            results.append({
                'source': src_name,
                'count': len(items),
                'items': item_list,
                'ok': True,
            })
        except Exception as e:
            results.append({
                'source': src_name,
                'count': 0,
                'items': [],
                'ok': False,
                'error': str(e),
            })
        finally:
            await spider.stop()

    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    total = sum(r['count'] for r in results)

    # 构建 HTML
    parts = []
    parts.append('''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>财经快讯抓取结果 - 试运行</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
    background: #f0f2f5;
    color: #1a1a1a;
    padding: 20px;
  }
  .container { max-width: 960px; margin: 0 auto; }
  .header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 30px;
    border-radius: 12px;
    margin-bottom: 20px;
  }
  .header h1 { font-size: 24px; margin-bottom: 8px; }
  .header .meta { font-size: 14px; opacity: 0.9; }
  .stats { display: flex; gap: 12px; margin-top: 16px; flex-wrap: wrap; }
  .stat-item {
    background: rgba(255,255,255,0.2);
    padding: 8px 16px;
    border-radius: 20px;
    font-size: 13px;
  }
  .stat-item .num { font-size: 18px; font-weight: bold; margin-right: 4px; }
  .source-card {
    background: white;
    border-radius: 12px;
    margin-bottom: 16px;
    box-shadow: 0 2px 12px rgba(0,0,0,0.06);
    overflow: hidden;
  }
  .source-header {
    padding: 16px 20px;
    border-bottom: 1px solid #f0f0f0;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .source-title { font-size: 17px; font-weight: 600; }
  .source-badge {
    background: #e8f5e9;
    color: #2e7d32;
    padding: 4px 12px;
    border-radius: 12px;
    font-size: 12px;
  }
  .source-badge.error { background: #ffebee; color: #c62828; }
  .news-list { padding: 0 20px; }
  .news-item {
    padding: 14px 0;
    border-bottom: 1px solid #f5f5f5;
  }
  .news-item:last-child { border-bottom: none; }
  .news-top { display: flex; align-items: center; margin-bottom: 6px; }
  .news-time { color: #999; font-size: 12px; margin-right: 10px; font-family: monospace; }
  .stars { color: #ff9800; font-size: 12px; margin-right: 10px; letter-spacing: 1px; }
  .news-title {
    font-size: 14.5px;
    line-height: 1.5;
    font-weight: 500;
    color: #1a1a1a;
  }
  .news-content {
    color: #666;
    font-size: 13px;
    line-height: 1.6;
    margin-top: 6px;
    margin-bottom: 8px;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .news-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .tag {
    display: inline-block;
    background: #f5f5f5;
    color: #666;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 11px;
  }
  .stock {
    display: inline-block;
    background: #fff3e0;
    color: #e65100;
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 11px;
    font-family: monospace;
  }
  .footer { text-align: center; color: #999; font-size: 12px; padding: 20px; }
  a { color: inherit; text-decoration: none; }
  .news-item:hover .news-title { color: #1976d2; }
</style>
</head>
<body>
<div class="container">
''')

    parts.append(f'''
<div class="header">
  <h1>📡 股票交易信号捕捉系统 - 财经讯息收集</h1>
  <div class="meta">试运行结果 · 抓取时间 {now}</div>
  <div class="stats">
    <div class="stat-item"><span class="num">{total}</span>条快讯</div>
    <div class="stat-item"><span class="num">{len(results)}</span>个数据源</div>
  </div>
</div>
''')

    for r in results:
        badge_cls = '' if r['ok'] else 'error'
        badge_text = f'✓ {r["count"]} 条' if r['ok'] else f'✗ {r.get("error", "失败")}'

        parts.append(f'''
<div class="source-card">
  <div class="source-header">
    <div class="source-title">{r["source"]}</div>
    <div class="source-badge {badge_cls}">{badge_text}</div>
  </div>
  <div class="news-list">''')

        for item in r['items']:
            if item.get('importance_band') == 'RED':
                stars = '红旗'
            else:
                stars = '★' * item['importance'] + '☆' * (5 - item['importance'])
            parts.append(f'''
    <div class="news-item">
      <div class="news-top">
        <span class="news-time">{item["time"]}</span>
        <span class="stars">{stars}</span>
      </div>
      <a href="{item["url"]}" target="_blank">
        <div class="news-title">{item["title"]}</div>
      </a>''')

            if item['content'] and item['content'] != item['title']:
                parts.append(f'      <div class="news-content">{item["content"]}</div>')

            if item['stocks'] or item['tags']:
                parts.append('      <div class="news-meta">')
                for s in item['stocks'][:4]:
                    parts.append(f'<span class="stock">{s}</span>')
                for t in item['tags'][:5]:
                    parts.append(f'<span class="tag">{t}</span>')
                parts.append('</div>')

            parts.append('    </div>')

        parts.append('''
  </div>
</div>''')

    parts.append(f'''
<div class="footer">
  股票交易信号捕捉系统 · 第一阶段讯息收集模块 · {now}
</div>
</div>
</body>
</html>''')

    html = ''.join(parts)
    with open('抓取结果预览.html', 'w', encoding='utf-8') as f:
        f.write(html)

    print(f'报告已生成: 抓取结果预览.html')
    print(f'数据源: {len(results)} 个')
    print(f'总快讯数: {total} 条')


if __name__ == '__main__':
    asyncio.run(main())
