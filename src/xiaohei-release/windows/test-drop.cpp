// Use the release executable's resource table, fall clock and layered DIB.
// The window inventory is deterministic. No physical input is injected.
#include "pet.cpp"
#include <cassert>
#include <cstdio>

int main(){
    GdiplusStartupInput opt;ULONG_PTR token;
    if(GdiplusStartup(&token,&opt,nullptr)!=Ok)return 2;
    auto h=CreateWindowEx(WS_EX_LAYERED|WS_EX_TOOLWINDOW,L"STATIC",L"DropProbe",WS_POPUP,0,0,1,1,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    assert(h);
    auto r=area(300,300);
    double cx=(r.left+r.right)/2., ledge=r.bottom-155;
    assert(clips.at("low").count==46 && clips.at("high").count==39);
    for(double s:{.5,.64,.85,1.}){
        Pet p;p.s=s;p.h=h;
        Edge sill{h,cx-190,cx+190,ledge,cx-190};
        p.desktop.edges={sill};
        int routes=0,paints=0;
        for(double height:{0.,8.,70.,85.,85.1,180.}){
            for(int hand:{-1,17,78}){
                p.x=cx;p.y=ledge-height*s;p.fall(hand);
                bool high=height>85;
                auto name=high?"high":"low";
                if(p.fly.clip!=name){printf("THRESHOLD %.3f %.3f %s\n",s,height,p.fly.clip.c_str());fflush(stdout);return 1;}
                auto c=clips.at(name);
                double lead=hand<0?0:7./30,contact=lead+(high?highContact:lowContact),start=p.fly.t;
                assert(p.fly.edge.id==h&&abs(p.fly.duration-c.duration()-lead)<1e-6);
                if(hand>=0)for(int k=0;k<=6;k++){
                    auto& f=p.flying(start+k/30.);
                    auto expected=k?clips.at("recover").data+hand*6+k-1:clips.at("hold").data+hand;
                    assert(&f==expected);
                }
                for(int i=0;i<c.count;i++){
                    double t=lead+(high?c.data[i].t:i/30.);
                    auto& f=p.flying(start+t);
                    assert(&f==c.data+i);
                    assert(abs(p.x-cx)<1e-6);
                    double gap=height*s*(1-pow(min(1.,t/contact),2));
                    assert(abs(p.y-ledge+gap)<1e-5);
                    if((height==70||height==180)&&hand==17){
                        p.canvas.paint(h,f,p.x,p.y,s);
                        auto& a=p.canvas.alpha;
                        int w=p.canvas.width,last=-1;
                        for(int j=0;j<int(a.size());j++)if(a[j]>=128)last=j/w;
                        assert(last>0&&abs((last+1)-224*s)<1.6);
                        if(t>=contact)assert(abs(p.canvas.last.y+last+1-ledge)<=2);
                        assert(!f.eyes[0]);
                    }
                    paints++;
                }
                assert(!p.fly.duration&&p.edge.id==h&&p.y==ledge);
                routes++;
            }
        }
        for(int sign:{-1,1}){
            p.x=cx+sign*(190-47*s);p.y=ledge-60*s;p.fall(17);
            assert(p.fly.toX-94*s>=sill.left && p.fly.toX+81*s<=sill.right);
            p.x=sign<0?r.left+106*s:r.right-106*s;p.y=r.bottom-64*s;p.fall(-1);
            assert(p.fly.toX-102*s>=r.left && p.fly.toX+127*s<=r.right);
        }
        p.x=cx;p.y=ledge-60*s;p.fall(-1);
        p.flying(p.fly.t+.73);
        p.desktop.edges={{h,sill.left+19,sill.right+19,ledge-11,sill.origin+19}};
        p.followSurface();p.flying(p.fly.t+.77);
        assert(abs(p.x-cx-19)<1e-6&&abs(p.y-ledge+11)<1e-6);
        p.desktop.edges.clear();p.followSurface();
        assert(!p.fly.edge.id&&p.fly.clip=="high");
        assert(&p.flying(p.fly.t-.016)==clips.at("high").data);
        p.desktop.edges={sill};p.x=cx;p.y=ledge-60*s;p.fall(-1);
        p.mouseDown();assert(!p.down);
        p.fly.t=now()-.8;
        p.flying(now());p.mouseDown();assert(p.down);
        p.scanAt=now()+10;p.pressed=now()-.3;
        p.tick();assert(p.drag&&!p.fly.duration&&p.canvas.painted==clips.at("hold").data);
        ReleaseCapture();
        printf("PASS %.2f %d routes, %d fall cels, 85 DIBs, edges, moving sill, support loss, pickup\n",s,routes,paints);
        fflush(stdout);
    }
    DestroyWindow(h);GdiplusShutdown(token);
}
