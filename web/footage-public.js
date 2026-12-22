// Each MP4 contains 70 consecutive decision frames with no frame-rate conversion.
function publicFootage(fps, count) {
  const span=70, packets=new Map(), decoders=new Map();
  let generation=0;
  function get(id,block) {
    const key=id+'-'+block;
    if(!packets.has(key)){
      const path='footage/'+key+'.mp4';
      const source=location.protocol==='file:'?Promise.resolve(path):
        fetch(path,{signal:AbortSignal.timeout(25000)}).then(r=>{
          if(!r.ok)throw Error('无法读取 '+key+'，请重试');
          return r.blob();
        });
      packets.set(key,source.catch(e=>{packets.delete(key);throw e}));
    }
    return packets.get(key);
  }
  function prefetch(id,index){
    const block=Math.floor(index/span);
    for(let k=block;k<=block+2 && k*span<count;k++)get(id,k).catch(()=>{});
  }
  async function frame(id,index){
    const serial=++generation, block=Math.floor(index/span),key=id+'-'+block;
    const data=await get(id,block);
    if(serial!==generation)throw Error('已跳帧');
    prefetch(id,index);
    if(!decoders.has(key)){
      const v=document.createElement('video');
      v.muted=true;v.playsInline=true;v.preload='auto';
      v.src=typeof data==='string'?data:URL.createObjectURL(data);
      decoders.set(key,v);
      if(decoders.size>3){
        const oldest=decoders.keys().next().value,old=decoders.get(oldest);
        old.cancelSeek?.();
        if(old.src.startsWith('blob:'))URL.revokeObjectURL(old.src);
        old.removeAttribute('src');old.load();decoders.delete(oldest);
      }
    }
    const v=decoders.get(key);
    v.cancelSeek?.();
    // Seek into the middle of the frame, away from timestamp rounding boundaries.
    const time=(index%span+.5)/fps;
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>finish(Error('画面读取超时，请重试')),12000);
      function finish(err){
        clearTimeout(timer);
        v.cancelSeek=v.onseeked=v.onerror=v.onloadedmetadata=null;
        if(err)reject(err);else resolve(v);
      }
      v.cancelSeek=()=>finish(Error('已跳帧'));
      v.onerror=()=>{packets.delete(key);decoders.delete(key);finish(Error('视频分段解码失败'))};
      v.onseeked=()=>finish();
      if(v.readyState>=1)v.currentTime=time;
      else v.onloadedmetadata=()=>{v.currentTime=time};
    });
  }
  return {frame,prefetch};
}
