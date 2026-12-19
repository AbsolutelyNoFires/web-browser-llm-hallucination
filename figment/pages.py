"""Built-in pages: the (static) homepage and error pages."""

from __future__ import annotations

from html import escape

HOME_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Google</title>
<style>
  html, body { height: 100%; margin: 0; }
  body { font-family: Arial, Helvetica, sans-serif; color: #202124; background: #fff;
         display: flex; flex-direction: column; }
  header { display: flex; justify-content: flex-end; gap: 15px; padding: 15px 20px; font-size: 13px; align-items: center; }
  header a { color: #202124; text-decoration: none; }
  header a:hover { text-decoration: underline; }
  .avatar { width: 32px; height: 32px; border-radius: 50%; background: #8e44ad; color: #fff;
            display: inline-flex; align-items: center; justify-content: center; font-size: 15px; }
  main { flex: 1; display: flex; flex-direction: column; align-items: center; padding-top: 14vh; }
  .logo { font-family: "Product Sans", "Century Gothic", Arial, sans-serif; font-size: 92px;
          letter-spacing: -4px; user-select: none; margin-bottom: 26px; }
  .logo span:nth-child(1), .logo span:nth-child(4) { color: #4285f4; }
  .logo span:nth-child(2), .logo span:nth-child(6) { color: #ea4335; }
  .logo span:nth-child(3) { color: #fbbc05; }
  .logo span:nth-child(5) { color: #34a853; display: inline-block; transform: rotate(-8deg); }
  form { width: 100%; display: flex; flex-direction: column; align-items: center; }
  .box { width: min(584px, 90vw); display: flex; align-items: center; border: 1px solid #dfe1e5;
         border-radius: 24px; padding: 0 16px; height: 46px; box-sizing: border-box; }
  .box:hover, .box:focus-within { box-shadow: 0 1px 6px rgba(32,33,36,.28); border-color: transparent; }
  .box input { flex: 1; border: none; outline: none; font-size: 16px; padding: 0 12px; height: 100%; background: transparent; }
  .buttons { margin-top: 28px; display: flex; gap: 12px; }
  .buttons button { background: #f8f9fa; border: 1px solid #f8f9fa; border-radius: 4px; color: #3c4043;
                    font-size: 14px; padding: 0 16px; height: 36px; cursor: pointer; }
  .buttons button:hover { border-color: #dadce0; box-shadow: 0 1px 1px rgba(0,0,0,.1); }
  .langs { margin-top: 28px; font-size: 13px; color: #4d5156; }
  .langs a { color: #1a0dab; text-decoration: none; margin: 0 4px; }
  footer { background: #f2f2f2; font-size: 14px; color: #70757a; }
  footer .country { padding: 15px 30px; border-bottom: 1px solid #dadce0; }
  footer .links { display: flex; justify-content: space-between; padding: 0 20px; flex-wrap: wrap; }
  footer .links div { display: flex; }
  footer a { color: #70757a; text-decoration: none; padding: 15px; display: inline-block; }
  footer a:hover { text-decoration: underline; }
</style></head>
<body>
  <header>
    <a href="https://mail.google.com/mail/">Gmail</a>
    <a href="https://www.google.com/imghp">Images</a>
    <a href="https://www.google.com/intl/en/about/products">&#x2637;</a>
    <span class="avatar" title="You (probably)">&#x1F642;</span>
  </header>
  <main>
    <div class="logo" title="Results may be entirely imaginary"><span>G</span><span>o</span><span>o</span><span>g</span><span>l</span><span>e</span></div>
    <form action="https://www.google.com/search" method="get">
      <div class="box">
        <span>&#x1F50D;</span>
        <input name="q" autocomplete="off" autofocus aria-label="Search">
        <span title="Search by daydream">&#x1F4AD;</span>
      </div>
      <div class="buttons">
        <button type="submit" name="btnK" value="Google Search">Google Search</button>
        <button type="submit" name="btnI" value="I'm Feeling Delusional">I'm Feeling Delusional</button>
      </div>
    </form>
    <div class="langs">Google offered in: <a href="https://www.google.com/setprefs?hl=imaginary">Imaginary</a></div>
  </main>
  <footer>
    <div class="country">Somewhere that doesn't exist</div>
    <div class="links">
      <div><a href="https://about.google/">About</a><a href="https://ads.google.com/">Advertising</a><a href="https://www.google.com/services/">Business</a><a href="https://www.google.com/search/howsearchworks/">How Search works</a></div>
      <div><a href="https://policies.google.com/privacy">Privacy</a><a href="https://policies.google.com/terms">Terms</a><a href="https://www.google.com/preferences">Settings</a></div>
    </div>
  </footer>
</body></html>
"""


def error_page(heading: str, detail: str, hint: str = "") -> str:
    hint_html = f"<p class='hint'>{escape(hint)}</p>" if hint else ""
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{escape(heading)}</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #fdf6ff; color: #3b2f4a;
         display: flex; justify-content: center; padding-top: 12vh; margin: 0; }}
  .card {{ max-width: 560px; padding: 0 24px; }}
  .face {{ font-size: 72px; }}
  h1 {{ font-size: 26px; margin: 12px 0; }}
  p {{ line-height: 1.5; }}
  .detail {{ font-family: ui-monospace, monospace; font-size: 13px; background: #f1e6f7;
             padding: 10px 12px; border-radius: 8px; white-space: pre-wrap; word-break: break-word; }}
  .hint {{ color: #7a6a8a; }}
</style></head>
<body><div class="card">
  <div class="face">&#x1F635;&#x200D;&#x1F4AB;</div>
  <h1>{escape(heading)}</h1>
  <p class="detail">{escape(detail)}</p>
  {hint_html}
  <p class="hint">Press reload to try imagining it again.</p>
</div></body></html>
"""
