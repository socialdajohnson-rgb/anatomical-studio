const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const core=fs.readFileSync('review/coordinates.js','utf8');
const api=vm.runInNewContext(core+';({planeGrid,pick,crosshair,sampleFrame})');
const shape=[3,4,5],spacing=[3,1.5,1],data=Uint8Array.from({length:60},(_,i)=>i);
for(let axis=0;axis<3;axis++){
  const g=api.planeGrid(shape,spacing,axis);
  assert.equal(g.aspect,[5/6,5/9,6/9][axis]);
  for(let z=0;z<3;z++)for(let y=0;y<4;y++)for(let x=0;x<5;x++){
    const p=[z,y,x], row=axis===0?y:2-z,col=axis===2?y:x;
    const [u,v]=api.crosshair(g,p);
    assert.deepEqual(Array.from(api.pick(g,p[axis],u,v)),p);
    const out=new Uint8ClampedArray(g.height*g.width*4);
    api.sampleFrame(shape,g,p,data,out,0,255);
    const base=(row*g.width+col)*4;
    assert.equal(out[base],z*20+y*5+x);
    assert.equal(out[base+3],255);
  }
}
console.log('PASS | 180 synthetic voxel, aspect and crosshair checks');
