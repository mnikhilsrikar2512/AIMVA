// Shapes and scenes. d.x distance, d.y material. SCENE picks one.
float hash(vec3 p){p=fract(p*.3183099+vec3(.1,.17,.13));p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float hash2(vec2 p){return hash(vec3(p,1.7));}
float box(vec3 p,vec3 b,float r){vec3 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;}
float cyl(vec3 p,float r,float h,float e){vec2 d=abs(vec2(length(p.xz),p.y))-vec2(r,h)+e;return min(max(d.x,d.y),0.)+length(max(d,0.))-e;}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
void put(inout vec2 d,float x,float m){if(x<d.x)d=vec2(x,m);}

// ---- an architect's model: white card, pale wood, turned wooden trees ----
void tree(inout vec2 d,vec3 p,vec2 at,float h){
  p.xz-=at;float b=length(p-vec3(0,h*.6,0))-h*.75;if(b>.4){d.x=min(d.x,b);return;}
  put(d,cyl(p-vec3(0,h*.3,0),.012,h*.3,.002),3.);
  // turned shapes, as model makers use: some round, some tall
  float k=hash2(at*7.3),w=h*(k<.55?.3:.21),t=h*(k<.55?.3:.4);vec3 q=p-vec3(0,h*.2+t*1.15,0),e=vec3(w,t,w);
  float a=length(q/e),c=length(q/(e*e));put(d,a*(a-1.)/max(c,1e-4)*.85,fract(k*9.)<.35?3.:2.);
}
// a tower: slabs with deep balconies, a core, glass set back
void tower(inout vec2 d,vec3 p,vec2 at,vec2 half_,float n,float f){
  p.xz-=at;float H=n*f;float b=box(p-vec3(0,H*.5,0),vec3(half_.x+.12,H*.5+.3,half_.y+.12),0.);if(b>.25){d.x=min(d.x,b);return;}
  float i=clamp(floor(p.y/f),0.,n-1.);vec3 q=p;q.y-=(i+.5)*f;
  put(d,box(p-vec3(0,H*.5,0),vec3(half_.x-.09,H*.5,half_.y-.09),.004),4.);                  // glass line
  for(float k=-1.;k<=0.;k++){float y=(clamp(i+k+1.,0.,n))*f;put(d,box(p-vec3(0,y,0),vec3(half_.x,.016,half_.y),.004),1.);}  // slabs
  float w=.26;vec2 c=vec2(clamp(floor(p.x/w+.5),-floor((half_.x-.03)/w),floor((half_.x-.03)/w))*w,clamp(floor(p.z/w+.5),-floor((half_.y-.03)/w),floor((half_.y-.03)/w))*w);
  float fins=min(box(vec3(p.x-c.x,p.y-H*.5,abs(p.z)-half_.y+.045),vec3(.014,H*.5,.045),.003),box(vec3(abs(p.x)-half_.x+.045,p.y-H*.5,p.z-c.y),vec3(.045,H*.5,.014),.003));put(d,fins,1.);
  for(float k=0.;k<=1.;k++){float fl=min(i+k,n-1.),off=mod(floor(fl*.5),2.)*2.*w;                                       // rails, two bays wide, stepping every second floor
    vec3 r=vec3(mod(p.x+off+20.*w,4.*w)-2.*w,p.y-fl*f-.055,abs(p.z)-half_.y+.006);put(d,max(box(r,vec3(w,.042,.005),.002),abs(p.x)-half_.x+.004),1.);}
  put(d,box(p-vec3(half_.x*.35,H+.1,0),vec3(half_.x*.4,.11,half_.y*.5),.006),1.);
  put(d,box(p-vec3(0,H+.02,0),vec3(half_.x+.02,.03,half_.y+.02),.005),1.);
}
void villa(inout vec2 d,vec3 p,vec2 at,float a,float s){
  p.xz-=at;p.xz=rot(a)*p.xz;p/=s;float b=length(p-vec3(0,.3,0))-1.15;if(b>.3){d.x=min(d.x,b*s);return;}
  vec2 e=vec2(1e3,0);
  put(e,max(box(p-vec3(0,.19,0),vec3(.72,.19,.42),.006),-box(p-vec3(.2,.18,.5),vec3(.42,.13,.3),.004)),1.);
  put(e,box(p-vec3(.2,.18,.24),vec3(.42,.13,.01),.002),4.);
  put(e,max(box(p-vec3(-.22,.56,.06),vec3(.44,.17,.46),.006),-box(p-vec3(-.22,.56,.6),vec3(.36,.12,.2),.004)),1.);
  put(e,box(p-vec3(-.22,.56,.42),vec3(.36,.12,.01),.002),4.);
  put(e,box(p-vec3(0,.385,.1),vec3(.84,.014,.62),.004),3.);put(e,box(p-vec3(-.22,.745,.08),vec3(.56,.016,.6),.004),1.);
  for(float i=0.;i<4.;i++)put(e,cyl(p-vec3(.32+i*.15,.19,.64),.011,.19,.002),3.);
  put(e,max(box(p-vec3(.98,.012,.3),vec3(.24,.02,.46),.005),-box(p-vec3(.98,.03,.3),vec3(.2,.03,.42),.004)),1.);put(e,box(p-vec3(.98,.004,.3),vec3(.2,.01,.42),.002),5.);
  for(float i=0.;i<5.;i++)put(e,box(p-vec3(-.78+i*.0,.2,-.3+i*.15),vec3(.008,.2,.012),.002),3.);
  if(e.x*s<d.x)d=vec2(e.x*s,e.y);
}
#if SCENE<4
vec2 map(vec3 p){
  vec2 d=vec2(smin(p.y+.16,p.z+8.,5.),7.);
#if SCENE==0
  put(d,box(p-vec3(0,-.05,0),vec3(3.5,.05,2.6),.01),3.);put(d,box(p-vec3(0,.004,0),vec3(3.3,.012,2.4),.004),1.);
  tower(d,p-vec3(0,.016,0),vec2(-.75,-.75),vec2(.62,.42),13.,.2);tower(d,p-vec3(0,.016,0),vec2(1.05,-1.),vec2(.46,.46),9.,.2);
  villa(d,p-vec3(0,.016,0),vec2(-1.7,1.05),.0,.62);villa(d,p-vec3(0,.016,0),vec2(.2,1.15),.0,.62);villa(d,p-vec3(0,.016,0),vec2(2.05,1.05),.0,.62);
  tree(d,p,vec2(-2.5,.15),.62);tree(d,p,vec2(-2.05,-.35),.5);tree(d,p,vec2(-.75,.35),.46);tree(d,p,vec2(.35,.1),.6);tree(d,p,vec2(1.1,.25),.44);tree(d,p,vec2(2.1,-.1),.66);tree(d,p,vec2(2.6,.35),.48);tree(d,p,vec2(-2.7,1.8),.5);tree(d,p,vec2(-.72,1.85),.42);tree(d,p,vec2(1.2,1.95),.5);tree(d,p,vec2(2.3,-1.3),.52);
#elif SCENE==1
  put(d,box(p-vec3(0,-.05,0),vec3(2.1,.05,1.6),.01),3.);put(d,box(p-vec3(0,.004,0),vec3(1.95,.012,1.45),.004),1.);
  villa(d,p-vec3(0,.016,0),vec2(-.1,-.1),.0,1.05);tree(d,p,vec2(-1.45,.35),.95);tree(d,p,vec2(-1.2,-.95),1.15);tree(d,p,vec2(1.55,-.75),1.05);tree(d,p,vec2(.55,-1.1),.8);tree(d,p,vec2(-1.55,1.1),.5);tree(d,p,vec2(1.65,1.05),.42);
#elif SCENE==2
  put(d,box(p-vec3(0,-.05,0),vec3(3.4,.05,2.5),.01),3.);
  // plots cut from card, with the roads left between them
  vec3 q=p;vec2 c=vec2(clamp(floor(q.x/1.02+.5),-2.,2.),0.);float row=q.z>.0?1.:-1.;q.x-=c.x*1.02;q.z-=row*(abs(p.z)>1.25?1.83:.72);
  if(abs(c.x)<=2.){float hh=.018+.012*hash2(vec2(c.x,row*3.+floor(abs(p.z)/1.25)));put(d,box(q-vec3(0,hh,0),vec3(.47,hh,.5),.004),1.);}
  put(d,max(box(p-vec3(-1.02,.05,.72),vec3(.5,.03,.53),.002),-box(p-vec3(-1.02,.05,.72),vec3(.482,.06,.512),.002)),8.);
  put(d,cyl(p-vec3(-1.02,.3,.72),.012,.28,.002),3.);put(d,length(p-vec3(-1.02,.62,.72))-.07,8.);
  villa(d,p-vec3(0,.05,0),vec2(1.02,-.72),0.,.4);villa(d,p-vec3(0,.05,0),vec2(2.0,.72),0.,.4);villa(d,p-vec3(0,.05,0),vec2(-2.04,-.76),0.,.4);
  for(float i=0.;i<7.;i++){tree(d,p,vec2(-2.6+i*.86,.06),.34+.1*hash2(vec2(i,2.)));tree(d,p,vec2(-2.9+i*.98,-1.27),.3+.12*hash2(vec2(i,5.)));}
#else
  put(d,box(p-vec3(0,-.05,0),vec3(4.,.05,4.),.01),3.);
  tower(d,p,vec2(-.3,-.2),vec2(.8,.62),16.,.24);tower(d,p,vec2(1.9,-1.4),vec2(.7,.55),12.,.24);tree(d,p,vec2(.9,.8),.7);tree(d,p,vec2(1.5,.4),.9);tree(d,p,vec2(-1.7,.7),.8);
#endif
  return d;
}
#else
// ---- groceries on a stone counter ----
float grain(vec3 p,float s,vec3 r,float seed){ // loose grains: one turned ellipsoid in each cell and its neighbours
  p/=s;vec3 i=floor(p-.5);float d=1.;
  for(int k=0;k<8;k++){vec3 c=i+vec3(k&1,(k>>1)&1,(k>>2)&1);vec3 h=vec3(hash(c+seed),hash(c+seed+7.1),hash(c+seed+13.7));vec3 q=p-c-.5-(h-.5)*.55;q.xz=rot(h.x*6.28)*q.xz;q.xy=rot((h.y-.5)*1.6)*q.xy;float k0=length(q/r),k1=length(q/(r*r));d=min(d,k0*(k0-1.)/max(k1,1e-3));}
  return d*s;}
void bowl(inout vec2 d,vec3 p,vec3 at,float R,float s,vec3 r,float m,float seed){
  p-=at;float b=length(p-vec3(0,R*.35,0))-R*1.25;if(b>.2){d.x=min(d.x,b);return;}
  vec3 c=vec3(0,R*.82,0);float o=length(p-c)-R,shell=max(abs(o+.014)-.014,p.y-R*.62);
  shell=min(shell,length(vec2(length(p.xz)-R*.965,p.y-R*.62))-.02);put(d,shell,9.);put(d,cyl(p-vec3(0,.02,0),R*.45,.03,.008),9.);
  float heap=p.y-(R*.6+R*.34*exp(-dot(p.xz,p.xz)/(R*R*.32)));float in_=max(max(heap,o+.03),-(heap+s*3.));
  if(in_<s*1.5){float g=max(max(grain(p,s,r,seed),in_-s*.5),o+.034);put(d,g*.7,m);put(d,max(heap+s*1.1,o+.03),m+.5);}else put(d,in_-s*.6,m);
}
void bottle(inout vec2 d,vec3 p,vec3 at,float s,float m){
  p-=at;p/=s;float b=cyl(p-vec3(0,.9,0),.5,1.1,0.);if(b>.2){d.x=min(d.x,b*s);return;}
  float body=cyl(p-vec3(0,.6,0),.36,.6,.09),neck=cyl(p-vec3(0,1.42,0),.115,.34,.02);float g=smin(body,neck,.34);put(d,g*s*.9,m);
  put(d,cyl(p-vec3(0,1.84,0),.15,.13,.025)*s,10.);put(d,(length(vec2(length(p.xz)-.125,p.y-1.68))-.022)*s,10.);
}
void soap(inout vec2 d,vec3 p,vec3 at,float a,float m){p-=at;p.xz=rot(a)*p.xz;float e=box(p,vec3(.5,.13,.31),.07);e=max(e,-(length((p-vec3(0,.33,0))/vec3(2.2,1.,1.4))-.215));put(d,e*.7,m);}
void biscuit(inout vec2 d,vec3 p,vec3 at,float m){p-=at;float b=length(p)-.55;if(b>.2){d.x=min(d.x,b);return;}float a=atan(p.z,p.x);float r=.4+.012*cos(a*26.);float e=cyl(p,r,.045,.02);vec2 g=vec2(length(p.xz),mod(a+.26,.5236)-.26);e=max(e,-(length(vec3((g.x-.24),g.x*g.y,p.y-.05))-.024));put(d,e*.7,m);}
vec2 map(vec3 p){
  vec2 d=vec2(smin(p.y,p.z+6.,4.),11.);
#if SCENE==4
  bowl(d,p,vec3(-1.05,0,.35),.82,.052,vec3(.66,.24,.24),12.,1.);bowl(d,p,vec3(.75,0,.6),.68,.06,vec3(.46,.3,.46),13.,2.);bowl(d,p,vec3(.12,0,-.95),.74,.05,vec3(.46,.28,.46),14.,3.);bowl(d,p,vec3(1.95,0,-.6),.6,.062,vec3(.46,.42,.46),15.,4.);
  bottle(d,p,vec3(-1.25,0,-1.35),1.,20.);bottle(d,p,vec3(-2.2,0,-.95),.82,21.);
#elif SCENE==5
  bottle(d,p,vec3(-.75,0,.1),1.05,20.);bottle(d,p,vec3(.25,0,-.45),1.25,21.);bottle(d,p,vec3(1.15,0,.2),.9,20.);bowl(d,p,vec3(-1.9,0,.5),.5,.05,vec3(.46,.4,.46),15.,3.);
#elif SCENE==6
  soap(d,p,vec3(-.35,.13,.1),.25,16.);soap(d,p,vec3(-.3,.39,.08),-.12,17.);soap(d,p,vec3(-.36,.65,.1),.5,18.);soap(d,p,vec3(.95,.13,.55),-.5,17.);soap(d,p,vec3(1.35,.13,-.55),.9,16.);bottle(d,p,vec3(-1.6,0,-.55),.85,21.);
#else
  for(float i=0.;i<9.;i++)biscuit(d,p,vec3(-.5+.03*sin(i*4.),.045+i*.092,.0+.03*cos(i*7.)),19.);for(float i=0.;i<5.;i++)biscuit(d,p,vec3(.45+.03*sin(i*3.),.045+i*.092,-.35+.03*cos(i*5.)),19.);
  {vec3 q=p-vec3(.55,.405,.55);q.yz=rot(-1.12)*q.yz;q.xz=rot(.5)*q.xz;biscuit(d,q,vec3(0),19.);}biscuit(d,p,vec3(1.35,.045,.35),19.);bowl(d,p,vec3(-1.75,0,-.45),.72,.11,vec3(.46,.44,.46),22.,2.);bowl(d,p,vec3(1.7,0,-.95),.62,.05,vec3(.46,.4,.46),15.,6.);
#endif
  return d;
}
#endif
