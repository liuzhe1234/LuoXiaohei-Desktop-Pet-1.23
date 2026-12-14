// Feed production input and the layered renderer together, without moving the system pointer.
#include "pet.cpp"
#include <cassert>
#include <cstdio>
int main(){
    GdiplusStartupInput opt; ULONG_PTR token;
    if(GdiplusStartup(&token,&opt,nullptr)!=Ok)return 2;
    auto h=CreateWindowEx(WS_EX_LAYERED|WS_EX_TOOLWINDOW,L"STATIC",L"EyeMotion",WS_POPUP,0,0,1,1,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    assert(h);
    for(double scale:{.5,.64,.85,1.}){
        for(string path:{"left","right","fast","sweep","jitter","bridge"}){
            Pet p;
            double t=now();p.x=400;p.y=340;p.s=scale;p.idle=p.wander=t+100;
            auto &seated=clips.at("lick").data[0];
            p.canvas.paint(h,seated,p.x,p.y,scale);
            auto alpha=p.canvas.alpha;
            int updates=0;
            for(int i=0;i<180;i++){
                double a=i*2*acos(-1.)/36,x=0,y=0;
                if(path=="fast"){x=102+52*cos(a*3);y=112+17*sin(a*3);}
                else if(path=="jitter"){x=79+6*sin(a*2);y=104+5*cos(a*2);}
                else if(path=="bridge"){x=105+15*cos(a);y=110+5*sin(a);}
                else if(path=="sweep"){x=103+50*sin(a);y=112+3*sin(2*a);}
                else {x=(path=="left"?65.:137.)+17*cos(a);y=111+17*sin(a);}
                POINT point{lround(p.x+(x-110)*scale),lround(p.y+(y-224)*scale)};
                if(!i)p.prev=point;
                p.pointer(point,t);p.prev=point;
                if(!p.mood.empty()||p.stride.count){printf("FAIL %.2f %s frame %d: %s\n",scale,path.c_str(),i,p.mood.c_str());return 1;}
                p.canvas.follow(x,y,t);
                if(p.canvas.eyesMoved)updates++;
                p.canvas.paint(h,seated,p.x,p.y,scale);
                assert(p.canvas.alpha==alpha);
                t+=1./30;
            }
            assert(updates>160);
            printf("PASS %.2f %s 180 stable frames with moving eyes\n",scale,path.c_str());
        }
    }
    DestroyWindow(h);GdiplusShutdown(token);
}
