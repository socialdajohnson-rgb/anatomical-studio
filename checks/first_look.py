"""Offline form smoke test. Only the checklist copy is loaded into Chrome."""
import re
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
page = root / 'review/first-look.html'
html = page.read_text()
links = re.findall(r'href="([^"]+)"', html)
assert len(links) == 2 and all((page.parent / link).is_file() for link in links)
test = """
function check(ok){if(!ok) throw Error('form check')}
function choose(s,v){s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}))}
check(rows.flat().length===9 && el('progress').textContent.startsWith('0/9'));
choose(el('use'),'Could not open');
check(el('report').value.includes('Could not open') && el('report').value.split('unchecked').length===10);
for(const s of rows.flat())choose(s,'complete');
check(el('progress').textContent.includes('Ready for project review'));
choose(rows[1][2],'unknown');
check(el('report').value.includes('Right kidney: complete / complete / unknown') && el('progress').textContent.includes('Uncertain'));
choose(rows[0][1],'incomplete');
check(el('progress').textContent.includes('Clipping') && el('report').value.includes('Left kidney: complete / incomplete / complete'));
Object.defineProperty(navigator,'clipboard',{value:undefined});
el('copy').click();
check(el('message').textContent.includes('Ctrl+C'));
document.body.dataset.passed='yes';
"""
with tempfile.TemporaryDirectory(dir=root/'runs') as folder:
    target = Path(folder)/'test.html'
    target.write_text(html.replace('</script>',test+'</script>'))
    result = subprocess.run(['google-chrome','--headless','--disable-gpu','--disable-background-networking',
        '--no-first-run','--disable-sync','--user-data-dir='+folder+'/profile','--dump-dom',target.as_uri()],
        capture_output=True, text=True, timeout=25, check=True)
    assert 'data-passed="yes"' in result.stdout
print('PASS | Local targets, blank, unavailable, complete, uncertain, clipped, manual copy')
