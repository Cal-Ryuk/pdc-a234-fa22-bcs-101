"""Renders terminal-style screenshots of election/election_log.txt (before/after the kill)."""
import asyncio, html, re, sys
from playwright.async_api import async_playwright
lines = open("election/election_log.txt").read().splitlines()
kill = next(i for i, l in enumerate(lines) if "KILL -9 leader node4" in l)
agree = next(i for i, l in enumerate(lines) if "agree on leader node3" in l)
def esc(l):
    h = html.escape(l)
    for k, c in (("COORDINATOR", "#7ee787"), ("ELECTION", "#f0c674"), ("LEADER_DOWN", "#ff7b72"), ("HB_MISS", "#ffa657"),
                 ("I_AM_LEADER", "#7ee787"), ("KILL -9", "#ff7b72"), ("PASS", "#7ee787")):
        h = h.replace(k, f'<b style="color:{c}">{k}</b>')
    return h
def page(title, body_lines, hl=()):
    rows = []
    for i, l in enumerate(body_lines):
        bg = "background:#3a2f00;" if i in hl else ""
        rows.append(f'<div style="{bg}">{esc(l)}</div>')
    return f"""<html><body style="margin:0;background:#0d1117"><div style="font:12px/1.35 'DejaVu Sans Mono',monospace;color:#c9d1d9;padding:10px 14px;width:1060px;white-space:pre">
<div style="color:#8b949e">zain@pdc:~/pdc-a234-fa22-bcs-101/election$ {html.escape(title)}</div>{''.join(rows)}</div></body></html>"""
before = lines[:5] + ["   ... (boot-time elections; each booting node starts one and node4 bullies it) ..."] + lines[107:108] + ["   ..."] + lines[137:kill] + ["   (no lines for 3.7 s: heartbeats to node4 succeed silently - cluster steady with node4 as leader)"]
first_detect = next(i for i in range(kill, agree) if "LEADER_DOWN" in lines[i])
after = lines[kill:agree + 1]
hl = {0, first_detect - kill, len(after) - 1}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await b.new_page(viewport={"width": 1120, "height": 200}, device_scale_factor=2)
        for name, title, body, h in (("election_before", "less election_log.txt   # BEFORE the kill: node4 elected and announced as leader", before, set()),
                                     ("election_after", "sed -n '/KILL -9 leader node4/,/agree on leader node3/p' election_log.txt", after, hl)):
            await pg.set_content(page(title, body, h))
            await pg.screenshot(path=f"report/fig/{name}.png", full_page=True)
        await b.close()
asyncio.run(main())
print("kill line", lines[kill]); print("detect line", lines[first_detect]); print("agree line", lines[agree])
