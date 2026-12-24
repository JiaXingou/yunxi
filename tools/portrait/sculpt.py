"""Build the in-game neutral head and blink target from the two archived R5 cages.
All modelling units are millimetres. This is an offline mesh tool only (NumPy).
"""
import io
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / 'art' / 'characters' / 'v7-r5' / 'rebuild.zip'


def source():
    # Read data, never execute the archived production scripts.
    with zipfile.ZipFile(ARCHIVE) as archive:
        def blob(name):
            return archive.read('V7-R5-source/base/' + name)
        models = {}
        for sex in 'mf':
            with np.load(io.BytesIO(blob(sex + '.npz')), allow_pickle=False) as d:
                models[sex] = d['cage__xyz'].astype(float)
                quads = d['cage__quads'].copy()
        obj = blob('topology.obj').decode().splitlines()
    pos = np.array([list(map(float, row[2:].split())) for row in obj if row.startswith('v ')])
    faces = np.array([[int(p.split('/')[0])-1 for p in row[2:].split()]
                      for row in obj[obj.index('g body')+1:obj.index('g helper-tights')]
                      if row.startswith('f ')])
    faces = faces[(pos[faces, 1]*100-728.415).max(1) > -215]
    ids, ind = np.unique(faces.flatten(), return_inverse=True)
    assert np.array_equal(quads, ind.reshape(-1,4))
    pos = pos[ids]
    # Index contralateral loops from the undeformed, symmetric topology.
    lookup = {tuple(np.round(p, 5)): i for i, p in enumerate(pos)}
    opposite = []
    for p in pos * [-1,1,1]:
        ix = lookup.get(tuple(np.round(p, 5)))
        if ix is None:
            ix = ((pos-p)**2).sum(1).argmin()
        opposite.append(ix)
    return models, quads, ids, np.array(opposite)


def eye_loops(quads, ids):
    edges = {}
    for q in quads:
        a, b, c, d = q
        for _ in range(4):
            edges[a,b] = (c,d)
            a,b,c,d = b,c,d,a
    ring = {0: ids.searchsorted([66,63,102,60,57,54,1,0,6,9,12,15,18,21,
                                 24,27,5078,30,33,36,41,44,47,50,5080,53,72,69])}
    for direction, count in [(1,9),(-1,3)]:
        for step in range(1,count+1):
            r = ring[direction*(step-1)]
            ring[direction*step] = np.array([edges[b,a][0] if direction>0 else edges[a,b][1]
                                             for a,b in zip(r,np.roll(r,-1))])
    return ring


def ss(t):
    u = np.clip(t, 0, 1)
    return u*u*(3-2*u)


def g(t):
    return np.exp(-t*t)


def ring_cut(q, ids):
    """Walk the low neck edge loop and retain its cranial component."""
    neck = ids.searchsorted([803,799]).tolist()
    while True:
        here = q[(q == neck[-1]).any(1)]
        direct = np.array([a for a in np.unique(here) if (here == a).sum() == 2])
        nxt, = set(direct) - set(here[(here == neck[-2]).any(1)].flatten())
        if nxt == neck[0]:
            break
        neck.append(nxt)
        assert len(neck) <= 42
    assert len(neck) == 42
    visited = np.zeros(q.max()+1, bool)
    visited[ids.searchsorted(297)] = True
    while True:
        select = visited[q].any(1)
        n = visited.sum()
        visited[q[select]] = True
        visited[neck] = False
        if n == visited.sum():
            break
    return q[select], np.array(neck)


def polish(v, quads, f):
    """Fair the mandibular plane and the submental fold, retaining landmarks.

    Smooth in the coarse control lattice. Inverse edge length weights avoid
    pulling the dense lip, cheek and ear loops towards sparse cranium samples.
    """
    x,y,z = v.T.copy()
    a = abs(x)
    cheek = ss((a-21)/15)*ss((68-a)/11)*ss((-y-13)/18)*ss((y+113)/19)*ss((z+92)/31)
    chin = ss((-y-74)/16)*ss((y+122)/14)*ss((z+60)/32)
    weight = np.maximum(cheek, chin*.68)
    weight = np.maximum(weight, ss((-y-94)/14)*ss((y+148)/13)*ss((z+114)/27)*.59)
    i, j = quads.ravel(), np.roll(quads,-1,axis=1).ravel()
    w = 1/np.maximum(.55,np.linalg.norm(v[i]-v[j],axis=1))
    total = np.maximum(np.bincount(i,w,minlength=len(v)),1e-8)
    for step in (.55, .42, -.37, .38, -.15):
        dst = np.stack([np.bincount(i,w*c[j],minlength=len(v))/total for c in v.T],axis=1)
        v += (step*weight)[:,None]*(dst-v)
    # Fill the lower half of her cheek and shorten the mandibular turn.
    # Keep the male ramus noticeably straighter in the same light.
    jaw = ss((a-19)/25)*g((y+65)/26)*ss((z+96)/51)
    v[:,0] += np.sign(x)*jaw*(3.1 if f else -.96)
    v[:,2] += jaw*(1.32 if f else .66)
    # Ease the malar-to-ramus transition before the dense topology begins.
    v[:,2] += (1.59 if f else .52)*g((a-36)/22)*g((y+52)/29)*ss((z+41)/24)
    v[:,0] += np.sign(x)*ss((z+78)/25)*g((a-36)/17)*g((y+83)/15)*(.94 if f else -.22)
    v[:,1] += ss((-y-66)/31)*ss((y+128)/22)*ss((z+52)/26)*(.81 if f else -.62)


def model(v, loops, opposite, sex):
    """Local sculpt passes, followed by a blink defined on the actual lid loops."""
    f = sex == 'f'
    x,y,z = v.T
    a = np.abs(x)
    side = np.sign(x)
    front = ss((z+30)/21)
    # Rounded malar sweep and a distinct, longer male ramus. Ease the
    # transition from the mouth corners to the chin in oblique light.
    y0 = -67.4 if f else -70.8
    x += side * front * ((.85 if f else .4)*g((a-36)/14)*g((y+68)/30)
                         + (.64 if f else 1.75)*g((a-19)/14)*g((y+96)/13))
    z += front * ((1.27 if f else .73)*g((a-24)/15)*g((y+77)/16)
                  + (1.25 if f else 1.48)*g((a-8)/16)*g((y+94)/12))
    # Reshape the lower vermilion and the fold beneath it as one profile.
    z += front * g(x/14) * ((1.28 if f else 2.34)*g((y-y0+5.4)/4.8)
                            + (.52 if f else 1.21)*g((y-y0+12)/5.6)
                            - (.24 if f else .38)*g((y-y0-4)/4.2))
    y += front * ((.46 if f else -.21)*g((a-18)/6.4)*g((y-y0)/7)
                  + (.48 if f else .25)*g(x/8)*g((y-y0-5)/3))
    # Alar base, dorsum and glabella each retain a separate plane.
    z += front * (g(x/6)*((-.26 if f else -.71)*g((y+40)/7)
                         + (.24 if f else .48)*g((y+12)/14))
                  + g((a-34)/21)*g((y-(16 if f else 13))/6)*(.24 if f else .73))
    # Lift the tip above the wings. Broaden the transition to the cheek,
    # and give the central bridge a consistent highlight in three-quarter view.
    wing = g((a-12.1)/6.8)*g((y+(42.2 if f else 45.5))/7.2)*front
    x -= side*wing*(1.62 if f else 1.12)
    z += g(x/8.4)*g((y+22)/14)*front*(1.31 if f else .55)
    y += g(x/10.6)*g((y+(42 if f else 46))/8.4)*front*(1.19 if f else .62)
    y += g(a/19)*g((y-y0)/14)*front*(.62 if f else .74)
    # Widen the helix in profile and lower the lobe towards its jewellery.
    ear_weight = ss((a-61)/10)*ss((y+64)/18)*ss((21-y)/16)*g((z+94)/39)
    x += side*ear_weight*(3.9 if f else 3.85)
    z += ear_weight*(5.71 if f else 7.03)
    y -= ear_weight*2.4
    # Tuck the upper helix underneath the swept temporal locks.
    ear = ss((a-64)/13)*ss((y+54)/21)*ss((19-y)/15)*g((z+94)/33)
    x -= side * ear * (3.2 if f else 2.6)
    z += ear * (6.8 if f else 2.8)
    y -= ear * (1.7 if f else 1.)

    # Round the far canthus and add curvature to the lower lid. Keep the
    # transition continuous through the eye socket, independently of makeup.
    blink = np.zeros((len(v), 2))
    ink = np.zeros(len(v))
    upper = np.arange(28) < 14
    for sign in [-1, 1]:
        rings = {k: (r if sign<0 else opposite[r]) for k,r in loops.items()}
        for r in range(-3,9):
            ix = rings[r]
            xx = abs(x[ix])
            w = ss((9-r)/6)*ss((xx-17)/5)*ss(((51.5 if f else 49)-xx)/5)
            t = (xx-32.)/16
            top = (-.54 if f else -.38)*g((xx-31)/10.2) - (.47 if f else .69)*t
            # Angle the lateral canthus inwards slightly so the upper lid
            # hugs the globe instead of extending past its visible edge.
            x[ix] -= np.sign(x[ix])*(1.17 if f else .76)*g((xx-48)/7.1)*ss((10-r)/6)
            low = (.72 if f else .4)*g((xx-23)/4.) - (.25 if f else .32)*g((xx-33)/7.2)
            y[ix] += w*np.where(upper,top,low) + (.27 if f else .03)*ss((8-r)/5)*g((xx-48)/4) + .5*ss((8-r)/5)*g((xx-18)/4)
            z[ix] += w*np.where(upper,.07,.12) + (.71 if f else .46)*ss((10-r)/5)*g((xx-48)/7.1)
            # Soft infraorbital roll separate from the lash roots.
            z[ix] += w*np.where(upper,-.36*g((r-5.4)/1.7),.53*g((r-4.2)/1.8)-.14*g((r-7.)/1.4))
            if r in (-2, -1, 0, 1, 2, 3):
                amount = [.32,.83,1,.73,.21,.026][r+2]
                ink[ix] = amount*np.where(upper,.64+.36*ss((xx-22)/12),.085+.19*ss((xx-35)/10))
        # The wet line rolls over a prolate eyeball. Keep the lash roots
        # ahead of the cornea even at full closure.
        for r in range(-3,9):
            ix = rings[r]
            xx = abs(x[ix])
            t = np.clip((xx-17.7)/(32.3 if f else 30.4),0,1)
            lid = -4.4+3.85*t-1.35*np.sin(np.pi*t)
            amount = ss((8.7-r)/7.5) * ss((xx-16.6)/3.7) * ss(((51.9 if f else 49.95)-xx)/4.8)
            delta = (lid-y[ix] + np.where(upper,-.43,.43)) if r<1 else (
                lid-y[rings[0]] + np.where(upper,-.43,.43))
            dy = amount*delta*np.where(upper,1.,ss((5.8-r)/4))
            yy = y[ix]+dy
            sphere = -15.62+15.8*np.sqrt(np.maximum(0,1-((xx-28.8)/(23.1 if f else 20.9))**2-(yy/15.7)**2))
            cover = 1.08+.74*g((xx-31.6)/7)
            dz = .53*amount*np.where(upper,1.,.23)*g((xx-32.)/13)
            if r >= -1:
                dz = np.maximum(dz,(sphere+cover-z[ix])*amount)
            blink[ix] = np.c_[dy, dz]
    return np.column_stack((v,blink,ink))


def extend_neck(v, q, neck, f):
    """Join the head to the 1.430 m dress neckline. The lower rings
    are part of the same skin, with a continuous tangent under the jaw."""
    sx,sy,sz = axes(f)
    xo,yo,zo = offset(f)
    a = -np.linspace(0, 2*np.pi, len(neck), endpoint=False)
    ring = v[neck].copy()
    ring[:,:3] = ring[:,:3]*[sx,sy,sz]+[xo,yo,zo]
    # Ease into a circular section from the nonuniform anatomical sampling.
    # Keep the front of the neck behind the mandibular fold.
    original = np.arctan2(ring[:,0],ring[:,2]+(7 if f else 15))
    original = np.unwrap(original)
    original -= np.round(original[0]/(2*np.pi))*2*np.pi
    prev = neck
    for step in range(1,11):
        t = step/10
        ang = original*(1-ss(t))+a*ss(t)
        u,c = np.sin(ang),np.cos(ang)
        end_y = 1430. if f else 1400.
        Y = ring[:,1]*(1-t)+end_y*t
        width = (45.3+5.7*ss((1470-Y)/40)) if f else (53.5+16*ss((1460-Y)/60))
        depth = (43.1+5.9*ss((1472-Y)/42)) if f else (46.1+7.7*ss((1463-Y)/63))
        cord = g((abs(u)-.3-.36*ss((Y-1430)/69))/.16)*ss(c*2.5)*np.sin(t*np.pi)
        throat = g(u/.26)*ss(c*2)*g((Y-1467)/18)*np.sin(t*np.pi)
        target = np.c_[u*(width+cord*1.63),Y,(-10 if f else -14)+depth*c+cord*2+throat*(.68 if f else 1.81)]
        mix = ss(t*1.75)
        out = ring.copy()
        out[:,:3] = ((1-mix)*ring[:,:3]+mix*target-[xo,yo,zo])/[sx,sy,sz]
        out[:,1] = (Y-yo)/sy
        nxt = len(v)+np.arange(len(neck))
        v = np.vstack([v,out])
        q = np.vstack([q,np.column_stack((prev,np.roll(prev,-1),np.roll(nxt,-1),nxt))])
        prev = nxt
    return v,q


def axes(f):
    return (.979,.955,.957) if f else (.966,.943,.95)


def offset(f):
    return (0,1617.8,75.4) if f else (0,1618.1,74.6)


def subdivide(v, q):
    """Catmull-Clark with shared edge / face samples and boundary rules."""
    flat = q.ravel()
    pairs = np.column_stack((flat, np.roll(q,-1,axis=1).ravel()))
    edges, index, counts = np.unique(np.sort(pairs,axis=1), axis=0, return_inverse=True, return_counts=True)
    index = index.ravel()
    assert counts.max()==2
    face = v[q].mean(1)
    mid = v[edges].mean(1)
    edge_sum = np.zeros_like(mid)
    np.add.at(edge_sum,index,face.repeat(4,axis=0))
    epos = np.where((counts==2)[:,None],.5*mid+.25*edge_sum,mid)
    faces = np.zeros_like(v)
    np.add.at(faces,flat,face.repeat(4,axis=0))
    mids = np.zeros_like(v)
    np.add.at(mids,edges.ravel(),mid.repeat(2,axis=0))
    n = np.maximum(1, np.bincount(flat,minlength=len(v)))[:,None]
    smooth = ((n-3)*v+(2*mids+faces)/n)/n
    boundary = edges[counts==1]
    bs = np.zeros_like(v)
    np.add.at(bs, boundary.ravel(), v[boundary[:,::-1].ravel()])
    outer = np.unique(boundary)
    smooth[outer] = .75*v[outer]+.125*bs[outer]
    qe = len(v)+index.reshape(-1,4)
    center = len(v)+len(edges)+np.arange(len(q))
    quad = np.stack((q,qe,np.tile(center[:,None],(1,4)),np.roll(qe,1,axis=1)),axis=2).reshape(-1,4)
    return np.vstack((smooth,epos,face)),quad,qe,center


def tessellate(heads,q):
    # Keep the second subdivision around the facial features. Transition
    # polygons use the same fine edge samples as their neighbours.
    first = []
    for v in heads:
        p,base,_,_ = subdivide(v,q)
        first.append(p)
    p = first[0][base,:3].mean(1)
    x,y,z = p.T
    keep = (z>-73) & (y<48) & (y>-126)
    keep &= ((abs(x)>14) | (y>-33) | (z>5) | (y<-80))
    fine = []
    for v in first:
        p,refined,edges,center = subdivide(v,base)
        fine.append(p)
    split = np.isin(edges,edges[keep])
    secondary = refined[keep.repeat(4)]
    uncut = base[~keep & ~split.any(1)]
    tri = []
    for a in (secondary,uncut):
        tri.extend((a[:,[0,1,2]],a[:,[0,2,3]]))
    for j in range(4):
        k = (j+1)%4
        for mask in [False,True]:
            select = ~keep & split.any(1) & (split[:,j]==mask)
            u,w,m,c = base[select,j],base[select,k],edges[select,j],center[select]
            if mask:
                tri.extend((np.column_stack((c,u,m)),np.column_stack((c,m,w))))
            else:
                tri.append(np.column_stack((c,u,w)))
    used, idx = np.unique(np.concatenate(tri).ravel(),return_inverse=True)
    assert len(used) < 65535
    return [v[used] for v in fine],idx.reshape(-1,3),used


def validate(v,tri):
    assert np.isfinite(v).all() and abs(v[:,:3]).max()<255
    p = v[tri,:3]
    normals = np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    x,y,z = p.mean(1).T
    front = (abs(x)<10) & (y>5) & (y<60) & (z>2)
    assert normals[front,2].mean()>0
    neck = (abs(x)<10)&(y<-168)&(z>-65)
    assert normals[neck,2].mean()>0
    a = np.concatenate([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]])
    e,n = np.unique(np.sort(a,axis=1),axis=0,return_counts=True)
    assert n.max()==2 and np.all(v[e[n==1],1]<-160)
    assert len(np.unique(a,axis=0))==len(a)
    print(f'{len(v):,} vertices, {len(tri):,} triangles, {sum(n==1)} open neckline edges')


def build():
    import base64
    def encoded(array, dtype):
        return base64.b64encode(array.astype(dtype).tobytes()).decode()
    models, q, ids, opposite = source()
    loops = eye_loops(q,ids)
    cut, neck = ring_cut(q,ids)
    heads = []
    for s in 'mf':
        polish(models[s],q,s=='f')
        cage = model(models[s],loops,opposite,s)
        v,retained = extend_neck(cage,cut,neck,s=='f')
        heads.append(v)
    meshes,tri,used = tessellate(heads,retained)
    # Compact indexed rest positions, sparse eyelid deltas and paint weights.
    from hands import build as hands
    data = {'triangles':encoded(tri,'<u2'), 'hands':hands()}
    for s,v in zip('mf',meshes):
        validate(v,tri)
        mask = np.flatnonzero(np.max(abs(v[:,3:]),axis=1)>.001)
        sparse = np.column_stack((mask,np.rint(v[mask,3:5]*1024),np.rint(v[mask,5]*255)))
        ring = loops[0]
        ids2 = np.stack([ring,opposite[ring]])
        assert np.all(used[used.searchsorted(ids2)]==ids2)
        data[s] = dict(xyz=encoded(np.rint(v[:,:3]*128),'<i2'),
                       lids=encoded(sparse,'<i2'),edge=used.searchsorted(ids2).tolist(),
                       origin=offset(s=='f'),axis=axes(s=='f'))
    return data


if __name__ == '__main__':
    import argparse
    import json
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    args.output.write_text(json.dumps(build(),separators=(',',':')))
