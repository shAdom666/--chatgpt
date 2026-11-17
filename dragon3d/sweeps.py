"""Curved, closed cross sections for the crown curl, spiral horns and scaled tail."""
from math import cos, pi, sin
from pathlib import Path
import numpy as np
from PIL import Image
from painted import SOURCE, TEMP, art, height, local_x

def spline(points,t):
    index=min(int(t*(len(points)-1)),len(points)-2)
    u=t*(len(points)-1)-index
    a,b,c,d=(points[max(0,min(len(points)-1,k))] for k in (index-1,index,index+1,index+2))
    return .5*(2*b+(-a+c)*u+(2*a-5*b+4*c-d)*u*u+(-a+3*b-3*c+d)*u**3)

def crown_sweep(paint,name,knots):
    image=np.asarray(art(name))
    knots=np.array(knots,dtype=float)
    width,height_px=256,384
    atlas=np.zeros((height_px,width,3),dtype=np.uint8)
    def section(t):
        x,y,z,w=spline(knots,t)
        tangent=spline(knots,min(1,t+.001))[:2]-spline(knots,max(0,t-.001))[:2]
        normal=np.array([-tangent[1],tangent[0]])/max(.001,np.linalg.norm(tangent))
        return x,y,z,max(.4,w),normal
    # Read the bands along the painted profile as well. Sampling only the
    # front sheet stretches the dark front outline across a horn seen edge-on.
    side_image=np.asarray(Image.open(SOURCE/'sideviews/right-body.png').convert('RGBA'))
    profile_curves={
        'horn_right':[(476,305,23),(467,275,42),(462,234,39),(467,196,31),
                      (466,167,23),(445,140,17),(413,132,11),(387,140,5),(371,153,.5)],
        'horn_left':[(416,330,24),(405,302,35),(406,266,32),(417,230,27),
                     (413,200,22),(397,182,15),(374,177,12),(352,186,6),(338,208,.5)],
        'ahoge':[(551,205,2),(527,173,15),(514,134,20),(526,94,22),
                 (555,70,19),(591,62,14),(620,71,11),(637,95,6),(632,121,.5)]}
    side_knots=np.array(profile_curves[name])
    angles=np.linspace(0,2*pi,width)
    def center(t):
        px,py,d,_=spline(knots,t)
        return np.array([local_x(px),height(py),d])
    def frame(t,normal):
        tangent=center(min(1,t+.001))-center(max(0,t-.001))
        tangent/=np.linalg.norm(tangent)
        across=np.array([normal[0],-normal[1],0.])
        across-=tangent*np.dot(tangent,across)
        across/=np.linalg.norm(across)
        deep=np.cross(tangent,across)
        if deep[2]<0:deep=-deep
        return across,deep
    def stroke(sheet,cx,cy,half_width,norm,offset):
        axis=np.linspace(-.91,.91,161)
        pixels=sheet[np.rint(cy+norm[1]*half_width*axis).astype(int),
                     np.rint(cx+norm[0]*half_width*axis).astype(int)]
        valid=pixels[:,3]>150
        if not valid.any():return np.full((width,3),[213,186,232],dtype=float)
        return np.column_stack([np.interp(offset,axis[valid],pixels[valid,c]) for c in range(3)])
    for j,t in enumerate(np.linspace(0,1,height_px)):
        x,y,z,r,normal=section(t)
        u,v,rp=spline(side_knots,t)
        tangent=spline(side_knots,min(1,t+.001))[:2]-spline(side_knots,max(0,t-.001))[:2]
        n=np.array([tangent[1],-tangent[0]])/np.linalg.norm(tangent)
        across,deep=frame(t,normal)
        radial=np.sin(angles)[:,None]*across+np.cos(angles)[:,None]*deep
        front=stroke(image,x,y,r,normal,.78*np.sin(angles))
        side=stroke(side_image,u,v,max(.4,rp),n,.82*(n[0]*radial[:,2]-n[1]*radial[:,1]))
        blend=(.14+.86*np.abs(radial[:,0])**.75)[:,None]
        atlas[j]=np.clip(front*(1-blend)+side*blend,0,255)
    path=Path(TEMP.name)/(name+'-sweep.png');Image.fromarray(atlas).save(path)
    mat=paint.avatar.material('Sculpted'+name,'FFFFFF',path)
    rows=[]
    for t in np.linspace(0,1,57):
        x,y,z,r,normal=section(t);ring=[]
        across,deep=frame(t,normal)
        origin=center(t)
        for k in range(33):
            a=k/32*2*pi
            point=origin+.00156*r*np.sin(a)*across+.00153*r*np.cos(a)*deep
            ring.append((tuple(point),None,(k/32,t)))
        rows.append(ring)
    paint.avatar.surface(mat,rows,'Head')

def build_crown(paint):
    crown_sweep(paint,'horn_left',[(315,293,-.084,24),(324,262,-.095,46),(349,214,-.096,47),
        (380,171,-.102,33),(392,142,-.125,24),(380,119,-.157,17),(356,107,-.199,12),
        (332,108,-.233,6),(318,120,-.259,.5)])
    crown_sweep(paint,'horn_right',[(696,291,-.067,29),(693,252,-.061,46),(672,204,-.054,43),
        (645,163,-.064,33),(625,132,-.090,23),(629,107,-.129,17),(650,93,-.169,12),
        (675,90,-.204,6),(691,100,-.223,.5)])
    crown_sweep(paint,'ahoge',[(496,167,.041,3),(467,138,.008,17),(452,99,-.021,22),
        (464,62,-.009,22),(497,36,.028,18),(535,31,.089,13),(569,43,.147,9),
        (585,57,.164,5),(592,72,.155,.6)])

def build_tail(avatar,points):
    yy,xx=np.mgrid[0:384,0:256]
    # Curved rows of overlapping scales, with a lilac ink seam and reflected light.
    v=yy/383;u=xx/255
    row=v*19;band=np.floor(row)
    arc=(u*10+.5*(band%2))%1
    edge=np.abs(row%1-(.21+.60*(1-(2*arc-1)**2)))
    seam=np.exp(-(edge/.055)**2)
    light=.5+.5*np.cos(2*pi*u)
    shade=np.array([195,159,218])+light[...,None]*np.array([44,55,34])-seam[...,None]*np.array([54,62,40])
    path=Path(TEMP.name)/'scales.png';Image.fromarray(np.uint8(np.clip(shade,0,255))).save(path)
    mat=avatar.material('PearlScales','FFFFFF',path)
    points=np.asarray(points);rows=[]
    for k,t in enumerate(np.linspace(0,1,73)):
        center=spline(points,t)
        along=spline(points,min(1,t+.001))-spline(points,max(0,t-.001));along/=np.linalg.norm(along)
        side=np.cross(along,[0,1,0]);side/=np.linalg.norm(side);up=np.cross(side,along)
        r=.008+.094*(1-t)**.70
        slot=min(t*6,5.9999);index=min(int(slot),5)
        w={'Tail'+str(index):1.}
        if index<5:w={'Tail'+str(index):1-slot%1,'Tail'+str(index+1):slot%1}
        ring=[]
        for j in range(33):
            a=2*pi*j/32;pos=center+r*(up*cos(a)+side*sin(a))
            ring.append((tuple(pos),w,(j/32,t)))
        rows.append(ring)
    avatar.surface(mat,rows,'Tail0')


def face_framing_locks(avatar):
    """Loft the cheek fringe and the loose nape curls along the side drawing."""
    profile=np.asarray(Image.open(SOURCE/'sideviews/right-body.png').convert('RGBA'))
    # Profile pixel, lateral distance from centre, painted half-width.
    locks={
        'CheekFringe':[(594,217,.171,3),(573,256,.232,18),(554,320,.274,28),
                       (551,388,.289,30),(556,449,.284,23),(578,486,.257,15),(608,505,.222,.6)],
        # The short lock alongside the outer lash turns toward the cheek.
        # Its root sits inside the larger fringe; only the tapered end emerges.
        'TempleFeather':[(551,350,.281,2),(558,381,.282,10),(567,407,.277,13),
                         (575,428,.270,10),(585,444,.255,6),(599,457,.237,3),
                         (608,462,.222,.35)],
        'TempleWisp':[(567,237,.231,2),(544,285,.269,14),(535,343,.299,21),
                      (535,401,.312,21),(543,449,.304,16),(558,475,.288,9),(575,487,.267,.5)],
        'NapeTaper':[(496,442,.213,2),(508,475,.237,14),(527,506,.231,19),
                     (544,539,.191,17),(562,559,.141,11),(578,577,.097,.6)],
        'NapeCurl':[(458,364,.267,4),(423,385,.298,14),(378,403,.318,24),
                    (334,399,.321,19),(311,381,.302,10),(324,352,.278,.6)],
        'LowerRinglet':[(465,485,.237,4),(439,512,.286,17),(395,546,.306,24),
                        (348,557,.297,18),(311,544,.272,11),(301,514,.247,.7)]}
    ref_y=[177,195,309,444,550,612,688]
    front_y=[130,158,300,440,553,625,710]
    for label,keys in locks.items():
        knots=np.asarray(keys)
        def section(t):
            u,v,x,r=spline(knots,t)
            tangent=spline(knots,min(t+.001,1))[:2]-spline(knots,max(0,t-.001))[:2]
            normal=np.array([tangent[1],-tangent[0]])/np.linalg.norm(tangent)
            return u,v,x,max(.45,r),normal
        angles=np.linspace(0,2*pi,128)
        atlas=np.empty((256,128,3),dtype=np.uint8)
        for j,t in enumerate(np.linspace(0,1,len(atlas))):
            u,v,x,r,n=section(t)
            offset=r*.87*np.sin(angles)
            px=np.rint(u+n[0]*offset).astype(int);py=np.rint(v+n[1]*offset).astype(int)
            color=profile[py,px,:3].astype(float)
            valid=(profile[py,px,3]>160)&(color[:,2]+3>color[:,0])
            if valid.any():
                for c in range(3):color[:,c]=np.interp(np.arange(len(color)),np.flatnonzero(valid),color[valid,c])
            else:color[:]=atlas[j-1] if j else [203,173,227]
            # Ink only along the rolled outer edge, as in the drawn locks.
            satin=(1-.11*abs(np.sin(angles))**8+.032*np.cos(angles*3+.4*np.sin(pi*t)))
            atlas[j]=np.clip(color*satin[:,None],0,255)
        path=Path(TEMP.name)/(label+'.png');Image.fromarray(atlas).save(path)
        mat=avatar.material(label,'FFFFFF',path)
        for sign in (-1,1):
            rows=[]
            for t in np.linspace(0,1,59):
                u,v,x,r,n=section(t);ring=[]
                for k,a in enumerate(np.linspace(0,2*pi,33)):
                    sample=np.array([u,v])+r*np.sin(a)*n
                    xyz=(sign*(x+.00148*r*.45*np.cos(a)),
                         height(np.interp(sample[1],ref_y,front_y)),(sample[0]-521)*.00148)
                    ring.append((xyz,None,(k/32,t)))
                rows.append(ring)
            avatar.surface(mat,rows,'Head',reverse=sign<0)
