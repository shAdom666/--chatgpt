import {Matrix4,Quaternion,Vector3,MathUtils} from 'three';

const vec=(x=0,y=0,z=0)=>new Vector3(x,y,z);
const direction=vec(),normal=vec(),sideAxis=vec(),up=vec(),front=vec();
const restElbow=new Quaternion(),restHand=new Quaternion(),guide=new Quaternion(),finish=new Quaternion();
const forearmLine=vec(),gravity=vec(0,-1,0),waveFan=vec(0,0,1);
const desired=new Quaternion(),parent=new Quaternion(),rotation=new Quaternion(),basis=new Matrix4();

// Define a frame from a finger direction and the outward normal of its palm.
function frame(long,palm,out) {
  up.copy(long).normalize();
  sideAxis.crossVectors(up,palm).normalize();
  front.crossVectors(sideAxis,up).normalize();
  return out.setFromRotationMatrix(basis.makeBasis(sideAxis,up,front));
}

function orient(bone,long,palm,inverseBind,weight) {
  frame(long,palm,desired).multiply(inverseBind);
  bone.parent.getWorldQuaternion(parent).invert();
  bone.quaternion.slerp(desired.premultiply(parent),weight);
}

// A world-space guide carries the fingertips out past the sleeve on the
// way up. Blending the palm in world space avoids adding forearm rotation
// a second time when its parent has already begun to turn.
function waveArc(bone,start,guideDirection,guidePalm,endDirection,endPalm,bind,amount) {
  frame(guideDirection,guidePalm,guide).multiply(bind);
  frame(endDirection,endPalm,finish).multiply(bind);
  desired.copy(start).slerp(guide,amount);
  guide.slerp(finish,amount);
  desired.slerp(guide,amount);
  bone.parent.getWorldQuaternion(parent).invert();
  bone.quaternion.copy(desired.premultiply(parent));
}
const midDirection=vec(),midPalm=vec();

export function handGestures(bones) {
  const rig={};
  for(const [l,s] of [['L',-1],['R',1]]) {
    const arm=bones['Arm'+l],elbow=bones['Forearm'+l],hand=bones['Hand'+l];
    const joint=(name,i)=>bones[name+l+i].getWorldPosition(vec());
    const long=joint('FingerTip',2).sub(joint('Finger',2)).normalize();
    const wide=joint('Finger',4).sub(joint('Finger',1)).normalize();
    const palm=wide.cross(long).multiplyScalar(s).normalize();
    const palmFrame=frame(long,palm,new Quaternion()).invert();
    const forearm=hand.position.clone().normalize();
    // Bind-space hinges follow each shaft toward the palm. The thumb also
    // travels across the palm, while the four fingers close at different rates.
    const across=joint('Finger',4).sub(joint('Finger',1)).normalize();
    const digits=Array.from({length:5},(_,i)=>{
      const chain=['Finger','FingerTip','Distal'].map(stem=>bones[stem+l+i]);
      const toward=palm.clone().addScaledVector(across,i===0?.9:-.045*(i-2)).normalize();
      return chain.map((bone,j)=>{
        const shaft=(chain[j+1]||bone).position;
        return {bone,hinge:vec().crossVectors(shaft,toward).normalize()};
      });
    });
    rig[l]={arm,elbow,hand,long,palmFrame,forearm,forearmFrame:frame(forearm,palm,new Quaternion()).invert(),digits};
  }
  let breath=0,breathRate=1;
  let waving='R',lastToken;
  const liftState={L:{x:0,v:0,wrist:0,open:0},R:{x:0,v:0,wrist:0,open:0}};
  return function apply(input,facing,gait,freedom,params,dt,tipFreedom=freedom,fingerPause=0) {
    // Slow the fingertip idle motion through the last knuckle rotation,
    // then resume from that phase so it cannot pull the hand open at rest.
    const rate=1-fingerPause;
    breathRate=MathUtils.damp(breathRate,rate,rate<breathRate?14:1.8,dt);
    breath+=breathRate*dt;
    if(input.mode==='wave'&&lastToken!==input.token) {
      // Choose the near arm when a wave starts during a turn, then keep it.
      waving=(Math.abs(input.heading)>.5?input.heading:facing)>.50?'L':'R';
      lastToken=input.token;
    }
    const bend=-params.ParamRotation_rightElbow;
    const lift=MathUtils.clamp((bend-3)/51,0,1)*freedom*(1-gait);
    for(const [l,s] of [['L',-1],['R',1]]) {
      const {arm,elbow,hand,long,palmFrame,forearm,forearmFrame,digits}=rig[l];
      const target=l===waving&&input.mode==='wave'?lift:0;
      const state=liftState[l];
      // Exact critically damped response, including a release or a new
      // gesture before the last one has finished.
      const omega=14,decay=Math.exp(-omega*dt),offset=state.x-target;
      const rate=state.v+omega*offset;
      state.x=target+(offset+rate*dt)*decay;
      state.v=(state.v-omega*rate*dt)*decay;
      const wave=MathUtils.clamp(state.x,0,1);
      // On release the forearm brings the hand down first. The wrist
      // eases through the turn and the fingertips keep their extension
      // until the palm is nearly alongside the skirt.
      state.wrist=MathUtils.damp(state.wrist,wave,wave<state.wrist?5.5:35,dt);
      const opening=state.wrist>wave+.009?MathUtils.smoothstep(state.wrist,.03,.60):wave;
      state.open=MathUtils.damp(state.open,opening,opening<state.open?5.4:28,dt);
      const profile=Math.abs(Math.sin(facing));
      const walking=Math.max(gait,profile);
      elbow.getWorldQuaternion(rotation);
      direction.copy(forearm).applyQuaternion(rotation);
      // A lowered forearm turns the palm towards the dress. Let raised
      // gestures recover their authored twist as the elbow comes up.
      const lowered=MathUtils.smoothstep(-direction.y,.38,.75);
      const rest=lowered*(1-walking);
      forearmLine.copy(direction);
      const weight=(walking+rest)*freedom;
      if(weight>.001) {
        normal.set(-s,.04,.12-.23*rest).applyAxisAngle(Y,facing);
        orient(elbow,direction,normal,forearmFrame,.62*weight);
        hand.getWorldQuaternion(rotation);
        direction.copy(long).applyQuaternion(rotation);
        // Continue the actual sleeve line through the wrist before letting
        // gravity draw it down. A moving elbow carries the hand with it.
        forearmLine.lerp(gravity,.39).normalize();
        direction.lerp(forearmLine,.87*rest).normalize();
        orient(hand,direction,normal,palmFrame,weight);
      }
      for(let i=0;i<digits.length;i++){
        const delay=[.11,.07,.12,.18,.22][i];
        const open=MathUtils.smoothstep(state.open,delay,.79+delay*.66);
        const relaxed=(1-open)*(1+.045*Math.sin(1.3*breath+i*.22));
        const bend=relaxedBend[i];
        for(let j=0;j<3;j++){
          const {bone,hinge}=digits[i][j];
          const settle=MathUtils.lerp(freedom,tipFreedom,(j+1)/3);
          bone.rotateOnAxis(hinge,bend[j]*relaxed*settle);
          if(j===0&&open>.001)bone.rotateOnAxis(waveFan,s*open*(i-2)*.041);
        }
      }
      if(Math.max(wave,state.wrist)<.0001)continue;
      elbow.getWorldQuaternion(restElbow);
      hand.getWorldQuaternion(restHand);
      direction.set(s*(.92-.70*profile),.10,.40+.66*profile).normalize().applyAxisAngle(Y,facing);
      arm.parent.getWorldQuaternion(parent).invert();
      desired.setFromUnitVectors(up.copy(elbow.position).normalize(),direction.applyQuaternion(parent));
      arm.quaternion.slerp(desired,wave);
      const wrist=(params.ParamWristR||0)*Math.PI/180;
      direction.set(s*(.39-.22*profile+wrist*.20),.86,.19+.50*profile).normalize().applyAxisAngle(Y,facing);
      normal.set(s*.18,-.06,1);
      midDirection.set(s*.73,.02,.71).normalize().applyAxisAngle(Y,facing);
      midPalm.set(-s*.24,-.12,.96);
      waveArc(elbow,restElbow,midDirection,midPalm,direction,normal,forearmFrame,wave);
      const outward=MathUtils.lerp(s,Math.sign(facing),MathUtils.smoothstep(profile,.35,.93));
      direction.set(outward*(.16+wrist*1.5),1,.045).normalize();
      normal.set(-s*.055,.018,1);
      midDirection.set(s*.81,-.13,.58).normalize().applyAxisAngle(Y,facing);
      midPalm.set(-s*.55,-.38,.75);
      waveArc(hand,restHand,midDirection,midPalm,direction,normal,palmFrame,state.wrist);
    }
    return {side:waving,weight:liftState[waving].x};
  };
}
// Proximal, middle and distal flexion in radians from thumb to little finger.
const relaxedBend=[[.19,.17,.09],[.11,.20,.09],[.17,.30,.14],[.23,.38,.18],[.29,.44,.22]];
const Y=vec(0,1,0);
