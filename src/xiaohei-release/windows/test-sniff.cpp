// Production gesture, frame resources and layered window. A fixed screen
// coordinate stays fixed while the pet takes its step underneath it.
#include "pet.cpp"
#include <cassert>
#include <cstdio>
int main(){
    GdiplusStartupInput opts;ULONG_PTR token;
    if(GdiplusStartup(&token,&opts,nullptr)!=Ok)return 2;
    auto h=CreateWindowEx(WS_EX_LAYERED|WS_EX_TOOLWINDOW,L"STATIC",L"SniffProbe",WS_POPUP,0,0,1,1,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    assert(h);
    for(double scale:{.5,.64,.85,1.})for(int sign:{1,-1}){
        for(string route:{"direct","approach","center","jitter","leave","edge","short","tap","stroke","repeat"}){
            Pet p;p.x=420;p.y=340;p.s=scale;
            double origin=now(),t=origin;
            p.wander=p.idle=t+100;
            auto [lo,hi]=p.bounds();
            double edge=sign<0?lo:hi;
            if(route=="edge")p.x=edge;
            if(route=="short")p.x=edge-sign*10*scale;
            double x=p.x,prevX=x;
            const string name=route=="direct"?(sign<0?"left":"right"):(sign<0?"left-"+route:route);
            const string sniffClip=sign<0?"sniff_left":"sniff";
            const auto readyCels=clips.at(sign<0?"tipLeftReady":"tipRightReady").data;
            int sniff=0,walk=0,closed=0,open=0,ready=-1,first=-1,move=-1;
            bool seenSniff=false,walking=false,rub=false,tap=false,gaze=false;
            auto point=[&](double a,double b)->POINT{return {lround(x+(a-110)*scale),lround(340+(b-224)*scale)};};
            POINT entry=point(route=="center"&&sign<0?62:102,113);
            p.prev=entry;
            p.canvas.paint(h,clips.at("lick").data[0],x,p.y,p.s);
            POINT target=point(route=="center"?100:100+sign*11,141);
            for(int i=0;i<(route=="repeat"?300:225);i++){
                t=origin+i/30.;
                if(route=="approach")target=point(100+sign*max(11.,150.-i*6.),141);
                if(route=="jitter")target=point(100+sign*(11+1.3*sin(i)),141+cos(i));
                if(route=="tap"&&i==37){p.zone="nose";p.touch();tap=p.original==2;}
                if(route=="leave"&&i==37)target=point(100+sign*250,80);
                if(route=="stroke"&&i>=37&&i<=61)target=point(100+sign*(-24+(i-37)*3.2),72);
                if(route=="repeat"&&i==128)target=point(100+sign*250,85);
                if(route=="repeat"&&i==142)target=point(100+sign*43,141);
                auto cursor=i==0&&route!="approach"?entry:target;
                if(!i)p.prev=cursor;
                p.pointer(cursor,t);p.prev=cursor;
                bool smelling=p.mood.find("sniff")==0;
                if(smelling)assert(p.mood==sniffClip);
                if(smelling&&!seenSniff){sniff++;if(first<0)first=i;}
                seenSniff=smelling;
                if(p.mood=="rub")rub=true;
                if(p.mood=="gaze")gaze=true;
                const Frame *f;
                if(p.stride.count){
                    if(!walking){
                        walk++;
                        assert(p.stride.fromSniff&&p.stride.invited&&p.stride.count==1&&p.stride.sign==sign);
                        if(ready<0)ready=i;
                    }
                    auto [lo,hi]=p.bounds();
                    f=&p.stride.advance(t,p.x,lo,hi);
                    walking=p.stride.count!=0;
                    double age=t-p.stride.start;
                    if(age<.39){
                        assert(f==&readyCels[int(age*30+0.00001)]);
                        assert(open && f->marks[1]>=208 && f->marks[3]>=208);
                    }
                    if(!walking)p.idle=t+5;
                }else{
                    auto c=clips.at(p.mood.empty()?"lick":p.mood);
                    int j=0;while(!p.mood.empty()&&j+1<c.count&&c.data[j].t<=t-p.started)j++;
                    f=&c.data[j];
                    if(smelling&&j>=16&&j<=36){assert(!f->eyes[0]);closed++;}
                    if(smelling&&j>=41&&j<=45){assert(f->eyes[0]>0);open++;}
                }
                p.canvas.follow((cursor.x-p.x)/scale+110,(cursor.y-p.y)/scale+224,t);
                p.canvas.paint(h,*f,p.x,p.y,p.s);
                if(abs(p.x-x)>.001&&move<0)move=i;
                assert((p.x-prevX)*sign>=-.001 && p.y==340);
                prevX=p.x;
            }
            double dx=(p.x-x)/scale;
            int count=route=="repeat"?2:1;
            bool canWalk=route!="tap"&&route!="leave"&&route!="stroke"&&route!="edge";
            printf("%.2f %s sniff=%d closed=%d open=%d start=%d ready=%d move=%d steps=%d dx=%.2f\n",scale,name.c_str(),sniff,closed,open,first,ready,move,walk,dx);
            fflush(stdout);
            assert(sniff==count && walk==(canWalk?count:0) && !p.stride.count);
            assert(abs(dx-(canWalk?(route=="short"?10:32)*sign*count:0))<.01);
            if(route=="tap")assert(tap);
            if(route=="stroke")assert(rub);
            if(canWalk)assert(!gaze&&closed>=22*count && open>=4*count && ready>first+53 && move>ready+10);
        }
    }
    DestroyWindow(h);GdiplusShutdown(token);
    printf("PASS 80 nose routes, both sides and four sizes\n");
}
