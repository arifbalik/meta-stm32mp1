#!/usr/bin/env python3
# The CVE pages and badges for GitHub Pages, from sbom-cve-check's per-recipe reports (yocto-cve-check-manifest
# format) of the recipes this layer builds. $1: the build's deploy directory, $2: machine, $3: output directory.
#
# Writes, for each recipe: cve-<recipe>.json (a shields.io endpoint file), <recipe>.html (the CVEs that are not
# patched, with status, score and description) and reports/<recipe>.json (every CVE of the recipe with its status,
# reason and score, without descriptions). index.html lists the recipes.
# A recipe's report also covers its dependencies, native tools included, so only the recipe's own package counts.
#
# Compiled code only: a per-recipe report judges CVEs by version alone, because the recipe SBOM does not carry the
# build's compiled sources. Where the build's SPDX lists them (SPDX_INCLUDE_COMPILED_SOURCES, with debug info), an
# unpatched CVE whose record names affected files, none of them compiled, counts as ignored, as sbom-cve-check
# itself does for an image.
import datetime, html, json, os, pathlib, sys

deploy_root, machine, out = sys.argv[1], sys.argv[2], sys.argv[3]
deploy = os.path.join(deploy_root, 'images', machine)
spdx_builds = os.path.join(deploy_root, 'spdx', '3.0.1', machine.replace('-', '_'), 'builds')
cvelist = os.path.join(deploy_root, 'sbom-cve-check', 'databases', 'cvelist', 'cves')


def compiled_sources(recipe):
    """Source files of the recipe's build SPDX, relative to the source tree; empty when it lists none."""
    path = os.path.join(spdx_builds, f'build-{recipe}.spdx.json')
    if not os.path.exists(path):
        return set()
    names = {o.get('name', '') for o in json.load(open(path)).get('@graph', []) if o.get('type') == 'software_File'}
    files = {n.split('/', 1)[1] for n in names if '/' in n}
    # a kernel's list is only complete if it has init/main.c (sbom-cve-check's own check)
    if recipe.startswith('linux-') and 'init/main.c' not in files:
        return set()
    return files


def affected_files(cve):
    """Files the CVE record names as affected, without Makefile and Kconfig (always compiled)."""
    try:
        _, year, number = cve.split('-')
        rec = json.load(open(os.path.join(cvelist, year, f'{int(number) // 1000}xxx', f'{cve}.json')))
    except (ValueError, OSError):
        return set()
    files = {f for a in rec.get('containers', {}).get('cna', {}).get('affected', []) for f in a.get('programFiles', [])}
    return {f for f in files if pathlib.PurePosixPath(f).name not in ('Makefile', 'Kconfig')}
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
td:first-child { white-space: nowrap; } table.cves th:last-child { width: 60%; }
.Unpatched, td.open { color: #cf222e; font-weight: 600; } .Patched { color: #1a7f37; }
.Ignored, .Unknown { color: #59636e; }
small { color: #59636e; }
'''
os.makedirs(os.path.join(out, 'reports'), exist_ok=True)
now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
source = f'meta-stm32mp1 <a href="{server}/commit/{commit}">{commit}</a>, ' if commit else ''
footer = (f'<p><small>{source}scanned {now} with OpenEmbedded-Core\'s sbom-cve-check for the STM32MP135F-DK. '
          'Counts are of each recipe\'s own CVEs, not of its build dependencies. Where the build lists its compiled '
          'sources (the kernel), a CVE whose affected files are not compiled in this build counts as '
          'ignored.</small></p>')


def page(title, body):
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><style>{CSS}</style></head>'
            f'<body>{body}{footer}</body></html>\n')


def score(issue):
    for key in ('scorev4', 'scorev3', 'scorev2'):
        value = issue.get(key)
        if value not in (None, '', '0.0', 0):
            return value, key[-2:]
    return '', ''


rows = []
for recipe, name in RECIPES.items():
    report = os.path.join(deploy, f'{recipe}-recipe-sbom.sbom-cve-check.yocto.json')
    packages = json.load(open(report))['package']
    own = [p for p in packages if p.get('name') == recipe]
    if not own:
        sys.exit(f'{report} has no package named {recipe}; packages: {sorted({p.get("name") for p in packages})}')

    issues = {}
    for p in own:
        for i in p.get('issue', []):
            issues.setdefault(i['id'], i)

    compiled = compiled_sources(recipe)
    if compiled:
        for i in issues.values():
            files = affected_files(i['id']) if i.get('status') == 'Unpatched' else set()
            if files and not files & compiled:
                i['status'] = 'Ignored'
                i['detail'] = 'not-applicable-config: none of the affected files is compiled in this build'
    counts = {s: sum(1 for i in issues.values() if i.get('status') == s) for s in ORDER}
    version = ', '.join(sorted({p.get('version', '') for p in own}))
    n = counts['Unpatched']

    colour = 'brightgreen' if n == 0 else 'yellow' if n < 20 else 'orange' if n < 100 else 'red'
    with open(os.path.join(out, f'cve-{recipe}.json'), 'w') as f:
        json.dump({'schemaVersion': 1, 'label': f'{name} CVEs', 'message': f'{n} unpatched', 'color': colour}, f)

    # one CVE per line, so the gh-pages history only grows by the CVEs that change
    entries = [json.dumps({'id': i['id'], 'status': i.get('status', 'Unknown'), 'detail': i.get('detail', ''),
                           'score': score(i)[0]}) for i in sorted(issues.values(), key=lambda i: i['id'])]
    with open(os.path.join(out, 'reports', f'{recipe}.json'), 'w') as f:
        f.write('[\n' + ',\n'.join(entries) + '\n]\n')

    lines = []
    for i in sorted((i for i in issues.values() if i.get('status') != 'Patched'),
                    key=lambda i: (ORDER.get(i.get('status'), 9), i['id'])):
        status = i.get('status', 'Unknown')
        link = i.get('link') or f'https://www.cve.org/CVERecord?id={i["id"]}'
        # ignored CVEs show their reason only, which keeps the kernel's page small
        text = '' if status == 'Ignored' else i.get('summary') or i.get('description') or ''
        detail = i.get('detail', '')
        value, kind = score(i)
        lines.append(f'<tr><td><a href="{html.escape(link)}">{html.escape(i["id"])}</a></td>'
                     f'<td class="{html.escape(status)}">{html.escape(status)}'
                     f'{"<br><small>" + html.escape(detail) + "</small>" if detail else ""}</td>'
                     f'<td class="n">{f"{value} <small>({kind})</small>" if value else ""}</td>'
                     f'<td>{html.escape(text)}</td></tr>')
    body = (f'<p><a href="index.html">All recipes</a></p><h1>{name} ({html.escape(recipe)} {html.escape(version)})</h1>'
            f'<p>{n} unpatched, {counts["Patched"]} patched, {counts["Ignored"]} ignored. The table lists the CVEs '
            f'that are not patched; <a href="reports/{recipe}.json">{recipe}.json</a> has all of them.</p>'
            '<table class="cves"><tr><th>CVE</th><th>Status</th><th>Score</th><th>Description</th></tr>'
            + ''.join(lines) + '</table>')
    with open(os.path.join(out, f'{recipe}.html'), 'w') as f:
        f.write(page(f'{name} CVEs', body))
    rows.append(f'<tr><td><a href="{recipe}.html">{name}</a></td><td>{html.escape(recipe)}</td>'
                f'<td>{html.escape(version)}</td><td class="n{" open" if n else ""}">{n}</td>'
                f'<td class="n">{counts["Patched"]}</td><td class="n">{counts["Ignored"]}</td></tr>')
    print(f'{name}: {n} unpatched, {counts["Patched"]} patched, {counts["Ignored"]} ignored')

body = ('<h1>meta-stm32mp1 CVE report</h1>'
        f'<p>The recipes this layer builds, checked for known CVEs. Source: <a href="{server}">{server}</a></p>'
        '<table><tr><th>Component</th><th>Recipe</th><th>Version</th><th>Unpatched</th><th>Patched</th>'
        '<th>Ignored</th></tr>' + ''.join(rows) + '</table>')
with open(os.path.join(out, 'index.html'), 'w') as f:
    f.write(page('meta-stm32mp1 CVE report', body))
