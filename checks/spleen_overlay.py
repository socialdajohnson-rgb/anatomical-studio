"""Exercise the production page builder using only synthetic fixtures in Chrome."""
import sys
import subprocess
import tempfile
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
import a1_overlay as overlay
import local_planes

mask=np.zeros((5,7,9),dtype=np.uint8)
for bad in [mask,mask+1,mask+2,mask.astype(float)]:
    try:
        overlay.guide_for(bad)
    except AssertionError:
        continue
    raise AssertionError('bad mask accepted')
mask[1,3,7]=mask[4,0,2]=mask[2,4,3]=1
g=overlay.guide_for(mask)
assert g['center']==[2,4,3]
assert [p[i] for i,p in enumerate(g['first'])]==[1,0,2]
assert [p[i] for i,p in enumerate(g['last'])]==[4,4,7]
assert np.array_equal(overlay.grid(dict(spacing=[3,2,1])),np.diag([-1,-2,3,1]))
test="""
function check(ok){if(!ok)throw Error('overlay check')}
function gold(){
  for(const [a,v] of frames.entries()){
    const pixels=v.ctx.getImageData(0,0,v.grid.width,v.grid.height).data;
    for(let k=0;k<pixels.length;k+=4){
      const i=k/4,x=i%v.grid.width,y=Math.floor(i/v.grid.width);
      const pos=[[point[0],y,x],[4-y,point[1],x],[4-y,x,point[2]]][a];
      const marked=['1,3,7','4,0,2','2,4,3'].includes(pos.join(','));
      check((pixels[k]>pixels[k+2])===($('tint').checked && marked));
    }
  }
}
check(point.join(',')==='2,4,3');gold();
for(const v of frames)for(const b of v.article.lastElementChild.querySelectorAll('button')){
  b.click();check(region[(point[0]*7+point[1])*9+point[2]]===1);gold();
}
$('tint').click();gold();$('locate').click();gold();
check(point.join(',')==='2,4,3');
const opts=document.querySelectorAll('select');check(opts.length===3);
opts[1].value='Unsure';opts[1].dispatchEvent(new Event('change'));
check(document.querySelector('input[readonly]').value.includes('Coronal Unsure'));
document.body.dataset.passed='yes';
"""
with tempfile.TemporaryDirectory(dir=root/'runs') as tmp:
    file=Path(tmp)/'fixture.html'
    local_planes.write(np.arange(mask.size).reshape(mask.shape),[3,2,1],file)
    html=overlay.render(file.read_bytes(),mask).decode()
    for ok in (True,False):
        if ok:
            page=html.replace('start().catch','start().then(()=>{'+test+'}).catch')
        else:
            page=html.replace(g['digest'],'0'*64).replace('panels.replaceChildren()',"""panels.replaceChildren();if(!frames.length && $('controls').hidden)document.body.dataset.passed='yes'""")
        file.write_text(page)
        result=subprocess.run(['google-chrome','--headless','--disable-gpu','--disable-background-networking',
           '--no-first-run','--disable-sync','--user-data-dir='+tmp+'/profile','--virtual-time-budget=4500',
           '--dump-dom',file.as_uri()],capture_output=True,text=True,timeout=30,check=True)
        assert 'data-passed="yes"' in result.stdout,ok
print('PASS synthetic asymmetric projection, navigation, tint, feedback and corrupt mask refusal')
