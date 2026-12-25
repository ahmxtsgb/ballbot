// "Zeitbombe" – Perlen-Physik: 2 gegenläufige Uhrzeiger, Perlen teilen sich bei jedem Treffen
// Aufruf über ../build.sh ; ./sim <seed> <outdir> ; Werte stehen in config.h
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#include <stdint.h>
#include "config.h"

#define FPS 60
#define SUB 10
#define MAXN C_ZIEL
#define RN 360
#define KX 30
#define PI 3.14159265358979f
#define D2R (PI/180.f)

static const float CX=540.f, CY=985.f, R0=430.f, AMAX=482.f, BMAX=640.f;
static const float DELTA=137.5f, SNAP=0.5f, PSI1=215.f, T1=C_T1*C_LANG, TV0=C_ABSTAND_START*C_LANG, TV1=C_ABSTAND_ENDE*C_LANG;
static const float HOLD=0.64f, OUTRO=4.60f;
static const float DT=1.f/(FPS*SUB);

typedef struct {float x,y; int16_t vx,vy; float r; uint8_t kb,heat,press,alpha; uint8_t blur,pad[3];} Rec;
typedef struct {int32_t frame,n; float t,thA,wA,thB,wB,ri,ro,s,hold,burst; float ring[RN];} Hdr;

static float X[MAXN],Y[MAXN],QX[MAXN],QY[MAXN],VX[MAXN],VY[MAXN],R[MAXN],RT[MAXN],KB[MAXN],HEAT[MAXN],PR[MAXN],HITT[MAXN],GRT[MAXN];
static float Z[MAXN],VZ[MAXN],TF[MAXN],TW[MAXN],KB0[MAXN];
static int CAP[MAXN]; static int N=0;
static float Rr[RN],Rv[RN],Rb[RN],Pp[RN],Ps[RN];
static double tk[KX+3], psi[KX+3], Tk[KX+3];
static int Nk[KX+1]=C_PERLEN;
static float grow=0;

static uint64_t rs=88172645463325252ULL;
static inline float rnd(void){ rs^=rs<<13; rs^=rs>>7; rs^=rs<<17; return (float)((rs>>11)*(1.0/9007199254740992.0)); }
static inline float rnds(void){ return rnd()*2.f-1.f; }
static inline float clampf(float v,float a,float b){ return v<a?a:(v>b?b:v); }
static inline float sstep(float a,float b,float x){ float t=clampf((x-a)/(b-a),0,1); return t*t*(3-2*t); }
static inline float wrap180(float d){ d=fmodf(d+180.f,360.f); if(d<0)d+=360.f; return d-180.f; }

static double Eu(double u){ return u+SNAP*sin(2*M_PI*u)/(2*M_PI); }
static double dEu(double u){ return 1+SNAP*cos(2*M_PI*u); }

static int kAt(double t){ int k=0; while(k<KX && t>=tk[k+1]) k++; return k; }
static void hands(double t,double*a,double*wa,double*b,double*wb,double*gapClose,double*gapOpen,int*kk){
  int k=kAt(t); double u=(t-tk[k])/Tk[k]; double e=Eu(u),d=dEu(u)/Tk[k];
  *a=psi[k]+(360-DELTA)*e; *wa=(360-DELTA)*d; *b=psi[k]-DELTA*e; *wb=-DELTA*d;
  *gapClose=360*(1-e); *gapOpen=360*e; *kk=k;
}
static float radNew(float n){ return 24.f*powf(n,-0.163f); }

static float baseR(float th,float s,float inhale){
  float a=R0+(AMAX-R0)*powf(s,0.8f), b=R0+(BMAX-R0)*s, n=2.f+0.42f*s;
  float c=fabsf(cosf(th))/a, q=fabsf(sinf(th))/b;
  return powf(powf(c,n)+powf(q,n)+1e-20f,-1.f/n)*(1.f-0.028f*inhale);
}
static inline float ringAt(float thDeg,float*slope){
  float f=thDeg; f=fmodf(f,360.f); if(f<0)f+=360.f; int i=(int)f; float w=f-i; int j=(i+1)%RN; i%=RN;
  if(slope)*slope=(Rr[j]-Rr[i])/D2R; return Rr[i]*(1-w)+Rr[j]*w;
}

// ---- Gitter
#define CELL 13.f
#define GW 92
#define GH 128
static int cellStart[GW*GH+1], cellItem[MAXN], cellOf[MAXN];
static float gx0,gy0;
static void buildGrid(void){ if(N<=48){ for(int i=0;i<N;i++) cellOf[i]=0; return; }
  gx0=CX-GW*CELL/2; gy0=CY-GH*CELL/2; memset(cellStart,0,sizeof cellStart);
  for(int i=0;i<N;i++){ int cx=(int)clampf((X[i]-gx0)/CELL,0,GW-1),cy=(int)clampf((Y[i]-gy0)/CELL,0,GH-1); cellOf[i]=cy*GW+cx; cellStart[cellOf[i]+1]++; }
  for(int c=0;c<GW*GH;c++) cellStart[c+1]+=cellStart[c];
  static int pos[GW*GH]; memcpy(pos,cellStart,sizeof pos);
  for(int i=0;i<N;i++) cellItem[pos[cellOf[i]]++]=i;
}

static FILE*fe; static double curT; static int logBudget=0;
static uint64_t rl=1234567; static float HC[MAXN]; static inline float rndl(void){ rl^=rl<<13; rl^=rl>>7; rl^=rl<<17; return (float)((rl>>11)*(1.0/9007199254740992.0)); }
static void logHit(int i,float sp,char kind){ if(curT-HITT[i]<0.09) return; HITT[i]=(float)curT; if(N>260 && rndl()>260.f/N) return; if(logBudget<=0) return; logBudget--; fprintf(fe,"C %.4f %c %.1f %.1f %.0f %.2f\n",curT,kind,X[i],Y[i],sp,R[i]); }

static inline void pairFix(int i,int j,float maxc){ float dx=X[j]-X[i],dy=Y[j]-Y[i],s=R[i]+R[j],d2=dx*dx+dy*dy; if(d2>=s*s) return; float d=sqrtf(d2); if(d<1e-3f){dx=1;dy=0;d=1;} float ov=s-d,corr=ov*0.9f; if(corr>maxc)corr=maxc; float wi=1.f/(R[i]*R[i]),wj=1.f/(R[j]*R[j]),w=corr/((wi+wj)*d); X[i]-=dx*w*wi;Y[i]-=dy*w*wi;X[j]+=dx*w*wj;Y[j]+=dy*w*wj; float p=ov/s; PR[i]+=p*.10f;PR[j]+=p*.10f; float rv=((VX[i]-VX[j])*dx+(VY[i]-VY[j])*dy)/d; if(rv>150.f) logHit(i,rv,'b'); }
static void solvePairs(void){
  if(N<=48){ float mc=900.f*DT; for(int i=0;i<N;i++) for(int j=i+1;j<N;j++) pairFix(i,j,mc); return; }
  float maxc=(N<200?900.f:420.f)*DT;
  for(int i=0;i<N;i++){
    float ri=R[i]; int cr=(int)ceilf(2*ri/CELL);
    int cx=cellOf[i]%GW, cy=cellOf[i]/GW;
    int x0=cx-cr<0?0:cx-cr,x1=cx+cr>=GW?GW-1:cx+cr,y0=cy-cr<0?0:cy-cr,y1=cy+cr>=GH?GH-1:cy+cr;
    float xi=X[i],yi=Y[i];
    for(int yy=y0;yy<=y1;yy++) for(int c=cellStart[yy*GW+x0];c<cellStart[yy*GW+x1+1];c++){
      int j=cellItem[c]; if(j==i) continue; float rj=R[j]; if(rj>ri||(rj==ri&&j>i)) continue;
      float dx=X[j]-xi,dy=Y[j]-yi,s=ri+rj,d2=dx*dx+dy*dy; if(d2>=s*s) continue;
      float d=sqrtf(d2); if(d<1e-3f){ dx=rnds();dy=rnds();d=sqrtf(dx*dx+dy*dy)+1e-3f; }
      float ov=s-d; float corr=ov*0.9f; if(corr>maxc) corr=maxc;
      float wi=1.f/(ri*ri),wj=1.f/(rj*rj),w=corr/((wi+wj)*d);
      xi-=dx*w*wi; yi-=dy*w*wi; X[j]+=dx*w*wj; Y[j]+=dy*w*wj;
      float p=ov/s; PR[i]+=p*0.10f; PR[j]+=p*0.10f;
      if(N<900){ float rv=((VX[i]-VX[j])*dx+(VY[i]-VY[j])*dy)/d; if(rv>150.f) logHit(i,rv,'b'); }
    }
    X[i]=xi;Y[i]=yi;
  }
}

static void solveHand(float thDeg,float ri,float ro,int kNext){
  float c=cosf(thDeg*D2R),s=sinf(thDeg*D2R),uw=ri+0.80f*(ro-ri),W=17.f;
  for(int i=0;i<N;i++){
    if(CAP[i]) continue;
    float dx=X[i]-CX,dy=Y[i]-CY,u=dx*c+dy*s; float r=R[i]; if(u<ri-r||u>ro+r) continue;
    float v=-dx*s+dy*c; float av=fabsf(v); if(av>W+r) continue; float sg=v>=0?1.f:-1.f;
    if(u<ri||u>ro){ float we=u<ri?1.5f:4.f; float du=u<ri?ri-u:u-ro, dv=av-we; if(dv<0)dv=0; float d=sqrtf(du*du+dv*dv); if(d>=r) continue;
      float pen=r-d; float nu=(u<ri?-du:du), nv=sg*dv; float l=sqrtf(nu*nu+nv*nv)+1e-4f; u+=nu/l*pen; v+=nv/l*pen; }
    else { float w=u<uw?1.5f+(W-1.5f)*(u-ri)/(uw-ri):W-(W-4.f)*(u-uw)/(ro-uw); float pen=w+r-av; if(pen<=0) continue;
      if(N<900){ if(curT-HC[i]>0.07) logHit(i,400.f,'h'); HC[i]=(float)curT; } v+=sg*pen; }
    X[i]=CX+u*c-v*s; Y[i]=CY+u*s+v*c;
  }
}

static void solveRing(float rmin){
  float lim=rmin-30.f;
  for(int i=0;i<N;i++){
    float dx=X[i]-CX,dy=Y[i]-CY,d2=dx*dx+dy*dy; if(d2<lim*lim) continue;
    float d=sqrtf(d2),th=atan2f(dy,dx)/D2R,sl,rr=ringAt(th,&sl); float ca=1.f/sqrtf(1+(sl/rr)*(sl/rr));
    float pen=(d-rr)*ca+R[i]+2.5f; if(pen<=0) continue;
    float ex=dx/d,ey=dy/d,tx=-ey,ty=ex; float nx=ex-tx*sl/rr,ny=ey-ty*sl/rr; float l=sqrtf(nx*nx+ny*ny); nx/=l;ny/=l;
    X[i]-=nx*pen; Y[i]-=ny*pen;
    int k=((int)floorf(th+360.5f))%360; Pp[k]+=pen*R[i]; PR[i]+=0.02f*pen/R[i];
    if(N<900){ float rv=VX[i]*nx+VY[i]*ny; if(rv>160.f) logHit(i,rv,'r'); }
  }
  // Achse in der Mitte
  for(int i=0;i<N;i++){ float dx=X[i]-CX,dy=Y[i]-CY,d2=dx*dx+dy*dy,m=13.f+R[i]; if(d2<m*m){ float d=sqrtf(d2)+1e-3f; X[i]+=dx/d*(m-d); Y[i]+=dy/d*(m-d);} }
}

static void ringStep(float inhale){
  float tot=0; for(int i=0;i<N;i++) tot+=PI*R[i]*R[i];
  float A0=PI*R0*R0,AM=1031000.f; float need=tot/0.93f; float st=clampf((need-A0*0.60f)/(AM-A0*0.60f),0,1);
  grow+=(st-grow)*DT/0.55f;
  static float lg=-1,li=-1; if(grow!=lg||inhale!=li){ for(int i=0;i<RN;i++) Rb[i]=baseR(i*D2R,grow,inhale); lg=grow;li=inhale; }
  // Druck glätten
  static float tmp[RN],ke[25],kw=0; if(kw==0) for(int k=-12;k<=12;k++){ ke[k+12]=expf(-k*k/(2*5.f*5.f)); kw+=ke[k+12]; }
  memset(tmp,0,sizeof tmp); for(int i=0;i<RN;i++) if(Pp[i]!=0) for(int k=-12;k<=12;k++) tmp[(i+k+RN)%RN]+=ke[k+12]*Pp[i]/kw;
  for(int i=0;i<RN;i++){ Ps[i]+=(tmp[i]-Ps[i])*DT/0.035f; Pp[i]=0; }
  float ks=(2*PI*2.7f)*(2*PI*2.7f), cd=2*0.20f*sqrtf(ks), ten=160000.f;
  static float acc[RN];
  for(int i=0;i<RN;i++){ float l=Rr[(i+1)%RN]-Rb[(i+1)%RN]+Rr[(i+RN-1)%RN]-Rb[(i+RN-1)%RN]-2*(Rr[i]-Rb[i]); float lv=Rv[(i+1)%RN]+Rv[(i+RN-1)%RN]-2*Rv[i];
    float push=clampf(Ps[i]*0.55f,0,44.f)*ks; acc[i]=-ks*(Rr[i]-Rb[i])-cd*Rv[i]+ten*l+60.f*lv+push; }
  for(int i=0;i<RN;i++){ Rv[i]+=acc[i]*DT; Rr[i]+=Rv[i]*DT; float o=Rr[i]-Rb[i]; if(o>62.f){Rr[i]=Rb[i]+62.f; if(Rv[i]>0)Rv[i]*=0.5f;} if(o<-34.f){Rr[i]=Rb[i]-34.f; if(Rv[i]<0)Rv[i]*=0.5f;} }
}

static int cmpf(const void*a,const void*b){ float x=*(const float*)a,y=*(const float*)b; return (x>y)-(x<y); }

static void crossing(int k){
  static int idx[MAXN]; int c=0; for(int i=0;i<N;i++) if(CAP[i]) idx[c++]=i;
  int need=Nk[k]-N; float pk=(float)(psi[k]); float ex=cosf(pk*D2R),ey=sinf(pk*D2R),tx=-ey,ty=ex; int n0=N;
  float ro=0.975f*R0+38.f*grow;
  if(c==0){ // Sicherheitsnetz: nimm die nächsten Perlen
    float best=1e9f;int b=0; for(int i=0;i<N;i++){ float dx=X[i]-(CX+ex*ro*.85f),dy=Y[i]-(CY+ey*ro*.85f); float d=dx*dx+dy*dy; if(d<best){best=d;b=i;} } idx[c++]=b; CAP[b]=k; }
  // mischen
  for(int i=c-1;i>0;i--){ int j=(int)(rnd()*(i+1)); int t=idx[i];idx[i]=idx[j];idx[j]=t; }
  float rn=radNew((float)Nk[k]); int made=0; static int fam[MAXN]; int fn=0;
  int per=c?need/c:0, rest=c?need-per*c:0;
  for(int q=0;q<c;q++){
    int i=idx[q]; int kids=per+(q<rest?1:0); if(N+kids>MAXN) kids=MAXN-N; fam[fn++]=i;
    if(kids>0){ RT[i]=rn*(k>=5?0.86f+0.28f*rnd():1.f); R[i]=RT[i]*0.72f; KB[i]=(float)k; HEAT[i]=1.f; GRT[i]=(float)curT; }
    else HEAT[i]=fmaxf(HEAT[i],0.45f);
    for(int m=0;m<kids;m++){ int j=N++; float a=rnd()*2*PI,rr=rn*0.45f; X[j]=X[i]+cosf(a)*rr; Y[j]=Y[i]+sinf(a)*rr; QX[j]=X[j];QY[j]=Y[j]; RT[j]=rn*(k>=5?0.86f+0.28f*rnd():1.f);R[j]=RT[j]*0.72f;KB[j]=(float)k;HEAT[j]=1.f;PR[j]=0;CAP[j]=k;HITT[j]=(float)curT;GRT[j]=(float)curT; VX[j]=VX[i];VY[j]=VY[i]; fam[fn++]=j; made++; }
  }
  // Abschuss: frühe Runden gezielt quer durch den Ring, später breiter Stoß nach innen
  float drag=2.2f;
  if(k<=9){
    float f=k<=6?1.f:1.f-(k-6)*0.17f;
    for(int q=0;q<fn;q++){ int i=fam[q]; float al; if(k<=5){ int side=fn<=2?q:(rnd()<0.55f); al=side?193.f+46.f*rnd():138.f+30.f*rnd(); } else al=95.f+190.f*((q+0.5f)/fn)+rnds()*10.f;
      float rad=R0*(k<=5?0.56f+0.32f*rnd():0.50f+0.36f*rnd()); float ta=(pk+al)*D2R; float gx=CX+cosf(ta)*rad,gy=CY+sinf(ta)*rad;
      VX[i]=drag*(gx-X[i])*1.12f*f+rnds()*40; VY[i]=drag*(gy-Y[i])*1.12f*f+rnds()*40; }
  } else {
    float J=980.f-24.f*(k-10); if(J<330)J=330;
    for(int q=0;q<fn;q++){ int i=fam[q]; float dx=X[i]-CX,dy=Y[i]-CY; float lat=(dx*tx+dy*ty); float dep=(dx*ex+dy*ey)/ro; float jj=J*(0.35f+0.75f*dep)*(0.75f+0.5f*rnd());
      VX[i]=-ex*jj+tx*lat*2.6f+rnds()*90; VY[i]=-ey*jj+ty*lat*2.6f+rnds()*90; }
  }
  float J=clampf(130.f+260.f*sqrtf((float)c/600.f),130.f,430.f);
  for(int i=0;i<RN;i++){ float d=wrap180(i-pk)/13.f; Rv[i]+=J*expf(-d*d); }
  fprintf(fe,"X %d %.5f %.3f %d %d %d %.3f %.2f\n",k,tk[k],fmod(pk+3600.,360.),n0,c,N,grow,rn);
}

static void substep(double t);
#define SNAPF(OP) OP(X)OP(Y)OP(QX)OP(QY)OP(VX)OP(VY)OP(R)OP(RT)OP(KB)OP(HEAT)OP(PR)OP(HITT)OP(GRT)OP(CAP)OP(HC)
static uint64_t searchLaunch(int k,double th){
  enum{C=256}; static float buf[16][C]; int n0=N; float r0[RN],r1[RN],r2[RN],r3[RN],g0=grow; uint64_t rs0=rs; FILE*fk=fe; static FILE*nul=0; if(!nul)nul=fopen("/dev/null","w");
  #define SV(A) memcpy(buf[bi++],A,sizeof(float)*C);
  #define RS(A) memcpy(A,buf[bi++],sizeof(float)*C);
  int bi=0; SNAPF(SV) memcpy(r0,Rr,sizeof r0);memcpy(r1,Rv,sizeof r1);memcpy(r2,Ps,sizeof r2);memcpy(r3,Pp,sizeof r3);
  uint64_t best=rs0; int bestMiss=1<<30; fe=nul; int tries=0;
  for(int a=0;a<(k<=3?4000:2500);a++){ tries++; rs=rs0+(uint64_t)a*0x9E3779B97F4A7C15ULL; if(!rs)rs=1; uint64_t use=rs; crossing(k); double t=th; int hops=0; do{ substep(t); ringStep(0); t+=DT; hops++; }while(t<tk[k+1]&&hops<2000);
    int miss=0; for(int i=0;i<N;i++) if(CAP[i]!=k+1) miss++; if(miss<bestMiss){bestMiss=miss;best=use;}
    bi=0; N=n0; SNAPF(RS) memcpy(Rr,r0,sizeof r0);memcpy(Rv,r1,sizeof r1);memcpy(Ps,r2,sizeof r2);memcpy(Pp,r3,sizeof r3); grow=g0; if(bestMiss==0||(k==5&&bestMiss<=2&&a>400))break; }
  fe=fk; fprintf(stderr,"Suche k%d: %d Versuche, verpasst %d\n",k,tries,bestMiss); return best; }

static void substep(double t){
  curT=t; double a,wa,b,wb,gc,go; int k; hands(t,&a,&wa,&b,&wb,&gc,&go,&k);
  float ri=0.40f*R0, ro=0.975f*R0+38.f*grow;
  float cdrag=N<60?2.2f:(2.2f+1.5f*sstep(300,5000,(float)N)); float dmp=expf(-cdrag*DT);
  float vmax=N<200?2600.f:2000.f;
  for(int i=0;i<N;i++){ VX[i]*=dmp;VY[i]*=dmp; QX[i]=X[i];QY[i]=Y[i]; X[i]+=VX[i]*DT;Y[i]+=VY[i]*DT; PR[i]*=0.93f; float g=1-expf(-DT/0.06f); R[i]+=(RT[i]-R[i])*g; HEAT[i]*=expf(-DT/(N<300?0.42f:0.26f)); }
  buildGrid(); solvePairs();
  // Einfangen kurz vor dem Treffen / freigeben danach
  float G=N<120?26.f:30.f; if(k<KX && gc<G){ float pn=(float)psi[k+1]; float lo=-(360-DELTA)*(float)(gc/360)-1.5f, hi=DELTA*(float)(gc/360)+1.5f;
    for(int i=0;i<N;i++) if(!CAP[i]){ float dx=X[i]-CX,dy=Y[i]-CY; float d=sqrtf(dx*dx+dy*dy); if(d<ri-R[i]) continue; float rel=wrap180(atan2f(dy,dx)/D2R-pn); if(rel>lo&&rel<hi) CAP[i]=k+1; } }
  // Eingeklemmte Perlen bleiben sichtbar ZWISCHEN den Zeigern, bis diese sich treffen
  if(k<KX && gc<G && N<=700){ float st=N<=70?0.30f:0.30f*(1-(N-70)/630.f)*0.6f; float pn=(float)psi[k+1]; float lo=-(360-DELTA)*(float)(gc/360),hi=DELTA*(float)(gc/360);
    for(int i=0;i<N;i++) if(CAP[i]==k+1){ float dx=X[i]-CX,dy=Y[i]-CY,d=sqrtf(dx*dx+dy*dy)+1e-3f; float rel=wrap180(atan2f(dy,dx)/D2R-pn); float m=(R[i]+9.f)/d/D2R; float a=lo+m,b=hi-m; float tg=a<b?clampf(rel,a,b):0.5f*(lo+hi); float nr=rel+(tg-rel)*st; float th=(pn+nr)*D2R; X[i]=CX+cosf(th)*d; Y[i]=CY+sinf(th)*d; } }
  if(k>=1 && go>34.f && go<200.f) for(int i=0;i<N;i++) if(CAP[i]&&CAP[i]<=k) CAP[i]=0;
  solveHand((float)a,ri,ro,k+1); solveHand((float)b,ri,ro,k+1);
  float rmin=1e9f; for(int i=0;i<RN;i++) if(Rr[i]<rmin) rmin=Rr[i];
  solveRing(rmin);
  for(int i=0;i<N;i++){ float vx=(X[i]-QX[i])/DT,vy=(Y[i]-QY[i])/DT; float v2=vx*vx+vy*vy; if(v2>vmax*vmax){ float f=vmax/sqrtf(v2); vx*=f;vy*=f; } VX[i]=vx;VY[i]=vy; }
}

int main(int argc,char**argv){
  int seed=argc>1?atoi(argv[1]):1; const char*od=argc>2?argv[2]:"."; rs^=(uint64_t)seed*0x9E3779B97F4A7C15ULL; for(int i=0;i<20;i++)rnd();
  char p[512]; snprintf(p,512,"%s/states.bin",od); FILE*fs=fopen(p,"wb"); snprintf(p,512,"%s/index.bin",od); FILE*fi=fopen(p,"wb"); snprintf(p,512,"%s/events.txt",od); fe=fopen(p,"w");
  for(int k=0;k<=KX+1;k++){ double q=pow(fmin(k,29)/29.0,1.1); Tk[k]=TV0+(TV1-TV0)*q; }
  tk[1]=T1; tk[0]=T1-Tk[0]; for(int k=2;k<=KX;k++) tk[k]=tk[k-1]+Tk[k-1]; tk[KX+1]=1e9; tk[KX+2]=1e9;
  psi[1]=PSI1; psi[0]=PSI1+DELTA; for(int k=2;k<=KX+1;k++) psi[k]=psi[k-1]-DELTA;
  double tB=tk[KX], tX=tB+HOLD, tE=tX+OUTRO; int F=(int)lround(tE*FPS); tE=(double)F/FPS;
  N=1; float pa=120.f*D2R; float SX=CX+cosf(pa)*0.62f*R0, SY=CY+sinf(pa)*0.62f*R0; X[0]=SX;Y[0]=SY;R[0]=RT[0]=24;KB[0]=0;
  for(int i=0;i<RN;i++){Rr[i]=Rb[i]=R0;}
  Rec*rec=malloc(sizeof(Rec)*(MAXN+4)); int64_t off=0; double th=0; double acc=0; int nextK=1; int exploded=0; double a0,wa0,b0,wb0,gc,go;int kk;
  hands(0,&a0,&wa0,&b0,&wb0,&gc,&go,&kk); double aX=0,waX=0,bX=0,wbX=0,aE=0,bE=0;
  fprintf(fe,"T %.5f %.5f %.5f %d\n",tB,tX,tE,F);
  for(int k=0;k<=KX;k++) fprintf(fe,"K %d %.5f %.5f %.3f\n",k,tk[k],Tk[k],fmod(psi[k]+3600,360));
  float hold=0; int seedI=-1; static float ox[MAXN],oy[MAXN];
  for(int f=0;f<F;f++){
    double t=(double)f/FPS; Hdr h; memset(&h,0,sizeof h); h.frame=f; h.t=(float)t; int n=0;
    if(t<tX){
      double a,wa,b,wb; hands(th,&a,&wa,&b,&wb,&gc,&go,&kk); double ts=t<tB?1:0.05+0.95*pow(1-fmin(1,(t-tB)/0.16),3);
      h.thA=(float)a;h.wA=(float)(wa*ts);h.thB=(float)b;h.wB=(float)(wb*ts);h.ri=0.40f*R0;h.ro=0.975f*R0+38.f*grow;h.s=grow;h.hold=hold; h.burst=0; memcpy(h.ring,Rr,sizeof Rr);
      float fr=(float)acc;
      for(int i=0;i<N;i++){ Rec*r=&rec[n++]; memset(r,0,sizeof*r); r->x=X[i]+VX[i]*DT*fr*(ts<1?1:0); r->y=Y[i]+VY[i]*DT*fr*(ts<1?1:0); float vx=VX[i]*ts,vy=VY[i]*ts; r->vx=(int16_t)clampf(vx,-32000,32000); r->vy=(int16_t)clampf(vy,-32000,32000); r->r=R[i]; r->kb=(uint8_t)(KB[i]/KX*255); r->heat=(uint8_t)(clampf(HEAT[i],0,1)*255); r->press=(uint8_t)(clampf(PR[i]*1.6f,0,1)*255); r->alpha=255; }
      // vorwärts
      acc+=SUB*ts; logBudget=3; hold=t<tB?0:sstep(0,1,(float)((t-tB)/HOLD));
      while(acc>=1){ acc-=1; double tn=th+DT; if(nextK<=KX && tn>=tk[nextK]){ curT=tk[nextK]; if(nextK<=5) rs=searchLaunch(nextK,tn); crossing(nextK); nextK++; } th=tn; substep(th); ringStep(hold); }
      if(N<900) logBudget=3;
    } else {
      double tb=t-tX;
      if(!exploded){ exploded=1; double wa,wb; hands(th,&aX,&wa,&bX,&wb,&gc,&go,&kk); waX=560; wbX=-400; aE=a0; while(aE<aX+(waX+wa0)*0.36*OUTRO) aE+=360; bE=b0; while(bE>bX+(wbX+wb0)*0.36*OUTRO) bE-=360;
        float bd=1e9f;
        for(int i=0;i<N;i++){ float dx=X[i]-CX,dy=Y[i]-CY,d=sqrtf(dx*dx+dy*dy)+1e-3f; float q=d/480.f; float V=2350.f*(0.16f+0.95f*q)*(0.62f+0.76f*rnd()); float an=atan2f(dy,dx)+rnds()*0.16f; VX[i]=cosf(an)*V+rnds()*140;VY[i]=sinf(an)*V+rnds()*140; Z[i]=rnds()*20; float zr=rnds(); VZ[i]=zr*fabsf(zr)*2300.f; TF[i]=1.15f+1.55f*rnd(); TW[i]=rnd()*6.283f; KB0[i]=KB[i]; ox[i]=X[i];oy[i]=Y[i];
          float s=(X[i]-(CX+34))*(X[i]-(CX+34))+(Y[i]-(CY-78))*(Y[i]-(CY-78)); if(s<bd){bd=s;seedI=i;} }
        VX[seedI]=18;VY[seedI]=-14;VZ[seedI]=0;Z[seedI]=0; ox[seedI]=X[seedI];oy[seedI]=Y[seedI]; fprintf(fe,"S %.1f %.1f\n",X[seedI],Y[seedI]); }
      double D=OUTRO,u=fmin(1,tb/D),u2=u*u,u3=u2*u; // Hermite für die Zeiger -> exakt Startzustand
      h.thA=(float)((2*u3-3*u2+1)*aX+(u3-2*u2+u)*D*waX+(-2*u3+3*u2)*aE+(u3-u2)*D*wa0);
      h.thB=(float)((2*u3-3*u2+1)*bX+(u3-2*u2+u)*D*wbX+(-2*u3+3*u2)*bE+(u3-u2)*D*wb0);
      h.wA=(float)(((6*u2-6*u)*aX+(3*u2-4*u+1)*D*waX+(-6*u2+6*u)*aE+(3*u2-2*u)*D*wa0)/D);
      h.wB=(float)(((6*u2-6*u)*bX+(3*u2-4*u+1)*D*wbX+(-6*u2+6*u)*bE+(3*u2-2*u)*D*wb0)/D);
      h.ri=0.40f*R0; float back=sstep(0.6f,2.6f,(float)tb); h.ro=0.975f*R0+38.f*grow*(1-back); h.s=0; h.hold=1; h.burst=(float)tb; for(int i=0;i<RN;i++) h.ring[i]=R0;
      float ts=0.16f+0.84f*sstep(0.12f,0.95f,(float)tb); float D3=1500.f;
      for(int i=0;i<N;i++){
        float al=1-sstep(TF[i],TF[i]+0.95f,(float)tb); if(i==seedI) al=1; if(al<=0.003f) continue;
        float x=X[i],y=Y[i],rr=RT[i],sc=1,bl=0; float kb=KB0[i]*(1-0.80f*sstep(0.45f,2.5f,(float)tb)); float ht=0;
        if(i==seedI){ float m=sstep(OUTRO-1.45f,OUTRO-0.12f,(float)tb); m=m*m*(3-2*m)*0.4f+m*0.6f; x=X[i]+(SX-X[i])*m; y=Y[i]+(SY-Y[i])*m; rr=RT[i]+(24-RT[i])*sstep(0.9f,OUTRO-0.35f,(float)tb); kb=KB0[i]*(1-sstep(0.7f,OUTRO-0.6f,(float)tb)); ht=0.35f*(1-sstep(0.2f,OUTRO-0.4f,(float)tb)); }
        else { float zz=D3+Z[i]; if(zz<D3*0.13f) continue; sc=D3/zz; x=CX+(X[i]-CX)*sc; y=CY+(Y[i]-CY)*sc; rr*=sc; bl=fabsf(sc-1)*7.5f; if(sc>1) bl*=1.0f+0.5f*sc; float tw=sinf(TW[i]+(float)tb*(7+5*fabsf(sinf(TW[i]*3)))); ht=tw>0?powf(tw,10)*0.85f*sstep(0.7f,1.3f,(float)tb):0; ht=fmaxf(ht,0.62f*(1-sstep(0,0.45f,(float)tb))); }
        if(x<-120||x>1200||y<-120||y>2040) continue;
        Rec*r=&rec[n++]; memset(r,0,sizeof*r); r->x=x;r->y=y;r->r=rr; float vx=VX[i]*sc*ts,vy=VY[i]*sc*ts; if(i==seedI)vx=vy=0; r->vx=(int16_t)clampf(vx,-32000,32000); r->vy=(int16_t)clampf(vy,-32000,32000); r->kb=(uint8_t)clampf(kb/KX*255,0,255); r->heat=(uint8_t)(clampf(ht,0,1)*255); r->alpha=(uint8_t)(al*255); r->blur=(uint8_t)clampf(bl*4,0,255);
      }
      for(int q=0;q<4;q++){ float d=ts/(FPS*4.f), dm=expf(-1.95f*d), g=520.f*sstep(0.35f,1.2f,(float)tb); for(int i=0;i<N;i++){ if(i==seedI){ float s=1-sstep(0.5f,2.6f,(float)tb); X[i]+=VX[i]*d*s; Y[i]+=VY[i]*d*s; continue; } VX[i]*=dm;VY[i]*=dm;VZ[i]*=dm; VY[i]+=g*d; X[i]+=VX[i]*d;Y[i]+=VY[i]*d;Z[i]+=VZ[i]*d; } }
    }
    h.n=n; fwrite(&off,8,1,fi); fwrite(&h,sizeof h,1,fs); fwrite(rec,sizeof(Rec),n,fs); off+=sizeof h+(int64_t)n*sizeof(Rec);
    if(f%300==0||f==F-1) fprintf(stderr,"f %d t %.2f N %d grow %.3f\n",f,t,N,grow);
  }
  fclose(fs);fclose(fi);fclose(fe); fprintf(stderr,"frames %d dauer %.3f tB %.3f tX %.3f\n",F,tE,tB,tX); return 0;
}
