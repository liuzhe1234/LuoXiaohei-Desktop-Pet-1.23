// Run in the isolated test desktop, linked with the production sprite resources.
#include "pet.cpp"
#include <cassert>
#include <cstdio>
int main(){
    GdiplusStartupInput opts; ULONG_PTR token;
    if(GdiplusStartup(&token,&opts,nullptr)!=Ok)return 2;
    auto h=CreateWindowEx(WS_EX_LAYERED|WS_EX_TOOLWINDOW,L"STATIC",L"GazeProbe",WS_POPUP,0,0,1,1,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    assert(h);
    for(double s:{.50,.64,.85,1.}){
        Pet p; p.s=s;p.x=420;p.y=410;p.idle=p.wander=now()+200;
        auto& f=clips.at("lick").data[0];
        double t=now();
        p.canvas.paint(h,f,p.x,p.y,s);
        auto hit=p.canvas.alpha;
        for(int k=0;k<8;k++){
            double a=k*acos(-1.)/4;
            for(int i=0;i<30;i++){
                p.canvas.follow(102+145*cos(a),114+145*sin(a),t+=1./30);
                p.canvas.paint(h,f,p.x,p.y,s);
            }
            assert(p.canvas.alpha==hit);
            assert(p.canvas.plate.size()==240*240*4);
            for(int side=0;side<2;side++){
                auto eye=f.eyes+1+side*9;
                double x=0,y=0,n=0;
                for(int j=70;j<158;j++)for(int i=side?101:35;i<(side?175:95);i++){
                    auto pix=&p.canvas.plate[4*(j*240+i)];
                    if(pix[3]>240&&pix[2]<24){x+=i+.5;y+=j+.5;n++;}
                }
                assert(n>1000);
                double dx=x/n-eye[0],dy=y/n-eye[1]-1;
                assert(dx*cos(a)+dy*sin(a)>6);
            }
        }
        for(int i=0;i<50;i++)p.canvas.follow(520,110,t+=1./30);
        p.canvas.paint(h,f,p.x,p.y,s);
        assert(p.canvas.gaze.weight==0 && p.canvas.alpha==hit);
        p.prev={LONG(p.x),lround(p.y-180*s)};p.wander=t;
        for(int i=0;i<900;i++){p.pointer(p.prev,t+=1./30);assert(p.stride.count==0);}
        POINT distant={lround(p.x+360*s),LONG(p.y)};p.pointer(distant,t+=1./30);
        assert(p.wander>=t+4 && p.wander<=t+9 && !p.stride.count);
        for(int dir:{-1,1}){
            // Approach the near edge from the same side. Jumping across the
            // whole cat is a separate fast-pass reaction, checked below.
            p.prev={lround(p.x+dir*360*s),LONG(p.y)};p.visit=false;p.side=0;p.play("");p.wander=p.idle=t+100;
            POINT side={lround(p.x+dir*121*s),lround(p.y-100*s)};
            for(int i=0;i<15;i++){p.pointer(side,t+=1./30);p.prev=side;}
            assert(p.stride.count==1 && p.stride.invited && p.stride.sign==dir);
            p.stride.count=0;
            for(int i=0;i<70;i++){p.pointer(side,t+=1./30);assert(!p.stride.count);}
        }
        for(int dir:{-1,1}){
            p.prev={lround(p.x-dir*360*s),LONG(p.y)};p.visit=false;p.side=0;p.play("");p.wander=p.idle=t+100;
            POINT across={lround(p.x+dir*117*s),lround(p.y-100*s)};
            p.pointer(across,t+=1./30);p.prev=across;
            assert(p.mood==(dir>0?"startle_left":"startle")&&!p.stride.count);
            for(int i=0;i<80&&!p.stride.count;i++)p.pointer(across,t+=1./30);
            assert(p.stride.count==1&&p.stride.invited&&p.stride.sign==dir);
            p.stride.count=0;
            for(int i=0;i<70;i++){p.pointer(across,t+=1./30);assert(!p.stride.count);}
        }
        for(int i=0;i<500;i++){
            Stride path;path.begin(t,500,s,1,false);
            assert(path.count>=1 && path.count<=2);
            double pause=p.quietPause();assert(pause>=30 && pause<=60);
        }
        printf("PASS %.2f: eight directions, both eyes, unchanged alpha, return, watching, invitation and 500 pauses\n",s);
    }
    DestroyWindow(h);GdiplusShutdown(token);
}
