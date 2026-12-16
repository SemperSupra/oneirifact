// Presentation only. Resolve the saved preference before the first body paint.
(() => {
  const key='oneirifact-theme', root=document.documentElement;
  const labels={system:'System',light:'Light',dark:'Dark',contrast:'High contrast'};
  const os=matchMedia('(prefers-color-scheme: dark)');
  let choice='system', select;
  function apply(value){
    choice=Object.hasOwn(labels,value)?value:'system';
    const palette=choice==='system'?(os.matches?'dark':'light'):choice;
    root.dataset.theme=choice;
    root.dataset.palette=palette;
    if(select)select.value=choice;
  }
  try{apply(localStorage.getItem(key));}catch{apply('system');}
  os.addEventListener('change',()=>apply(choice));
  window.addEventListener('storage',e=>{
    if(e.key===key||e.key===null)apply(e.newValue);
  });
  function bind(){
    select=document.querySelector('#theme,#human-theme');
    if(!select){
      const label=document.createElement('label');
      label.className='appearance';
      select=document.createElement('select');
      select.id='theme';
      label.append('Theme ',select);
      const host=document.querySelector('header .bar')||document.querySelector('header,main>nav');
      if(host)host.append(label);else document.body.prepend(label);
    }
    select.replaceChildren(...Object.entries(labels).map(([v,name])=>new Option(name,v)));
    select.value=choice;
    select.addEventListener('change',()=>{
      apply(select.value);
      try{localStorage.setItem(key,choice);}catch{}
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bind,{once:true});
  else bind();
})();
