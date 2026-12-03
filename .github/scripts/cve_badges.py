#!/usr/bin/env python3
# shields.io endpoint files for the CI's CVE badges, one per recipe of the boot chain and the kernel, from
# sbom-cve-check's per-recipe reports (yocto-cve-check-manifest format). $1: deploy directory, $2: output directory.
#
# A recipe's report also covers its dependencies, native tools included, so only the recipe's own package counts.
import json, os, sys

deploy, out = sys.argv[1], sys.argv[2]
RECIPES = {
    'trusted-firmware-a': 'TF-A CVEs',
    'optee-os': 'OP-TEE CVEs',
    'u-boot': 'U-Boot CVEs',
    'linux-yocto': 'Linux CVEs',
}

for recipe, label in RECIPES.items():
    report = os.path.join(deploy, f'{recipe}-recipe-sbom.sbom-cve-check.yocto.json')
    packages = json.load(open(report))['package']
    own = [p for p in packages if p.get('name') == recipe]
    if not own:
        sys.exit(f'{report} has no package named {recipe}; packages: {sorted({p.get("name") for p in packages})}')
    n = len({i['id'] for p in own for i in p.get('issue', []) if i.get('status') == 'Unpatched'})
    colour = 'brightgreen' if n == 0 else 'yellow' if n < 20 else 'orange' if n < 100 else 'red'
    with open(os.path.join(out, f'cve-{recipe}.json'), 'w') as f:
        json.dump({'schemaVersion': 1, 'label': label, 'message': f'{n} unpatched', 'color': colour}, f)
    print(f'{label}: {n} unpatched')
