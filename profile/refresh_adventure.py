"""Refresh GitHub contributions and GitHubCard stats in adventure.svg. Python 3.10+."""
from html.parser import HTMLParser
from urllib.request import urlopen, Request
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from http.client import HTTPException
from datetime import date

class Graph(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.count = ''
        self.heading = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == 'h2' and attr.get('id') == 'js-contribution-activity-description':
            self.heading = True
        if 'data-date' in attr and 'data-level' in attr:
            self.cells[date.fromisoformat(attr['data-date'])] = int(attr['data-level'])

    def handle_data(self, data):
        if self.heading:
            self.count += data

    def handle_endtag(self, tag):
        if tag == 'h2':
            self.heading = False

def heatmap(html):
    g = Graph()
    g.feed(html)
    dates = sorted(g.cells)
    count = re.search(r'([\d,]+)\s+contributions?\b', g.count)
    if not count or not 360 <= len(dates) <= 371 or (dates[-1]-dates[0]).days+1 != len(dates):
        raise ValueError("Unexpected GitHub contribution data; previous SVG retained.")
    palette = ['#4b426a','#9266ac','#ee88a4','#ffb364','#fff18d']
    start = (dates[0].weekday()+1)%7
    if any(level not in range(5) for level in g.cells.values()):
        raise ValueError("Unknown contribution level")
    cols = (start+len(dates)+6)//7
    step = 583/cols
    total = int(count.group(1).replace(',', ''))
    lines = [f'<g id="contributions"><title>{total:,} contributions · {dates[0]} to {dates[-1]}</title>',
             f'<text x="118" y="362" font-size="41" text-anchor="middle" font-family="DejaVu Sans,Arial,sans-serif" font-weight="bold" fill="#ffdb82" letter-spacing="-2">{total:,}</text>',
             ]
    for i,d in enumerate(dates,start):
        x, y = 216+i//7*step, 331+i%7*11
        lines.append(f'<rect x="{x:.2f}" y="{y}" width="9" height="9" rx="1" fill="{palette[g.cells[d]]}"/>')
    return '\n'.join(lines) + '\n</g>'

# GitHubCard provides the same rank and totals as the original profile card.
def stats(source):
    root = ET.fromstring(source)
    block = root.find('.//{*}g[@clip-path="url(#widget-clip-stats)"]')
    if block is None:
        raise ValueError('GitHubCard stats panel missing')
    texts = [''.join(t.itertext()).strip() for t in block.findall('.//{*}text')]
    if "starwey604's GitHub Stats" not in texts:
        raise ValueError('Unexpected GitHubCard subject')
    def read(label):
        i = texts.index(label)
        value = texts[i+1].replace(',', '') if i+1 < len(texts) else ''
        if not re.fullmatch(r'[0-9]{1,8}(?:\.[0-9]+)?[kKmM]?', value):
            raise ValueError(f'Invalid GitHubCard count: {label}')
        if len(value)>4 and value.isdigit():
            val = int(value)
            value = f'{val/1000:.0f}k' if val<1000000 else f'{val/1000000:.0f}m'
        return value
    rank, = [t for t in texts if re.fullmatch(r'[SABCDF]{1,3}[-+]?',t)]
    stars,prs,issues = map(read, ('Total Stars Earned:', 'Total PRs:', 'Total Issues:'))
    lines = [f'<g id="stats"><title>GitHubCard rank {rank} · {stars} stars · {prs} pull requests · {issues} issues</title>']
    size = min(1, 62/(len(rank)*31))
    lines.append(f'<g transform="translate(989 86) scale({size:.3f})">')
    for i,c in enumerate(rank):
        x = (i-(len(rank)-1)/2)*31
        lines.append(f'<use xlink:href="#grade{ord(c)}" x="{x}"/>')
    lines.append('</g>')
    for x,value in [(93,stars),(239,prs),(366,issues)]:
        size = min(23, 55/len(value))
        lines.append(f'<text x="{x}" y="189" font-family="DejaVu Sans,Arial,sans-serif" text-anchor="middle" font-weight="bold" font-size="{size:g}" fill="#fff5d0">{value}</text>')
    return ''.join(lines)+'</g>'

def fetch(url):
    req = Request(url,headers={"User-Agent":"Adventure-Profile","Accept-Language":"en"})
    with urlopen(req, timeout=30) as response:
        return response.read().decode()

def update(svg):
    old = svg.read_text(encoding='utf-8')
    new = old
    failures = []
    for key,url,render in [
        ('calendar','https://github.com/users/starwey604/contributions',heatmap),
        ('stats','https://githubcard.com/starwey604.svg',stats),
    ]:
        try:
            data = render(fetch(url))
            begin,end = f'<!--{key}-->',f'<!--/{key}-->'
            new,n = re.subn(begin+'.*?'+end,lambda _:begin+data+end,new,flags=re.S)
            if n!=1:
                raise RuntimeError(f'Expected one {key} block in adventure.svg')
            print(key, re.search(r"<title>([^<]+)</title>", data).group(1))
        except (OSError, HTTPException, ValueError, ET.ParseError) as exc:
            failures.append(key)
            print(f'::warning::{key} refresh failed; keeping previous values: {exc}')
    if len(failures)==2:
        raise RuntimeError('Neither data source could be refreshed')
    if new != old:
        ET.fromstring(new)
        svg.write_text(new, encoding='utf-8')
    else:
        print('Card unchanged; no commit needed.')

if __name__ == '__main__':
    update(Path(__file__).with_name('adventure.svg'))
