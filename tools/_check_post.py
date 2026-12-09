import re, pathlib
s = "2026-12-09-1000-anker-qi2-patent-philips"
html = pathlib.Path(f"docs/{s}.html").read_text()
print("title:", re.search(r"<title>[^<]*", html).group(0))
print("tables:", html.count("<table>"))
print("share btns:", html.count('class="share__btn'))
print("wa.me:", html.lower().count("wa.me"))
print("pin media:", re.findall(r'media=[^"&]*', html))
print("imgs:", sorted(set(re.findall(r'/assets/img/[^"]*', html))))
print("md leak '|---':", html.count("|---"))
print("pct-s leak:", html.count("%s"))
print("h1:", len(re.findall(r"<h1", html)))
print("h2:", len(re.findall(r"<h2", html)))
print("sources block:", "sources" in html.lower())
