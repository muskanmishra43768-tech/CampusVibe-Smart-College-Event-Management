from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
PROJECT = Path.cwd()
source_css = ROOT / 'static' / 'css' / 'theme.css'
target_css = PROJECT / 'static' / 'css' / 'theme.css'
templates = PROJECT / 'templates'

if not templates.is_dir():
    raise SystemExit('ERROR: templates folder nahi mila. Is script ko Flask project ke root folder se run karo.')

target_css.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(source_css, target_css)
link = '    <link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/theme.css\') }}">\n'
updated = 0
for file in templates.glob('*.html'):
    content = file.read_text(encoding='utf-8')
    if 'css/theme.css' in content:
        continue
    position = content.lower().rfind('</head>')
    if position == -1:
        print(f'SKIPPED (head tag missing): {file.name}')
        continue
    content = content[:position] + link + content[position:]
    file.write_text(content, encoding='utf-8')
    updated += 1
print(f'Done! theme.css copied and {updated} HTML page(s) updated.')
print('Ab Flask app restart karke browser mein Ctrl + F5 press karo.')
