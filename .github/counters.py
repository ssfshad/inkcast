"""Draws the two animated counters in the README: downloads and page views.

Usage: python .github/counters.py folder   (run every hour by .github/workflows/counters.yml)
The folder holds the last pictures and counters.json; both are updated.
"""
import json
import os
import re
import sys
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY") or "ssfshad/inkcast"
VIEWS_URL = "https://komarev.com/ghpvc/?username=ssfshad-inkcast"
VIEWS_BEFORE = 232          # GitHub's own count of the two weeks before this counter started. GitHub forgets older
                            # views, so the real lifetime number is higher: that is what the + on the picture says

ARROW = ('<g fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">'
         '<g class="a"><path d="M66 46v25M55 61l11 11 11-11"/></g><path d="M50 85h32"/></g>')
EYE = ('<g class="e"><path d="M44 66q22-27 44 0q-22 27-44 0z" fill="none" stroke="#fff" stroke-width="5.5" stroke-linejoin="round"/>'
       '<circle cx="66" cy="66" r="7.5" fill="#fff"/></g>')


def get(url, **headers):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return r.read().decode()


def downloads():
    head = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        head["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    releases = json.loads(get(f"https://api.github.com/repos/{REPO}/releases?per_page=100", **head))
    return sum(a["download_count"] for r in releases for a in r["assets"])


def views(old):
    """Asking for the number counts as a view too, so our own questions are taken off again."""
    picture = get(VIEWS_URL, **{"User-Agent": "inkcast-readme"})
    numbers = re.findall(r">\s*(\d[\d,]*)\s*<", picture)
    if not numbers:
        raise ValueError("no number in the view counter")
    asked = old.get("asked", 0) + 1
    return max(old.get("views", 0), int(numbers[-1].replace(",", "")) - asked + VIEWS_BEFORE), asked


def svg(n, what, color, icon, label, plus=False):
    text, w, h, step, x = f"{n:,}", 440, 132, 62, 132
    css, cols, commas = [], [], []
    for i, ch in enumerate(text):
        if ch == ",":
            commas.append(f'<text x="{x}" y="78" class="n">,</text>')
            x += 17
            continue
        end = 10 + int(ch) if int(ch) or i else 0
        css.append(f"@keyframes d{i}{{0%{{transform:translateY(0)}}{14 + i * 4}%,100%{{transform:translateY(-{end * step}px)}}}}"
                   f".d{i}{{transform:translateY(-{end * step}px);animation:d{i} 12s cubic-bezier(.16,.84,.3,1) infinite}}")
        cols.append(f'<g class="d{i}">' + "".join(f'<text x="{x}" y="{78 + k * step}" class="n">{k % 10}</text>' for k in range(end + 1)) + "</g>")
        x += 35
    if plus:
        commas.append(f'<text x="{x + 3}" y="76" class="n">+</text>')
        x += 38
    line = x + 4 - 132
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="InkCast: {n:,}{"+" if plus else ""} {what}">
<defs><linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a1220"/><stop offset=".4" stop-color="#10131d"/><stop offset="1" stop-color="#0f3a78"/></linearGradient><clipPath id="c"><rect x="120" y="26" width="300" height="60"/></clipPath></defs>
<style>.n{{font:800 56px 'Segoe UI',system-ui,-apple-system,sans-serif;fill:#fff}}.l{{font:600 17px 'Segoe UI',system-ui,-apple-system,sans-serif;fill:#c4cad8}}
{"".join(css)}
@keyframes ink{{0%,18%{{stroke-dashoffset:400}}32%,100%{{stroke-dashoffset:0}}}}.ink{{stroke-dasharray:400;animation:ink 12s ease-in-out infinite}}
@keyframes drop{{0%,60%,100%{{transform:translateY(0)}}30%{{transform:translateY(7px)}}}}.a{{animation:drop 1.6s ease-in-out infinite}}
@keyframes blink{{0%,43%,49%,100%{{transform:scaleY(1)}}46%{{transform:scaleY(.08)}}}}.e{{transform-origin:66px 66px;animation:blink 4s ease-in-out infinite}}
@keyframes ring{{0%{{r:36px;opacity:.55}}100%{{r:52px;opacity:0}}}}.r{{animation:ring 2.4s ease-out infinite}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect width="{w}" height="{h}" rx="16" fill="url(#b)"/>
<circle class="r" cx="66" cy="66" r="36" fill="none" stroke="{color}" stroke-width="3"/><circle cx="66" cy="66" r="36" fill="{color}"/>
{icon}
<g clip-path="url(#c)">{"".join(cols)}</g>{"".join(commas)}
<path class="ink" d="M132 91q{line / 4:.0f} -7 {line / 2:.0f} 0t{line / 2:.0f} -1" fill="none" stroke="{color}" stroke-width="5" stroke-linecap="round"/>
<text x="133" y="116" class="l">{label}</text></svg>'''


def main(folder):
    state = os.path.join(folder, "counters.json")
    try:
        with open(state, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    new = dict(old)
    try:
        new["downloads"] = downloads()
    except Exception as e:                  # keep the last number
        print("downloads:", e)
    try:
        new["views"], new["asked"] = views(old)
    except Exception as e:
        print("views:", e)
        new.setdefault("views", VIEWS_BEFORE)
    print(new)
    for name, color, icon, label, plus in (("downloads", "#ff3b30", ARROW, "downloads and counting", False),
                                           ("views", "#0a84ff", EYE, "lifetime views", True)):
        if name in new:
            with open(os.path.join(folder, name + ".svg"), "w", encoding="utf-8") as f:
                f.write(svg(new[name], name, color, icon, label, plus))
    with open(state, "w", encoding="utf-8") as f:
        json.dump(new, f)


if __name__ == "__main__":
    main(sys.argv[1])
