"""Draws the animated download counter in the README, from GitHub's own release numbers.

Usage: python .github/downloads.py picture.svg   (run every hour by .github/workflows/downloads.yml)
"""
import json
import os
import sys
import urllib.request


def total(repo):
    q = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases?per_page=100", headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"):
        q.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    return sum(a["download_count"] for r in json.load(urllib.request.urlopen(q, timeout=30)) for a in r["assets"])


def svg(n):
    text, W, H, step, x = f"{n:,}", 440, 132, 62, 132
    css, cols, commas = [], [], []
    for i, ch in enumerate(text):
        if ch == ",":
            commas.append(f'<text x="{x}" y="78" class="n">,</text>'); x += 17; continue
        end = 10 + int(ch) if int(ch) or i else int(ch)
        css.append(f"@keyframes d{i}{{0%{{transform:translateY(0)}}{14 + i * 4}%,100%{{transform:translateY(-{end * step}px)}}}}.d{i}{{transform:translateY(-{end * step}px);animation:d{i} 12s cubic-bezier(.16,.84,.3,1) infinite}}")
        cols.append(f'<g class="d{i}">' + "".join(f'<text x="{x}" y="{78 + k * step}" class="n">{k % 10}</text>' for k in range(end + 1)) + "</g>"); x += 35
    end = x + 4
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="InkCast has been downloaded {n:,} times">
<defs><linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a1220"/><stop offset=".4" stop-color="#10131d"/><stop offset="1" stop-color="#0f3a78"/></linearGradient><clipPath id="c"><rect x="120" y="26" width="300" height="60"/></clipPath></defs>
<style>.n{{font:800 56px 'Segoe UI',system-ui,-apple-system,sans-serif;fill:#fff}}.l{{font:600 17px 'Segoe UI',system-ui,-apple-system,sans-serif;fill:#c4cad8}}
{"".join(css)}
@keyframes ink{{0%,18%{{stroke-dashoffset:400}}32%,100%{{stroke-dashoffset:0}}}}.ink{{stroke-dasharray:400;animation:ink 12s ease-in-out infinite}}
@keyframes drop{{0%,60%,100%{{transform:translateY(0)}}30%{{transform:translateY(7px)}}}}.a{{animation:drop 1.6s ease-in-out infinite}}
@keyframes ring{{0%{{r:36px;opacity:.55}}100%{{r:52px;opacity:0}}}}.r{{animation:ring 2.4s ease-out infinite}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect width="{W}" height="{H}" rx="16" fill="url(#b)"/>
<circle class="r" cx="66" cy="66" r="36" fill="none" stroke="#ff3b30" stroke-width="3"/><circle cx="66" cy="66" r="36" fill="#ff3b30"/>
<g fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><g class="a"><path d="M66 46v25M55 61l11 11 11-11"/></g><path d="M50 85h32"/></g>
<g clip-path="url(#c)">{"".join(cols)}</g>{"".join(commas)}
<path class="ink" d="M132 91q{(end - 132) / 4:.0f} -7 {(end - 132) / 2:.0f} 0t{(end - 132) / 2:.0f} -1" fill="none" stroke="#ff3b30" stroke-width="5" stroke-linecap="round"/>
<text x="133" y="116" class="l">downloads and counting</text></svg>'''


if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else total(os.environ.get("GITHUB_REPOSITORY") or "ssfshad/inkcast")
    open(sys.argv[1], "w", encoding="utf-8").write(svg(n)); print(n)
