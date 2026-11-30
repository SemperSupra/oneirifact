"""Diagnostic marker geometry; no participant calibration or held TRC access."""
import numpy as np


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def closest_triangle(target, tri):
    """Exact closest point over nondegenerate triangles, including edge cases."""
    a,b,c=tri.transpose(1,0,2)
    u,v=b-a,c-a
    q=target-a
    uu=np.einsum('ij,ij->i',u,u); vv=np.einsum('ij,ij->i',v,v); uv=np.einsum('ij,ij->i',u,v)
    uq=np.einsum('ij,ij->i',u,q); vq=np.einsum('ij,ij->i',v,q)
    den=uu*vv-uv*uv
    valid=den>1e-18
    safe=np.where(valid,den,1)
    s=(vv*uq-uv*vq)/safe; t=(uu*vq-uv*uq)/safe
    bw=np.stack([1-s-t,s,t],axis=1)
    candidates=[(bw,valid & (bw.min(axis=1)>=0))]
    for i,j in [(0,1),(1,2),(2,0)]:
        d=tri[:,j]-tri[:,i]; ll=np.einsum('ij,ij->i',d,d)
        z=np.clip(np.einsum('ij,ij->i',target-tri[:,i],d)/np.where(ll>0,ll,1),0,1)
        w=np.zeros_like(bw);w[:,i]=1-z;w[:,j]=z
        candidates.append((w,valid & (ll>1e-12)))
    best=None
    for w,ok in candidates:
        p=np.einsum('ni,nij->nj',w,tri);d=np.linalg.norm(p-target,axis=1);d[~ok]=np.inf
        k=int(np.argmin(d))
        if best is None or d[k]<best[0]:best=(float(d[k]),k,w[k],p[k])
    require(best is not None and np.isfinite(best[0]),'no eligible triangle')
    return best


def unit(v):
    n=np.linalg.norm(v);require(n>1e-8,'degenerate anatomical direction');return v/n


def attach(m):
    h=np.ptp(m.p[:,1]);J=lambda n:m.bind[m.n[n],:3,3]
    out={}
    for side,sign in [('L',1),('R',-1)]:
        b=lambda n:n+'.'+side
        lat=np.array([sign,0,0]);ant=np.array([0,0,1]);up=np.array([0,1,0])
        hip,knee,ankle,shoulder,elbow,wrist=[J(b(n)) for n in ('upperleg01','lowerleg01','foot','upperarm01','lowerarm01','wrist')]
        require(sign*hip[0]>0 and J(b('toe2-1'))[2]>ankle[2],'rest axes')
        # Wrist A: local thumb-side rather than global lateral. This is a skin proxy, not a wristband.
        hand=unit(J(b('finger3-1'))-wrist);thumb=J(b('finger1-1'))-wrist
        radial=unit(thumb-hand*np.dot(thumb,hand))
        toe=J(b('toe2-1'))+h*.006*up
        heel=ankle-h*.034*ant;heel[1]=toe[1]
        # Left distal third, right proximal third, a protocol hypothesis only.
        thigh=hip+(knee-hip)*(.72 if side=='L' else .28)+h*.055*lat
        pelvis=['root','spine05','spine04',b('pelvis'),b('upperleg01')]
        foot=[n for n in m.names if n.endswith('.'+side) and n.startswith(('foot','toe'))]
        specs={
            'ASI':(hip+h*(.018*lat+.032*up+.060*ant),pelvis,'ASIS proxy'),
            'PSI':(hip+h*(.006*lat+.040*up-.055*ant),pelvis,'PSIS proxy; skeletal registration required'),
            'HEE':(heel,foot,'calcaneal skin proxy; footwear unknown'),
            'TOE':(toe,foot,'second toe-base proxy for metatarsal head'),
            'THI':(thigh,[b('upperleg01'),b('upperleg02')],'asymmetric lateral thigh protocol hypothesis'),
            'KNE':(knee+h*.037*lat,[b('upperleg02'),b('lowerleg01')],'lateral knee proxy'),
            'ANK':(ankle+h*.025*lat,[b('lowerleg02'),b('foot')],'lateral malleolus proxy'),
            'SHO':(shoulder+h*.033*up,[b('clavicle'),b('shoulder01'),b('upperarm01')],'superior shoulder proxy; AC identity unverified'),
            'ELB':(elbow+h*.023*lat,[b('upperarm02'),b('lowerarm01')],'lateral elbow proxy'),
            'WRA':(wrist+h*.014*radial,[b('lowerarm02'),b('wrist')],'local radial wrist skin proxy; band and styloid unverified')}
        for name,(target,region,meaning) in specs.items():
            allowed=(m.reg(lambda n:n in region)>.30)&(sign*m.p[:,0]>0)
            ids=np.flatnonzero(np.all(allowed[m.tri],axis=1));require(len(ids)>0,'empty surface region '+name)
            d,i,w,p=closest_triangle(target,m.p[m.tri[ids]])
            require(d<.09*h and abs(w.sum()-1)<1e-10 and w.min()>=-1e-12,'invalid attachment')
            face=int(ids[i]);vs=m.tri[face];near=float(np.linalg.norm(m.p[vs]-target,axis=1).min())
            out[side+name]={'triangle':face,'vertices':vs.tolist(),'barycentric':w.tolist(),'rest_m':p.tolist(),'target_m':target.tolist(),'target_distance_m':d,'nearest_face_vertex_distance_m':near,'meaning':meaning,'region':region}
    require(len(out)==20,'marker coverage')
    return out


def sample(points,mapping):
    ids=np.array([v['vertices'] for v in mapping.values()]);w=np.array([v['barycentric'] for v in mapping.values()]);return np.einsum('ni,nij->nj',w,points[ids])


def events(height):
    require(len(height)==97 and np.isfinite(height).all(),'invalid native signal')
    smooth=np.convolve(np.pad(height,2,mode='edge'),np.ones(5)/5,mode='valid');lo,hi=np.percentile(smooth,[5,95]);require(hi-lo>=.20,'insufficient depth')
    depth=(hi-smooth)/(hi-lo);last=bottom=None;windows=[]
    for i,x in enumerate(depth):
        if last is not None and x>=.60 and (bottom is None or x>depth[bottom]):bottom=i
        if x<=.20:
            if bottom is not None and .6<=(i-last)/24<=8:windows.append([last,bottom,i])
            last=i;bottom=None
    require(len(windows)==1,'ambiguous or missing complete squat')
    return windows[0]


def selftest():
    t=np.array([[[0.,0,0],[1,0,0],[0,1,0]]]);d,i,w,p=closest_triangle(np.array([.25,.25,1.]),t)
    np.testing.assert_allclose(w,[.5,.25,.25]);np.testing.assert_allclose(p,[.25,.25,0]);assert d==1
    _,_,w,p=closest_triangle(np.array([2.,0,0]),t);np.testing.assert_allclose(p,[1,0,0])
    for x in [np.zeros((1,3,3))]:
        try:closest_triangle(np.zeros(3),x)
        except ValueError:pass
        else:raise AssertionError('degenerate triangle accepted')
    for x in [np.ones(97),np.full(97,np.nan)]:
        try:events(x)
        except ValueError:pass
        else:raise AssertionError('invalid phase accepted')
