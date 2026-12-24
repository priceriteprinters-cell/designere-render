// Vectors, mesh primitives, projection and depth rasteriser adapted from Style Auditions unit 01 studio.h.
// Architectural camera and triangle press. All geometry and materials are built locally.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <vector>
#include <utility>
using std::vector;
using std::min;
using std::max;
constexpr float pi=3.14159265359f, tau=2*pi;
const bool control=std::getenv("STUDY_CONTROL") && std::atoi(std::getenv("STUDY_CONTROL"))!=0;
inline float sq(float t){return t*t;}
inline float cube(float t){return t*t*t;}
inline float sat(float t){return min(1.f,max(0.f,t));}
inline float fract(float t){return t-floorf(t);}
inline float curve(float t){t=sat(t);return t*t*(3-2*t);}
inline float ease(float a,float b,float t){return curve((t-a)/(b-a));}
inline float step(float a,float b,float t){return sat((t-a)/(b-a));}
inline uint32_t hashInt(uint32_t x){x ^= x >> 16; x *= 0x7feb352d; x ^= x >> 15; x *= 0x846ca68b; return x ^ (x >> 16);}
inline float randf(int n){return (hashInt(n)>>8)*(1.f/16777216.f);}
inline float randf(int x,int y){return randf((uint32_t)x + 0x1894bfdu*(uint32_t)y);}
inline float signedf(int n){return randf(n)*2-1;}
inline float signedf(int x,int y){return randf(x,y)*2-1;}
template<class T> inline T mix(T a,T b,float t){return a+(b-a)*t;}
inline float noise(float x,float y){
 int ix=floorf(x),iy=floorf(y);float u=curve(x-ix),v=curve(y-iy);
 return mix(mix(signedf(ix,iy),signedf(ix+1,iy),u),mix(signedf(ix,iy+1),signedf(ix+1,iy+1),u),v);
}
struct V {
 float x=0,y=0,z=0;
 constexpr V()=default;
 constexpr V(float n):x(n),y(n),z(n){}
 constexpr V(float X,float Y,float Z):x(X),y(Y),z(Z){}
 V operator-()const{return {-x,-y,-z};}
 V operator+(V v)const{return {x+v.x,y+v.y,z+v.z};}
 V operator-(V v)const{return {x-v.x,y-v.y,z-v.z};}
 V operator*(float a)const{return {x*a,y*a,z*a};}
 V operator*(V v)const{return {x*v.x,y*v.y,z*v.z};}
 V operator/(float a)const{return (*this)*(1.f/a);}
 V &operator+=(V v){return *this=*this+v;}
 V &operator-=(V v){return *this=*this-v;}
 V &operator*=(float a){return *this=*this*a;}
 V &operator*=(V v){return *this=*this*v;}
};
inline V operator*(float a,V v){return v*a;}
constexpr V X={1,0,0},Y={0,1,0},Z={0,0,1},O={0,0,0};
inline V rgb(unsigned x){return V((x>>16)&255,(x>>8)&255,x&255)/255.f;}
inline V pos(V c){return {max(c.x,0.f),max(c.y,0.f),max(c.z,0.f)};}
inline V saturate(V c){return {sat(c.x),sat(c.y),sat(c.z)};}
inline float lum(V c){return .252f*c.x+.64f*c.y+.108f*c.z;}
inline float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
inline V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
inline float len2(V v){return dot(v,v);}
inline float len(V v){return sqrtf(len2(v));}
inline V unit(V v){return v*(1.f/sqrtf(max(1e-20f,len2(v))));}
inline V orthogonal(V v){return unit(cross(v, fabsf(v.y)>.91f?X:Y));}
inline V rotate(V v,V axis,float a){float s=sinf(a),c=cosf(a);return v*c+cross(axis,v)*s+axis*(dot(v,axis)*(1-c));}
inline V reflect(V v,V n){return v-2*dot(v,n)*n;}
inline V xy(float a){return {cosf(a),sinf(a),0};}
inline V xz(float a){return {cosf(a),0,sinf(a)};}
struct Basis {
 V p,x=X,y=Y,z=Z;
 V dir(V v) const {return x*v.x+y*v.y+z*v.z;}
 V at(V v) const {return p+dir(v);}
 V at(float a=0,float b=0,float c=0)const{return p+x*a+y*b+z*c;}
 Basis shift(V v) const {return {at(v),x,y,z};}
 Basis turn(V axis,float a) const{return {p,rotate(x,axis,a),rotate(y,axis,a),rotate(z,axis,a)};}
 Basis yaw(float a)const{return turn(y,a);}
 Basis roll(float a)const{return turn(z,a);}
 Basis pitch(float a)const{return turn(x,a);}
 Basis local(Basis b)const{return {at(b.p),dir(b.x),dir(b.y),dir(b.z)};}
 V inv(V v)const{v-=p;return {dot(x,v),dot(y,v),dot(z,v)};}
};
struct Ink {
 V color;
 int mat;
 Ink():color(.5f),mat(0){}
 Ink(V c,int m=0):color(c),mat(m){}
 Ink(unsigned hex,int m=0):color(rgb(hex)),mat(m){}
 Ink operator*(float t)const{return {color*t,mat};}
};
struct Face {
 V p,q,r;
 V n,l,k;
 Ink ink;
 bool smooth;
};
struct Scene {
 vector<Face> tris;
 Scene(){tris.reserve(60000);}
 void tri(V a,V b,V c,Ink ink){
   V n=unit(cross(b-a,c-a));
   tris.push_back({a,b,c,n,O,O,ink,false});
 }
 void quad(V a,V b,V c,V d,Ink ink){tri(a,b,c,ink);tri(c,d,a,ink);}
 void stri(V a,V b,V c,V n,V l,V k,Ink ink){tris.push_back({a,b,c,n,l,k,ink,true});}
 void squad(V a,V b,V c,V d,V n,V l,V k,V m,Ink ink){stri(a,b,c,n,l,k,ink);stri(c,d,a,k,m,n,ink);}
 void block(V p,V u,V v,V w,Ink ink){
  V a=p-u-v,b=p+u-v,c=p+u+v,d=p-u+v;
  quad(a+w,b+w,c+w,d+w,ink);
  quad(a-w,d-w,c-w,b-w,ink);
  quad(a-w,b-w,b+w,a+w,ink);
  quad(b-w,c-w,c+w,b+w,ink);
  quad(c-w,d-w,d+w,c+w,ink);
  quad(d-w,a-w,a+w,d+w,ink);
 }
 void box(V p,V dim,Ink ink){block(p,X*(dim.x*.5f),Y*(dim.y*.5f),Z*(dim.z*.5f),ink);}
 void box(const Basis& b,V p,V dim,Ink ink){block(b.at(p),b.x*(dim.x*.5f),b.y*(dim.y*.5f),b.z*(dim.z*.5f),ink);}
 void beam(V a,V b,float w,float h,Ink ink,V guide=Y){
  V axis=unit(b-a),u=cross(axis,guide);if(len2(u)<.001f)u=orthogonal(axis);else u=unit(u);
  block((a+b)*.5f,u*(w*.5f),cross(axis,u)*(h*.5f),(b-a)*.5f,ink);
 }
 void tube(V a,V b,float r,float s,Ink ink,int sides=12,bool end=true,bool smooth=true){
    V z=unit(b-a),u=orthogonal(z),v=cross(z,u),norm=z*((r-s)/max(.001f,len(b-a)));
    V m=u;for(int i=1;i<=sides;i++){
       float t=i*tau/sides;V n=i==sides?u:u*cosf(t)+v*sinf(t);
       V p=a+m*r,q=a+n*r,h=b+n*s,k=b+m*s;
       if(smooth)squad(p,q,h,k,m+norm,n+norm,n+norm,m+norm,ink);else quad(p,q,h,k,ink);
       if(end){tri(a,q,p,ink);tri(b,k,h,ink);}
       m=n;
    }
 }
 void rod(V a,V b,float r,Ink ink,int sides=8,bool end=true){tube(a,b,r,r,ink,sides,end);}
 void arc(V p,V u,V v,float r,float s,float a,float b,Ink ink,int n=24){
   V l=(u*cosf(a)+v*sinf(a));
   for(int i=1;i<=n;i++){
    float t=mix(a,b,float(i)/n);V k=(u*cosf(t)+v*sinf(t));
    quad(p+l*r,p+l*s,p+k*s,p+k*r,ink);l=k;
   }
 }
 void ring(V p,V u,V v,float r,float s,float a,float b,float depth,Ink ink,int n=24){
   V w=unit(cross(u,v))*depth*.5f;
   V l=(u*cosf(a)+v*sinf(a));
   for(int i=1;i<=n;i++){
    float t=mix(a,b,float(i)/n);V k=(u*cosf(t)+v*sinf(t));
    quad(p+w+l*r,p+w+l*s,p+w+k*s,p+w+k*r,ink);
    quad(p-w+l*r,p-w+l*s,p-w+k*s,p-w+k*r,ink);
    squad(p-w+l*r,p+w+l*r,p+w+k*r,p-w+k*r,l,l,k,k,ink);
    squad(p-w+l*s,p+w+l*s,p+w+k*s,p-w+k*s,l,l,k,k,ink);
    if(i==1)quad(p+w+l*r,p-w+l*r,p-w+l*s,p+w+l*s,ink);
    if(i==n)quad(p+w+k*r,p-w+k*r,p-w+k*s,p+w+k*s,ink);
    l=k;
   }
 }
 void oval(V p,V a,V b,V c,Ink ink,int m=12,int n=8,bool smooth=true){
    V ua=unit(a)/max(.001f,len(a)),ub=unit(b)/max(.001f,len(b)),uc=unit(c)/max(.001f,len(c));
    for(int i=0;i<m;i++){
      float f=i*tau/m,g=(i+1)*tau/m;
      V x=a*cosf(f)+c*sinf(f),z=a*cosf(g)+c*sinf(g);
      V u=ua*cosf(f)+uc*sinf(f),v=ua*cosf(g)+uc*sinf(g);
      V l=p-b,k=l,nl=-ub,nk=nl;
      for(int j=1;j<=n;j++){
        float t=(float(j)/n-.5f)*pi,h=cosf(t),w=sinf(t);
        V q=p+x*h+b*w,r=p+z*h+b*w,nq=u*h+ub*w,nr=v*h+ub*w;
        if(smooth)squad(l,k,r,q,nl,nk,nr,nq,ink);else quad(l,k,r,q,ink);
        l=q;k=r;nl=nq;nk=nr;
      }
    }
 }
 void ball(V p,V dim,Ink ink,int m=10,int n=6,bool smooth=true){oval(p,X*dim.x,Y*dim.y,Z*dim.z,ink,m,n,smooth);}
};
struct Camera {
 Basis b;
 float fov=60, focus=10;
 void look(V p,V aim,float horizontal=60,float roll=0){
   V z=unit(aim-p),x=rotate(unit(cross(z,Y)),z,roll);
   b={p,x,cross(x,z),z};fov=horizontal;focus=len(aim-p);
 }
 float focal(int w)const{return (.5f*w)/tanf(fov*pi/360);}
 V screen(V p,int w,int h)const{V d=b.inv(p);float s=focal(w)/d.z;return V(.5f*w+s*d.x,.5f*h-s*d.y,d.z);}
};
struct Sun {
 V dir=unit(V(1,1,1)),target;
 float extent=60;
 int resolution=1500;
 float bias=.018f;
};
struct Raster {
 int w,h;
 vector<float> z;
 vector<int> ids;
 vector<V> normal;
 Basis light;
 float smul=1,sbias=0;
 int sw=0;bool spans=false;
 vector<float> shade;
 Camera cam;
 float focal,ox=0,oy=0;
 Raster(int width,int height):w(width),h(height),z(w*h),ids(w*h,-1),normal(w*h){}
 template<bool shadow> void raster(V a,V b,V c,int index,V na,V nb,V nc,bool smooth){
    const int width=shadow?sw:w,height=shadow?sw:h;
    float lx=min({a.x,b.x,c.x}),ly=min({a.y,b.y,c.y}),rx=max({a.x,b.x,c.x}),ry=max({a.y,b.y,c.y});
    if(lx>=width||ly>=height||rx<0||ry<0)return;
    int x1=max(0,(int)ceilf(lx)), x2=min(width-1,(int)floorf(rx)),y1=max(0,(int)ceilf(ly)),y2=min(height-1,(int)floorf(ry));
    if(x2<x1||y2<y1)return;
    float ax=b.x-a.x,ay=b.y-a.y,bx=c.x-a.x,by=c.y-a.y;
    float det=ax*by-ay*bx;
    if(fabsf(det)<1e-9f)return;
    float inv=1.f/det;
    float ux=by*inv,uy=-bx*inv,vx=-ay*inv,vy=ax*inv;
    float u0=(x1-a.x)*ux,v0=(x1-a.x)*vx;
    float dz1=b.z-a.z,dz2=c.z-a.z;
    float *depth=shadow?shade.data():z.data();
    V nn=na*a.z,dn=nb*b.z-nn,en=nc*c.z-nn;
    for(int y=y1;y<=y2;y++){
      int start=x1,end=x2;
      float u=u0+(y-a.y)*uy,v=v0+(y-a.y)*vy;
      if(spans&&x2-x1>=16){
       auto clip=[&](float f,float delta){
        if(abs(delta)<1.e-9f)return;
        float z=std::clamp((-.000012f-f)/delta,-1.e6f,1.e6f);
        if(delta>0)start=max(start,x1+int(min(z,1.e6f)));else end=min(end,x1+int(max(z,-1.e6f))+1);
       };
       clip(u,ux);clip(v,vx);clip(1-u-v,-ux-vx);
       u+=(start-x1)*ux;v+=(start-x1)*vx;
      }
      int i=y*width+start;
      for(int x=start;x<=end;x++,i++,u+=ux,v+=vx){
        if(min(min(v,u),1.f-v-u)<-1e-5f)continue;
        float d=a.z+u*dz1+v*dz2;
        if(depth[i]<d){
           depth[i]=d;
           if constexpr(!shadow){ids[i]=index;normal[i]=smooth?(nn+dn*u+en*v):na;}
        }
      }
    }
 }
 void draw(const Scene &s,Camera camera,Sun sun){
    cam=camera;focal=cam.focal(w);
    light={sun.target,orthogonal(sun.dir),O,sun.dir};light.y=cross(light.z,light.x);
    sw=sun.resolution;smul=sw/sun.extent;sbias=sun.bias;
    if(sw>0){
      shade.assign(sw*sw,-1e6f);
      auto transform=[&](V p){V l=light.inv(p);return V(l.x*smul+.5f*sw,l.y*smul+.5f*sw,l.z);};
      for(auto &f:s.tris){
        raster<true>(transform(f.p),transform(f.q),transform(f.r),0,O,O,O,false);
      }
    }
    auto transform=[&](V p){float z=1.f/p.z;return V(.5f*(w-1)+ox+focal*p.x*z,.5f*(h-1)+oy-focal*p.y*z,z);};
    constexpr float cut=.15f;
    for(int i=0;i<int(s.tris.size());i++){
      const Face &f=s.tris[i];
      V a=cam.b.inv(f.p),b=cam.b.inv(f.q),c=cam.b.inv(f.r);
      if(max({a.z,b.z,c.z})<cut)continue;
      if(min({a.z,b.z,c.z})>=cut)raster<false>(transform(a),transform(b),transform(c),i,f.n,f.l,f.k,f.smooth);
      else {
        V out[6],ns[6],pts[]={a,b,c},n[]={f.n,f.l,f.k};
        int k=0;
        for(int j=0;j<3;j++){
          int h=(j+1)%3;
          if(pts[j].z>=cut){out[k]=transform(pts[j]);ns[k++]=n[j];}
          if((pts[j].z>=cut)!=(pts[h].z>=cut)){
            float u=(cut-pts[j].z)/(pts[h].z-pts[j].z);
            out[k]=transform(mix(pts[j],pts[h],u));ns[k++]=mix(n[j],n[h],u);
          }
        }
        for(int j=2;j<k;j++)raster<false>(out[0],out[j-1],out[j],i,ns[0],ns[j-1],ns[j],f.smooth);
      }
    }
 }
 float shadow(V p,float extra=0)const{
   if(sw<2)return 1;
   V l=light.inv(p);
   float x=l.x*smul+sw*.5f,y=l.y*smul+sw*.5f;
   if(x<0 || x>=sw-1 || y<0 || y>=sw-1)return 1;
   int i=int(x)+sw*int(y);
   const float *a=shade.data()+i;
   float s=l.z+sbias+extra;
   float value=mix(mix(float(a[0]<s),float(a[1]<s),x-int(x)),mix(float(a[sw]<s),float(a[sw+1]<s),x-int(x)),y-int(y));
   return mix(1.f,value,sat(min({x,y,sw-x-1,sw-y-1})*.025f));
 }
 float contact(int i,float d,float extent=.45f)const {
   float radius=std::clamp(extent*focal/d,3.f,28.f);
   int x=i%w,y=i/w;
   if(min({x,y,w-1-x,h-1-y})<int(radius))return 0.f;
   int a=int(radius*.82f),b=int(radius*.36f);
   float l=d/focal;
   auto test=[&](int off,float t){
     float n=z[i+off];
     float s=(d*n-1.f)/(max(1e-7f,n)*l*t);
     return sat((s-.35f)*.66f)*sat(1.1f-s*.12f);
   };
   float v=test(b,b)+test(-b,b)+test(b*w,b)+test(-b*w,b);
   v+=test(a*w+b,a)+test(-a*w-b,a)+test(a-b*w,a)+test(b*w-a,a);
   return .125f*v;
 }
};
struct Pixel {
 V p,n,ray;
 Ink ink;
 float d,nv,nd,l,ao;
 int i,x,y;
};
struct Frame {
 int w,h;
 vector<V> pix;
 Frame(int width,int height):w(width),h(height),pix(w*h){}
 V &at(int x,int y){return pix[y*w+x];}
 V sample(int x,int y)const{return pix[std::clamp(x,0,w-1)+std::clamp(y,0,h-1)*w];}
 V bilerp(float x,float y)const{
   int i=floorf(x),j=floorf(y);return mix(mix(sample(i,j),sample(i+1,j),x-i),mix(sample(i,j+1),sample(i+1,j+1),x-i),y-j);
 }
 void blur(int radius){
   vector<V> tmp(w*h);
   float inv=1.f/(2*radius+1);
   for(int y=0;y<h;y++){
     V s=O;for(int i=-radius;i<=radius;i++)s+=sample(i,y);
     for(int x=0;x<w;x++){tmp[y*w+x]=s*inv;s+=sample(x+radius+1,y)-sample(x-radius,y);}
   }
   pix.swap(tmp);
   for(int x=0;x<w;x++){
     V s=O;for(int i=-radius;i<=radius;i++)s+=sample(x,i);
     for(int y=0;y<h;y++){tmp[y*w+x]=s*inv;s+=sample(x,y+radius+1)-sample(x,y-radius);}
   }
   pix.swap(tmp);
 }
 Frame down(int factor)const{
   Frame result(w/factor,h/factor);float inv=1.f/(factor*factor);
   for(int y=0;y<result.h;y++)for(int x=0;x<result.w;x++){
     V c=O;
     for(int j=0;j<factor;j++)for(int i=0;i<factor;i++)c+=pix[(y*factor+j)*w+x*factor+i];
     result.at(x,y)=c*inv;
   }
   return result;
 }
 void halo(float strength,float threshold=.8f,float width=.012f){
   const int R=4;Frame buf=down(R);int rad=max(1,int(width*buf.w));
   for(auto& p:buf.pix)p*=max(0.f,lum(p)-threshold);
   buf.blur(rad);buf.blur(rad);
   for(int y=0;y<h;y++)for(int x=0;x<w;x++)at(x,y)+=buf.bilerp((x+.5f)/R-.5f,(y+.5f)/R-.5f)*strength;
 }
 void output() const{
   vector<unsigned char> line(w*3);
   for(int y=0;y<h;y++){
     for(int x=0;x<w;x++){
       V c=saturate(pix[y*w+x])*255.f+.5f;
       line[3*x]=c.x;line[3*x+1]=c.y;line[3*x+2]=c.z;
     }
     std::fwrite(line.data(),1,line.size(),stdout);
   }
 }
};
#include <initializer_list>
using std::abs;
using std::clamp;
constexpr V ivory={1,.948,.813},cold={.64,.88,1};
inline float q4(float x){return sq(sq(x));}
inline float q8(float x){return sq(q4(x));}
inline float q16(float x){return sq(q8(x));}
inline float bell(float x){return 1/sq(1+x*x);}
inline float rad(float x,float y){return sqrtf(x*x+y*y);}
inline float saw(float x){return fract(x+.5f)-.5f;}
inline float wave(float x){return .5f+.5f*cosf(x);}
inline float fb(float x,float y){return noise(x,y)*.56f+noise(x*2.2f+y,y*2.21f-x)*.26f+.18f*noise(x*6,y*6);}
inline V bez(V a,V b,V c,V d,float t){float u=1-t;return a*cube(u)+b*(3*t*u*u)+c*(3*u*t*t)+d*cube(t);}
inline V along(float a,V u,V v){return u*cosf(a)+v*sinf(a);}
inline V arcpoint(float a,V u,V v,V start){return start+along(a,u,v);}
inline V sqrtv(V v){return {sqrtf(max(0.f,v.x)),sqrtf(max(0.f,v.y)),sqrtf(max(0.f,v.z))};}
inline Basis lookAt(V p,V z,V up=Y){z=unit(z);V x=unit(cross(up,z));return {p,x,cross(z,x),z};}
inline float edge(float x,float y,float d=1){return 1-ease(y-d,y+d,abs(x));}
inline float power(V n,V l,float exponent){return powf(sat(dot(n,l)),exponent);}
struct Set:Scene{
 void ell(Basis b,V dim,Ink ink,int m=16,int n=10){oval(b.p,b.x*dim.x,b.y*dim.y,b.z*dim.z,ink,m,n);}
 template<class Path,class Radius> void wire(int count,int sides,Path at,Radius rr,Ink ink,V helper=O){
  vector<V> prev(sides),pn(sides);
  V n=helper;
  for(int i=0;i<=count;i++){
    float t=float(i)/count;
    V p=at(t),d=unit(at(min(1.f,t+.46f/count))-at(max(0.f,t-.46f/count)));
    if(len2(cross(n,d))<.00001f)n=orthogonal(d);
    V b=unit(cross(d,n));n=cross(b,d);
    float r=rr(t);V na,nc,pa,pc,first=prev[0],fn=pn[0];
    for(int j=0;j<=sides;j++){
     V nb=along(tau*j/sides,n,b),pb=p+nb*r;int k=j%sides;
     if(i&&j)squad(pa,pc,pb,j==sides?first:prev[k],na,nc,nb,j==sides?fn:pn[k],ink);
     if(j){prev[j-1]=pc;pn[j-1]=nc;}
     pa=prev[k];na=pn[k];pc=pb;nc=nb;
    }
  }
 }
 template<class Path> void wire(int count,int sides,Path at,float r,Ink ink,V helper=O){
  wire(count,sides,at,[=](float){return r;},ink,helper);
 }
 void spline(V a,V b,V c,V d,float radius,Ink ink,int m=18,int k=7){
  wire(m,k,[=](float t){return bez(a,b,c,d,t);},radius,ink);
 }
 void torus(V p,V u,V v,float r,float w,Ink ink,int m=48,int k=8,float a=0,float b=tau){
   wire(m,k,[=](float t){return p+along(mix(a,b,t),u,v)*r;},w,ink,unit(cross(u,v)));
 }
 void turned(Basis b,std::initializer_list<std::pair<float,float>> row,Ink ink,int m=18){
   bool first=true;float R=0,H=0;for(auto [h,r]:row){
    if(!first){if(abs(h-H)>.000001f)tube(b.at(0,H),b.at(0,h),R,r,ink,m,false);
    else arc(b.at(0,H),b.x,b.z,R,r,0,tau,ink,m);}
    first=false;R=r;H=h;
   }
 }
 void trim(Basis b,V d,float r,Ink ink){
   d=d*.5f-V(r);
   for(int i=-1;i<=1;i+=2){
    for(int j=-1;j<=1;j+=2){
     rod(b.at(-d.x,i*d.y,j*d.z),b.at(d.x,i*d.y,j*d.z),r,ink,10,false);
     rod(b.at(i*d.x,-d.y,j*d.z),b.at(i*d.x,d.y,j*d.z),r,ink,10,false);
     rod(b.at(i*d.x,j*d.y,-d.z),b.at(i*d.x,j*d.y,d.z),r,ink,10,false);
     for(int k:{-1,1})ball(b.at(i*d.x,j*d.y,k*d.z),V(r),ink,8,6);
    }
   }
   box(b,O,(d+X*r)*2,ink);box(b,O,(d+Y*r)*2,ink);box(b,O,(d+Z*r)*2,ink);
 }
};
struct Stock{
 float focus=0,hold=.58f,aperture=0,diffusion=.16f,vignette=.17f,grain=.009f,exposure=1,knee=.87f,threshold=.74f;
 void print(Frame &film,const vector<float>&z)const{
   int w=film.w,h=film.h;
   if(aperture>0){
    vector<V> src=film.pix;
    V disk[14];for(int j=0;j<14;j++)disk[j]=xy(j*2.399963f)*sqrtf((j+.45f)/14);
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
     int i=x+y*w;float d=z[i];float r=min(w*.022f,max(0.f,abs(d-focus)-hold)/max(d,.1f)*aperture*w/1024);
     if(r<.5f)continue;
     V val=src[i]*src[i];float wt=1;
     for(V q:disk){int j=clamp(y+int(roundf(q.y*r)),0,h-1)*w+clamp(x+int(roundf(q.x*r)),0,w-1);
      if(z[j]+.25f*hold<d&&abs(z[j]-focus)<abs(d-focus)*.65f)continue;
      float a=1+max(0.f,lum(src[j])-.8f);
      val+=src[j]*src[j]*a;wt+=a;
     }
     film.pix[i]=mix(src[i],sqrtv(val/wt),ease(.5f,1.75f,r));
    }
   }
   if(diffusion>0){film.halo(diffusion,threshold,.016f);film.halo(diffusion*.48f,threshold,.004f);}
   for(int y=0;y<h;y++)for(int x=0;x<w;x++){
    int i=x+w*y;V v=film.pix[i]*exposure*(1-vignette*(sq((x+.5f)/w-.5f)+sq((y+.5f)/h-.5f))*2.25f);
    auto comp=[&](float a){float t=max(0.f,a-knee);return min(knee,a)+(1-knee)*t/(1-knee+t);};
    film.pix[i]=V(comp(v.x),comp(v.y),comp(v.z))+V(signedf(i+17017)*grain);
   }
   film.output();
 }
};
struct Lab{
 int w,h; Set live,ghost;Camera cam;Sun sun;Stock stock;
 V skyTone=rgb(0x252f42),rim=V(.32,.52,.7),sunlight=V(.89,.8,.65),bounce=V(.38,.41,.46),foot=V(.35,.26,.27);
 float width=.08f;bool spans=false;
 Lab(int W,int H):w(W),h(H){}
 V sky(V ray)const{return skyTone;}
 float shadow(V p,V n,const Raster&r)const{
    float px=1/r.smul;V a=p+n*(1.52f*px);
    V x=r.light.x*(1.25f*px),y=r.light.y*(1.25f*px);
    float q=r.shadow(a,px*.35f);if(q==1.f||q==0.f)return q;return (q*2+r.shadow(a+x)+r.shadow(a-x)+r.shadow(a+y)+r.shadow(a-y))*(1.f/6);
 }
 V paint(const Pixel&p,V albedo,float gloss=.05f,float rough=.36f)const{
   float ao=sq(max(.25f,1-p.ao*.58f)),key=sat(.08f+.92f*p.nd)*p.l;
   V light=mix(foot,bounce,.5f+.5f*p.n.y)*ao+sunlight*key*(.62f+.38f*ao);
   V R=reflect(p.ray,p.n);
   float spec=q16(sat(dot(R,sun.dir))),grazing=cube(1-p.nv);
   V sh=ivory*((spec*rough+q4(spec)*(1-rough))*p.l*gloss);
   return albedo*light+sh+rim*((.08f+.38f*gloss)*grazing*ao*(.65f+.35f*p.n.y));
 }
 V metal(const Pixel&p,V albedo,float rough=.2f)const{
    V r=reflect(p.ray,p.n);float x=r.x+.18f*r.z+.06f*p.p.x,y=r.y+.061f*p.p.y;
    float u=.075f+.19f*rough;
    float val=.28f+.24f*sat(y)+1.1f*bell((y-.49f)/(u*1.7f))+.64f*bell((y+.4f)/u)+.99f*bell((x+.47f)/u)+.4f*bell((x-.83f)/u);
    return albedo*((.41f+.42f*p.l)*val*(1-.42f*p.ao))+paint(p,albedo,.68f,rough)*.35f+ivory*(.58f*q16(sat(dot(r,sun.dir)))*p.l);
 }
 V layer(V val,const Pixel&p,float behind,int mat)const{return val;}
 template<class Shader>void shoot(Shader &shader){
   Raster main(w*2,h*2),thin(0,0);
   main.spans=spans;main.draw(live,cam,sun);
   bool layers=!ghost.tris.empty();
   if(layers){thin=Raster(w*2,h*2);Sun s=sun;s.resolution=0;thin.draw(ghost,cam,s);}
   Frame film(w,h);vector<float> depth(w*h,1e4f);
   for(int y=0;y<h;y++)for(int x=0;x<w;x++){
    int i=(y*main.w+x)*2;
    int ids[]={i,i+1,i+main.w,i+main.w+1};
    V c=O;float nearest=1e4f;int done=0;
    for(int a=0;a<4;a++){
     if(done&(1<<a))continue;
     int j=ids[a],face=main.ids[j],veil=layers?thin.ids[j]:-1;
     if(veil>=0&&thin.z[j]<=main.z[j])veil=-1;
     int count=1;float tx=float(x*2+(a&1)),ty=float(y*2+(a>>1)),d=main.z[j],e=veil>=0?thin.z[j]:0;
     for(int b=a+1;b<4;b++){
      int k=ids[b];
      if(main.ids[k]!=face||(layers&&((thin.z[k]>main.z[k]?thin.ids[k]:-1)!=veil)))continue;
      count++;done|=1<<b;tx+=x*2+(b&1);ty+=y*2+(b>>1);d+=main.z[k];if(veil>=0)e+=thin.z[k];
     }
     tx/=count;ty/=count;
     V v=cam.b.z+(cam.b.x*(tx+.5f-w)+cam.b.y*(h-.5f-ty))/main.focal,ray=unit(v);
     V val;float z=face>=0?count/d:1e4f;
     if(face<0)val=shader.sky(ray);
     else{
       auto&f=live.tris[face];V p=cam.b.p+v*z;
       V n=f.smooth?unit(main.normal[j]):f.n;if(dot(n,ray)>0)n=-n;
       float nd=dot(n,sun.dir),l=nd>-.08f?shader.shadow(p,n,main):0;
       Pixel a={p,n,ray,f.ink,z,-dot(n,ray),nd,l,main.contact(j,z,width),j,int(tx),int(ty)};
       val=shader.surface(a,main);
     }
     if(veil>=0){
       auto&f=ghost.tris[veil];float D=count/e;V p=cam.b.p+v*D;
       V n=f.smooth?unit(thin.normal[j]):f.n;if(dot(n,ray)>0)n=-n;
       Pixel a={p,n,ray,f.ink,D,-dot(n,ray),dot(n,sun.dir),1,thin.contact(j,D,width),j,int(tx),int(ty)};
       val=shader.layer(val,a,z-D,face>=0?live.tris[face].ink.mat:-1);
       z=min(z,D);
     }
     nearest=min(nearest,z);c+=val*count;
    }
    film.pix[y*w+x]=c*.25f;depth[y*w+x]=nearest;
   }
   stock.print(film,depth);
 }
};
