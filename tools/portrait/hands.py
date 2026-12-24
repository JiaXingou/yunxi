"""Shape, articulate and subdivide the hm08 hand from the local R5 archive.
Units are millimetres. Each pose uses the same wrist loop and polygon order.
"""
import base64
import zipfile

import numpy as np
from sculpt import ARCHIVE, subdivide, ss


def normalize(a):
    return a/np.linalg.norm(a)


def load():
    with zipfile.ZipFile(ARCHIVE) as archive:
        obj=archive.read('V7-R5-source/base/topology.obj').decode().splitlines()
    xyz, groups = [], {}
    for line in obj:
        if line.startswith('v '):
            xyz.append(list(map(float,line.split()[1:])))
        if line.startswith('g '):
            quads=groups[line[2:]]=[]
        if line.startswith('f '):
            quads.append([int(a.split('/')[0])-1 for a in line.split()[1:]])
    points=np.asarray(xyz)*100
    def joint(name):
        return points[np.unique(groups['joint-l-'+name])].mean(0)
    origin=joint('hand')
    j=np.array([[joint(f'finger-{i}-{k}') for k in range(1,5)] for i in range(1,6)])
    # x runs from the index to the little finger, y faces the palm.
    z=normalize(j[1:,0].mean(0)-origin)
    x=normalize(j[4,0]-j[1,0])
    y=normalize(np.cross(x,z))
    axes=np.column_stack([normalize(np.cross(z,y)),y,z])
    assert np.linalg.det(axes)<0 and y[0]<0
    local=(points-origin)@axes
    raw=np.array(groups['body'])
    keep=(local[raw,2].min(axis=1)>-33) & (np.linalg.norm(local[raw],axis=-1).max(1)<256)
    ids,poly=np.unique(raw[keep].ravel(),return_inverse=True)
    # Account for the reflection into palm coordinates.
    return local[ids],poly.reshape(-1,4)[:,::-1],ids,(j-origin)@axes


def digit_weights(rest,quad):
    # Flood from a transverse cut beyond the webs. Diffuse down each
    # metacarpal using the mesh edges so close fingers do not share weights.
    x,y,z=rest.T
    edges=np.stack([quad,np.roll(quad,-1,axis=1)],axis=2).reshape(-1,2)
    i,j=edges.T
    # Cut whole quads. Retaining even a single edge of a web would bind
    # two finger islands to one chain.
    seeds=np.zeros((len(rest),6))
    labels=np.arange(len(rest))
    high=quad[z[quad].min(axis=1)>103]
    a,b=high.ravel(),np.roll(high,-1,axis=1).ravel()
    for _ in range(128):
        prev=labels.copy()
        np.minimum.at(labels,a,prev[b])
        np.minimum.at(labels,b,prev[a])
        if np.array_equal(prev,labels):break
    islands=[labels==k for k in np.unique(labels[a])]
    islands.sort(key=lambda mask:x[mask].mean())
    assert len(islands)==4 and all(m.sum()>200 for m in islands)
    for k,mask in enumerate(islands):
        seeds[mask,k+1]=1
    seeds[(x<-48)&(z<99),0]=1
    seeds[(z<12)|((z<58)&(x>-29))|((z<77)&(x>0)),5]=1
    stuck=seeds.sum(1)>0
    w=seeds.copy()
    n=np.bincount(i,minlength=len(rest))+np.bincount(j,minlength=len(rest))
    for _ in range(86):
        field=np.zeros_like(w)
        np.add.at(field,i,w[j])
        np.add.at(field,j,w[i])
        w=np.where(stuck[:,None],seeds,.26*w+.74*field/n[:,None])
    return (w/np.maximum(1,w.sum(1))[:,None])[:,:5]


def paint(rest,ids,joints):
    x,y,z=rest.T
    # Knuckle flush, the thenar and fingertip pads share a warm tint.
    blush=np.zeros(len(rest))
    for k,chain in enumerate(joints):
        for p,r,v in zip(chain,[16,12,10,14],[.25,.24,.17,.37]):
            blush+=v*np.exp(-np.sum((rest-p)**2,axis=1)/r**2)
    blush+=.095*ss((y-1)/15)*ss((z-20)/55)
    # A continuous nail bed and pale free edge on the actual distal loops.
    nail=np.zeros(len(rest))
    base=np.array([8566,8758,8950,9142,9334])
    for k,start in enumerate(base):
        a=ids-start
        if k==4:
            a=a+18
        nail[np.isin(a,[24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,43])]=.79
        nail[np.isin(a,[29,32])]=1
    return np.column_stack([blush,nail])


def bend(rest,w,joints,pose):
    # Extra flexion at MCP, PIP and DIP, in degrees, relative to hm08.
    angles={
        'fold': ((-2,3,1),(-3,4,1),(-2,4,3),(-3,6,2)),
        'offer': ((-6,-4,-2),(-5,-5,-2),(-2,-4,0),(-5,0,0)),
        'hang': ((8,19,8),(12,23,11),(14,28,12),(12,30,13)),
        'rest': ((3,9,3),(7,12,7),(8,15,11),(8,17,9)),
        'lap': ((0,6,6),(1,5,3),(2,5,6),(2,6,6))
    }[pose]
    fold=pose=='fold'
    scale={'hang':.223,'rest':.279,'fold':.027,'lap':.46,'offer':.39}[pose]
    x,y,z=rest.T
    out=rest.copy()
    # Rotate each distal chain before its parent, with blended joint collars.
    for k in range(1,5):
        finger=rest.copy()
        for h in range(2,-1,-1):
            pivot=joints[k,h]
            amount=ss((z-pivot[2]+9)/18)*np.radians(angles[k-1][h])
            co,si=np.cos(amount),np.sin(amount)
            dy,dz=(finger-pivot).T[1:]
            finger[:,1]=pivot[1]+co*dy+si*dz
            finger[:,2]=pivot[2]-si*dy+co*dz
        # Narrow the fan, keeping all four proximal pads and the lateral arch.
        along=ss((z-64)/45)
        distal=ss((z-joints[k,0,2]+3)/28)
        angle=(1-scale)*np.array([.234,.004,-.154,-.264])[k-1]*distal
        xo,zo=x-joints[k,0,0],z-joints[k,0,2]
        finger[:,0]+=np.sin(angle)*zo+(np.cos(angle)-1)*xo
        finger[:,2]+=(np.cos(angle)-1)*zo-np.sin(angle)*xo
        finger[:,0]+=(1-scale)*[3.42,-1.14,-1.8,-2.76][k-1]*along
        if fold:
            finger[:,1]-=np.array([.5,0,1.5,2.3])[k-1]*along
            finger[:,2]+=np.array([1,0,-1,1.51])[k-1]*along
        out+=w[:,k,None]*(finger-rest)
    # Thumb opposition is separate from the common fan.
    a=ss((-x-27)/31)*{'hang':.367,'fold':0.283,'rest':.347,'offer':.16,'lap':.21}[pose]
    omega=np.cos(a)
    st=np.sin(a)
    thumb=np.column_stack([(omega-1)*(x+26)+st*(z-32),
              -ss((-x-22)/49)*(28.0 if fold else 16 if pose=='hang' else 10),
              (omega-1)*(z-32)-st*(x+26)])
    if fold:
        thumb[:,1]-=8.0*ss((z-33)/42)
    out+=w[:,0,None]*thumb
    wrist=ss((26-z)/41)
    out[:,0]-=1.15*wrist
    out[:,1]-=wrist*(6.83-.31*z)+1.47
    out[:,0]*=1+.056*wrist
    out[:,1]*=.925+.065*(1-wrist)
    return out


def build():
    def code(a,typ):
        return base64.b64encode(a.astype(typ).tobytes()).decode()
    rest,q,ids,j=load()
    w=digit_weights(rest,q)
    mask=paint(rest,ids,j)
    out={}
    for k in ['fold','hang','offer','rest','lap']:
        sculpt=bend(rest,w,j,k)
        v,f,_,_=subdivide(np.column_stack([sculpt,mask]),q)
        assert np.isfinite(v).all() and abs(v[:,:3]).max()<251
        out[k]=code(np.rint(v[:,:3]*128),'<i2')
    tri=np.vstack([f[:,[0,1,2]],f[:,[0,2,3]]])
    borders=np.sort(np.stack([tri,np.roll(tri,-1,axis=1)],axis=2).reshape(-1,2),axis=1)
    edges,n=np.unique(borders,axis=0,return_counts=True)
    assert n.max()==2 and (n==1).sum()==40 and v[edges[n==1],2].max()<-18
    out['index']=code(tri,'<u2')
    out['paint']=code(np.rint(np.clip(v[:,3:],0,1)*255),'u1')
    print(f'{len(v):,} vertices per hand, {len(tri):,} triangles and 5 poses')
    return out
