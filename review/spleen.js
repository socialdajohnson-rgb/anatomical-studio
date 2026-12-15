let region;
async function loadRegion() {
  const element=$('region'), text=atob(element.textContent);
  element.remove();
  const data=Uint8Array.from(text,c=>c.charCodeAt(0));
  const raw=await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer();
  region=new Uint8Array(raw);
  if(region.length!==voxels.length || region.some(x=>x>1)) throw Error();
  const hash=await crypto.subtle.digest('SHA-256',raw);
  if(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')!==guide.digest) throw Error();
  const jump=p=>{
    if(!p.every((v,i)=>Number.isInteger(v)&&v>=0&&v<shape[i]) ||
       !region[(p[0]*shape[1]+p[1])*shape[2]+p[2]]) throw Error();
    point=p.slice();
  };
  jump(guide.center);
  $('tint').onchange=draw;
  $('locate').onclick=()=>{jump(guide.center);draw()};
}
function tintFrame(g,p,dst) {
  if(!$('tint').checked) return;
  const stride=[shape[1]*shape[2],shape[2],1];
  for(let row=0,k=0;row<g.height;row++){
    let i=p[g.axis]*stride[g.axis]+(g.row===0?g.height-1-row:row)*stride[g.row];
    for(let col=0;col<g.width;col++,i+=stride[g.col],k+=4){
      if(!region[i]) continue;
      const gray=dst[k];
      dst[k]=gray*.53+120;
      dst[k+1]=gray*.53+83;
      dst[k+2]=gray*.53+28;
    }
  }
}
function guidePanel(view,axis) {
  const bar=document.createElement('div');
  bar.className='caption';
  bar.style.flexWrap='wrap';
  for(const [label,key] of [['First','first'],['Middle','mid'],['Last','last']]){
    const p=guide[key][axis];
    const button=document.createElement('button');
    button.textContent=label+' · '+(p[axis]+1);
    button.setAttribute('aria-label',titles[axis]+' '+label+' predicted slice '+(p[axis]+1));
    button.onclick=()=>{point=p.slice();draw()};
    bar.appendChild(button);
  }
  panels.children[axis].appendChild(bar);
}
function feedback() {
  const row=document.createElement('div');
  row.className='controls';
  const report=document.createElement('input');
  report.readOnly=true;
  report.style.cssText='flex:1;min-width:240px;padding:9px;color:white;background:#182830;border:1px solid #41555e';
  report.setAttribute('aria-label','Summary to copy into chat');
  const entries=titles.map(title=>{
    const label=document.createElement('label');
    label.textContent=title+' ';
    const select=document.createElement('select');
    select.style.cssText='font:inherit;padding:6px;background:#182830;color:white';
    for(const option of ['Unchecked','Complete','Clipped','Unsure']) select.add(new Option(option,option));
    label.appendChild(select);row.appendChild(label);
    select.onchange=update;
    return select;
  });
  function update(){
    report.value='A1 spleen · '+entries.map((s,i)=>titles[i]+' '+s.value).join(' / ');
  }
  update();
  report.onclick=()=>report.select();
  row.appendChild(report);
  const tip=document.createElement('p');
  tip.textContent='Choose one answer per view. Click the summary to select it, then copy it into chat. Answers stay on this page until you close or reload it.';
  panels.after(tip,row);
}
