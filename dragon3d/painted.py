"""Loft painted garment and anatomy sections from the original registered drawings."""
from math import cos, pi, sin, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageChops

SOURCE = Path(__file__).resolve().parents[1] / 'live2d/source'
LAYERS = SOURCE / 'layers'
TEMP = TemporaryDirectory()
SCALE = .00156
CENTER = 517

def art(*names):
    result = Image.new('RGBA', (1024, 1536))
    for name in names:
        result.alpha_composite(Image.open(LAYERS / (name + '.png')).convert('RGBA'))
    return result

def cut(image, polygon):
    mask = Image.new('L', image.size)
    ImageDraw.Draw(mask).polygon(polygon, fill=255)
    result = image.copy()
    result.putalpha(ImageChops.multiply(mask, image.getchannel('A')))
    return result

def height(y):
    return float(np.interp(y, [0, 159, 553, 620, 770, 1419, 1536],
                           [2.18, 1.91, 1.235, 1.105, .79, .023, -.13]))

def local_x(x):
    return (x - CENTER) * SCALE

def cylindrical_atlas(crop, y0, profile, lining, width=768):
    """Project front and profile art once into a continuous, angular UV atlas."""
    source=np.asarray(crop)
    theta=(np.arange(width)+.5)/width*2*pi-pi/2
    a,f=np.sin(theta),np.cos(theta)
    side=np.clip((np.abs(a)-.60)/.38,0,1) if profile else np.clip((np.abs(a)-.83)/.165,0,1)
    side=(side*side*(3-2*side))[:,None]
    back=np.asarray(lining.resize(crop.size)) if lining is not None else None
    profile_image,section=profile if profile is not None else (None,None)
    if profile_image is not None: profile_image=np.asarray(profile_image)
    atlas=np.zeros((crop.height,width,4),dtype=np.uint8)
    for y,line in enumerate(source):
        opaque=np.flatnonzero(line[:,3]>64)
        if len(opaque)<2: continue
        l,r=opaque[[0,-1]]
        indices=np.clip(np.rint((l+r)/2+(r-l)/2*a).astype(int),l,r)
        front=line[indices].copy()
        # A one-pixel ink edge is for the silhouette, not the middle of the profile.
        if back is not None: front[f<0]=back[y,indices[f<0]]
        if section is None:
            sx=(l+r)/2+(r-l)*.37*f
            sample=np.stack([np.interp(sx,opaque,line[opaque,k]) for k in range(3)],axis=1)
        else:
            py,left,right=section(y+y0)
            py=int(np.clip(round(py),0,profile_image.shape[0]-1))
            sx=np.clip(np.rint((left+right)/2+(right-left)*.48*f).astype(int),0,profile_image.shape[1]-1)
            sample=profile_image[py,sx,:3]
        atlas[y,:,:3]=np.round(front[:,:3]*(1-side)+sample*side)
        atlas[y,:,3]=np.round(front[:,3]*(1-side[:,0])+255*side[:,0])
    return Image.fromarray(atlas)

class PaintedMesh:
    def __init__(self, avatar):
        self.avatar = avatar

    def surface(self, name, image, bone, shape, **options):
        material, rows = self.painted_rows(name, image, shape, **options)
        self.avatar.surface(material, rows, bone, reverse=True)

    def painted_rows(self, name, image, shape, *, weights=None, step=11, sides=52, lining=None, profile=None):
        """Use the drawing's row contour as a longitudinal section. UVs follow both halves of the volume."""
        box = image.getchannel('A').point(lambda a: 255 if a > 68 else 0).getbbox()
        x0, y0, x1, y1 = box
        crop = image.crop(box)
        texture = cylindrical_atlas(crop,y0,profile,lining,width=min(2048,max(768,3*crop.width)))
        path = Path(TEMP.name) / (name + '.png')
        texture.save(path)
        mat = self.avatar.material(name, 'FFFFFF', path)
        alpha = np.asarray(crop.getchannel('A'))
        rows = []
        for raw_y in np.linspace(0, crop.height-1, max(6, int(crop.height / step)) + 1):
            row = round(raw_y)
            xs = np.where(alpha[max(0,row-1):row+2].max(axis=0) > 48)[0]
            if len(xs) < 2:
                continue
            mid = x0 + (xs[0] + xs[-1]) * .5
            radius = max(1., (xs[-1] - xs[0]) * .5)
            y = y0 + raw_y
            ring = []
            for col in range(sides+1):
                # Start and finish at the left seam. Both side edges share UVs.
                angle = (col/sides*2-.5)*pi
                across, forward = sin(angle), cos(angle)
                px = mid + across*radius
                vertex = shape(px, y, mid, radius, across, forward)
                ring.append((vertex, weights(vertex,y,angle) if weights else None,
                             (col/sides,(raw_y+.5)/crop.height)))
            rows.append(ring)
        return mat, rows

    def patch(self, name, image, bone, shape, step=8, targets=None):
        box=image.getchannel('A').getbbox()
        x0,y0,x1,y1=box
        crop=image.crop(box)
        path=Path(TEMP.name)/(name+'.png')
        crop.save(path)
        mat=self.avatar.material(name,'FFFFFF',path)
        def patch_rows(surface):
            rows=[]
            for v in np.linspace(0,1,max(3,(y1-y0)//step)+1):
                y=y0+(y1-y0-1)*v
                row=[]
                for u in np.linspace(0,1,max(4,(x1-x0)//step)+1):
                    x=x0+(x1-x0-1)*u
                    row.append((surface(x,y),None,(u,v)))
                rows.append(row)
            return rows
        self.avatar.surface(mat,patch_rows(shape),bone,reverse=True)
        if targets:
            self.avatar.morphs[mat]={key:patch_rows(surface) for key,surface in targets.items()}

def build_face(paint,bone,strand):
    # Sculpted jaw section and profile. The cheek, muzzle and nose all share the skin mesh.
    # Half-widths follow the registered master drawing at the temples, cheeks
    # and exposed jaw. Interpolate between measurements rather than flattening
    # the last cheek segment into a straight diagonal.
    ys=[188,208,250,320,365,389,415,438,458,476,492,505,515,520,525,530,535,540]
    widths=[8,79,126,157,164,164,161,153,149,145,139,128,116,109,101,90,76,55]
    slopes=np.gradient(widths,ys)
    # Finish the lower jaw with one parabolic arc. Match its tangent at the
    # join so the cheeks roll into the underside without a chin corner.
    chin_top,chin_tip=ys[-1],548
    slopes[-1]=-widths[-1]/(2*(chin_tip-chin_top))
    def half_width(y):
        if y>=chin_top:
            return widths[-1]*sqrt(max(0,(chin_tip-y)/(chin_tip-chin_top)))
        k=int(np.clip(np.searchsorted(ys,y)-1,0,len(ys)-2))
        span=ys[k+1]-ys[k];t=np.clip((y-ys[k])/span,0,1)
        return ((1+2*t)*(1-t)**2*widths[k]+t*(1-t)**2*span*slopes[k]
                +t*t*(3-2*t)*widths[k+1]+t*t*(t-1)*span*slopes[k+1])
    # Centreline registered to the outline of right-body.png, including the
    # shallow bridge, short nose, rounded muzzle and underside of the chin.
    profile_y=[188,245,320,385,420,444,460,470,477,483,488,498,514,529,540,547,552,554]
    profile_x=[550,622,663,677,680,677,676,677,680,691,694,693,688,680,668,656,640,616]
    def depth(px,y):
        radius=half_width(y)*SCALE
        q=min(1.,abs(local_x(px))/max(.001,radius))
        # Keep the previous side profile down to the lip. The underside of
        # the jaw converges in depth as well as width at the rounded chin.
        profile_row=np.interp(y,[188,510,548],[188,510,554])
        front=(np.interp(profile_row,profile_y,profile_x)-521)*.00148
        close=np.clip((y-497)/51,0,1)
        centre=.018+.120*close*close*(3-2*close)
        nose=.017*np.exp(-((y-489)/15)**2)
        section=sqrt(max(0,1-q*q))
        # Give the lower cheek volume between its silhouette and the nose.
        # The turn drawings have a full pad below the near eye, rolling
        # inward again just above the chin. Use a broad lobe along the
        # diagonal section so the frontal and profile landmarks stay fixed.
        cheek=.027*np.exp(-((y-501)/38)**2)*4*q*q*(1-q*q)
        # On the side drawing the iris sits back from the bridge, with room
        # for white between the iris and the outer lash. Hollow the orbit
        # through the middle of the section; keep its centreline and seam.
        orbit=.026*np.exp(-((y-442)/44)**4)*np.sin(pi*q)**2
        # Ease the surface under the iris toward the flatter front plane.
        # The temporal edge of the sclera still turns back around the head.
        socket=np.exp(-((y-443)/41)**4)
        iris_plane=.009*np.exp(-((q-.55)/.17)**2)*socket
        return centre+(front-centre-nose)*section+nose*np.exp(-(q/.22)**2)+cheek-orbit+iris_plane
    face=Image.new('RGBA',(1024,1536))
    draw=ImageDraw.Draw(face)
    for y in range(188,549):
        radius=half_width(y)
        draw.line((CENTER-radius,y,CENTER+radius,y),fill=(255,233,225,255))
    data=np.array(face)
    yy,xx=np.mgrid[476:510,390:646]
    # Recover the soft blush and fine hatch marks inside the cheek in the
    # master illustration. Feather before the lash, fringe and mouth.
    master=np.array(Image.open(SOURCE/'master-a-pose.png').convert('RGB'))
    cheeks=np.maximum(0,1-((np.abs(xx-519)-78)/24)**2-((yy-490)/11)**2)
    cheeks=(.66*cheeks*cheeks*(3-2*cheeks))[...,None]
    skin=data[476:510,390:646,:3]
    skin[:]=skin*(1-cheeks)+master[476:510,390:646]*cheeks
    def head(px,y,mid,radius,a,f):
        # Use the same mathematical section for the skin and its facial
        # features. Raster row bounds alone jump near the chin pole.
        width=half_width(y)
        x=a*width
        if f>=0:
            z=depth(CENTER+x,y)
        else:
            close=np.clip((y-497)/51,0,1)
            close=close*close*(3-2*close)
            z=.018+.120*close+.211*f*(width/164)**.85*(1-close)
        # Lift the back of the jaw toward the ear, then taper into the
        # common chin pole. The near cheek keeps its weight at three quarters.
        jaw=np.clip((y-450)/82,0,1)
        taper=np.clip(width/110,0,1)
        jaw=jaw*jaw*(3-2*jaw)*taper*taper*(3-2*taper)
        rear=.5*(1-f)
        # Carry the underside into the throat with a shallow arch, visible
        # from either side, without pulling up the centre of the chin.
        lift=.026*jaw*rear**2
        return x*SCALE,height(y)+lift,z
    sides=112
    material, rows=paint.painted_rows('Complexion',Image.fromarray(data),head,step=2,sides=sides)
    # Keep the illustrated cheeks through the profile lip. The remaining rings
    # turn back under the chin and then down the throat, with no pole at the jaw.
    rows=[ring for ring in rows if ring[sides//4][0][1]>=height(520)]
    last=rows[-1]
    front,side,back=[last[i][0] for i in (sides//4,sides//2,3*sides//4)]
    def section(f,front,side,back):
        return (side[1]+((front[1] if f>=0 else back[1])-side[1])*f*f,
                side[2]+(front[2]-side[2] if f>=0 else side[2]-back[2])*f)
    # Retain the cheek pad's diagonal section and the lift toward the ear at
    # the join. Gradually release that shape as the surface turns under the chin.
    junction=[]
    for col,(point,_,uv) in enumerate(last):
        phi=(col/sides*2-.5)*pi
        y,z=section(cos(phi),front,side,back)
        junction.append((sin(phi),cos(phi),point[1]-y,point[2]-z,uv))
    def skin_tint(point,shadow):
        x,y,z=point
        # Soft contact shadow under the cheek and the lock beside the ear.
        # The forward chin catches light even when the neck is in shade.
        lateral=min(1.,abs(x)/.065)
        t=np.clip((1.323-.38*z-y)/.044,0.,1.)
        occlusion=shadow+.34*(1.-shadow)*lateral*t*t*(3.-2.*t)
        return (1.-.075*occlusion,1.-.245*occlusion,1.-.265*occlusion)
    colors=[skin_tint(point,0.) if point[1]<1.35 else (1.,1.,1.)
            for ring in rows for point,_,_ in ring]
    # Front (height, depth), side (height, radius, depth), back (height, depth),
    # head influence, and diffuse occlusion from the jaw above.
    for fy,fz,sy,rx,sz,by,bz,follow,shadow in [
            (1.286,.237,1.292,.162,.072,1.307,-.012,1.,0.),
            (1.277,.231,1.284,.148,.077,1.297,-.005,1.,0.),
            (1.268,.222,1.276,.131,.081,1.287, .001,1.,.01),
            (1.258,.209,1.268,.111,.083,1.278, .007,1.,.05),
            (1.250,.192,1.262,.090,.081,1.270, .012,.99,.14),
            (1.245,.173,1.257,.071,.078,1.263, .017,.97,.28),
            (1.244,.153,1.253,.055,.074,1.257, .022,.94,.48),
            (1.245,.136,1.249,.045,.071,1.252, .026,.89,.69),
            (1.246,.124,1.245,.039,.069,1.248, .029,.82,.87),
            (1.244,.117,1.240,.036,.068,1.243, .030,.73,.98),
            (1.237,.111,1.234,.035,.066,1.236, .031,.62,1.),
            (1.223,.101,1.223,.036,.064,1.223, .030,.47,.90),
            (1.203,.095,1.203,.040,.058,1.203, .021,.29,.76),
            (1.177,.095,1.177,.049,.050,1.177, .005,.13,.70),
            (1.151,.095,1.151,.065,.041,1.151,-.013,.04,.65),
            (1.111,.094,1.111,.091,.034,1.111,-.026,0.,.60),
            (1.071,.089,1.071,.107,.028,1.071,-.033,0.,.60)]:
        ring=[]
        t=np.clip((rx-.075)/(side[0]-.075),0.,1.)
        cheek=t*t*(3.-2.*t)
        for a,f,dy,dz,uv in junction:
            y,z=section(f,(0,fy,fz),(rx,sy,sz),(0,by,bz))
            point=(rx*a,y+cheek*dy,z+cheek*dz)
            ring.append((point,{'Head':follow,'Chest':1-follow},uv))
            colors.append(skin_tint(point,shadow))
        rows.append(ring)
    paint.avatar.surface(material,rows,'Head',reverse=True)
    part=paint.avatar.parts[material]
    part['color']=colors
    # The atlas wrap has two UVs but represents one skin normal at the left jaw.
    for start in range(0,len(colors),sides+1):
        end=start+sides
        normal=np.add(part['n'][start],part['n'][end])
        part['n'][start]=part['n'][end]=tuple(normal/max(1e-12,np.linalg.norm(normal)))
    for sign,label,suffix in [(-1,'L','l'),(1,'R','r')]:
        x=CENTER+sign*83
        eye=bone('Eye'+label,(local_x(x),height(443),depth(x,443)),'Head')
        # The upper lash and sclera sit on one convex surface. A tapered
        # mask excludes the skin and fringe carried by the original eye layer.
        outline=[(368,428),(377,429),(388,424),(383,419),(390,420),(401,414),
                 (394,406),(407,409),(416,404),(413,398),(421,402),(436,399),
                 (448,400),(460,404),(473,412),(482,422),(485,433),(481,429),
                 (480,448),(475,462),(468,472),(455,478),(443,479),(431,477),
                 (417,471),(409,465),(400,457),(389,446),(386,439),(377,434)]
        if sign>0:outline=[(1036-u,v) for u,v in outline]
        eye_image=cut(Image.fromarray(master).convert('RGBA'),outline)
        def eye_surface(u,v,width=1.):
            # Curl the outer lash down and back along the temple. Narrow the
            # last few pixels of the wing so its tip stays on the facial arc.
            outer=np.clip((sign*(u-518)-86)/65,0,1)
            outer=outer*outer*(3-2*outer)
            iris=448 if sign<0 else 588
            px=iris+width*(u-sign*8*outer-iris)
            py=v+8*outer
            return local_x(px),height(py),depth(px,py)+.0035
        paint.patch('PaintedEye'+label,eye_image,eye,eye_surface,step=2,
                    targets={'EyeTurn':lambda u,v:eye_surface(u,v,.74)})
        lid=bone('Lid'+label,(local_x(x),height(450),depth(x,450)),'Head')
        pts=[(x+sign*t,y) for t,y in [(-48,448),(-26,454),(0,457),(30,452),(50,442)]]
        strand('ink',lid,[(local_x(u),height(v),depth(u,v)+.008) for u,v in pts],
               [.0007,.0028,.0038,.003,.0006],sides=8)
        brow=[(x+sign*t,y) for t,y in [(-39,369),(0,358),(39,363)]]
        strand('brow','Head',[(local_x(u),height(v),depth(u,v)+.003) for u,v in brow],
               [.0005,.0037,.0007],sides=8)
        # Roll the ear rim back from the temple and lift the tapered tip.
        ear=art('ear_left' if sign<0 else 'ear_right')
        lo,_,hi,_=ear.getbbox()
        def pinna(px,y,m,r,a,f):
            t=(px-lo)/(hi-lo) if sign>0 else (hi-px)/(hi-lo)
            z=.019-.205*t**1.16+.018*f
            return local_x(px)+sign*.019*t,height(y)+.013*t,z
        paint.surface('Ear'+label,ear,'Head',pinna,step=3,sides=64)
    # Draw a tapered ribbon directly on the facial surface. The intermediate
    # shape is the short, almost level stroke from the three-quarter drawing.
    def lip_ribbon(center,half_width,center_y,tilt,arc):
        rows=[]
        for t in np.linspace(-1,1,33):
            u=CENTER+center+half_width*t
            y=center_y+tilt*t+arc*(1-t*t)
            thickness=.16+1.03*(1-t*t)
            row=[]
            for edge in (-1,1):
                v=y+edge*thickness
                row.append(((local_x(u),height(v),depth(u,v)+.0024),None,((t+1)/2,(edge+1)/2)))
            rows.append(row)
        return rows
    lipstick=paint.avatar.material('LipStroke','B97876')
    paint.avatar.surface(lipstick,lip_ribbon(1.,19.,503.,0.,4.4),'Head')
    shapes={}
    for sign,label in [(-1,'L'),(1,'R')]:
        # Both quarter-view corners stay inside the original smile. The
        # near end holds its place while the far end closes toward it.
        shapes['LipQuarter'+label]=lip_ribbon(sign*5.5,11.5,507.8,sign*.85,-.7)
        shapes['LipProfile'+label]=lip_ribbon(sign*30,15.,513.1,sign*1.65,-.75)
    paint.avatar.morphs[lipstick]=shapes


def build_ornament(paint,strand,ball):
    # A convex rosette with an actual open diamond chain and bell tassel.
    cx,cy,cz=.312,height(321),.057
    angle=.56
    def jewel(u,v,d):
        return cx+cos(angle)*u+sin(angle)*d,cy+v,cz-sin(angle)*u+cos(angle)*d
    texture=art('hair_ornament').crop((659,273,758,359))
    path=Path(TEMP.name)/'rosette.png';texture.save(path)
    mat=paint.avatar.material('SilkRosette','FFFFFF',path)
    rows=[]
    for j in range(24):
        t=.003+(pi-.006)*j/23;ring=[]
        for k in range(49):
            a=2*pi*k/48;u,v=sin(t)*sin(a),cos(t)
            ring.append((jewel(.082*u,.075*v,.040*sin(t)*cos(a)),None,(.50+.46*u,.51-.46*v)))
        rows.append(ring)
    paint.avatar.surface(mat,rows,'Head',reverse=True)
    for y in [-.103,-.154]:
        p=[jewel(x,y+v,.020) for x,v in [(0,.023),(.019,0),(0,-.024),(-.019,0),(0,.023)]]
        strand('trim','Head',p,[.006]*5,sides=10)
        ball('gem','Head',jewel(0,y,.020),(.007,.010,.007),rows=8,cols=8)
    ball('trim','Head',jewel(0,-.193,.021),(.014,.009,.012))
    strand('white','Head',[jewel(0,y,.021) for y in [-.197,-.220,-.264,-.272]],
           [.009,.011,.017,.014],[.008,.009,.013,.011])
