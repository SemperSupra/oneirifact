# Bounded research-use execution of an unmodified publisher model.
# Raw donor coordinates never leave the process. Emit aggregate diagnostics only.
from java.lang import System, Double, Math
from java.io import PrintWriter, File
from artisynth.core.modelbase import CompositeComponent
from artisynth.core.femmodels import FemModel3d
from artisynth.core.mechmodels import RigidBody
OUT=System.getenv("ONEIRIFACT_ANATOMY_OUT")
CLASS=System.getenv("ONEIRIFACT_ANATOMY_CLASS")
def safe(x):
    return str(x).replace("\t"," ").replace("\n"," ").replace("\r"," ")
def emit(w,row):
    w.println("\t".join([safe(x) for x in row]))
    w.flush()
def java_type(c):
    # Jython represents Java Class instances as PyJavaType; getName() on
    # that wrapper may resolve the model class method rather than Class.getName.
    t=type(c)
    s=str(t)
    if s.startswith("<type \'") and s.endswith("\'>"):
        return s[7:-2]
    module=str(t.__module__)
    n=str(t.__name__)
    return n if "." in n else module+"."+n

def name(c):
    return c.getName() or str(c.getNumber())
def xyz(p):
    q=[float(p.x),float(p.y),float(p.z)]
    assert all(not Double.isNaN(v) and not Double.isInfinite(v) for v in q)
    return q
def collect(c,path,depth,out,visited):
    assert depth<32
    visited[0]+=1
    assert visited[0]<100000
    if isinstance(c,FemModel3d):
        bundles=list(c.getMuscleBundles()) if hasattr(c,"getMuscleBundles") else []
        nodes=list(c.getNodes())
        elems=list(c.getElements())
        if not nodes or not elems:
            print("ANATOMY_EMPTY_FEM "+path)
            return
        assert len(nodes)<200000,("node budget",path,len(nodes))
        out.append((path,c,"fem",nodes,elems,bundles))
        return
    if isinstance(c,RigidBody):
        out.append((path,c,"rigid",[],[],[]))
        return
    if isinstance(c,CompositeComponent):
        for i in range(c.numComponents()):
            q=c.get(i)
            collect(q,path+"/"+str(i)+":"+name(q),depth+1,out,visited)
def load():
    print("ANATOMY_STAGE load "+CLASS)
    loadModel(CLASS)
    r=root()
    actual=java_type(r)
    print("ANATOMY_STAGE root "+actual)
    assert actual==CLASS,("root identity",actual,CLASS)
    assert abs(float(getTime()))<1e-8
    objects=[]
    print("ANATOMY_STAGE collect")
    collect(r,"root",0,objects,[0])
    print("ANATOMY_STAGE objects "+str(len(objects)))
    assert len(objects)>1
    assert any(o[2]=="fem" for o in objects) and any(o[2]=="rigid" for o in objects)
    assert sum(len(o[3]) for o in objects)<300000
    return objects
def snapshot(objects):
    result={}
    for path,c,kind,nodes,elems,bundles in objects:
        result[path]=[xyz(n.getPosition()) for n in nodes] if kind=="fem" else [xyz(c.getPose().p)]
    return result
def delta(a,b):
    assert len(a)==len(b)
    return max([Math.sqrt(sum((x-y)**2 for x,y in zip(p,q))) for p,q in zip(a,b)] or [0.0])

from maspack.matrix import Matrix3d
def finite(x):
    return not Double.isNaN(x) and not Double.isInfinite(x)
def determinant(a):
    return a[0][0]*(a[1][1]*a[2][2]-a[1][2]*a[2][1])-a[0][1]*(a[1][0]*a[2][2]-a[1][2]*a[2][0])+a[0][2]*(a[1][0]*a[2][1]-a[1][1]*a[2][0])
def jacobian(coords,grads):
    return [[sum(p[i]*g[j] for p,g in zip(coords,grads)) for j in range(3)] for i in range(3)]

# Native quadrature oracle with an independent sampled determinant check.
# All donor coordinates and per-node trajectory comparisons stay in memory.
def prepare(objects):
    result=[]
    for path,c,kind,nodes,elems,bundles in objects:
        if kind!="fem":continue
        groups={}
        for i,e in enumerate(elems):
            key=java_type(e)
            assert str(e.getElementClass())=="VOLUMETRIC",key
            en=e.getNodes()
            ips=list(e.getIntegrationPoints())[:e.numIntegrationPoints()]
            assert ips
            points=[]
            for ip in ips:
                mr=Matrix3d();ip.computeRestJacobian(mr,en)
                jr=float(mr.determinant());wt=float(ip.getWeight())
                assert finite(jr) and jr>0 and finite(wt)
                points.append((ip,jr,wt))
            groups.setdefault(key,[]).append((en,points,i%127==0))
        result.append((path,groups))
    assert sum(len(es) for path,g in result for es in g.values())==7082
    return result
def inspect(prepared,w,case,frame):
    minimum=1e100;bad=0;total=0
    M=Matrix3d()
    for path,groups in prepared:
        for key,es in sorted(groups.items()):
            mn=1e100;mx=-1e100;b=0;n=0;rv=0.;cv=0.;err=0.;checks=0
            for en,points,verify in es:
                x=[xyz(z.getLocalPosition()) for z in en] if verify else None
                for ip,jr,wt in points:
                    ip.computeJacobian(M,en);jc=float(M.determinant())
                    assert finite(jc)
                    ratio=jc/jr
                    mn=min(mn,ratio);mx=max(mx,ratio);b+=int(jc<=0);n+=1
                    rv+=wt*jr;cv+=wt*jc
                    if verify:
                        calc=determinant(jacobian(x,[xyz(g) for g in ip.getGNs()]))
                        err=max(err,abs(calc-jc)/max(abs(calc),abs(jc),1e-12));checks+=1
            assert rv>0 and checks>0 and err<1e-6
            emit(w,[case,frame,float(getTime()),path,key,len(es),n,b,mn,mx,cv/rv,checks,err])
            minimum=min(minimum,mn);bad+=b;total+=n
    assert total==56020,total
    return minimum,bad
def dist_stats(a,b):
    assert len(a)==len(b) and len(a)>0
    q=[sum((x-y)**2 for x,y in zip(p,z)) for p,z in zip(a,b)]
    return Math.sqrt(max(q)),Math.sqrt(sum(q)/len(q))


# Independent topology and strict transverse triangle crossing witness.
# Open surfaces have no certified solid inside/outside. No raw coordinates
# or connectivity arrays leave the process.
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def norm(a):return Math.sqrt(dot(a,a))
def edge(a,b):return (min(a,b),max(a,b))
def components(graph):
    unseen=set(graph);out=[]
    while unseen:
        todo=[next(iter(unseen))];part=set()
        while todo:
            x=todo.pop()
            if x in part:continue
            part.add(x);unseen.discard(x);todo.extend(graph[x]-part)
        out.append(part)
    return out
def topology(vcount,faces):
    edges={};graph={i:set() for i in range(vcount)};links={i:{} for i in range(vcount)};duplicates=0;seen=set()
    for f in faces:
        assert len(f)==3 and len(set(f))==3 and min(f)>=0 and max(f)<vcount
        key=tuple(sorted(f));duplicates+=int(key in seen);seen.add(key)
        for i in range(3):
            a,b,c=f[i],f[(i+1)%3],f[(i+2)%3]
            edges.setdefault(edge(a,b),[]).append(int(a<b))
            graph[a].add(b);graph[b].add(a)
            links[a].setdefault(b,set()).add(c);links[a].setdefault(c,set()).add(b)
    boundary=[k for k,v in edges.items() if len(v)==1]
    bg={}
    for a,b in boundary:bg.setdefault(a,set()).add(b);bg.setdefault(b,set()).add(a)
    bc=components(bg);loop=sum(int(all(len(bg[x])==2 for x in part)) for part in bc)
    badlinks=0
    for v,l in links.items():
        if not l:continue
        degrees=[len(x) for x in l.values()]
        path=degrees.count(1)==2 and all(x in (1,2) for x in degrees)
        cycle=all(x==2 for x in degrees)
        badlinks+=int(len(components(l))!=1 or not(path or cycle))
    return (len(edges),len(boundary),sum(int(len(x)>2) for x in edges.values()),sum(int(len(x)==2 and x[0]==x[1]) for x in edges.values()),duplicates,len(components(graph)),sum(int(not x) for x in graph.values()),len(bc),loop,len(bc)-loop,badlinks,vcount-len(edges)+len(faces)),boundary
def selftest():
    a,b=topology(3,[(0,1,2)])
    assert a[:5]==(3,3,0,0,0) and a[7:11]==(1,1,0,0) and a[-1]==1
    a,b=topology(4,[(0,2,1),(0,1,3),(1,2,3),(2,0,3)])
    assert a[:5]==(6,0,0,0,0) and a[10]==0 and a[-1]==2
    a,b=topology(5,[(0,1,2),(1,0,3),(0,1,4)])
    assert a[2]==1 and a[9]>0
    a,b=topology(5,[(0,1,2),(0,3,4)])
    assert a[10]>0
    a,b=topology(3,[(0,1,2),(0,1,2)])
    assert a[3]==3 and a[4]==1
def triangle_data(points,faces):
    out=[]
    for f in faces:
        t=[points[i] for i in f];a,b,c=t
        n=cross(sub(b,a),sub(c,a));area=norm(n)*.5
        box=tuple((min(p[i] for p in t),max(p[i] for p in t)) for i in range(3))
        out.append((t,n,area,box))
    return out
def strict_edge_hit(a,b,t,n,eps):
    # Positive witness only for strict plane crossing and triangle interior.
    nn=norm(n)
    if nn<=eps*eps:return 0
    d0=dot(n,sub(a,t[0]))/nn;d1=dot(n,sub(b,t[0]))/nn
    if not((d0>eps and d1<-eps) or (d0<-eps and d1>eps)):
        return 0
    q=d0/(d0-d1);p=tuple(a[i]+q*(b[i]-a[i]) for i in range(3))
    u=sub(t[1],t[0]);v=sub(t[2],t[0]);z=sub(p,t[0])
    uu=dot(u,u);vv=dot(v,v);uv=dot(u,v);den=uu*vv-uv*uv
    if den<=eps**4:return 0
    s=(dot(z,u)*vv-dot(z,v)*uv)/den
    r=(dot(z,v)*uu-dot(z,u)*uv)/den
    return int(s>1e-8 and r>1e-8 and s+r<1.-1e-8)
def crossing(a,b,eps):
    t,n,area,box=a;u,m,other,bb=b
    if any(box[i][1]+eps<bb[i][0] or bb[i][1]+eps<box[i][0] for i in range(3)):return -1
    if area<=eps*eps or other<=eps*eps:return 0
    for i in range(3):
        if strict_edge_hit(t[i],t[(i+1)%3],u,m,eps) or strict_edge_hit(u[i],u[(i+1)%3],t,n,eps):return 1
    # Remaining box-overlap pairs are not certified disjoint. AABB-only
    # candidates include near-coplanar/boundary contacts and false positives.
    return 0
def crossing_controls():
    a=triangle_data([(0.,0.,0.),(2.,0.,0.),(0.,2.,0.)],[(0,1,2)])[0]
    b=triangle_data([(.4,.4,-1.),(.4,.4,1.),(.7,.5,1.)],[(0,1,2)])[0]
    c=triangle_data([(0.,0.,1.),(2.,0.,1.),(0.,2.,1.)],[(0,1,2)])[0]
    d=triangle_data([(.1,.1,0.),(.8,.1,0.),(.1,.8,0.)],[(0,1,2)])[0]
    assert crossing(a,b,1e-8)==1 and crossing(b,a,1e-8)==1
    assert crossing(a,c,1e-8)==-1 and crossing(a,d,1e-8)==0
def sample_mesh(mesh):
    vs=list(mesh.getVertices());fs=list(mesh.getFaces())
    assert sorted(int(v.getIndex()) for v in vs)==list(range(len(vs)))
    points=[xyz(v.getWorldPoint()) for v in sorted(vs,key=lambda x:int(x.getIndex()))]
    faces=[tuple(int(i) for i in f.getVertexIndices()) for f in fs]
    top,boundary=topology(len(points),faces);data=triangle_data(points,faces)
    areas=[d[2] for d in data]
    assert all(finite(a) and a>=0 for a in areas)
    length=sum(norm(sub(points[a],points[b])) for a,b in boundary)
    return faces,top,data,(len(points),len(faces),int(mesh.isClosed()),int(mesh.isManifold()),sum(int(a<=1e-12) for a in areas),min(areas),sum(areas),length)
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    selftest();crossing_controls()
    print("OPEN_SURFACE_ANALYTIC_CONTROLS PASS")
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv")); rows=PrintWriter(File(OUT,"mesh.tsv")); pair=PrintWriter(File(OUT,"pairs.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(meta,["case","command","enabled","status","last_time_s","min_detF","nonpositive_points"])
        emit(rows,["case","frame","mesh","vertices","faces","native_closed","native_manifold","degenerate_area_faces","min_triangle_area","total_surface_area","boundary_length","edges","boundary_edges","nonmanifold_edges","winding_conflicts","duplicate_faces","components","isolated_vertices","boundary_components","boundary_loops","nonloop_boundary_components","bad_vertex_links","euler"])
        emit(pair,["case","frame","time_s","triangle_pairs","aabb_disjoint_pairs","strict_transverse_pairs","unresolved_box_overlap_pairs","native_handlers","native_in_contact","native_triangle_intersections","native_contact_records"])
        initial=None;signature=None
        for case,cmd,enabled in [("rest",0.,True),("active",.1,True),("disabled",.1,False)]:
            objects=load();root().setMaxStepSize(.002);start=snapshot(objects)
            if initial is None:initial=start
            else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
            face=[c for p,c,k,n,e,b in objects if k=="fem" and name(c)=="badinface"][0]
            mech=find("models/jawmodel");assert mech is not None
            upper=face.getMeshComp("upperlip");lower=face.getMeshComp("lowerlip")
            assert upper is not None and lower is not None and upper!=lower
            behavior=mech.getCollisionBehavior(face,face);assert behavior is not None and behavior.isEnabled()
            assert str(behavior.getColliderType())=="TRI_INTERSECTION"
            behavior.setEnabled(enabled);assert behavior.isEnabled()==enabled
            manager=mech.getCollisionManager();prepared=prepare(objects)
            hits=[b for o in objects for b in o[5] if name(b)=="OOM"];assert len(hits)==1
            hits[0].setExcitation(cmd)
            minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
            for frame in range(5):
                if frame:
                    if frame==4:hits[0].setExcitation(0.)
                    play(.01);waitForStop()
                t=float(getTime())
                if abs(t-frame*.01)>1e-7:status="HELD_SOLVER_STOPPED";break
                last=t;mn,bad=inspect(prepared,w,case,frame);minimum=min(minimum,mn);badtotal+=bad
                assert behavior.isEnabled()==enabled and str(behavior.getColliderType())=="TRI_INTERSECTION"
                u=sample_mesh(upper.getMesh());l=sample_mesh(lower.getMesh())
                assert u[3][:2]==(258,448) and l[3][:2]==(274,479)
                sig=(u[0],u[1],l[0],l[1])
                if signature is None:signature=sig
                else:assert signature==sig,"source triangle topology changed"
                for k,s in (("upper",u),("lower",l)):emit(rows,[case,frame,k]+list(s[3])+list(s[1]))
                counts={-1:0,0:0,1:0}
                # Broadphase AABB and positive strict interior crossing; no
                # negative inside/outside inference for open donor surfaces.
                for a in u[2]:
                    for b in l[2]:counts[crossing(a,b,1e-8)]+=1
                resp=manager.getCollisionResponse(upper,lower);hs=list(resp.getHandlers())
                assert len(hs)<=1
                inter=-1
                for h in hs:
                    assert h.getBodyIndex(upper) in (0,1) and h.getBodyIndex(lower)==1-h.getBodyIndex(upper)
                    info=h.getLastContactInfo()
                    if info is not None:
                        its=info.getIntersections()
                        if its is not None:inter=len(its)
                emit(pair,[case,frame,t,sum(counts.values()),counts[-1],counts[1],counts[0],len(hs),int(resp.inContact()),inter,len(resp.getContactData())])
                if bad:status="HELD_NONPOSITIVE_DETERMINANT";break
            emit(meta,[case,cmd,int(enabled),status,last,minimum,badtotal])
            print("OPEN_SURFACE_CASE "+case+" "+status+" "+str(last))
    finally:
        w.close();meta.close();rows.close();pair.close()
try:
    run();quit()
except BaseException as e:
    print("OPEN_SURFACE_RUNTIME_ERROR "+str(type(e))+" "+str(e))
    System.exit(1)
