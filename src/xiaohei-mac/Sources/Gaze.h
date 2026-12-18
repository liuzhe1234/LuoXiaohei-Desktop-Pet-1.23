#pragma once
#include "Routine.h"
#include "Landing.h"
#include <math.h>
#include <stdint.h>
#include <string.h>

// The little teal muzzle straddles the old nose, chin and lifted-paw
// click targets. Hover uses a separate, fixed ellipse so the moving head
// cannot make its own pointer leave and re-enter the gesture.
typedef struct {
    double x, y, since;
    int waiting, used, side;
} XHSnout;
static inline int xhEyeBridge(double x,double y) {
    return fabs(x-102)<=12 && y>=109 && y<125;
}
static inline int xhAtSnout(double x,double y) {
    return hypot((x-100)/19., (y-143)/18.)<=1;
}
static inline int xhSnoutVisit(XHSnout *v,double x,double y,double speed,double t,int active) {
    if(fabs(x-100)>22)v->side=x<100?-1:1;
    if(hypot(x-100,y-143)>48 && speed>0)v->used=0;
    if(!active || v->used || !xhAtSnout(x,y)){
        v->waiting=0;
        return 0;
    }
    if(!v->waiting || hypot(x-v->x,y-v->y)>4){
        v->waiting=1;v->x=x;v->y=y;v->since=t;
    }
    if(t-v->since<.40)return 0;
    v->used=1;
    v->waiting=0;
    return fabs(x-100)>3 ? (x<100?-1:1) : (v->side?v->side:1);
}
// Pivot to the all-paws-down lead-in just after the eyes have reopened.
// The rest of the sniff clip is reserved for a return to the seated pose.
static inline int xhSniffReady(double age) {return age>=1.86 && age<1.99;}
static inline int xhNearMuzzle(double x,double y){return hypot(x-100,y-143)<=25;}

// Inside the face, follow the pointer with the pupils. Whole-head turns
// require a wider orbit. A cheek stroke must travel across the bridge,
// not accumulate the length of little loops inside one eye.
static inline int xhOrbitRadius(double radius) {
    return radius>=70 && radius<172;
}
typedef struct { double lo, hi, travel; } XHBrush;
static inline int xhBrushSegment(XHBrush *brush,double distance,double x0,double y0,double x,double y,int chin) {
    if(chin)return 1;
    // Only count consecutive travel along the forehead or cheeks. Distance
    // spent looking into the eyes must not carry over to the next stroke.
    if(distance==0 || !brush->travel){brush->lo=x0;brush->hi=x0;brush->travel=0;}
    if(!((y<=105 && y0<=105) || (y>=123 && y0>=123))){
        brush->travel=0;
        return 0;
    }
    brush->lo=fmin(brush->lo,x); brush->hi=fmax(brush->hi,x);
    brush->travel+=hypot(x-x0,y-y0);
    if(brush->travel<=40)return 0;
    if(y<=82 && y0<=82)return 1;
    return brush->lo<=99 && brush->hi>=107 && fabs(x-x0)>=fabs(y-y0);
}
// Both clients use 240px, top-down art coordinates. No cursor events are intercepted.
typedef struct { double x,y,weight,time; } XHGaze;
static inline double xhUnit(double x) { return fmin(1.,fmax(0.,x)); }
static inline double xhSmooth(double x) { x=xhUnit(x); return x*x*(3-2*x); }
static inline int xhNearby(double x,double y) { return hypot(x-102,y-114)<250; }
static inline double xhPause(double setting,double randomUnit) {
    // Old 6/9-second behaviour packs must not restore the rapid patrol.
    return fmax(30.,setting*3.)+30.*xhUnit(randomUnit);
}
static inline int xhAdvance(XHGaze *g, double x, double y, double now) {
    double dx=x-102,dy=y-114,r=hypot(dx,dy);
    double weight=xhSmooth((250-r)/74.);
    double dt=g->time>0 ? fmin(.1,fmax(.0,now-g->time)) : 1./30.;
    g->time=now;
    double rate=1-exp(-dt/(weight>g->weight ? .075:.145));
    double ease=1-exp(-dt/.065);
    double d=sqrt(r*r+38*38);
    // Continue looking in the last direction while relaxing to the drawn pose.
    double tx=weight>0 ? dx/d : g->x,ty=weight>0 ? dy/d : g->y;
    double ox=g->x,oy=g->y,old=g->weight;
    g->x+=ease*(tx-g->x); g->y+=ease*(ty-g->y);
    g->weight+=rate*(weight-g->weight);
    if(fabs(g->weight-weight)<.001)g->weight=weight;
    if(fabs(g->x-tx)<.001)g->x=tx;
    if(fabs(g->y-ty)<.001)g->y=ty;
    if(g->weight==0)g->x=g->y=0;
    return old!=g->weight || ox!=g->x || oy!=g->y;
}

// Only the iris plate is composited. Anti-alias both the opening and the ink
// contour at source resolution, before either OS scales the transparent window.
static inline void xhEyes(uint8_t *pixels, int bgra, const double *pair, XHGaze g) {
    memset(pixels,0,240*240*4);
    if(!pair || pair[0]<=0 || g.weight<=0)return;
    double amount=g.weight*pair[0];
    for(int side=0;side<2;side++){
        const double *e=pair+1+side*9;
        double cx=e[0],cy=e[1],rx=e[2],ry=e[3],c=cos(e[4]),s=sin(e[4]);
        double px=e[5]+amount*(cx+rx*.38*g.x-e[5]);
        double py=e[6]+amount*(cy+1+ry*.40*g.y-e[6]);
        double prx=e[7],pry=e[8];
        int extent=(int)ceil(fmax(rx,ry))+1;
        int x0=(int)fmax(0,cx-extent),x1=(int)fmin(240,cx+extent+1);
        int y0=(int)fmax(0,cy-extent),y1=(int)fmin(240,cy+extent+1);
        for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++){
            double a=x+.5-cx,b=y+.5-cy;
            double u=(a*c+b*s)/rx,v=(b*c-a*s)/ry;
            double edge=(1-sqrt(u*u+v*v))*fmin(rx,ry);
            if(edge<=-1.5)continue;
            a=x+.5-px;b=y+.5-py;
            u=(a*c+b*s)/prx;v=(b*c-a*s)/pry;
            double pupil=(sqrt(u*u+v*v)-1)*fmin(prx,pry);
            double alpha=xhUnit(edge+1.5)*xhSmooth(amount/.20);
            double white=xhUnit(pupil-.85),ink=xhUnit(pupil+1.75)-white;
            double rim=xhUnit(.55-edge); white*=1-rim; ink=ink*(1-rim)+rim;
            uint8_t *p=pixels+4*(240*y+x);
            p[bgra?2:0]=(uint8_t)round((255*white+83*ink)*alpha);
            p[1]=(uint8_t)round((255*white+53*ink)*alpha);
            p[bgra?0:2]=(uint8_t)round((255*white+34*ink)*alpha);
            p[3]=(uint8_t)round(255*alpha);
        }
    }
}
