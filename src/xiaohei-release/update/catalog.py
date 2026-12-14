"""Freeze the accepted artwork layout at build time."""
from pathlib import Path
import json, struct
root=Path(__file__).resolve().parents[2]/'xiaohei-mac/Sprites'
catalog={str(p.relative_to(root)):struct.unpack('>II',p.read_bytes()[16:24]) for p in sorted(root.rglob('*.png')) if 'Bridges' not in p.parts}
Path(__file__).with_name('catalog.json').write_text(json.dumps(catalog,indent=1)+'\n')
