function planeGrid(shape,spacing,axis) {
  const row=axis===0?1:0, col=axis===2?1:2;
  return {axis,row,col,width:shape[col],height:shape[row],
          aspect:shape[col]*spacing[col]/(shape[row]*spacing[row])};
}
function pick(grid,index,u,v) {
  const p=[0,0,0];
  p[grid.axis]=index;
  p[grid.col]=Math.min(grid.width-1, Math.max(0,Math.floor(u*grid.width)));
  const y=Math.min(grid.height-1, Math.max(0,Math.floor(v*grid.height)));
  p[grid.row]=grid.row===0?grid.height-1-y:y;
  return p;
}
function crosshair(grid,p) {
  const v=(p[grid.row]+0.5)/grid.height;
  return [(p[grid.col]+0.5)/grid.width,grid.row===0?1-v:v];
}
function sampleFrame(shape,grid,p,src,dst,low,high) {
  const stride=[shape[1]*shape[2],shape[2],1], scale=255/(high-low);
  let k=0;
  for(let row=0;row<grid.height;row++){
    let j=p[grid.axis]*stride[grid.axis]+(grid.row===0?grid.height-1-row:row)*stride[grid.row];
    for(let col=0;col<grid.width;col++,j+=stride[grid.col]){
      const value=Math.round((src[j]-low)*scale);
      dst[k++]=value; dst[k++]=value; dst[k++]=value; dst[k++]=255;
    }
  }
}
