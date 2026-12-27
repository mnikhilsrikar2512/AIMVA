precision highp float;precision highp int;out vec4 o;uniform sampler2D prev;uniform float frame;uniform vec2 res;uniform vec3 eye,look;uniform float fov,lens;
uint sd;float rnd(){sd=sd*747796405u+2891336453u;uint w=((sd>>((sd>>28u)+4u))^sd)*277803737u;return float((w>>22u)^w)/4294967296.;}
//SCENES
vec3 nrm(vec3 p,float e){vec2 k=vec2(1,-1);return normalize(k.xyy*map(p+k.xyy*e).x+k.yyx*map(p+k.yyx*e).x+k.yxy*map(p+k.yxy*e).x+k.xxx*map(p+k.xxx*e).x);}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z);}
float march(vec3 ro,vec3 rd,float mx,float sgn,out float m){float t=0.;m=0.;for(int i=0;i<190;i++){vec2 h=map(ro+rd*t);h.x*=sgn;if(h.x<.0006+.0002*t){m=h.y;return t;}t+=h.x*.92;if(t>mx)break;}return -1.;}
const vec3 SUN=normalize(vec3(-.62,.62,.42));
vec3 sky(vec3 d){float soft=smoothstep(.55,1.,dot(d,normalize(vec3(-.8,.5,-.2))));return mix(vec3(.5,.52,.56),vec3(.8,.88,1.),clamp(d.y*.7+.35,0.,1.))*.5+vec3(1.,.95,.88)*soft*1.5;}
// colour, and how much of a clear polish it has
vec4 mat(float m,vec3 p){
  if(m<1.5)return vec4(vec3(.86,.85,.82),0.);if(m<2.5)return vec4(.47,.53,.4,.12);
  if(m<3.5){float g=vn(vec3(p.x*1.3,p.y*30.,p.z*24.))*.5+vn(vec3(p.x*4.,p.y*60.,p.z*70.))*.5;return vec4(mix(vec3(.68,.5,.33),vec3(.82,.66,.47),g),.15);}
  if(m<4.5)return vec4(.33,.37,.39,.9);if(m<5.5)return vec4(.3,.52,.56,1.);if(m<7.5)return vec4(vec3(.66,.63,.59),0.);if(m<8.5)return vec4(.75,.2,.1,.2);
  if(m<9.75)return vec4(.78,.75,.7,3.);if(m<10.5)return vec4(.62,.45,.2,3.);
  if(m<11.5){float g=vn(p*2.)*.5+vn(p*7.)*.3+vn(p*23.)*.2;return vec4(mix(vec3(.3,.275,.25),vec3(.5,.46,.41),g),.35);}
  float v=.82+.3*hash(floor(p*19.));
  if(m<12.75)return vec4(vec3(.9,.87,.78)*v,.2);if(m<13.75)return vec4(vec3(.9,.58,.12)*v,.25);if(m<14.75)return vec4(vec3(.85,.3,.13)*v,.25);if(m<15.75)return vec4(vec3(.24,.3,.12)*v,.3);
  if(m<16.5)return vec4(.93,.88,.76,.4);if(m<17.5)return vec4(.55,.68,.52,.4);if(m<18.5)return vec4(.86,.56,.5,.4);
  if(m<19.5){float g=vn(p*9.)*.6+vn(p*40.)*.4;return vec4(mix(vec3(.6,.33,.12),vec3(.88,.62,.3),g),.08);}
  return vec4(mix(vec3(.7,.36,.1),vec3(.9,.62,.25),v-.6),.2);
}
vec3 cosd(vec3 n){float a=6.2831853*rnd(),z=rnd()*2.-1.;return normalize(n+vec3(sqrt(1.-z*z)*vec2(cos(a),sin(a)),z)*.999);}
float fres(float c,float f0){return f0+(1.-f0)*pow(1.-c,5.);}
vec3 trace(vec3 ro,vec3 rd){
  vec3 col=vec3(0),th=vec3(1);
  for(int b=0;b<7;b++){
    float m;float t=march(ro,rd,40.,1.,m);if(t<0.){col+=th*sky(rd);break;}
    vec3 p=ro+rd*t,n=nrm(p,.0007);
#if SCENE>3
    if(m>19.75&&m<21.75){ // oil in glass: bend, colour by the depth of oil passed, bend again
      float c=max(-dot(rd,n),0.);if(rnd()<fres(c,.045)){rd=reflect(rd,n);ro=p+n*.003;continue;}
      vec3 r=refract(rd,n,1./1.46),q=p-n*.004;float mm;float s=0.;
      for(int k=0;k<4;k++){float u=march(q,r,8.,-1.,mm);if(u<0.)u=.4;s+=u;q+=r*u;vec3 nn=-nrm(q,.0007);vec3 x=refract(r,nn,1.46);if(dot(x,x)>.1){rd=x;ro=q-nn*.004;break;}r=reflect(r,nn);q+=nn*.004;rd=r;ro=q;}
      th*=exp(-(m<20.5?vec3(.05,.3,2.3):vec3(.06,.5,3.2))*s);continue;}
#endif
    vec4 a=mat(m,p);float c=max(-dot(rd,n),0.);
    if(a.w>2.){th*=a.rgb*.92;rd=normalize(reflect(rd,n)+cosd(n)*.16);if(dot(rd,n)<0.)rd=reflect(rd,n);ro=p+n*.002;continue;}
    if(a.w>0.&&rnd()<fres(c,.04)*min(a.w*1.4,1.)){rd=normalize(reflect(rd,n)+cosd(n)*(a.w>.8?.01:.22));ro=p+n*.002;continue;}
    th*=a.rgb;ro=p+n*.002;
    vec3 l=normalize(SUN+(vec3(rnd(),rnd(),rnd())-.5)*.16);float nl=dot(n,l);
    if(nl>0.){float sm;vec3 so=ro,at=vec3(1);float hit=march(so,l,12.,1.,sm);
#if SCENE>3
      if(hit>0.&&sm>19.75&&sm<21.75){at=vec3(.95,.66,.22)*.75;hit=-1.;}
#endif
      if(hit<0.)col+=th*nl*vec3(3.3,2.7,2.0)*at*.62;}
    rd=cosd(n);if(b>2){float q=max(th.r,max(th.g,th.b));if(rnd()>q)break;th/=q;}
  }
  return min(col,vec3(12.));
}
void main(){
  sd=uint(gl_FragCoord.x)*1973u+uint(gl_FragCoord.y)*9277u+uint(frame)*26699u|1u;rnd();rnd();
  vec2 uv=(gl_FragCoord.xy+vec2(rnd(),rnd())-.5*res)/res.y;vec3 f=normalize(look-eye),r=normalize(cross(f,vec3(0,1,0))),u=cross(r,f);
  vec3 rd=normalize(f*fov+uv.x*r+uv.y*u);float a=6.2831853*rnd(),k=sqrt(rnd())*lens;vec3 fp=eye+rd*(length(look-eye)/dot(rd,f)),ro=eye+(r*cos(a)+u*sin(a))*k;
  vec3 c=trace(ro,normalize(fp-ro));if(any(isnan(c))||any(isinf(c)))c=vec3(0);
  vec4 q=texelFetch(prev,ivec2(gl_FragCoord.xy),0);o=vec4(q.rgb+c,q.a+1.);
}
