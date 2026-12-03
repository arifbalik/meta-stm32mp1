#!/usr/bin/env python3
# The CVE pages and badges for GitHub Pages, from sbom-cve-check's per-recipe reports (yocto-cve-check-manifest
# format) of the recipes this layer builds. $1: deploy directory, $2: output directory.
#
# Writes, for each recipe: cve-<recipe>.json (a shields.io endpoint file), <recipe>.html (every CVE of the recipe
# with its status, score and description) and reports/ (the raw reports). index.html lists the recipes.
# A recipe's report also covers its dependencies, native tools included, so only the recipe's own package counts.
import datetime, html, json, os, shutil, sys

deploy, out = sys.argv[1], sys.argv[2]
commit = os.environ.get('GITHUB_SHA', '')[:12]
server = os.environ.get('GITHUB_SERVER_URL', 'https://github.com') + '/' + os.environ.get('GITHUB_REPOSITORY', '')
RECIPES = {
    'trusted-firmware-a': 'TF-A',
    'optee-os': 'OP-TEE',
    'u-boot': 'U-Boot',
    'linux-yocto': 'Linux',
}
ORDER = {'Unpatched': 0, 'Unknown': 1, 'Patched': 2, 'Ignored': 3}
CSS = '''
body { font: 15px/1.5 system-ui, sans-serif; max-width: 72rem; margin: 2rem auto; padding: 0 1rem; color: #1f2328;
       background: #fff; }
@media (prefers-color-scheme: dark) { body { color: #e6edf3; background: #0d1117; } a { color: #4493f8; }
  th, td { border-color: #30363d !important; } }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid #d1d9e0; padding: .35rem .6rem; text-align: left; vertical-align: top; }
td.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
td:first-child { white-space: nowrap; } th:last-child { width: 60%; }
.Unpatched { color: #cf222e; font-weight: 600; } .Patched { color: #1a7f37; } .Ignored, .Unknown { color: #59636e; }
small { color: #59636e; }
'''
os.makedirs(os.path.join(out, 'reports'), exist_ok=True)
now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
source = f'meta-stm32mp1 <a href="{server}/commit/{commit}">{commit}</a>, ' if commit else ''
footer = (f'<p><small>{source}scanned {now} with OpenEmbedded-Core\'s sbom-cve-check for the STM32MP135F-DK. '
          'Counts are of each recipe\'s own CVEs, not of its build dependencies.</small></p>')


def page(title, body):
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><style>{CSS}</style></head>'
            f'<body>{body}{footer}</body></html>\n')


def score(issue):
    for key in ('scorev4', 'scorev3', 'scorev2'):
        value = issue.get(key)
        if value not in (None, '', '0.0', 0):
            return f'{value} <small>({key[-2:]})</small>'
    return ''


rows = []
for recipe, name in RECIPES.items():
    base = f'{recipe}-recipe-sbom.sbom-cve-check'
    report = os.path.join(deploy, f'{base}.yocto.json')
    packages = json.load(open(report))['package']
    own = [p for p in packages if p.get('name') == recipe]
    if not own:
        sys.exit(f'{report} has no package named {recipe}; packages: {sorted({p.get("name") for p in packages})}')
    for ext in ('.yocto.json', '.cve.txt'):
        if os.path.exists(os.path.join(deploy, base + ext)):
            shutil.copy(os.path.join(deploy, base + ext), os.path.join(out, 'reports', base + ext))

    issues = {}
    for p in own:
        for i in p.get('issue', []):
            issues.setdefault(i['id'], i)
    counts = {s: sum(1 for i in issues.values() if i.get('status') == s) for s in ORDER}
    version = ', '.join(sorted({p.get('version', '') for p in own}))

    n = counts['Unpatched']
    colour = 'brightgreen' if n == 0 else 'yellow' if n < 20 else 'orange' if n < 100 else 'red'
    with open(os.path.join(out, f'cve-{recipe}.json'), 'w') as f:
        json.dump({'schemaVersion': 1, 'label': f'{name} CVEs', 'message': f'{n} unpatched', 'color': colour}, f)

    lines = []
    for i in sorted(issues.values(), key=lambda i: (ORDER.get(i.get('status'), 9), i['id'])):
        status = i.get('status', 'Unknown')
        link = i.get('link') or f'https://www.cve.org/CVERecord?id={i["id"]}'
        text = i.get('summary') or i.get('description') or ''
        detail = i.get('detail', '')
        lines.append(f'<tr><td><a href="{html.escape(link)}">{html.escape(i["id"])}</a></td>'
                     f'<td class="{html.escape(status)}">{html.escape(status)}'
                     f'{"<br><small>" + html.escape(detail) + "</small>" if detail else ""}</td>'
                     f'<td class="n">{score(i)}</td><td>{html.escape(text)}</td></tr>')
    raw = ' '.join(f'<a href="reports/{base}{ext}">{ext.lstrip(".")}</a>'
                   for ext in ('.yocto.json', '.cve.txt')
                   if os.path.exists(os.path.join(out, 'reports', base + ext)))
    body = (f'<p><a href="index.html">All recipes</a></p><h1>{name} ({html.escape(recipe)} {html.escape(version)})</h1>'
            f'<p>{n} unpatched, {counts["Patched"]} patched, {counts["Ignored"]} ignored. Raw reports: {raw}</p>'
            '<table><tr><th>CVE</th><th>Status</th><th>Score</th><th>Description</th></tr>'
            + ''.join(lines) + '</table>')
    with open(os.path.join(out, f'{recipe}.html'), 'w') as f:
        f.write(page(f'{name} CVEs', body))
    rows.append(f'<tr><td><a href="{recipe}.html">{name}</a></td><td>{html.escape(recipe)}</td>'
                f'<td>{html.escape(version)}</td><td class="n Unpatched">{n}</td>'
                f'<td class="n">{counts["Patched"]}</td><td class="n">{counts["Ignored"]}</td></tr>')
    print(f'{name}: {n} unpatched, {counts["Patched"]} patched, {counts["Ignored"]} ignored')

body = ('<h1>meta-stm32mp1 CVE report</h1>'
        f'<p>The recipes this layer builds, checked for known CVEs. Source: <a href="{server}">{server}</a></p>'
        '<table><tr><th>Component</th><th>Recipe</th><th>Version</th><th>Unpatched</th><th>Patched</th>'
        '<th>Ignored</th></tr>' + ''.join(rows) + '</table>')
with open(os.path.join(out, 'index.html'), 'w') as f:
    f.write(page('meta-stm32mp1 CVE report', body))
