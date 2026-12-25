// Renderer "Zeitbombe": 1080x1920, lineares HDR, Kantenglättung analytisch, Bloom, Bewegungsunschärfe
// ./render <assets> <run> <startFrame> <endFrame> <step>  -> rgb24 auf stdout
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include <stdint.h>
#include "config.h"
#define W 1080
#define H 1920
#define QW 270
#define QH 480
#define RN 360
#define KX 30
#define PI 3.14159265358979f
#define D2R (PI/180.f)
static const float CX=540.f, CY=985.f, R0=430.f;
typedef struct {float x,y; int16_t vx,vy; float r; uint8_t kb,heat,press,alpha; uint8_t blur,pad[3];} Rec;
typedef struct {int32_t frame,n; float t,thA,wA,thB,wB,ri,ro,s,hold,burst; float ring[RN];} Hdr;
typedef struct {float r,g,b;} V3;
static float *FB,*FB2; // W*H*3
static float *EQ,*B1,*B2,*B3,*TMPQ;
static inline float clampf(float v,float a,float b){ return v<a?a:(v>b?b:v); }
static inline float sat(float v){ return clampf(v,0,1); }
static inline float mixf(float a,float b,float t){ return a+(b-a)*t; }
static inline float sstep(float a,float b,float x){ float t=sat((x-a)/(b-a)); return t*t*(3-2*t); }
static inline V3 v3(float r,float g,float b){ V3 v={r,g,b}; return v; }
static inline V3 mix3(V3 a,V3 b,float t){ return v3(mixf(a.r,b.r,t),mixf(a.g,b.g,t),mixf(a.b,b.b,t)); }
static inline V3 mul3(V3 a,float s){ return v3(a.r*s,a.g*s,a.b*s); }
static float s2l(float c){ return c<=0.04045f?c/12.92f:powf((c+0.055f)/1.055f,2.4f); }
static V3 hex(uint32_t h){ return v3(s2l(((h>>16)&255)/255.f),s2l(((h>>8)&255)/255.f),s2l((h&255)/255.f)); }
static uint32_t hs(uint32_t x){ x^=x>>16;x*=0x7feb352d;x^=x>>15;x*=0x846ca68b;x^=x>>16;return x; }
static float hf(uint32_t x){ return (hs(x)>>8)/16777216.f; }

// ---- Farbverlauf der Perlen in OKLab
static V3 LUT[256];
static void toLab(V3 c,float*o){ float l=cbrtf(0.4122214708f*c.r+0.5363325363f*c.g+0.0514459929f*c.b),m=cbrtf(0.2119034982f*c.r+0.6806995451f*c.g+0.1073969566f*c.b),s=cbrtf(0.0883024619f*c.r+0.2817188376f*c.g+0.6299787005f*c.b);
  o[0]=0.2104542553f*l+0.7936177850f*m-0.0040720468f*s;o[1]=1.9779984951f*l-2.4285922050f*m+0.4505937099f*s;o[2]=0.0259040371f*l+0.7827717662f*m-0.8086757660f*s; }
static V3 fromLab(const float*o){ float l=o[0]+0.3963377774f*o[1]+0.2158037573f*o[2],m=o[0]-0.1055613458f*o[1]-0.0638541728f*o[2],s=o[0]-0.0894841775f*o[1]-1.2914855480f*o[2]; l=l*l*l;m=m*m*m;s=s*s*s;
  V3 c=v3(4.0767416621f*l-3.3077115913f*m+0.2309699292f*s,-1.2684380046f*l+2.6097574011f*m-0.3413193965f*s,-0.0041960863f*l-0.7034186147f*m+1.7076147010f*s); c.r=fmaxf(c.r,0);c.g=fmaxf(c.g,0);c.b=fmaxf(c.b,0); return c; }
static void buildLUT(void){
  static const float pos[]=C_PALETTE_POS; static const uint32_t col[]=C_PALETTE;
  for(int i=0;i<256;i++){ float t=i/255.f; int k=0; while(k<4&&t>pos[k+1])k++; float u=(t-pos[k])/(pos[k+1]-pos[k]); float a[3],b[3],o[3]; toLab(hex(col[k]),a);toLab(hex(col[k+1]),b); for(int q=0;q<3;q++)o[q]=mixf(a[q],b[q],u); LUT[i]=fromLab(o); }
}

// ---- Ereignisse
static float tk[KX+2],Tk[KX+2],pk[KX+2]; static int Nk[KX+1],nBefore[KX+1],nCap[KX+1]; static float tB,tX,tE; static int FT;
static float tickT[61];
// Kamera
static float camS=1,camX=0,camY=0;
static inline float sx(float x){ return CX+(x-CX)*camS+camX; }
static inline float sy(float y){ return CY+(y-CY)*camS+camY; }

static inline void addPx(int x,int y,float r,float g,float b){ float*p=FB+3*((size_t)y*W+x); p[0]+=r;p[1]+=g;p[2]+=b; }
static inline void overPx(int x,int y,float r,float g,float b,float a){ float*p=FB+3*((size_t)y*W+x); p[0]+=(r-p[0])*a;p[1]+=(g-p[1])*a;p[2]+=(b-p[2])*a; }

static void capsule(float x0,float y0,float x1,float y1,float hw,V3 c,float a){
  float pad=hw+1.5f; int xa=(int)floorf(fminf(x0,x1)-pad),xb=(int)ceilf(fmaxf(x0,x1)+pad),ya=(int)floorf(fminf(y0,y1)-pad),yb=(int)ceilf(fmaxf(y0,y1)+pad);
  if(xa<0)xa=0; if(ya<0)ya=0; if(xb>=W)xb=W-1; if(yb>=H)yb=H-1; float dx=x1-x0,dy=y1-y0,l2=dx*dx+dy*dy+1e-6f; float fa=hw<0.5f?hw/0.5f:1; if(hw<0.5f)hw=0.5f;
  for(int y=ya;y<=yb;y++) for(int x=xa;x<=xb;x++){ float px=x+.5f-x0,py=y+.5f-y0,t=sat((px*dx+py*dy)/l2); float qx=px-dx*t,qy=py-dy*t,d=sqrtf(qx*qx+qy*qy)-hw; float cv=sat(0.5f-d)*a*fa; if(cv>0) overPx(x,y,c.r,c.g,c.b,cv); }
}
static void glow(float cx,float cy,float sg,V3 c){ int R=(int)(sg*3.2f)+1; int xa=(int)cx-R,xb=(int)cx+R,ya=(int)cy-R,yb=(int)cy+R; if(xa<0)xa=0; if(ya<0)ya=0; if(xb>=W)xb=W-1; if(yb>=H)yb=H-1; float k=1/(2*sg*sg);
  for(int y=ya;y<=yb;y++){ float dy=y+.5f-cy,ey=expf(-dy*dy*k); for(int x=xa;x<=xb;x++){ float dx=x+.5f-cx,g=ey*expf(-dx*dx*k); if(g<0.004f) continue; g-=0.004f; addPx(x,y,c.r*g,c.g*g,c.b*g);} } }
static void star(float cx,float cy,float L,float wd,float rot,V3 c){ float cr=cosf(rot),sr=sinf(rot); int R=(int)(L*3.5f); int xa=(int)cx-R,xb=(int)cx+R,ya=(int)cy-R,yb=(int)cy+R; if(xa<0)xa=0; if(ya<0)ya=0; if(xb>=W)xb=W-1; if(yb>=H)yb=H-1;
  for(int y=ya;y<=yb;y++) for(int x=xa;x<=xb;x++){ float dx=x+.5f-cx,dy=y+.5f-cy,u=fabsf(dx*cr+dy*sr),v=fabsf(-dx*sr+dy*cr); float g=0; if(v<wd*4&&u<L*3.5f) g+=expf(-u/L-(v*v)/(wd*wd)); if(u<wd*4&&v<L*3.5f) g+=0.7f*expf(-v/(L*.7f)-(u*u)/(wd*wd)); if(g>0.004f) addPx(x,y,c.r*g,c.g*g,c.b*g); } }

// ---- Ring
static float ring[RN]; static float rmin,rmax;
static inline float ringAt(float th,float*sl){ // kubisch
  float f=th/D2R; f-=360.f*floorf(f/360.f); int i=(int)f; float w=f-i; i%=RN; float a=ring[(i+RN-1)%RN],b=ring[i],c=ring[(i+1)%RN],d=ring[(i+2)%RN];
  float m0=.5f*(c-a),m1=.5f*(d-b),w2=w*w,w3=w2*w; if(sl)*sl=((6*w2-6*w)*b+(3*w2-4*w+1)*m0+(-6*w2+6*w)*c+(3*w2-2*w)*m1)/D2R; return (2*w3-3*w2+1)*b+(w3-2*w2+w)*m0+(-2*w3+3*w2)*c+(w3-w2)*m1; }
static inline float fatan2(float y,float x){ float ax=fabsf(x),ay=fabsf(y); float mx=fmaxf(ax,ay)+1e-12f,mn=fminf(ax,ay); float a=mn/mx,s=a*a; float r=((-0.0464964749f*s+0.15931422f)*s-0.327622764f)*s*a+a; if(ay>ax)r=1.57079637f-r; if(x<0)r=PI-r; return y<0?-r:r; }

// ---- Glyphen
typedef struct{int w,h;float ox,oy,adv,p;uint8_t*a;} Gl; static Gl G[16]; static int nG;
static void glyph(const Gl*g,float x,float y,float sc,V3 c,float al){ // x,y = links/Grundlinie, Atlas 2x
  float gw=g->w/2.f*sc,gh=g->h/2.f*sc,x0=x-g->ox*sc,y0=y-g->oy*sc; int xa=(int)floorf(x0),xb=(int)ceilf(x0+gw),ya=(int)floorf(y0),yb=(int)ceilf(y0+gh); if(xa<0)xa=0;if(ya<0)ya=0;if(xb>=W)xb=W-1;if(yb>=H)yb=H-1; float k=2.f/sc;
  for(int py=ya;py<=yb;py++) for(int px=xa;px<=xb;px++){ float s=0; for(int j=0;j<2;j++)for(int i=0;i<2;i++){ float u=(px+.25f+.5f*i-x0)*k-.5f,v=(py+.25f+.5f*j-y0)*k-.5f; int iu=(int)floorf(u),iv=(int)floorf(v); float fu=u-iu,fv=v-iv;
      #define AT(X,Y) ((X)<0||(Y)<0||(X)>=g->w||(Y)>=g->h?0.f:g->a[(Y)*g->w+(X)])
      s+=(AT(iu,iv)*(1-fu)+AT(iu+1,iv)*fu)*(1-fv)+(AT(iu,iv+1)*(1-fu)+AT(iu+1,iv+1)*fu)*fv; }
    s*=al/(4*255.f); if(s>0.002f) overPx(px,py,c.r,c.g,c.b,s); }
}

// ---- Glas
typedef struct{int n; float p[12][2]; float cx,cy;} Cell; static Cell*cells; static int nC,nE; static float*edges; static float RF[RN];

// ---- Zeichnen einer Perle
static void pearl(float cx,float cy,float r,float vx,float vy,V3 c,float hot,float al,float blur){
  float sp=sqrtf(vx*vx+vy*vy),L=sp*(0.5f/60.f); float ux=1,uy=0; if(L>0.3f){ux=vx/sp;uy=vy/sp;} else L=0; if(L>160)L=160;
  float hl=L*.5f; float pad=r+blur+1.f; float ex=fabsf(ux)*hl+pad,ey=fabsf(uy)*hl+pad; int xa=(int)floorf(cx-ex),xb=(int)ceilf(cx+ex),ya=(int)floorf(cy-ey),yb=(int)ceilf(cy+ey);
  if(xa<0)xa=0;if(ya<0)ya=0;if(xb>=W)xb=W-1;if(yb>=H)yb=H-1; if(xa>xb||ya>yb) return;
  float ir=1.f/r; float am=al*(1.57f*r)/(1.57f*r+L); if(blur>0.5f) am*=clampf((r*r)/((r+blur*.75f)*(r+blur*.75f))*1.25f,0,1);
  float soft=1.f+blur*1.6f,is=1.f/soft; const float lx=-0.42f,ly=-0.58f,lz=0.70f, hx=-0.228f,hy=-0.315f,hz=0.921f;
  float spg=sat((r-4.f)/7.f)*0.75f+0.25f; if(blur>1)spg*=1.f/(blur); float w=0.95f*hot;
  float iL=L>0.3f?1.f/L:0; am=al; if(blur>0.5f) am*=clampf((r*r)/((r+blur*.75f)*(r+blur*.75f))*1.25f,0,1);
  for(int y=ya;y<=yb;y++){ float*p=FB+3*((size_t)y*W+xa); float py=y+.5f-cy; for(int x=xa;x<=xb;x++,p+=3){ float px=x+.5f-cx; float qx,qy,cv,d2;
      if(iL>0){ float a=px*ux+py*uy,b=-px*uy+py*ux; float rs=r+.5f*soft; float hh=rs*rs-b*b; if(hh<=0) continue; hh=sqrtf(hh); float lo=fmaxf(a-hh,-hl),hi=fminf(a+hh,hl); float ov=hi-lo; if(ov<=0) continue; float tm=.5f*(lo+hi); cv=clampf(ov*iL,0,1); float rx=a-tm; float e=sat((r-sqrtf(rx*rx+b*b))*is+.5f); cv*=fminf(1.f,e*1.6f); if(cv<=0) continue; float ox=rx*ux-b*uy,oy=rx*uy+b*ux; qx=ox*ir;qy=oy*ir; d2=qx*qx+qy*qy; cv*=am; }
      else { qx=px*ir;qy=py*ir; d2=qx*qx+qy*qy; float d=sqrtf(d2)*r; cv=sat((r-d)*is+0.5f); if(cv<=0) continue; cv*=am; }
      float m=d2<1?d2:1; float nz=sqrtf(1-m); float nl=(qx*lx+qy*ly+nz*lz)*.5f+.5f; nl=nl>0?nl*nl:0; float nh=qx*hx+qy*hy+nz*hz; nh=nh>0?nh:0; float s2=nh*nh;s2*=s2;s2*=s2;s2*=s2;s2*=s2; // ^32
      float rim=(1-nz);rim*=rim; float m3=m*m*m; float edge=1-0.74f*m3; float sh=(0.07f+1.12f*nl)*edge+0.26f*rim*(1-m3*0.60f); float sw=s2*0.85f*spg+w*(0.35f+0.65f*nz);
      p[0]+=(c.r*sh+sw-p[0])*cv; p[1]+=(c.g*sh+sw*0.93f-p[1])*cv; p[2]+=(c.b*sh+sw*0.80f-p[2])*cv; } }
}

// ---- Zeiger (facettiert wie Dauphine-Uhrzeiger) mit Bewegungsunschärfe
static float *HA; // temporär RGBA+halo
static void hand(float th,float om,float ri,float ro,V3 lume,V3 env,float alpha){
  int S=(int)ceilf(fabsf(om)*(0.5f/60.f)*D2R*ro/1.6f); if(S<1)S=1; if(S>44)S=44;
  float x0=1e9,y0=1e9,x1=-1e9,y1=-1e9; for(int s=0;s<S;s++){ float a=(th+om*(0.5f/60.f)*((s+.5f)/S-.5f))*D2R; for(int e=0;e<2;e++){ float u=e?ro:ri; float X=sx(CX+cosf(a)*u),Y=sy(CY+sinf(a)*u); x0=fminf(x0,X);x1=fmaxf(x1,X);y0=fminf(y0,Y);y1=fmaxf(y1,Y);} }
  int xa=(int)x0-40,xb=(int)x1+40,ya=(int)y0-40,yb=(int)y1+40; if(xa<0)xa=0;if(ya<0)ya=0;if(xb>=W)xb=W-1;if(yb>=H)yb=H-1; if(xa>xb||ya>yb)return; int bw=xb-xa+1,bh=yb-ya+1; memset(HA,0,sizeof(float)*5*bw*bh);
  float uw=ri+0.80f*(ro-ri),Wd=17.f; float sl1=(Wd-1.5f)/(uw-ri),n1=1/sqrtf(1+sl1*sl1),sl2=(Wd-4.f)/(ro-uw),n2=1/sqrtf(1+sl2*sl2); float is=1.f/camS;
  for(int s=0;s<S;s++){ float a=(th+om*(0.5f/60.f)*((s+.5f)/S-.5f))*D2R; float c=cosf(a),n=sinf(a);
    // Facetten-Licht
    float br[2]; for(int f=0;f<2;f++){ float sg=f?1.f:-1.f; float nx=-n*sg*.62f,ny=c*sg*.62f,nz=.785f; float dl=nx*-.46f+ny*-.70f+nz*.55f; float dh=nx*-.261f+ny*-.398f+nz*.879f; dl=fmaxf(dl,0);dh=fmaxf(dh,0); float sp=powf(dh,22); br[f]=0.10f+0.55f*dl+0.95f*sp; }
    for(int y=ya;y<=yb;y++){ float py=(y+.5f-camY-CY)*is; float*q=HA+5*(size_t)(y-ya)*bw; for(int x=xa;x<=xb;x++,q+=5){ float px=(x+.5f-camX-CX)*is; float u=px*c+py*n; if(u<ri-22||u>ro+22) continue; float v=-px*n+py*c,av=fabsf(v); if(av>40) continue;
        float d1=(av-1.5f-sl1*(u-ri))*n1,d2=(av-Wd+sl2*(u-uw))*n2; float d=fmaxf(d1,d2); d=fmaxf(d,fmaxf(ri-u,u-ro));
        float hd=d<0?1:expf(-d*d/(2*8.5f*8.5f)); q[4]+=hd; float cv=sat(0.5f-d*camS); if(cv<=0) continue;
        float g=0.66f+0.44f*(u-ri)/(ro-ri); float ff=sat(v*camS+.5f); float b=mixf(br[0],br[1],ff)*g; b+=0.20f*expf(-v*v/1.1f); float wH=u<uw?1.5f+sl1*(u-ri):Wd-sl2*(u-uw); if(wH>5.f&&d>-1.8f) b*=mixf(1.f,0.46f+0.30f*sat(-d/1.8f),sat((wH-5.f)/4.f));
        V3 col=v3(b*(0.94f+0.10f*env.r),b*(0.96f+0.05f*env.g),b*1.02f);
        // Leuchtmasse
        float ul0=ri+0.44f*(ro-ri),ul1=ri+0.885f*(ro-ri); float wl=(u<uw?1.5f+sl1*(u-ri):Wd-sl2*(u-uw))*0.36f; float dl=fmaxf(av-wl,fmaxf(ul0-u,u-ul1)); float cb=sat(0.5f-(dl-1.6f)*camS),ci=sat(0.5f-dl*camS); col=mix3(col,v3(.006f,.006f,.01f),cb*.92f); col=mix3(col,lume,ci);
        q[0]+=col.r*cv;q[1]+=col.g*cv;q[2]+=col.b*cv;q[3]+=cv; } }
  }
  float k=1.f/S; for(int y=0;y<bh;y++){ float*q=HA+5*(size_t)y*bw; float*p=FB+3*((size_t)(y+ya)*W+xa); for(int x=0;x<bw;x++,q+=5,p+=3){ if(q[4]<=0) continue; float hd=1-0.90f*q[4]*k*alpha,A=q[3]*k; float ia=1-A*alpha; for(int c=0;c<3;c++) p[c]=p[c]*hd*ia+q[c]*k*alpha; } }
}

// ---- Bloom
static void boxH(const float*s,float*d,int r){ float k=1.f/(2*r+1); for(int y=0;y<QH;y++) for(int c=0;c<3;c++){ const float*a=s+3*(size_t)y*QW+c; float*o=d+3*(size_t)y*QW+c; float sum=0; for(int i=-r;i<=r;i++) if(i>=0&&i<QW) sum+=a[3*i]; for(int x=0;x<QW;x++){ o[3*x]=sum*k; if(x+r+1<QW)sum+=a[3*(x+r+1)]; if(x-r>=0)sum-=a[3*(x-r)]; } } }
static void boxV(const float*s,float*d,int r){ float k=1.f/(2*r+1); static float sum[QW*3]; memset(sum,0,sizeof sum); for(int y=0;y<=r&&y<QH;y++) for(int x=0;x<QW*3;x++) sum[x]+=s[(size_t)y*QW*3+x]; for(int y=0;y<QH;y++){ float*o=d+(size_t)y*QW*3; for(int x=0;x<QW*3;x++) o[x]=sum[x]*k; if(y+r+1<QH){const float*a=s+(size_t)(y+r+1)*QW*3; for(int x=0;x<QW*3;x++)sum[x]+=a[x];} if(y-r>=0){const float*a=s+(size_t)(y-r)*QW*3; for(int x=0;x<QW*3;x++)sum[x]-=a[x];} } }
static void blur3(const float*s,float*d,int r){ boxH(s,TMPQ,r);boxV(TMPQ,d,r);boxH(d,TMPQ,r);boxV(TMPQ,d,r);boxH(d,TMPQ,r);boxV(TMPQ,d,r); }

static uint16_t GAM[8193]; // *64
static uint8_t NOI[256*256];
static const char*AD,*RD; static FILE*fs; static int64_t*IDX;
static Rec*rec; static Hdr hd;
static void loadFrame(int f){ fseeko(fs,IDX[f],SEEK_SET); if(fread(&hd,sizeof hd,1,fs)!=1) exit(2); if(hd.n&&fread(rec,sizeof(Rec),hd.n,fs)!=(size_t)hd.n) exit(2); }

static float slowT(float tb){ float s=0; int n=(int)(tb*240); for(int i=0;i<n;i++){ s+=(0.16f+0.84f*sstep(0.12f,0.95f,i/240.f))/240.f; } return s; }
static float vnoise(float t,int seed){ int i=(int)floorf(t); float f=t-i; f=f*f*(3-2*f); return mixf(hf(i*7919+seed*104729),hf((i+1)*7919+seed*104729),f)*2-1; }

static void renderFrame(int f){
  loadFrame(f); float t=hd.t; memcpy(ring,hd.ring,sizeof ring); int burst=t>=tX; float tb=burst?t-tX:-1; float st=burst?slowT(tb):0;
  // Fortschritt / Hitze
  int lit=0; while(lit<60&&t>=tickT[lit+1]) lit++; float tl=lit>0?t-tickT[lit]:9; if(burst) lit=0;
  float prog=lit/60.f; if(lit<60&&!burst){ float a=lit?tickT[lit]:0; prog=(lit+sat((t-a)/(tickT[lit+1]-a)))/60.f; }
  float heat=burst?0:sstep(0.52f,1.0f,prog); float hold=hd.hold; if(burst)hold=0; float tickP=burst?0:expf(-tl/0.10f);
  int kc=0; while(kc<KX&&t>=tk[kc+1]) kc++; float dtc=kc>0?t-tk[kc]:9;
  // Kamera
  camS=1;camX=camY=0; for(int k=kc;k>0&&k>kc-2;k--){ float d=t-tk[k]; float A=0.006f+0.010f*sat(k/22.f); camS+=A*expf(-d/0.15f)*(1-expf(-d/0.018f)); }
  float tr=burst?0:4.2f*heat*heat+6.f*hold; if(burst) tr=30.f*expf(-tb/0.20f); camX=tr*vnoise(t*(burst?26:17),1); camY=tr*vnoise(t*(burst?26:17),2); if(burst) camS+=0.085f*expf(-tb/0.45f)*(1-expf(-tb/0.03f)); else camS-=0.018f*hold;
  // Hintergrund
  V3 c0=mix3(v3(C_BG_KALT),v3(C_BG_ROT),heat*(0.75f+0.25f*tickP)),c1=v3(C_BG_RAND); if(burst) c0=mix3(c0,v3(.20f,.075f,.022f),expf(-tb/0.55f));
  for(int y=0;y<H;y++){ float dy=(y+.5f-CY)/760.f; float ey=expf(-dy*dy*1.4f); float*p=FB+3*(size_t)y*W; for(int x=0;x<W;x++){ static float ex[W]; static int ini=0; if(!ini){ for(int i=0;i<W;i++){float d=(i+.5f-CX)/620.f; ex[i]=expf(-d*d*1.25f);} ini=1; } float g=ey*ex[x]; p[3*x]=c1.r+(c0.r-c1.r)*g;p[3*x+1]=c1.g+(c0.g-c1.g)*g;p[3*x+2]=c1.b+(c0.b-c1.b)*g; } }
  memset(EQ,0,sizeof(float)*QW*QH*3);
  int n=hd.n; float ln=logf((float)(n<1?1:n)); float em=mixf(3.0f,0.17f,powf(sstep(0.6f,8.0f,ln),.72f)); if(burst) em=mixf(mixf(.38f,2.3f,sstep(.15f,2.4f,tb)),3.0f,sstep(3.2f,4.4f,tb));
  // Lichtwelle nach jedem Treffen
  float big=sstep(4.2f,7.6f,ln); float wf[2]={0,0},wa[2]={0,0},wx[2]={0,0},wy[2]={0,0}; if(!burst) for(int q=0;q<2;q++){ int k=kc-q; if(k<1)break; float d=t-tk[k]; if(k==KX) d*=0.35f; float r=0.72f*(0.975f*R0+38.f*hd.s); wx[q]=CX+cosf(pk[k]*D2R)*r; wy[q]=CY+sinf(pk[k]*D2R)*r; wf[q]=1450.f*d; wa[q]=(n<40?0.f:mixf(.60f,.42f,big))*expf(-d/0.28f); }
  V3 hotc=v3(1.f,.80f,.50f);
  for(int i=0;i<n;i++){ Rec*r=&rec[i]; V3 c=LUT[r->kb]; float h=r->heat/255.f,pr=r->press/255.f; float x=r->x,y=r->y; for(int q=0;q<2;q++) if(wa[q]>0.02f){ float d=sqrtf((x-wx[q])*(x-wx[q])+(y-wy[q])*(y-wy[q]))-wf[q]; h+=wa[q]*expf(-d*d/(2*40.f*40.f)); }
    float hh=h*mixf(1.f,.52f,big); hh=hh>1.2f?1.2f:hh; int kb=r->kb+(int)(burst?0:pr*34.f+h*14.f*big); if(kb>255)kb=255; c=LUT[kb]; float mid=sstep(1.6f,3.8f,ln); float wm=mixf(mixf(.62f,.40f,mid),.34f,big)*sat(hh); V3 cc=mix3(c,mix3(v3(1.f,.93f,.86f),v3(1.f,.80f,.42f),big),wm); cc=mul3(cc,1+(burst?1.1f:mixf(mixf(.95f,.60f,mid),.55f,big))*hh+.22f*pr*big); h=hh; 
    float al=r->alpha/255.f; float X=sx(x),Y=sy(y),RR=r->r*camS; float bl=r->blur/4.f;
    pearl(X,Y,RR,r->vx*camS,r->vy*camS,cc,h*h*mixf(mixf(.34f,.10f,mid),.10f,big),al,bl);
    // Leuchten
    float qx=X*.25f,qy=Y*.25f,qr=(RR+bl)*.25f; float sg=fmaxf(0.8f,qr*.62f); float E=PI*(RR*.25f)*(RR*.25f)*em*al*(1+1.6f*h)/(2*PI*sg*sg); int R=(int)(sg*2.6f)+1; int xa=(int)qx-R,xb=(int)qx+R,ya=(int)qy-R,yb=(int)qy+R; if(xa<0)xa=0;if(ya<0)ya=0;if(xb>=QW)xb=QW-1;if(yb>=QH)yb=QH-1; float k2=1/(2*sg*sg);
    float gx[64]; int nx=xb-xa+1; if(nx>64) nx=64; for(int a=0;a<nx;a++){ float d=xa+a+.5f-qx; gx[a]=expf(-d*d*k2); } for(int b=ya;b<=yb;b++){ float d=b+.5f-qy,ey=expf(-d*d*k2)*E; float*p=EQ+3*((size_t)b*QW+xa); for(int a=0;a<nx;a++){ float w=ey*gx[a]; p[3*a]+=cc.r*w;p[3*a+1]+=cc.g*w;p[3*a+2]+=cc.b*w; } } }
  // Ring
  V3 rw=v3(C_RING_KALT),ra=v3(C_RING_WARM),rr=v3(C_RING_ROT); V3 rc=heat<.45f?mix3(rw,ra,heat/.45f):mix3(ra,rr,(heat-.45f)/.55f); float rI=1.25f+1.1f*heat+(0.35f+0.9f*heat)*tickP; rc=mul3(rc,rI); if(hold>0) rc=mix3(rc,v3(3.4f,2.5f,1.9f),hold*hold); float hw=2.3f+1.5f*heat;
  float rvis=1, rdraw=1; if(burst){ rdraw=sstep(2.45f,3.55f,tb); rvis=rdraw>0?1:0; rc=mul3(rw,1.25f+0.45f*(1-sstep(3.3f,4.4f,tb))); hw=2.3f; }
  float jit=burst?0:(1.6f*heat*heat+3.0f*hold);
  if(jit>0.05f) for(int i=0;i<RN;i++) ring[i]+=jit*(vnoise(i*0.35f+t*61.f,5)+vnoise(-i*0.21f+t*47.f,9))*0.6f;
  rmin=1e9;rmax=0; for(int i=0;i<RN;i++){ rmin=fminf(rmin,ring[i]);rmax=fmaxf(rmax,ring[i]); }
  if(rvis>0){ float lo=(rmin-34)*(rmin-34),hi=(rmax+22)*(rmax+22),is=1/camS; int ya=(int)sy(CY-rmax-22),yb=(int)sy(CY+rmax+22); if(ya<0)ya=0;if(yb>=H)yb=H-1; float inD=(burst?sstep(3.6f,4.5f,tb):1);
    for(int y=ya;y<=yb;y++){ float py=(y+.5f-camY-CY)*is; for(int x=0;x<W;x++){ float px=(x+.5f-camX-CX)*is; float d2=px*px+py*py; if(d2<lo||d2>hi) continue; float th=fatan2(py,px),rh=sqrtf(d2); float sl,R=ringAt(th,&sl); float ca=1/sqrtf(1+(sl/R)*(sl/R)); float d=(rh-R)*ca; if(d<-34||d>22) continue; float vis=1,tip=0; if(rdraw<1){ float a=fabsf(atan2f(px,-py))/PI; vis=sat((rdraw-a)*140.f); tip=expf(-powf((rdraw-a)*22.f,2))*(rdraw<0.995f); }
        float*p=FB+3*((size_t)y*W+x); if(d<0&&inD>0){ float k=1-0.62f*inD*expf(d/7.f); p[0]*=k;p[1]*=k;p[2]*=k; }
        // Glas-Kante aussen + Lichtsaum
        float cv=sat(.5f-(fabsf(d)-hw)*camS)*vis; float gl=(expf(-fabsf(d)/8.f)*(0.05f+0.10f*heat)+0.085f*expf(-(d-9)*(d-9)/1.3f))*vis; float tt=1+1.6f*tip; p[0]+=rc.r*gl*tt;p[1]+=rc.g*gl*tt;p[2]+=rc.b*gl*tt; if(cv>0){ p[0]+=(rc.r*tt-p[0])*cv;p[1]+=(rc.g*tt-p[1])*cv;p[2]+=(rc.b*tt-p[2])*cv; } } } }
  // Striche (60 = Countdown)
  for(int i=0;i<60;i++){ float va=1,pop=0; if(burst){ float a=fabsf((i<=30?i:60-i)/30.f); float q=(rdraw-a*0.96f)*9.f; va=sat(q); pop=va>0&&q<3?expf(-q):0; if(va<=0) continue; }
    float th=(-90.f+6.f*(i+1))*D2R,sl,R=ringAt(th,&sl); float ex=cosf(th),ey=sinf(th),nx=ex+ey*sl/R,ny=ey-ex*sl/R,l=sqrtf(nx*nx+ny*ny);nx/=l;ny/=l; int maj=(i+1)%5==0; int red=i>=50,amb=i>=36&&!red; int on=!burst&&i<lit; float age=on?t-tickT[i+1]:9; float p1=on?expf(-age/0.09f):0;
    float len=(maj?25.f:14.f)*(1+0.85f*p1+0.5f*pop),w=(maj?2.5f:1.6f)*(1+0.5f*p1); float o=17.f; V3 c; if(on){ c=red?v3(2.6f,.13f,.07f):amb?v3(1.75f,.78f,.17f):v3(1.25f,1.16f,1.0f); c=mul3(c,1+2.2f*p1+(red?0.5f*tickP:0)); if(hold>0) c=mix3(c,v3(3.2f,.5f,.25f),hold); } else c=red?v3(.215f,.016f,.020f):v3(.088f,.086f,.130f); if(pop>0) c=mix3(c,v3(1.6f,1.6f,1.8f),pop);
    float bx=CX+ex*R,by=CY+ey*R; capsule(sx(bx+nx*o),sy(by+ny*o),sx(bx+nx*(o+len)),sy(by+ny*(o+len)),w*camS,c,va); }
  // Zeiger + Achse
  V3 lume=heat<.5f?mix3(v3(C_LUME_KALT),v3(C_LUME_WARM),heat/.5f):mix3(v3(C_LUME_WARM),v3(C_LUME_ROT),(heat-.5f)/.5f); lume=mul3(lume,1+0.8f*expf(-dtc/0.12f)); if(burst) lume=mix3(v3(2.4f,.5f,.2f),v3(C_LUME_KALT),sat(tb/2.f));
  V3 env=mix3(LUT[0],LUT[(int)(255*sat(kc/30.f))],0.7f);
  if(hd.ro>0){ for(int q=0;q<2;q++){ float th=(q?hd.thB:hd.thA)*D2R; float c=cosf(th),s=sinf(th); capsule(sx(CX+c*12),sy(CY+s*12),sx(CX+c*(hd.ri+4)),sy(CY+s*(hd.ri+4)),3.2f*camS,v3(.004f,.004f,.008f),.55f); capsule(sx(CX+c*12),sy(CY+s*12),sx(CX+c*(hd.ri+4)),sy(CY+s*(hd.ri+4)),1.25f*camS,v3(.36f,.38f,.44f),.85f); }
    hand(hd.thB,hd.wB,hd.ri,hd.ro,lume,env,1); hand(hd.thA,hd.wA,hd.ri,hd.ro,lume,env,1);
    float X=sx(CX),Y=sy(CY); glow(X,Y,9,v3(-.0f,0,0));
    for(int y=(int)Y-20;y<=(int)Y+20;y++)for(int x=(int)X-20;x<=(int)X+20;x++){ float dx=x+.5f-X,dy=y+.5f-Y,d=sqrtf(dx*dx+dy*dy); float a=sat(16.5f-d); overPx(x,y,.004f,.004f,.008f,a*.75f); float o=sat(13.f-d); if(o>0){ float L=0.5f+0.5f*(-dx*.5f-dy*.75f)/(d+1e-3f); float b=0.10f+0.85f*L*L; overPx(x,y,b*.92f,b*.95f,b,o);} float in=sat(9.f-d); if(in>0) overPx(x,y,.01f,.01f,.014f,in); float je=sat(7.3f-d); if(je>0){ float nz=sqrtf(fmaxf(0,1-d*d/53.f)); float nl=sat(-dx/7.3f*.42f-dy/7.3f*.58f+nz*.7f); float sp=powf(nl,14); float pu=1+1.5f*expf(-dtc/0.14f); overPx(x,y,lume.r*(.14f+.55f*nl)*pu+sp*.8f,lume.g*(.14f+.55f*nl)*pu+sp*.8f,lume.b*(.14f+.55f*nl)*pu+sp*.8f,je); } } }
  // Funke im Treffpunkt
  if(!burst&&kc>0&&dtc<0.5f){ float ro=hd.ro,k=kc; float X=sx(CX+cosf(pk[kc]*D2R)*ro*.76f),Y=sy(CY+sinf(pk[kc]*D2R)*ro*.76f); float a=expf(-dtc/0.085f)*(1-0.0f); V3 c=mix3(LUT[(int)(255*k/30.f)],v3(1.f,.95f,.88f),.65f); float big=mixf(.75f,1.15f,k/30.f); glow(X,Y,30*big+240*dtc,mul3(c,mixf(.70f,.38f,k/30.f)*a)); star(X,Y,46*big,1.8f,(pk[kc]+45)*D2R,mul3(c,2.6f*a)); }
  // Uhrglas: Lichtreflex
  float gA=burst?sstep(3.0f,4.0f,tb):1; if(gA>0){ float is=1/camS; int ya=(int)sy(CY-rmax),yb=(int)sy(CY+20); if(ya<0)ya=0; for(int y=ya;y<yb&&y<H;y++){ float py=(y+.5f-camY-CY)*is; for(int x=40;x<W-40;x++){ float px=(x+.5f-camX-CX)*is; float d2=px*px+py*py; if(d2<rmin*rmin*.72f||d2>rmax*rmax) continue; float th=fatan2(py,px); float da=th+2.18f; if(fabsf(da)>0.95f) continue; float R=ringAt(th,0),q=sqrtf(d2)/R; float g=expf(-powf((q-.945f)/.0125f,2))*.21f; float w=cosf(da*1.65f); w=w>0?w*w:0; g*=w*gA; if(g>.0015f) addPx(x,y,g*.80f,g*.88f,g); } } }
  // Risse im Glas (wachsen vom Treffpunkt aus, kleben am Ring)
  if(!burst&&t>=tk[24]){ for(int i=0;i<nE;i++){ float*e=edges+8*i; int k=(int)e[4]; if(t<tk[k]) continue; float sp=k==30?1750.f:2300.f; float tt=t-tk[k]; float t0=e[5]/sp,t1=fmaxf(e[6]/sp,t0+1e-4f); if(tt<=t0) continue; float pr=sat((tt-t0)/(t1-t0));
      float r0=e[1]*ringAt(e[0]*D2R,0),r1=e[3]*ringAt(e[2]*D2R,0); float ax=CX+cosf(e[0]*D2R)*r0,ay=CY+sinf(e[0]*D2R)*r0,bx=CX+cosf(e[2]*D2R)*r1,by=CY+sinf(e[2]*D2R)*r1; bx=ax+(bx-ax)*pr;by=ay+(by-ay)*pr;
      float fr=expf(-(tt-t0)/0.10f); float wd=e[7]*(k==30?1.f:.95f); V3 c=mix3(v3(.86f,.90f,1.0f),v3(3.2f,2.2f,1.3f),sat(fr*.7f+hold*hold*.9f));
      capsule(sx(ax)+1.4f,sy(ay)+1.7f,sx(bx)+1.4f,sy(by)+1.7f,wd+.7f,v3(.004f,.001f,.001f),.62f*(1-.7f*hold)); capsule(sx(ax),sy(ay),sx(bx),sy(by),wd+.5f*hold,c,.92f); } }
  // Explosion: Scherben, Ringstücke
  if(burst&&tb<3.2f){ float dr=(1-expf(-1.5f*st))/1.5f; float D3=1500;
    for(int i=0;i<60;i++){ float th=(-90.f+6.f*(i+.5f))*D2R; int a0=((int)(-90+6*i)+360)%360,a1=((int)(-90+6*(i+1))+360)%360; static float R1[RN]; static int ok=0; if(!ok){ Hdr k=hd; int64_t o=IDX[(int)ceilf(tX*60)-1]; fseeko(fs,o,SEEK_SET); if(fread(&k,sizeof k,1,fs)==1) memcpy(R1,k.ring,sizeof R1); ok=1; }
      float x0=CX+cosf(a0*D2R)*R1[a0],y0=CY+sinf(a0*D2R)*R1[a0],x1=CX+cosf(a1*D2R)*R1[a1],y1=CY+sinf(a1*D2R)*R1[a1]; float mx=(x0+x1)/2,my=(y0+y1)/2; float V=1150+1150*hf(i*13+3),an=th+(hf(i*17+5)-.5f)*.5f; float z=-(hf(i*19+1)*1.5f-.45f)*900*dr; float X=mx+cosf(an)*V*dr,Y=my+sinf(an)*V*dr+260*st*st*.5f; float ro=(hf(i*23+9)-.5f)*17*dr*1.5f; float c=cosf(ro),s=sinf(ro)*1; float hx=(x1-x0)/2,hy=(y1-y0)/2; float qx=hx*c-hy*s,qy=hx*s+hy*c; float sc=D3/fmaxf(D3+z,190); X=CX+(X-CX)*sc;Y=CY+(Y-CY)*sc; float al=1-sstep(.9f,2.3f,tb); if(al<=0)continue; V3 cc=mix3(v3(3.6f,2.3f,1.5f),v3(1.5f,.10f,.05f),sat(tb/.55f)); capsule(sx(X-qx*sc),sy(Y-qy*sc),sx(X+qx*sc),sy(Y+qy*sc),3.4f*sc,cc,al); }
    for(int i=0;i<nC;i++){ Cell*c=&cells[i]; float dx=c->cx-CX,dy=c->cy-CY,d=sqrtf(dx*dx+dy*dy)+1; float V=(500+1500*d/560.f)*(0.7f+.7f*hf(i*7+1)); float z=-(260+1500*hf(i*11+2))*dr; float X=c->cx+dx/d*V*dr+(hf(i*5+3)-.5f)*240*dr,Y=c->cy+dy/d*V*dr+(hf(i*3+4)-.5f)*240*dr+320*st*st*.5f; float ax=hf(i*41+1)-.5f,ay=hf(i*43+2)-.5f,az=(hf(i*47+3)-.5f)*.8f; float al2=sqrtf(ax*ax+ay*ay+az*az)+1e-3f; ax/=al2;ay/=al2;az/=al2; float w=(2.5f+7.5f*hf(i*53+4))*dr*1.35f; float C=cosf(w),S=sinf(w),o=1-C;
      float r00=C+ax*ax*o,r01=ax*ay*o-az*S,r10=ay*ax*o+az*S,r11=C+ay*ay*o,r20=az*ax*o-ay*S,r21=az*ay*o+ax*S; float nx=ax*az*o+ay*S,ny=ay*az*o-ax*S,nz=C+az*az*o; float P[12][2]; int bad=0; float bx0=1e9,by0=1e9,bx1=-1e9,by1=-1e9; for(int k=0;k<c->n;k++){ float a=c->p[k][0]-c->cx,b=c->p[k][1]-c->cy; float x=a*r00+b*r01,y=a*r10+b*r11,zz=a*r20+b*r21; float dz=D3+z+zz; if(dz<170){bad=1;break;} float sc=D3/dz; P[k][0]=sx(CX+(X+x-CX)*sc);P[k][1]=sy(CY+(Y+y-CY)*sc); bx0=fminf(bx0,P[k][0]);bx1=fmaxf(bx1,P[k][0]);by0=fminf(by0,P[k][1]);by1=fmaxf(by1,P[k][1]); } if(bad) continue;
      float al=1-sstep(1.0f,2.2f,tb); if(al<=0) continue; float ar=0; for(int k=0;k<c->n;k++){int q=(k+1)%c->n; ar+=P[k][0]*P[q][1]-P[q][0]*P[k][1];} float sg=ar>=0?1:-1; if(fabsf(ar)<8) continue; if(nz<0){nx=-nx;ny=-ny;nz=-nz;} float gh=nx*-.30f+ny*-.42f+nz*.857f; gh=fmaxf(gh,0); float gl=powf(gh,26)*1.0f+powf(fmaxf(0,nx*.55f+ny*.2f+nz*.81f),40)*.7f; float base=.016f+.045f*(1-nz); float sa=cosf(ax*9+i),sb=sinf(ax*9+i); float ph=(w*38.f)*(i&1?1:-1); float msz=(bx1-bx0+by1-by0)*.16f+4; float mcx=.5f*(bx0+bx1),mcy=.5f*(by0+by1);
      int xa=(int)bx0-2,xb=(int)bx1+2,ya=(int)by0-2,yb=(int)by1+2; if(xa<0)xa=0;if(ya<0)ya=0;if(xb>=W)xb=W-1;if(yb>=H)yb=H-1; float N1[12],N2[12],N3[12]; for(int k=0;k<c->n;k++){int q=(k+1)%c->n; float ex=P[q][0]-P[k][0],ey=P[q][1]-P[k][1],l=sqrtf(ex*ex+ey*ey)+1e-4f; N1[k]=sg*ey/l;N2[k]=-sg*ex/l;N3[k]=-(N1[k]*P[k][0]+N2[k]*P[k][1]);}
      for(int y=ya;y<=yb;y++)for(int x=xa;x<=xb;x++){ float px=x+.5f,py=y+.5f,dm=-1e9; for(int k=0;k<c->n;k++){ float q=N1[k]*px+N2[k]*py+N3[k]; if(q>dm)dm=q; } if(dm>1) continue; float cv=sat(.5f-dm); float e=expf(-(dm+1.2f)*(dm+1.2f)/2.2f)*.62f+expf(dm/9.f)*.07f*cv; float sd=((px-mcx)*sa+(py-mcy)*sb+fmodf(ph,msz*3))/msz; float st2=expf(-sd*sd*3.2f)*.20f*(.35f+nz*.65f); float I=((base+gl*.60f+st2)*cv+e*(.60f+gl))*al; float*p=FB+3*((size_t)y*W+x); float k=1-.18f*cv*al; p[0]=p[0]*k+I*.96f;p[1]=p[1]*k+I*.94f;p[2]=p[2]*k+I*1.0f; } } }
  if(burst){ float X=sx(CX),Y=sy(CY); float a=expf(-tb/0.045f)*.80f; if(a>.01f){ for(int y=0;y<H;y++){ float dy=(y+.5f-Y)/640.f,ey=expf(-dy*dy); for(int x=0;x<W;x++){ float dx=(x+.5f-X)/560.f; float g=a*ey*expf(-dx*dx); addPx(x,y,g*1.10f,g*.72f,g*.34f); } } } float b=expf(-tb/0.22f); if(b>.01f) glow(X,Y,300,v3(.75f*b,.36f*b,.11f*b)); }
  else if(hold>0) glow(sx(CX),sy(CY),140+240*hold,v3(.20f*hold*hold,.12f*hold*hold,.04f*hold*hold));
  // Zähler (C_ZAEHLER in config.h)
  if(C_ZAEHLER){ float val; int k=kc; float ta=1; if(burst){ val=tb<1.5f?Nk[KX]:1; ta=tb<1.5f?1-sstep(0.02f,0.34f,tb):sstep(2.95f,3.75f,tb); } else if(k==0) val=1; else { float d=(t-tk[k])/fminf(.40f*Tk[k],.45f); float u=sat(d); u=1-(1-u)*(1-u)*(1-u); int a=k>1?Nk[k-1]:1; if(k<=6) u=1; val=a+(Nk[k]-a)*u; }
    int v=(int)lroundf(val); if(v<1)v=1; char s[16]; snprintf(s,16,"%d",v); int L=(int)strlen(s); float pu=burst?0:expf(-dtc/0.11f)*(kc>0); float sc=1+0.10f*pu+(hold>0?.12f*hold:0); if(burst&&tb<1.5f) sc=1.12f+1.6f*tb; float dw=0; for(int i=0;i<10;i++) dw=fmaxf(dw,G[i].adv); float gap=20;
    static float cw=-1; float tw=0; for(int nd=1;nd<=5;nd++){ // weiche Breite über die Stellenzahl
      } (void)cw; float lv=log10f(fmaxf(val,1)); float digs=1; for(int q=1;q<=5;q++) digs+=sstep(q-0.035f,q+0.035f,lv); tw=digs*dw+(digs>4.f?(digs-4.f):0)*14.f; float full=tw+gap+G[10].adv; float xl=540-full/2; float base=262; V3 col=mix3(v3(.93f,.94f,1.0f),v3(C_ZAHL_ROT),heat*(.90f+.10f*tickP)); col=mul3(col,1+.55f*pu); if(burst&&tb<1.5f) col=v3(2.2f,.9f,.45f); float xr=xl+tw; float x=xr-(L*dw+(L>4?14:0))*1.f;
    float px=540,py=base-42; for(int i=0;i<L;i++){ if(L>4&&i==L-3) x+=14; const Gl*g=&G[s[i]-'0']; float gx=x+(dw-g->adv)/2; if(ta>.004f) glyph(g,px+(gx-px)*sc,py+(base-py)*sc,sc,col,ta); x+=dw; }
    glyph(&G[10],px+(xr+gap-px)*sc,py+(base-py)*sc,sc,v3(.20f,.20f,.27f),ta); }
  // Schockwelle: verbiegt das Bild
  if(burst&&st<0.62f){ float rs=60+2500*st,A=34*expf(-st/.22f),w=75; memcpy(FB2,FB,sizeof(float)*W*H*3); for(int y=0;y<H;y++)for(int x=0;x<W;x++){ float dx=x+.5f-CX,dy=y+.5f-CY,d=sqrtf(dx*dx+dy*dy)+1e-3f,q=(d-rs)/w; if(fabsf(q)>2.6f) continue; float g=expf(-q*q); float of=A*g*-q*1.9f; float u=clampf(x-dx/d*of,0,W-1.01f),v=clampf(y-dy/d*of,0,H-1.01f); int iu=(int)u,iv=(int)v; float fu=u-iu,fv=v-iv; const float*a=FB2+3*((size_t)iv*W+iu),*b=a+3*W; float*p=FB+3*((size_t)y*W+x); float li=.16f*g*expf(-st/.25f); for(int c=0;c<3;c++) p[c]=(a[c]*(1-fu)+a[c+3]*fu)*(1-fv)+(b[c]*(1-fu)+b[c+3]*fu)*fv+li; } }
  // Bloom
  for(int y=0;y<QH;y++)for(int x=0;x<QW;x++){ float r=0,g=0,b=0; for(int j=0;j<4;j++){ const float*p=FB+3*((size_t)(4*y+j)*W+4*x); for(int i=0;i<4;i++,p+=3){ float m=fmaxf(p[0],fmaxf(p[1],p[2])); float k=m>.80f?(m-.80f)/m:0; if(m>6)k*=6/m; r+=p[0]*k;g+=p[1]*k;b+=p[2]*k; } } float*e=EQ+3*((size_t)y*QW+x); e[0]+=r*.085f;e[1]+=g*.085f;e[2]+=b*.085f; }
  blur3(EQ,B1,2); blur3(B1,B2,6); blur3(B2,B3,19);
  static uint8_t out[W*H*3]; float g1=.50f,g2=.40f,g3=.34f;
  for(size_t i=0;i<(size_t)QW*QH*3;i++) B1[i]=B1[i]*g1+B2[i]*g2+B3[i]*g3;
  uint32_t no=hs(f*2654435761u);
  for(int y=0;y<H;y++){ float v=(y+.5f)*.25f-.5f; int iv=(int)floorf(v); float fv=v-iv; int v0=iv<0?0:iv,v1=iv+1>=QH?QH-1:iv+1; const float*A=B1+3*(size_t)v0*QW,*B=B1+3*(size_t)v1*QW; static float row[QW*3+6]; for(int x=0;x<QW*3;x++) row[x]=A[x]*(1-fv)+B[x]*fv; const float*p=FB+3*(size_t)y*W; uint8_t*o=out+3*(size_t)y*W; const uint8_t*nr=NOI+(((y+(no>>8))&255)<<8);
    for(int x=0;x<W;x++){ float u=(x+.5f)*.25f-.5f; int iu=(int)floorf(u); float fu=u-iu; int u0=iu<0?0:iu,u1=iu+1>=QW?QW-1:iu+1; float r=p[3*x]+row[3*u0]*(1-fu)+row[3*u1]*fu,g=p[3*x+1]+row[3*u0+1]*(1-fu)+row[3*u1+1]*fu,b=p[3*x+2]+row[3*u0+2]*(1-fu)+row[3*u1+2]*fu;
      float m=fmaxf(r,fmaxf(g,b)); if(m>.55f){ float tm=.55f+.45f*(1-expf(-(m-.55f)/.62f)); float k=tm/m; float ds=sat((m-2.1f)/4.0f)*.70f; r*=k;g*=k;b*=k; r+=(tm-r)*ds;g+=(tm-g)*ds;b+=(tm-b)*ds; }
      int d=nr[(x+no)&255]; int R=(GAM[(int)(clampf(r,0,1)*8191.f)]+d)>>8,Gg=(GAM[(int)(clampf(g,0,1)*8191.f)]+((d*5+97)&255))>>8,Bb=(GAM[(int)(clampf(b,0,1)*8191.f)]+((d*3+41)&255))>>8; o[3*x]=R>255?255:R;o[3*x+1]=Gg>255?255:Gg;o[3*x+2]=Bb>255?255:Bb; } }
  fwrite(out,1,sizeof out,stdout);
}

int main(int argc,char**argv){
  AD=argv[1];RD=argv[2]; int f0=atoi(argv[3]),f1=atoi(argv[4]),stp=argc>5?atoi(argv[5]):1; char p[512];
  buildLUT(); for(int i=0;i<=8192;i++){ float l=i/8191.f; float s=l<=.0031308f?12.92f*l:1.055f*powf(l,1/2.4f)-.055f; GAM[i]=(uint16_t)clampf(s*255.f*256.f,0,65279); } for(int i=0;i<65536;i++) NOI[i]=(uint8_t)(hs(i*7+3)>>24);
  FB=aligned_alloc(64,sizeof(float)*W*H*3);FB2=aligned_alloc(64,sizeof(float)*W*H*3);EQ=calloc(QW*QH*3,4);B1=calloc(QW*QH*3,4);B2=calloc(QW*QH*3,4);B3=calloc(QW*QH*3,4);TMPQ=calloc(QW*QH*3,4);HA=malloc(sizeof(float)*5*W*H);
  snprintf(p,512,"%s/events.txt",RD); FILE*e=fopen(p,"r"); char ln[256]; while(fgets(ln,256,e)){ if(ln[0]=='T') sscanf(ln,"T %f %f %f %d",&tB,&tX,&tE,&FT); else if(ln[0]=='K'){ int k;float a,b,c; sscanf(ln,"K %d %f %f %f",&k,&a,&b,&c); tk[k]=a;Tk[k]=b;pk[k]=c; } else if(ln[0]=='X'){ int k,a,b,c;float q,w; sscanf(ln,"X %d %f %f %d %d %d",&k,&q,&w,&a,&b,&c); nBefore[k]=a;nCap[k]=b;Nk[k]=c; } } fclose(e);
  for(int k=1;k<=KX;k++){ tickT[2*k]=tk[k]; tickT[2*k-1]=tk[k]-Tk[k-1]*.5f; }
  snprintf(p,512,"%s/index.bin",RD); FILE*fi=fopen(p,"rb"); IDX=malloc(8*(FT+1)); if(fread(IDX,8,FT,fi)!=(size_t)FT) return 3; fclose(fi); snprintf(p,512,"%s/states.bin",RD); fs=fopen(p,"rb"); rec=malloc(sizeof(Rec)*(C_ZIEL+4));
  snprintf(p,512,"%s/font.bin",AD); FILE*ff=fopen(p,"rb"); if(fread(&nG,4,1,ff)!=1)return 3; for(int i=0;i<nG;i++){ if(fread(&G[i],4,6,ff)!=6)return 3; G[i].a=malloc(G[i].w*G[i].h); if(fread(G[i].a,1,G[i].w*G[i].h,ff)==0)return 3; } fclose(ff);
  snprintf(p,512,"%s/glass.bin",AD); FILE*fg=fopen(p,"rb"); if(fread(&nC,4,1,fg)!=1||fread(&nE,4,1,fg)!=1)return 3; cells=calloc(nC,sizeof(Cell)); for(int i=0;i<nC;i++){ if(fread(&cells[i].n,4,1,fg)!=1)return 3; if(fread(cells[i].p,8,cells[i].n,fg)!=(size_t)cells[i].n)return 3; float a=0,b=0; for(int k=0;k<cells[i].n;k++){a+=cells[i].p[k][0];b+=cells[i].p[k][1];} cells[i].cx=a/cells[i].n;cells[i].cy=b/cells[i].n; } edges=malloc(32*nE); if(fread(edges,32,nE,fg)!=(size_t)nE)return 3; if(fread(RF,4,RN,fg)!=RN)return 3; fclose(fg);
  if(f1>FT)f1=FT; for(int f=f0;f<f1;f+=stp) renderFrame(f); return 0;
}
