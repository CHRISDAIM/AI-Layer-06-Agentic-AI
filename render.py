"""Embed the audited replay into an offline demo, encoding script delimiters."""
from pathlib import Path
from json import dumps, loads
p=Path(__file__).resolve().parent/'docs'
payload=dumps(loads((p/'report.json').read_text())).replace('<','\\u003c')
(p/'index.html').write_text((p/'template.html').read_text().replace('__PAYLOAD__',payload))
