"""Pose library in rig-local coordinates; glTF rotations are xyzw."""
from math import sin,cos,pi
import drape
import clearance
from hands import DIGITS, palm_basis, resting_fingers
import numpy as np

def quat(x=0,y=0,z=0,hip_yaw=0):
    x,y,z=x/2,y/2,z/2
    q=(sin(x)*cos(y)*cos(z)+cos(x)*sin(y)*sin(z),cos(x)*sin(y)*cos(z)-sin(x)*cos(y)*sin(z),
            cos(x)*cos(y)*sin(z)+sin(x)*sin(y)*cos(z),cos(x)*cos(y)*cos(z)-sin(x)*sin(y)*sin(z))

    if not hip_yaw:
        return q
    # Turn the hip flexion plane toward the chest while keeping the ankle and knee in one chain.
    a,b=sin(hip_yaw/2),cos(hip_yaw/2)
    x,y,z,w=q
    return (b*x+a*z,b*y+a*w,b*z-a*x,b*w-a*y)

def ease(t,start,end):
    u=min(1.,max(0.,(t-start)/(end-start)))
    return u*u*(3-2*u)

def soft_release(t,start,end):
    u=np.clip((t-start)/(end-start),0.,1.)
    return u**3*(10+u*(-15+6*u))

def palm_frame(pitch):
    long=np.array([-.60*cos(pitch),sin(pitch),.80*cos(pitch)])
    back=np.array([.60*sin(pitch),cos(pitch),-.80*sin(pitch)])
    return np.column_stack((np.cross(long,back),long,back))

def spine_offset(avatar,t,pose,rising=False):
    # Curve the waist-to-rib section over the planted arm. Rotate this
    # segment about the waist, keeping its length as it takes the load.
    bend=.53*ease(t,3.82,5.37)
    hinge=.39*ease(t,.12,1.86)*(1-ease(t,2,3.45))
    offset=np.array([-.25*sin(bend),.25*(cos(bend)-1)+.33*(cos(hinge)-1),.33*sin(hinge)])
    # Let the shoulder settle over its loaded elbow before it rolls further.
    settle=ease(t,4.38,4.81)*(1-ease(t,5.02,5.39))
    if settle:
        hip,rib,arm=[np.asarray(avatar.centers[j]) for j in ('Hips','Chest','ArmL')]
        hips=drape.matrix(quat(*pose['Hips']))
        torso=hips@drape.matrix(quat(*pose['Chest']))
        shoulder=hip+hips@(rib-hip+offset)+torso@(arm-rib)
        offset+=hips[1]*(.478+.009*(4.9-t)-shoulder[1])*settle
    if rising:
        # The ribcage travels over the planted palm before the hips take over.
        press=soft_release(t,3.62,4.24)*(1-soft_release(t,4.58,4.78))
        if press:
            hip,rib,arm=[np.asarray(avatar.centers[j]) for j in ('Hips','Chest','ArmL')]
            hips=drape.matrix(quat(*pose['Hips']))
            torso=hips@drape.matrix(quat(*pose['Chest']))
            shoulder=hip+hips@(rib-hip+offset)+torso@(arm-rib)
            offset+=hips.T@(np.array([-.466,.584,.082])-shoulder)*press
    return offset

def sleep_pose(t):
    # Overlapping phases keep the pelvis moving through the seated pose.
    # The independently selectable crouch at t=2 still has both feet down.
    fold=.38*ease(t,0,1.33)+.62*ease(t,.05,2.)
    sit=ease(t,2.08,3.62)
    squat=fold*(1-sit)
    balance=ease(t,.24,1.65)*(1-sit)
    load=ease(t,0,.84)*(1-ease(t,.78,2.))
    roll=ease(t,2.65,5.30)
    curl=ease(t,3.15,5.87)
    chest_roll=ease(t,3.04,5.38)
    head_roll=ease(t,3.47,5.76)
    reach=ease(t,2.03,3.42)*(1-ease(t,3.65,5.40))
    # Counterbalance while sitting, then release the neck onto the lower arm.
    pose=dict(Hips=(0,.06*roll,1.49*roll),
              Chest=(.44*fold-.22*curl-.12*squat+.08*load,.03*roll+.08*reach,
                     1.49*(chest_roll-roll)-.38*curl+.10*ease(t,4.15,5.58)),
              Head=(-.24*fold-.04*curl+.10*squat,-.10*roll-.06*reach,
                    1.49*(head_roll-chest_roll)+.19*curl),Skirt=(0,0,0))
    for sign,label in [(-1,'L'),(1,'R')]:
        lower=sign<0
        knee=ease(t,3.08 if lower else 3.65,5.40 if lower else 5.88)
        ankle=ease(t,3.25 if lower else 3.82,5.67 if lower else 6.)
        arm_curl=ease(t,3.72 if lower else 3.26,5.72 if lower else 5.48)
        palm=ease(t,3.72 if lower else 3.53,5.96 if lower else 5.73)
        pose['Thigh'+label]=(-1.02*fold-.13*squat+.055*load-.68*sit+(-.15-.035*sign)*knee,.12*sign*(sit-knee),sign*(.09*fold-.095*squat-.19*knee),(.09-.14*sign)*knee)
        pose['Shin'+label]=(1.88*fold-.15*squat+.53*sit-(.22+.12*sign)*knee,0,0)
        pose['Foot'+label]=(-.87*fold+.29*squat-.055*load+.14*roll+(1.04+.08*sign)*ankle,0,0)
        brace=reach if lower else 0.
        pose['Arm'+label]=(-.72*fold+.26*squat-.65*arm_curl+.46*brace,.16*sign*roll-.12*brace,sign*(.08-.38*roll-.33*balance)-.40*brace)
        pose['Forearm'+label]=(-.70*fold+.33*squat-.77*arm_curl+.44*brace,sign*.15*roll,-sign*.65*arm_curl)
        pose['Hand'+label]=(-.13*fold-.13*palm-.19*brace,-sign*.28*palm,sign*(.15*roll+.10*palm))
        # Fold the lower wing behind the shoulder before the elbow takes weight.
        wing_lift=.43*ease(t,3.9,5.24) if lower else 0.
        pose['Wing'+label]=(.16*roll+wing_lift,sign*(.35*fold+.65*roll),-sign*.22*roll)
        pose.update(resting_fingers(sign,label,roll,palm))
    for i in range(11):
        pose['Lock'+str(i)]=(-.09*fold+.38*curl,-.05*roll,.10*roll)
        pose['Curl'+str(i)]=(.12*fold+.21*roll,0,.15*roll)
    for i in range(6):
        follow=ease(t,2.78+.12*i,5.32+.12*i)
        pose['Tail'+str(i)]=(-.16*follow,.18*curl,.035*fold)
    return pose,(fold,sit,roll,curl)

def pose_arms(avatar,t,pose,rising=False):
    center=lambda name: np.asarray(avatar.centers[name])
    def rotation(name):
        return drape.matrix(quat(*pose[name]))
    hip=center('Hips')
    chest=hip+rotation('Hips')@(center('Chest')-hip+spine_offset(avatar,t,pose,rising))
    torso=rotation('Hips')@rotation('Chest')
    follow=(.28*soft_release(t,0,.45)+.72*soft_release(t,.12,.71) if rising else ease(t,.18,1.64))*(1-soft_release(t,2.25,3.24))
    if follow:
        _,_,legs,_=drape.leg_geometry(avatar,pose,quat)
        for sign,label,knee in [(-1,'L',legs[0][1]),(1,'R',legs[3][1])]:
            # The fingertip passes outside the patella, leaving the pleat room.
            settle=ease(t,1.08,1.82)
            wrist=knee+np.array([sign*(.136-.021*settle),.196-.026*settle,.151-.006*settle])
            if rising:
                # Clear the flared lip of the overskirt as the hand passes it.
                wrist[2]+=.081*(1-soft_release(t,.70,1.18))
                if label=='L':
                    wrist[2]+=.09*soft_release(t,2.50,2.79)*(1-soft_release(t,2.90,3.22))
            aim_arm(avatar,pose,torso,chest,label,wrist,[sign*.80,-.20,-1.],
                    [-sign*.18,-.95,.58],follow)
    if rising and 1.60<t<4.91:
        # The take-up plays backwards. The ulnar fingers yield first on
        # the return arc; the index stays curved a little longer.
        curl=.60*(1-ease(t,3.28,3.97))
        hold=[soft_release(t,start,end) for start,end in (
            (1.76,3.13),(1.60,2.96),(1.78,3.16),(1.92,3.37),(1.99,3.45))]
        finger_weight=1-soft_release(t,4.65,4.91)
        for joint,angles in resting_fingers(-1,'L',0.,curl,hold).items():
            pose[joint]=tuple(np.asarray(pose[joint])*(1-finger_weight)+np.asarray(angles)*finger_weight)
    weight=soft_release(t,2.46,4.28)
    if not weight:
        return
    head=chest+torso@(center('Head')-center('Chest'))
    # A planted wrist lets the elbow flex under load and extend on the way
    # back up. Only after the shoulder has lowered does the cuff cushion the jaw.
    cushion=soft_release(t,4.65,5.78)
    cheek=head+torso@rotation('Head')@np.array([-.16,.096,.14])
    plant=np.array([-.536,.351,.176])
    wrist=plant*(1-cushion)+(cheek+[.018,-.044,.026])*cushion
    shoulder=chest+torso@(center('ArmL')-center('Chest'))
    anchor=np.array([-.530,.310,.122])-shoulder
    anchor/=np.linalg.norm(anchor)
    pivot=ease(t,4.65,5.04)*(1-ease(t,5.43,5.86))
    pole=np.array([.035,-1.,-.20])*(1-pivot)+anchor*pivot
    # Keep the forearm on its support as the shoulder rises. Construct the
    # wrist from the planted elbow so both segments retain their rest lengths.
    support=ease(t,4.63,4.88)*(1-ease(t,5.20,5.52))
    if support:
        elbow_dir=np.array([-.499,.302,.084])-shoulder
        elbow_dir/=np.linalg.norm(elbow_dir)
        elbow=shoulder+elbow_dir*np.linalg.norm(center('ForearmL')-center('ArmL'))
        towards=wrist-elbow
        held=elbow+towards/np.linalg.norm(towards)*np.linalg.norm(center('HandL')-center('ForearmL'))
        wrist+=(held-wrist)*support
        pole+=(elbow_dir-pole)*support
    turn=soft_release(t,4.49,5.78)
    palm_dir=np.array([-.25,-.30,.78])*(1-turn)+np.array([-.93,-.17,.34])*turn
    contact=soft_release(t,3.81,4.22)*(1-soft_release(t,4.65,4.91)) if rising else 0.
    bearing=ease(t,2.42,3.82)*(1-soft_release(t,4.65,4.91)) if rising else 0.
    pitch=.075
    if bearing:
        # Roll the heel of the hand around the middle fingertip. Keep the
        # palm's orientation through liftoff, then turn it over in the air.
        peel=1-soft_release(t,4.21,4.52)
        pitch-=.48*peel
        tip=DIGITS[2,-1]
        plant=np.array([-.524,.293,.175])+(palm_frame(.075)-palm_frame(pitch))@tip
        # The train settles while the fingers roll onto their pads.
        plant[1]-=.018*(1-soft_release(t,4.40,4.52))
        wrist+=(plant-wrist)*contact
    aim_arm(avatar,pose,torso,chest,'L',wrist,pole,palm_dir,weight,bearing,pitch)
    # Carry the free hand in front of the raised skirt folds as the torso
    # rolls upright. Preserve the flexion already authored at the elbow.
    if rising:
        clear=soft_release(t,3.47,3.79)*(1-soft_release(t,4.42,4.70))
        if clear:
            upper=rotation('ArmR')
            direction=torso@upper@(center('ForearmR')-center('ArmR')+
                rotation('ForearmR')@(center('HandR')-center('ForearmR')))
            axis=np.cross(direction,[0.,1.,.38])
            axis/=np.linalg.norm(axis)
            axis=torso.T@axis
            half=.31*clear
            turned=drape.matrix((*tuple(axis*sin(half)),cos(half)))@upper
            pose['ArmR']=(np.arctan2(-turned[1,2],turned[2,2]),np.arcsin(np.clip(turned[0,2],-1,1)),np.arctan2(-turned[0,1],turned[0,0]))

def aim_arm(avatar,pose,torso,chest,label,wrist,pole,palm_dir,weight,bearing=0.,pitch=0.):
    """Solve the wrist target with a pole controlling the elbow's plane."""
    center=lambda name: np.asarray(avatar.centers[name])
    arm,forearm,hand=[prefix+label for prefix in ('Arm','Forearm','Hand')]
    shoulder=chest+torso@(center(arm)-center('Chest'))
    upper=center(forearm)-center(arm)
    fore=center(hand)-center(forearm)
    axis=wrist-shoulder
    length=np.linalg.norm(axis)
    axis/=length
    a,b=np.linalg.norm(upper),np.linalg.norm(fore)
    span=np.clip(length,abs(a-b)+.002,a+b-.001)
    along=(a*a-b*b+span*span)/(2*span)
    bend=pole-axis*np.dot(pole,axis)
    elbow=axis*along+bend/np.linalg.norm(bend)*np.sqrt(max(0.,a*a-along*along))
    def aim(name,rest,direction):
        old=drape.matrix(quat(*pose[name]))
        v=old@rest/np.linalg.norm(rest)
        u=direction/np.linalg.norm(direction)
        normal=np.cross(v,u)
        sine=np.linalg.norm(normal)
        half=.5*weight*np.arctan2(sine,np.dot(v,u))
        turn=(*tuple(normal*(sin(half)/max(sine,1.e-9))),cos(half))
        result=drape.matrix(turn)@old
        pose[name]=(np.arctan2(-result[1,2],result[2,2]),
                    np.arcsin(np.clip(result[0,2],-1,1)),
                    np.arctan2(-result[0,1],result[0,0]))
        return result
    upper_world=torso@aim(arm,upper,torso.T@elbow)
    fore_world=upper_world@aim(forearm,fore,upper_world.T@(axis*span-upper_world@upper))
    hand_axis=np.array([-.021 if label=='L' else .021,-.051,.008])
    hand_rotation=aim(hand,hand_axis,fore_world.T@palm_dir)
    if bearing:
        # Orient both the long axis and the pad: pointing fingers forwards
        # alone can leave the hand resting on the edge of the little finger.
        basis=palm_basis(-1)
        flat=fore_world.T@palm_frame(pitch)@basis.T
        # Blend two rotations on SO(3) using the nearest orthogonal matrix.
        u,_,v=np.linalg.svd(hand_rotation*(1-bearing)+flat*bearing)
        result=u@v
        pose[hand]=(np.arctan2(-result[1,2],result[2,2]),np.arcsin(np.clip(result[0,2],-1,1)),np.arctan2(-result[0,1],result[0,0]))

def bake_clips(avatar):
    def clip(name,times,poses):
        samplers=[];channels=[];time=avatar.array(times,'SCALAR',bounds=True)
        for joint in sorted(set.union(*(set(p) for p in poses))):
            rots=[quat(*p.get(joint,(0,0,0))) for p in poses]
            output=avatar.array(rots,'VEC4')
            channels.append(dict(sampler=len(samplers),target=dict(node=avatar.bones[joint],path='rotation')))
            samplers.append(dict(input=time,output=output,interpolation='LINEAR'))
        avatar.doc['animations'].append(dict(name=name,channels=channels,samplers=samplers))
    times=[i/20 for i in range(121)]
    reclining=[]
    for t in times:
        pose,_=sleep_pose(t)
        pose_arms(avatar,t,pose)
        reclining.append(pose)
    clip('StandToCurledSleep',times,reclining)
    # Move the hips back by exactly the ankle's forward travel in the squat.
    # All cloth controls share the hip frame, so this preserves their fit.
    shifts=[]
    for t,pose in zip(times,reclining):
        _,_,legs,_=drape.leg_geometry(avatar,pose,quat)
        dz=(legs[1][1][2]+legs[4][1][2])*.5
        shifts.append(tuple(np.asarray(avatar.centers['Hips'])-[0,0,dz*(1-ease(t,2,3.5))]))
    anim=avatar.doc['animations'][-1]
    anim['channels'].append(dict(sampler=len(anim['samplers']),target=dict(node=avatar.bones['Hips'],path='translation')))
    anim['samplers'].append(dict(input=anim['samplers'][0]['input'],output=avatar.array(shifts,'VEC3'),interpolation='LINEAR'))
    rib_rest=np.asarray(avatar.centers['Chest'])-avatar.centers['Hips']
    ribs=[tuple(rib_rest+spine_offset(avatar,t,p)) for t,p in zip(times,reclining)]
    anim['channels'].append(dict(sampler=len(anim['samplers']),target=dict(node=avatar.bones['Chest'],path='translation')))
    anim['samplers'].append(dict(input=anim['samplers'][0]['input'],output=avatar.array(ribs,'VEC3'),interpolation='LINEAR'))
    cloth_times,cloth_frames=drape.frames(avatar,sleep_pose,quat)
    clearance.fit(avatar,cloth_times,cloth_frames,sleep_pose,quat)
    drape.emit(avatar,avatar.doc['animations'][-1],cloth_times,cloth_frames)
    # Both directions use the same clock, lower body and fitted cloth. Reuse
    # their accessors and replace just the tracks that differ on the way up.
    rise=[]
    for t in times:
        p,_=sleep_pose(t)
        pose_arms(avatar,t,p,rising=True)
        rise.append(p)
    ascent=dict(name='SupportedRise',channels=anim['channels'].copy(),samplers=[s.copy() for s in anim['samplers']])
    # Ascent plays backwards. Give the arms a short follow-through after
    # the legs reach neutral; keep hips, feet and every skirt panel in sync.
    body_times={}
    for time_input,keys in ((anim['samplers'][0]['input'],times),(anim['samplers'][-1]['input'],cloth_times)):
        shifted=[t+.23*(1-ease(t,0,.76)) for t in keys]
        body_times[time_input]=avatar.array(shifted,'SCALAR',bounds=True)
    # The wrist finishes between the legs and the fingertips.
    wrist_times=avatar.array([t+.12*(1-ease(t,0,.71)) for t in times],'SCALAR',bounds=True)
    for channel in ascent['channels']:
        target=channel['target']
        name=avatar.doc['nodes'][target['node']]['name']
        sampler=ascent['samplers'][channel['sampler']]
        if name.startswith(('Arm','Forearm','Hand')):
            sampler['input']=wrist_times
        elif not name.startswith(('Finger','Distal','RingCup','LittleCup')):
            sampler['input']=body_times[sampler['input']]
        if target['path']=='rotation' and any(p[name]!=q[name] for p,q in zip(reclining,rise) if name in p):
            sampler['output']=avatar.array([quat(*p[name]) for p in rise],'VEC4')
        elif target['path']=='translation' and name=='Chest':
            sampler['output']=avatar.array([rib_rest+spine_offset(avatar,t,p,True) for t,p in zip(times,rise)],'VEC3')
    cuff=np.asarray(avatar.centers['HandL'])-avatar.centers['ForearmL']
    cuff_positions=[cuff*(1-.46*soft_release(t,3.94,4.27)*(1-soft_release(t,4.68,4.91))) for t in times]
    ascent['channels'].append(dict(sampler=len(ascent['samplers']),target=dict(node=avatar.bones['CuffL'],path='translation')))
    ascent['samplers'].append(dict(input=anim['samplers'][0]['input'],output=avatar.array(cuff_positions,'VEC3'),interpolation='LINEAR'))
    avatar.doc['animations'].append(ascent)
    poses=[]
    for i in range(33):
        phase=2*pi*i/32
        pose={'Hips':(0,-.043*sin(phase),.020*cos(phase)),
              'Chest':(.024,.109*sin(phase-.08),-.032*cos(phase-.10)),
              'Head':(0,-.057*sin(phase-.19),.010*cos(phase))}
        for s,l in [(-1,'L'),(1,'R')]:
            swing=s*sin(phase);bend=max(0,-s*cos(phase))
            # Let the elbow pass its apex after the shoulder, and the wrist last.
            elbow=s*sin(phase-.43);wrist=s*sin(phase-.79)
            pose.update({'Thigh'+l:(.50*swing,0,0),'Shin'+l:(.57*bend+.045,0,0),
                'Foot'+l:(-.42*swing-.45*bend,0,0),
                'Arm'+l:(-.34*swing,s*(.025+.045*swing),-s*(.090+.022*elbow)),
                'Forearm'+l:(-.22-.15*elbow-.035*max(0,elbow)**2,0,s*.020*elbow),
                'Hand'+l:(.088*wrist,s*.035*wrist,s*.024*cos(phase-.79))})
        poses.append(pose)
    clip('Stride',[i/32 for i in range(33)],poses)

    # A stride starts from the same fitted neutral skirt as the posture clip.
    phases=np.linspace(0,2*pi,33)[:,None,None]
    row=np.linspace(0,1,drape.LEVELS)[None,:,None]
    angle=np.arange(drape.PANELS)[None,None,:]*2*pi/drape.PANELS
    walking=np.tile(cloth_frames[0],(33,1,1,1))
    walking[...,2]+=.048*row**1.5*np.sin(angle)*np.sin(phases-.5*row)
    walking[...,0]+=.013*row**2*np.cos(phases-.6*row)
    drape.emit(avatar,avatar.doc['animations'][-1],np.linspace(0,1,33),walking)
