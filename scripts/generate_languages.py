"""Aggregate selected GitHub language endpoints without logging repository details."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.request import Request, build_opener, HTTPRedirectHandler
from xml.sax.saxutils import escape

COLORS = {'Python': '#3572A5', 'Java': '#b07219', 'JavaScript': '#f1e05a', 'TypeScript': '#3178c6', 'HTML': '#e34c26', 'CSS': '#663399', 'Kotlin': '#A97BFF', 'Shell': '#89e051', 'C++': '#f34b7d', 'C': '#555555', 'Dart': '#00B4AB', 'Other': '#8b949e'}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def repositories(raw):
    items = json.loads(raw)
    if not isinstance(items, list) or not items or len(items) > 100:
        raise ValueError('Invalid selection')
    if any(not isinstance(x, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', x) for x in items):
        raise ValueError('Invalid selection')
    if len({x.lower() for x in items}) != len(items):
        raise ValueError('Duplicate selection')
    return items

def fetch(repo, token):
    request = Request('https://api.github.com/repos/' + repo + '/languages', headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'profile-language-statistics'})
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        payload = response.read(1048577)
        if len(payload) > 1048576:
            raise ValueError('Oversized response')
        return json.loads(payload)

def aggregate(payloads):
    totals = {}
    for data in payloads:
        if not isinstance(data, dict):
            raise ValueError('Invalid data')
        for name, size in data.items():
            if not isinstance(name, str) or not name.strip() or len(name) > 100 or any(ord(c) < 32 or ord(c) > 0xFFFF for c in name):
                raise ValueError('Invalid language')
            if type(size) is not int or size < 0:
                raise ValueError('Invalid byte count')
            if size:
                totals[name] = totals.get(name, 0) + size
    if not totals:
        raise ValueError('No detected languages')
    return totals

def distribution(totals):
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    if len(ordered) > 8:
        ordered = ordered[:8] + [('Other', sum(v for _, v in ordered[8:]))]
    return ordered

def rows(totals):
    ordered = distribution(totals)
    total = sum(totals.values())
    # Largest remainder rounding makes the displayed percentages sum to 100.0.
    units = [v * 1000 // total for _, v in ordered]
    rank = sorted(range(len(ordered)), key=lambda i: -(ordered[i][1] * 1000 % total))
    for i in rank[:1000 - sum(units)]:
        units[i] += 1
    return [(name, units[i] / 10) for i, (name, _) in enumerate(ordered)]

def render(totals):
    data = rows(totals)
    height = 174 + 32 * len(data)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="{height}" viewBox="0 0 640 {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Detected source-code composition</title><desc id="desc">Aggregate language byte counts across selected repositories, not programming proficiency.</desc>',
        '<style>text{font-family:system-ui,sans-serif;fill:#19191f;font-size:15px}.card{fill:#f5f3ef;stroke:#cbc5d2}.note{font-size:12px}.heading{fill:#5b35b1;font-size:21px;font-weight:600}@media(prefers-color-scheme:dark){text{fill:#f5f1f8}.card{fill:#101014;stroke:#3d3053}.heading{fill:#bda5ff}}</style>',
        f'<rect class="card" x="1" y="1" width="638" height="{height-2}" rx="12"/>',
        '<text class="heading" x="24" y="37">Source-code composition</text>']
    parts.append('<defs><clipPath id="bar"><rect x="24" y="58" width="592" height="14" rx="7"/></clipPath></defs>')
    offset = 24.0
    total = sum(totals.values())
    for name, size in distribution(totals):
        width = 592 * size / total
        parts.append(f'<rect class="segment" x="{offset:.9f}" y="58" width="{width:.9f}" height="14" fill="{COLORS.get(name, "#a78bfa")}" clip-path="url(#bar)"><title>{escape(name)}</title></rect>')
        offset += width
    for i, (name, percent) in enumerate(data):
        y = 108 + i * 32
        label = '&lt;0.1' if percent == 0 else f'{percent:.1f}'
        parts.append(f'<circle cx="30" cy="{y-5}" r="6" fill="{COLORS.get(name, "#a78bfa")}"/><text x="48" y="{y}">{escape(name)}</text><text x="610" y="{y}" text-anchor="end">{label}%</text>')
    parts.append(f'<text x="24" y="{height-28}" class="note">Detected source-code composition, not programming proficiency.</text></svg>')
    return '\n'.join(parts) + '\n'

def generate(destination, selection, token, getter=fetch):
    if not token or not token.strip():
        raise ValueError('Missing token')
    svg = render(aggregate(getter(repo, token) for repo in repositories(selection)))
    path = Path(destination)
    if path.exists() and path.read_text(encoding='utf-8') == svg:
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(svg)
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()

if __name__ == '__main__':
    try:
        generate('languages.svg', os.environ.get('METRICS_REPOSITORIES', ''), os.environ.get('METRICS_READ_TOKEN', ''))
    except Exception:
        print('Language generation failed; previous SVG preserved. Check secret configuration, API availability and rate limits.', file=sys.stderr)
        sys.exit(1)
