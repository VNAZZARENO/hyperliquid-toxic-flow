"""Page captures and frame-by-frame clip (system Chrome, headless)."""
import subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
import config as C

URL = (C.ROOT/'visualization/index.html').as_uri()
FPS, SECONDS, POSTER = 30, 12, .945


def shots(tmp):
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome', headless=True)
        for w, h in ((1440, 900), (390, 844)):
            c = b.new_context(viewport=dict(width=w, height=h), device_scale_factor=1 if w > 500 else 2, reduced_motion='reduce')
            g, log = c.new_page(), []
            g.on('console', lambda m: log.append(m.text)); g.on('pageerror', lambda x: log.append(str(x)))
            g.on('request', lambda r: r.url.startswith('http') and log.append('NETWORK '+r.url))
            g.goto(URL); g.wait_for_timeout(2000)
            H = g.evaluate('document.body.scrollHeight'); step = 1500 if w > 500 else 1800
            for i, y in enumerate(range(0, H, step)):
                g.screenshot(path=str(tmp/f'page_{w}_{i}.png'), full_page=True, clip=dict(x=0, y=y, width=w, height=min(step, H-y)))
            print(w, 'overflow', g.evaluate('document.documentElement.scrollWidth-innerWidth'), 'height', H, log)
        b.close()


def clip(tmp, only=None):
    n = FPS*SECONDS
    with sync_playwright() as p:
        b = p.chromium.launch(channel='chrome', headless=True)
        g = b.new_page(viewport=dict(width=1080, height=1080)); g.goto(URL+'?clip=1'); g.evaluate('window.ready')
        for i in only or range(n):
            g.evaluate(f'renderFrame({i/n})'); g.screenshot(path=str(tmp/f'f{i:04d}.png'))
        b.close()
    if only is None:
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', str(tmp/'f%04d.png'), '-c:v', 'libx264', '-threads', '2', '-crf', '18',
                        '-preset', 'slow', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(C.OUT/'clip.mp4')], check=True)
        (C.OUT/'poster.png').write_bytes((tmp/f'f{round(POSTER*n):04d}.png').read_bytes())


if __name__ == '__main__':
    t = Path(sys.argv[2]); t.mkdir(parents=True, exist_ok=True)
    shots(t) if sys.argv[1] == 'shots' else clip(t, [int(x) for x in sys.argv[3:]] or None)
