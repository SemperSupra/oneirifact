/* Oneirifact volumetric review. Only same-origin, digest-bound inputs. */
(() => {
  'use strict';
  const pins = {
  "quality.json": {
    "path": "quality.json",
    "sha256": "8973e49e3cd47a2768d9303467d9aa7d8548f8a77d80cd37dee656843bb87576",
    "bytes": 8643
  },
  "anatomy-taxonomy.json": {
    "path": "../human/anatomy-taxonomy.json",
    "sha256": "a9e0ee6eea54bc9db1990b045ec957aebd7a9585185659c56709d8eb1aff59ba",
    "bytes": 182525
  },
  "male-skeletal.glb": {
    "path": "../anatomy/data/male-skeletal.glb",
    "sha256": "0c0f551ff3a77ef002f9a148460c5fd8241d3641ee00cfba7d6591df06f32de4",
    "bytes": 1732812
  },
  "male-cardiac.glb": {
    "path": "../anatomy/data/male-cardiac.glb",
    "sha256": "6e4cc72171e890dbffd004d19a64cc6c263beab770ec86c05157dc1b4c8018d4",
    "bytes": 1307184
  },
  "male-respiratory.glb": {
    "path": "../anatomy/data/male-respiratory.glb",
    "sha256": "8e33124feab2de83c1424ebc4c67605f8afb1fc79e4c554f27d77ad01d21ed09",
    "bytes": 1330736
  },
  "jaw-0.png": {
    "path": "craniofacial/jaw-0.png",
    "sha256": "2582479901a1179f3a12d7f83425b8c3466118daeef515dd903db55dba0d3c12",
    "bytes": 73946
  },
  "jaw-20.png": {
    "path": "craniofacial/jaw-20.png",
    "sha256": "f2044158b059e564fd8cb05a159cad11cf7ebb1218d01d733da4d3638d6d66d8",
    "bytes": 81750
  },
  "jaw-motion.mp4": {
    "path": "craniofacial/jaw-motion.mp4",
    "sha256": "f22c9d602dee15d884fe9b2f61029c0857ee474e8607517e7f4dfe0a3e771874",
    "bytes": 222636
  }
};
  const $ = id => document.getElementById(id);
  async function read(name) {
    if (!Object.hasOwn(pins,name)) throw new Error('Unlisted asset');
    const {path,sha256,bytes} = pins[name];
    const response = await fetch(path,{mode:'same-origin',redirect:'error',cache:'no-store'});
    if (!response.ok) throw new Error('Missing asset');
    const data = await response.arrayBuffer();
    if (data.byteLength !== bytes) throw new Error('Length mismatch');
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256',data));
    const actual = [...digest].map(n=>n.toString(16).padStart(2,'0')).join('');
    if (sha256 !== actual) throw new Error('Content changed');
    return data;
  }
  window.loadLayer = name => read('male-'+name+'.glb');
  async function record(name) {
    return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await read(name)));
  }
  async function gates(){
    const pane = $('admission').querySelector('strong');
    try{
      const data = await record('quality.json');
      if (data.revision!=='R335'||data.required_gates.length!==8||data.candidates.length!==4 ||
          data.candidates.some(c=>data.required_gates.some(k=>c.gates[k].status!=='HOLD'))) throw new Error('Review changed');
      pane.textContent = '0 models admitted';
      $('decision').textContent = 'All four candidates are on hold across the eight R335 checks. There is no accepted full-body model to display.';
    }catch{
      pane.textContent='Review unverified';
      $('decision').textContent='The record is missing or has changed. Check the current qualification data before drawing a conclusion.';
    }
  }
  async function coverage(){
    const panel=$('census');
    try{
      const data=await record('anatomy-taxonomy.json');
      const {male:m,female:f}=data.datasets;
      // Frozen projection compared with the maintained coverage-model.mjs in tests.
      const flagged=["skeletal", "muscular", "connective", "lymphatic", "reproductive", "digestive", "endocrine", "other"];
      const summary=document.createElement('p'), list=document.createElement('p');
      const title=document.createElement('strong');
      title.textContent=flagged.length+' of '+data.systems.length+' categories flagged. ';
      summary.append(title,'Each has a review note or zero rows in at least one source. All 15 still need independent review.');
      list.textContent=flagged.join(' · ')+'  /  Adult source rows by reference — male '+m.adult_motion_source_nodes.toLocaleString('en-US')+', female '+f.adult_motion_source_nodes.toLocaleString('en-US')+'.';
      panel.replaceChildren(summary,list);
    }catch{panel.textContent='Coverage unavailable. Check the inventory version in the coverage audit.'}
  }
  const box=$('jaw-media'), label=$('jaw-caption');
  const controls=[...$('jaw-controls').querySelectorAll('button')];
  const frames=new Map();
  function show(name){
    for(const child of frames.values()){
      if(child.tagName==='VIDEO')child.pause();
      child.hidden=true;
    }
    const selected=frames.get(name);
    selected.hidden=false;
    for(const button of controls) button.setAttribute('aria-pressed',String(name===button.dataset.frame));
    label.textContent=name.endsWith('.mp4')?'Press play to inspect one opening and closing cycle.':selected.alt;
  }
  async function jaw(){
    let missing=0;
    for (const button of controls) {
      const name=button.dataset.frame, clip=name.endsWith('.mp4');
      try{
        const data=await read(name);
        const view=document.createElement(clip?'video':'img');
        view.hidden=true;
        if(clip){
          view.controls=true;view.playsInline=true;view.preload='metadata';
          view.setAttribute('aria-label','Silent rotation of the lower jaw with fixed upper teeth, front and side views');
        }else{
          view.alt=name==='jaw-0.png'?'Neutral position. Upper and lower teeth shown from the front and side.':'At 20° the lower teeth have rotated away from the stationary upper teeth.';
        }
        view.addEventListener('error',()=>{
          button.disabled=true;
          if (!view.hidden) label.textContent='This browser could not display the selection. Choose another available view.';
        });
        view.src=URL.createObjectURL(new Blob([data],{type:clip?'video/mp4':'image/png'}));
        frames.set(name,view);box.append(view);button.disabled=false;
        button.addEventListener('click',()=>show(name));
      }catch{missing++}
    }
    if(!frames.size){
      box.querySelector('span').textContent='Jaw media unavailable. Check the build and media records.';
      label.textContent='No verified images or video loaded.';
      return;
    }
    box.querySelector('span').remove();
    show(frames.has('jaw-20.png')?'jaw-20.png':frames.keys().next().value);
    if(missing)label.textContent+=' Unavailable files are disabled.';
  }
  gates();coverage();jaw();
})();

(() => {
  "use strict";
  const host = document.getElementById("atlas");
  if (!host) return;
  const layers = [
    ["skeletal", "Skeleton", [244, 220, 180]],
    ["respiratory", "Respiratory", [53, 200, 187]],
    ["cardiac", "Cardiac", [255, 108, 89]]
  ];
  host.dataset.state = "loading";
  host.innerHTML = `
    <div class="plate">
      <canvas width="600" height="480" role="img" aria-label="Partial adult reference anatomy"></canvas>
      <span class="view-label">Chest</span>
      <output for="atlas-angle">0°</output>
    </div>
    <div class="tools">
      <div role="group" aria-label="Framing">
        <button type="button" data-view="chest" aria-pressed="true" disabled>Chest</button>
        <button type="button" data-view="body" aria-pressed="false" disabled>Full body</button>
      </div>
      <label class="rotate" for="atlas-angle">Rotate</label>
      <input id="atlas-angle" type="range" min="-180" max="180" value="0" disabled>
      <fieldset><legend>Visible layers</legend>
        ${layers.map(([id, name]) => `<label><input type="checkbox" value="${id}" checked disabled><span class="${id}"></span>${name}</label>`).join("")}
      </fieldset>
      <div role="status">Checking reference layers…</div>
    </div>`;
  const canvas = host.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const status = host.querySelector('[role="status"]');
  const angle = host.querySelector("#atlas-angle");
  const checks = [...host.querySelectorAll('input[type="checkbox"]')];
  const buttons = [...host.querySelectorAll("button")];
  const output = host.querySelector("output");
  const caption = host.querySelector(".view-label");

  // This reader is specific to the three pinned, baked, single-buffer GLBs.
  // Position data is in metres, with Y up. Respect shared accessor references.
  function readMeshes(bytes) {
    const view = new DataView(bytes);
    const size = view.getUint32(12, true);
    const spec = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 20, size)));
    function array(i, coords) {
      const a = spec.accessors[i], b = spec.bufferViews[a.bufferView];
      if (a.componentType !== (coords ? 5126 : 5125) || b.byteStride || a.sparse ||
          a.type !== (coords ? "VEC3" : "SCALAR")) throw Error("Unexpected geometry format");
      const Type = coords ? Float32Array : Uint32Array;
      return new Type(bytes, 28 + size + (b.byteOffset || 0) + (a.byteOffset || 0), a.count * (coords ? 3 : 1));
    }
    return spec.nodes.filter(n => n.mesh !== undefined).map(n => {
      const p = spec.meshes[n.mesh].primitives[0];
      const v = array(p.attributes.POSITION, true), t = array(p.indices, false);
      const normals = new Float32Array(v.length);
      for (let i = 0; i < t.length; i += 3) {
        const a = 3*t[i], b = 3*t[i+1], c = 3*t[i+2];
        const x = v[b]-v[a], y = v[b+1]-v[a+1], z = v[b+2]-v[a+2];
        const u = v[c]-v[a], w = v[c+1]-v[a+1], h = v[c+2]-v[a+2];
        const nx = y*h-z*w, ny = z*u-x*h, nz = x*w-y*u;
        for (const k of [a,b,c]) {
          normals[k] += nx; normals[k+1] += ny; normals[k+2] += nz;
        }
      }
      for (let i = 0; i < normals.length; i += 3) {
        const d = Math.hypot(normals[i],normals[i+1],normals[i+2]) || 1;
        normals[i] /= d; normals[i+1] /= d; normals[i+2] /= d;
      }
      return {v,t,normals, projected:new Float32Array(4*v.length/3)};
    });
  }

  let meshes, frame = 0, body = false;
  function paint() {
    frame = 0;
    const rect = canvas.getBoundingClientRect();
    const factor = Math.min(2.4, 1400/Math.max(rect.width, rect.height, 1));
    const W = Math.max(1, Math.round(rect.width*factor)), H = Math.max(1, Math.round(rect.height*factor));
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    const pic = ctx.createImageData(W,H), pixels = pic.data;
    const depth = new Float32Array(W*H).fill(-Infinity);
    const rad = angle.valueAsNumber*Math.PI/180;
    const C = Math.cos(rad), S = Math.sin(rad);
    const scale = body ? Math.min(W/.74,H/1.82) : Math.min(W/.39,H/.415);
    const middle = body ? .783 : 1.235;
    const shown = [];
    for (let l = 0; l < layers.length; ++l) {
      if (!checks[l].checked) continue;
      const [,label,[R,G,B]] = layers[l];
      shown.push(label);
      for (const {v,t,normals:n,projected:p} of meshes[l]) {
        for (let i=0,k=0; i<v.length; i+=3,k+=4) {
          const x = v[i], z = v[i+2]-.107;
          p[k] = W/2 + scale*(C*x+S*z);
          p[k+1] = H/2 - scale*(v[i+1]-middle);
          p[k+2] = C*z-S*x;
          const nx = C*n[i]+S*n[i+2], ny = n[i+1], nz = C*n[i+2]-S*n[i];
          const light = (nz<0 ? -1 : 1)*(-.45*nx+.61*ny+.65*nz);
          p[k+3] = .34 + .73*Math.max(0,light) + .11*(1-Math.abs(nz));
        }
        // Orthographic barycentric rasterization. A shared depth buffer hides
        // occluded structures without moving or scaling layers independently.
        for (let i=0;i<t.length;i+=3) {
          const a=4*t[i], b=4*t[i+1], c=4*t[i+2];
          const x=p[a], y=p[a+1], bx=p[b], by=p[b+1], cx=p[c], cy=p[c+1];
          const x0=Math.max(0,Math.ceil(Math.min(x,bx,cx))), x1=Math.min(W-1,Math.floor(Math.max(x,bx,cx)));
          const y0=Math.max(0,Math.ceil(Math.min(y,by,cy))), y1=Math.min(H-1,Math.floor(Math.max(y,by,cy)));
          if (y0>y1 || x0>x1) continue;
          const det=(by-cy)*(x-cx)+(cx-bx)*(y-cy);
          if (!det) continue;
          const ax=(by-cy)/det, ay=(cx-bx)/det, ux=(cy-y)/det, uy=(x-cx)/det;
          for (let j=y0;j<=y1;++j) {
            let m=ax*(x0-cx)+ay*(j-cy), q=ux*(x0-cx)+uy*(j-cy);
            for (let k=j*W+x0, end=j*W+x1;k<=end;++k,m+=ax,q+=ux) {
              const r=1-m-q;
              if (m<0 || q<0 || r<0) continue;
              const z=m*p[a+2]+q*p[b+2]+r*p[c+2];
              if (z<=depth[k]) continue;
              depth[k]=z;
              const light=(m*p[a+3]+q*p[b+3]+r*p[c+3]) * (.91+.9*z);
              pixels[4*k]=R*light; pixels[4*k+1]=G*light; pixels[4*k+2]=B*light; pixels[4*k+3]=255;
            }
          }
        }
      }
    }
    ctx.putImageData(pic,0,0);
    caption.textContent = body ? "Full body" : "Chest";
    output.textContent = angle.value+"°";
    canvas.setAttribute("aria-label", caption.textContent+", "+angle.value+" degrees. Visible layers: "+(shown.join(", ") || "none"));
    const note = shown.length ? "Drag the view or use the slider to rotate." : "Select a layer to restore the view.";
    if (status.textContent !== note) status.textContent = note;
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(paint);
  }
  async function start() {
    try {
      if (!ctx) throw Error("No 2D context");
      meshes = await Promise.all(layers.map(async ([id]) => readMeshes(await window.loadLayer(id))));
      paint();
      for (const input of [angle,...checks]) {
        input.disabled=false;
        input.addEventListener("input",schedule);
      }
      for (const button of buttons) {
        button.disabled=false;
        button.addEventListener("click", () => {
          body = button.dataset.view === "body";
          for (const b of buttons) b.setAttribute("aria-pressed", String(b===button));
          schedule();
        });
      }
      let origin;
      canvas.addEventListener("pointerdown",e=>{
        if (!e.isPrimary || e.button !== 0) return;
        canvas.setPointerCapture(e.pointerId);
        origin = e.clientX-angle.valueAsNumber*canvas.clientWidth/240;
      });
      canvas.addEventListener("pointermove",e=>{
        if (!canvas.hasPointerCapture(e.pointerId)) return;
        angle.value = String(((Math.round((e.clientX-origin)*240/canvas.clientWidth)+180)%360+360)%360-180);
        schedule();
      });
      new ResizeObserver(schedule).observe(canvas);
      host.dataset.state = "ready";
    } catch {
      host.dataset.state = "error";
      host.querySelector(".plate").hidden = true;
      status.textContent = "3D view unavailable. The reference layers or renderer could not be verified.";
    }
  }
  start();
})();

(() => {
  "use strict";
  const host = document.getElementById("contact");
  if (!host) return;

  // Small integer coordinates keep every dot product exact. A shared edge
  // or point counts as contact, so only a strict separating gap qualifies.
  function intersects(a, b) {
    for (const t of [a, b]) {
      for (let i = 0; i < 3; i++) {
        const [x, y] = t[i], [u, v] = t[(i + 1) % 3];
        const project = ([p, q]) => p * (y - v) + q * (u - x);
        const s = a.map(project), r = b.map(project);
        if (Math.max(...s) < Math.min(...r) || Math.max(...r) < Math.min(...s)) return false;
      }
    }
    return true;
  }
  const surfaces = {
    A: [[20, 125], [82, 61], [144, 125]],
    B: [[176, 125], [238, 61], [300, 125]]
  };
  function sample(x, reversed = false) {
    const probe = [[x - 30, 18], [x + 30, 18], [x, 84]];
    const pairs = Object.entries(surfaces)
      .filter(([, triangle]) => intersects(triangle, probe))
      .map(([id]) => reversed ? ["P", id] : [id, "P"]);
    return { probe, pairs };
  }
  const canonical = pairs => [...new Set(pairs.map(p => [...p].sort().join("–")))].sort();
  const reference = sample(82);
  const modes = [
    ["move", "Shift contact", sample(238)],
    ["reverse", "Reverse IDs", sample(82, true)],
    ["detach", "Separate", sample(160)]
  ];

  function add(parent, tag, content, attributes = {}) {
    const el = tag.startsWith("svg:")
      ? document.createElementNS("http://www.w3.org/2000/svg", tag.slice(4))
      : document.createElement(tag);
    if (content) el.textContent = content;
    for (const [name, value] of Object.entries(attributes)) el.setAttribute(name, value);
    parent.append(el);
    return el;
  }
  function draw(parent, title, { probe, pairs }) {
    const panel = add(parent, "figure");
    const count = canonical(pairs).length;
    const caption = add(panel, "figcaption");
    add(caption, "strong", title);
    add(caption, "span", count + (count === 1 ? " contact" : " contacts"));
    const plot = add(panel, "svg:svg", "", {viewBox:"0 0 320 144", "aria-hidden":"true"});
    function triangle(points, tone) {
      add(plot, "svg:polygon", "", {
        points:points.map(p => p.join(",")).join(" "), fill:tone, "fill-opacity":".16",
        stroke:tone, "stroke-width":"2.2", "stroke-linejoin":"round"
      });
    }
    for (const [id, points] of Object.entries(surfaces)) {
      const active = pairs.some(pair => pair.includes(id));
      triangle(points, active ? "var(--accent)" : "var(--border)");
      add(plot, "svg:text", id, {x:points[1][0], y:111});
    }
    triangle(probe, "var(--warn)");
    add(plot, "svg:text", "P", {x:probe[2][0], y:43});
    if (count) add(plot, "svg:circle", "", {cx:probe[2][0], cy:84, r:5, fill:"var(--warn)"});
    add(panel, "div", count ? "Reported pair  " + pairs.map(p => p.join("–")).join(", ") : "No pair reported",
      {"class":"pair"});
  }

  host.replaceChildren();
  const controls = add(host, "div", "", {role:"group", "aria-label":"Contact scenario"});
  const figures = add(host, "div", "", {"class":"comparison"});
  const verdict = add(host, "div", "", {role:"status", "aria-live":"polite", "aria-atomic":"true"});
  function select(key, observed) {
    for (const button of controls.children) {
      button.setAttribute("aria-pressed", String(button.dataset.case === key));
    }
    figures.replaceChildren();
    draw(figures, "Reference", reference);
    draw(figures, "Observed", observed);
    const before = canonical(reference.pairs), after = canonical(observed.pairs);
    const lost = before.filter(id => !after.includes(id));
    const gained = after.filter(id => !before.includes(id));
    verdict.replaceChildren();
    if (!lost.length && !gained.length) {
      add(verdict, "strong", "Same contact. ");
      add(verdict, "span", "P–A and A–P identify the same two triangles. Sorting each pair prevents a false alarm.");
    } else {
      add(verdict, "strong", before.length === after.length ? "Same count, different contact. " : "Contact lost. ");
      add(verdict, "span", lost.join(", ") + " disappeared." + (gained.length ? " " + gained.join(", ") + " appeared." : " The probe sits between the two surfaces."));
    }
  }
  for (const [key, label, observed] of modes) {
    const button = add(controls, "button", label, {type:"button", "data-case":key});
    button.addEventListener("click", () => select(key, observed));
  }
  select(modes[0][0], modes[0][2]);
})();

(() => {
  'use strict';
  // Five-point round trip. Keep the fixture independent of the display.
  function reference() {
    const rest = Array.from('ABCDE', (id, x) => ({id, xyz:[x * 10, 0, 0]}));
    const edit = rest.map(({id, xyz}) => ({id, xyz:[xyz[0], 0, id === 'C' ? 4 : 0]}));
    return {frame:'fixture-xyz', units:'mm', rest, edit};
  }
  function saveCase(mode) {
    const saved = reference();
    switch (mode) {
      case 'clean': break;
      case 'reorder': saved.edit.reverse(); break;
      case 'offset': saved.rest[1].xyz[2] = saved.edit[1].xyz[2] = 3; break;
      case 'redirect': saved.edit[2].xyz[2] = 0; saved.edit[3].xyz[2] = 4; break;
      default: throw new Error('Unknown case');
    }
    return JSON.stringify(saved);
  }
  function reopen(serialized) {
    const expected = reference();
    const actual = JSON.parse(serialized);
    if (actual?.frame !== expected.frame || actual.units !== expected.units)
      throw new Error('Wrong frame or units');
    const ids = expected.rest.map(p => p.id);
    for (const state of ['rest', 'edit']) {
      const points = actual[state];
      if (!Array.isArray(points) || points.length !== ids.length) throw new Error('Wrong point count');
      const map = new Map(points.map(p => [p.id, p]));
      actual[state] = ids.map(id => {
        const p = map.get(id);
        if (!Array.isArray(p?.xyz) || p.xyz.length !== 3 || !p.xyz.every(Number.isSafeInteger))
          throw new Error('Invalid point identity or coordinates');
        return p;
      });
    }
    const different = (a,b) => a.xyz.some((v,i) => v !== b.xyz[i]);
    const moved = body => ids.filter((id,i) => different(body.rest[i],body.edit[i]));
    const before = moved(expected), after = moved(actual);
    const detected = [];
    if (before.length !== after.length) detected.push('changed_count');
    if (before.join() !== after.join()) detected.push('changed_ids');
    if (['rest','edit'].some(state => actual[state].some((p,i) => different(p,expected[state][i]))))
      detected.push('absolute_coordinates');
    return {expected, actual, detected};
  }
  // Display the result only after parsing and comparing both states.
  const scenarios = document.getElementById('scenarios');
  const checks = document.getElementById('checks');
  const table = document.querySelector('#points tbody');
  const messages = {
    offset: 'B is 3 mm too high at rest and after the edit. The displacement still matches.',
    redirect: 'D moved instead of C. The number of moving points stayed the same.',
    clean: 'Both states match. Only C moved.',
    reorder: 'The rows changed order. Matching by point ID preserves the edit.'
  };
  function render(mode) {
    const {expected, actual, detected} = reopen(saveCase(mode));
    for (const b of scenarios.children) b.setAttribute('aria-pressed',String(b.dataset.scenario === mode));
    table.replaceChildren();
    for (const [state,title] of [['rest','Rest'],['edit','Edit']]) {
      for (const [body,source] of [[expected,'Reference'],[actual,'Reopened']]) {
        const row = table.insertRow();
        const label = document.createElement('th');
        label.scope = 'row';
        label.textContent = source+' · '+title;
        row.appendChild(label);
        body[state].forEach((point,i) => {
          const cell = row.insertCell();
          const mismatch = point.xyz[2] !== expected[state][i].xyz[2];
          cell.textContent = String(point.xyz[2]) + (mismatch ? ' *' : '');
          if (mismatch) cell.className = 'difference';
        });
      }
    }
    checks.replaceChildren();
    for (const [key,label] of [['changed_count','Moved count'],['changed_ids','Moved IDs'],['absolute_coordinates','All coordinates']]) {
      const line = document.createElement('div'), verdict = document.createElement('strong');
      const changed = detected.includes(key);
      verdict.textContent = changed ? 'Mismatch' : 'Match';
      if (changed) verdict.className = 'difference';
      line.append(label,verdict);
      checks.appendChild(line);
    }
    const summary = document.createElement('p');
    summary.textContent = messages[mode];
    checks.appendChild(summary);
  }
  for (const [key,label] of [['offset','Raise B by 3 mm'],['redirect','Move D instead'],['reorder','Reorder rows'],['clean','Original edit']]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.scenario = key;
    button.textContent = label;
    button.addEventListener('click', () => render(key));
    scenarios.appendChild(button);
  }
  render('offset');
})();

(() => {
  const method = document.getElementById('method');
  const widths = document.getElementById('widths');
  function compareWidths() {
    const {m, f} = method.selectedOptions[0].dataset;
    widths.querySelectorAll('label').forEach((row, i) => {
      const value = i === 0 ? m : f;
      row.querySelector('meter').value = Number(value);
      row.querySelector('span').textContent = value + ' mm';
    });
    const delta = Number(m) - Number(f);
    widths.querySelector('strong').textContent =
      'Male reference is ' + Math.abs(delta).toFixed(3) + ' mm ' +
      (delta < 0 ? 'narrower.' : 'wider.');
  }
  method.addEventListener('change', compareWidths);
  compareWidths();
})();
