#define NOMINMAX
#include <windows.h>
#include <dwmapi.h>
#include <shlwapi.h>
#include <gdiplus.h>
#include <shellapi.h>
#include <cmath>
#include "../../xiaohei-mac/Sources/Gaze.h"
#include <vector>
#include <algorithm>
#include <map>
#include <string>
#include <memory>
#include <deque>
#include <stdexcept>
using namespace std;
using namespace Gdiplus;
struct Frame { double t; unsigned offset,length; int x,y,height,marks[16]; double eyes[19]; };
struct Clip { const Frame *data; int count; double duration()const{return data[count-1].t;} };
#include "frames.inc"
#include "updates.h"
static double now(){return GetTickCount64()/1000.;}
static double limit(double v,double a,double b){return a>b?(a+b)/2:clamp(v,a,b);}
static RECT area(double x,double y){
    MONITORINFO m{sizeof(m)};
    GetMonitorInfo(MonitorFromPoint({LONG(x),LONG(y)},MONITOR_DEFAULTTONEAREST),&m);
    return m.rcWork;
}
struct Edge { HWND id{}; double left=0,right=0,top=0,origin=0;
    bool fits(double x,double pad)const{return x>=left+pad && x<=right-pad;}
};
struct Desktop {
    vector<RECT> covers;
    vector<Edge> edges;
    static BOOL CALLBACK scan(HWND h,LPARAM arg){
        auto& d=*reinterpret_cast<Desktop*>(arg);
        DWORD pid=0,cloaked=0; GetWindowThreadProcessId(h,&pid);
        if(pid==GetCurrentProcessId()||!IsWindowVisible(h)||IsIconic(h)||h==GetShellWindow())return TRUE;
        DwmGetWindowAttribute(h,DWMWA_CLOAKED,&cloaked,sizeof(cloaked));
        if(cloaked)return TRUE;
        wchar_t name[80]={}; GetClassName(h,name,80);
        if(!wcscmp(name,L"WorkerW")||!wcscmp(name,L"Progman")||!wcscmp(name,L"Shell_TrayWnd"))return TRUE;
        RECT r;
        if(FAILED(DwmGetWindowAttribute(h,DWMWA_EXTENDED_FRAME_BOUNDS,&r,sizeof(r)))&&!GetWindowRect(h,&r))return TRUE;
        if(IsRectEmpty(&r))return TRUE;
        if(r.right-r.left>=140&&r.bottom-r.top>=55&&!(GetWindowLongPtr(h,GWL_EXSTYLE)&WS_EX_TOOLWINDOW)){
            vector<pair<LONG,LONG>> spans{{r.left,r.right}};
            for(auto c:d.covers)if(c.top<=r.top+1&&c.bottom>r.top+1){
                vector<pair<LONG,LONG>> next;
                for(auto [a,b]:spans){
                    if(c.left>a)next.push_back({a,min(b,c.left)});
                    if(c.right<b)next.push_back({max(a,c.right),b});
                }
                spans.swap(next);
            }
            for(auto [a,b]:spans)if(b-a>=28)d.edges.push_back({h,double(a),double(b),double(r.top),double(r.left)});
        }
        d.covers.push_back(r);
        return TRUE;
    }
    void refresh(){edges.clear();covers.clear();EnumWindows(scan,LPARAM(this));}
};
struct Atlas {
    unsigned key;
    IStream *stream=nullptr;
    unique_ptr<Bitmap> png;
    Atlas(const Frame& f):key(f.offset){
        if(!artDirectory.empty()){
            auto file=artDirectory+L"\\"+artNames.at(key);
            if(GetFileAttributes(file.c_str())!=INVALID_FILE_ATTRIBUTES){
                png.reset(Bitmap::FromFile(file.c_str()));
                if(png&&png->GetLastStatus()==Ok)return;
            }
        }
        auto h=FindResource(nullptr,MAKEINTRESOURCE(30),RT_RCDATA);
        auto p=(const BYTE*)LockResource(LoadResource(nullptr,h));
        stream=SHCreateMemStream(p+key,f.length);
        png.reset(Bitmap::FromStream(stream));
        if(!png||png->GetLastStatus()!=Ok)throw runtime_error("image");
    }
    ~Atlas(){png.reset();if(stream)stream->Release();}
};
struct Canvas {
    deque<unique_ptr<Atlas>> cache;
    const Frame *painted=nullptr;
    POINT last{};
    int width=0;
    vector<BYTE> alpha;
    XHGaze gaze{};
    bool eyesMoved=false;
    vector<BYTE> plate;
    void follow(double x,double y,double t){
        eyesMoved=xhAdvance(&gaze,x,y,t)!=0 || eyesMoved;
    }
    void relax(){
        if(gaze.weight>0)eyesMoved=true;
        gaze={};
    }
    bool opaque(double x,double y)const{
        if(!painted||width<=0||alpha.empty())return false;
        int ix=int(x*width/240),iy=int(y*width/240);
        return ix>=0&&ix<width&&iy>=0&&size_t(iy*width+ix)<alpha.size()&&alpha[iy*width+ix]>30;
    }
    void paint(HWND h,const Frame& f,double x,double y,double s){
        int w=lround(240*s),ht=lround(f.height*s);
        POINT pt{lround(x-110*s),lround(y-224*s)};
        if(width==w&&painted==&f&&(!eyesMoved||!f.eyes[0])){
            if(last.x!=pt.x||last.y!=pt.y)SetWindowPos(h,nullptr,pt.x,pt.y,0,0,SWP_NOACTIVATE|SWP_NOZORDER|SWP_NOSIZE);
            last=pt;return;
        }
        auto it=find_if(cache.begin(),cache.end(),[&](auto& a){return a->key==f.offset;});
        if(it==cache.end()){
            if(cache.size()>=3)cache.pop_back();
            cache.emplace_front(make_unique<Atlas>(f));
        }else rotate(cache.begin(),it,it+1);
        BITMAPINFO info{};auto& b=info.bmiHeader;
        b.biSize=sizeof(b);b.biWidth=w;b.biHeight=-ht;b.biPlanes=1;b.biBitCount=32;b.biCompression=BI_RGB;
        HDC dc=CreateCompatibleDC(nullptr);void *pixels=nullptr;
        auto dib=CreateDIBSection(dc,&info,DIB_RGB_COLORS,&pixels,nullptr,0);
        auto old=SelectObject(dc,dib);
        {
            Bitmap target(w,ht,w*4,PixelFormat32bppPARGB,(BYTE*)pixels);
            Graphics g(&target);g.Clear(Color(0,0,0,0));
            g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
            g.SetPixelOffsetMode(PixelOffsetModeHalf);
            if(g.DrawImage(cache.front()->png.get(),Rect(0,0,w,ht),f.x,f.y,240,f.height,UnitPixel)!=Ok)throw runtime_error("paint");
            if(gaze.weight>0&&f.eyes[0]>0){
                plate.resize(240*240*4);
                xhEyes(plate.data(),1,f.eyes,gaze);
                Bitmap overlay(240,240,240*4,PixelFormat32bppPARGB,plate.data());
                if(g.DrawImage(&overlay,Rect(0,0,w,w),0,0,240,240,UnitPixel)!=Ok)throw runtime_error("eyes");
            }
        }
        eyesMoved=false;
        alpha.resize(w*ht);
        for(int k=0;k<w*ht;k++)alpha[k]=static_cast<BYTE*>(pixels)[4*k+3];
        SIZE size{w,ht};POINT zero{};BLENDFUNCTION blend{AC_SRC_OVER,0,255,AC_SRC_ALPHA};
        auto ok=UpdateLayeredWindow(h,nullptr,&pt,&size,dc,&zero,0,&blend,ULW_ALPHA);
        SelectObject(dc,old);DeleteObject(dib);DeleteDC(dc);
        if(!ok)throw runtime_error("window");
        painted=&f;last=pt;width=w;
    }
};
struct Stride {
    double start=0,step=0,done=0;
    int count=0,sign=1,reach=8;
    bool invited=false,fromSniff=false;
    void begin(double t,double room,double s,int dir,bool visit,bool ready=false){
        fromSniff=ready;
        double len=min(room,(!visit&&rand()%4==0?2:1)*32*s);
        count=max(1,int(ceil(len/(32*s)-1e-5)));step=len/count;
        start=t;done=0;sign=dir;invited=visit;reach=clamp(int(round(step/(4*s))),0,8);
    }
    const Frame& advance(double t,double& x,double lo,double hi){
        int frame=int((t-start)*30+1e-5),k=max(0,frame-12),whole=min(count,k/16),i=k%16;
        string name=sign<0?"tipLeft":"tipRight";
        double dist=step*whole;
        int cel=frame;
        if(frame<12&&fromSniff)name+="Ready";
        if(frame>=12&&whole<count){
            double u=(i%8)/8.;
            dist+=step*((i/8)+u*u*(3-2*u))/2;
            if(reach==8)cel=12+i;
            else {name+=to_string(reach/4);cel=(reach%4)*16+i;}
        }else if(frame>=12)cel=28+min(17,k-count*16);
        x=limit(x+sign*max(0.,dist-done),lo,hi);done=dist;
        if(frame>=30+count*16)count=0;
        return clips.at(name).data[cel];
    }
};
const char *actions[]={"wiggle","roll","wave","run","celebrate","eat","sneak-eat","full","pillow","play-heixiu","friend","daze","bored"};
const wchar_t *titles[]={L"挠痒痒",L"打个滚",L"打招呼",L"跑一跑",L"庆祝一下",L"喂鸡腿",L"偷吃零食",L"吃撑了",L"递个软垫",L"和黑咻玩",L"叫黑咻出来",L"发呆",L"无聊"};
struct Pet {
    Updates updates;
    XHRoutine routine=xhRoutineStart(now());
    void notice(double t){xhNotice(&routine,t);}
    void schedule(double t,int hour){
        if(xhWindow(&routine,hour,t))play("");
        if(!mood.empty() && t>=until)settle();
        if(!mood.empty() || stride.count || down || fly.duration)return;
        int choice=xhIdleChoice(&routine,t);
        if(!choice)return;
        static constexpr int sequence[]={5,6,7,8,12,11};
        action(sequence[choice-1]);
        started=t;
        double len=clips.at(mood).duration();
        until=t+(choice==4?12:ceil(3/len))*len;
        xhScheduled(&routine,choice,t,until);
    }
    HWND h{}; Canvas canvas;Desktop desktop;Edge edge;
    double x=0,y=0,s=.5,zoom=.5,started=0,until=0,wander=0,idle=0,scanAt=0;
    double originX=0,originY=0,pressed=0,lastTap=-5;
    int taps=0,original=-1,held=-1,heading=-1,side=0;
    bool down=false,drag=false,visit=false,prevDown=false,paused=false;
    POINT press{},prev{},lastClick{};double clicked=-5,sideTime=0,lastMove=-5,face=-5,nose=0,stroke=0,arc=0;
    string mood="",zone="";
    XHBrush brush{};
    XHSnout snout{};
    int noseStep=0;
    double sampleTime=-1,lastStroke=-1;
    bool wasFace=false,strokeChin=false,wasNearby=false;
    double quietPause()const{return xhPause(updates.pause,double(rand())/RAND_MAX);}
    Stride stride;
    struct Flight {double t=0,fromX=0,fromY=0,toX=0,toY=0,duration=0;int pose=-1;string clip;Edge edge;} fly;
    void play(string key,double seconds=0,double time=now()){
        noseStep=0;snout.waiting=0;nose=0;
        routine.playing=0;stride.count=0;mood=key;started=time;original=-1;
        until=started+(seconds?seconds:key.empty()?0:clips.at(key).duration());
        idle=until+6+rand()%4;
    }
    void action(int i){
        taps=0;lastTap=-5;stroke=arc=nose=0;wasFace=false;
        string key=i==10?"dsh-heixiu":string("dsh-main-")+actions[i];
        double len=clips.at(key).duration();play(key,ceil(3/len)*len);original=i;
    }
    void settle(){
        if(mood=="rub")action(0);
        else if(mood=="five")action(4);
        else if(mood=="chaseHei")action(9);
        else if(mood=="peek")play("sleep",9);
        else play("");
    }
    void init(){
        RECT r=area(0,0);s=zoom*GetDpiForSystem()/96.;
        desktop.refresh();x=r.right-115*s;y=r.bottom;
        for(auto e:desktop.edges)if(e.top>r.top+215*s&&e.top<r.bottom&&e.right-e.left>215*s&&e.left<r.right-220*s&&e.right>r.left+220*s){
            x=limit(min(e.right,double(r.right))-115*s,max(e.left+46*s,r.left+106*s),min(e.right-46*s,r.right-106*s));y=e.top;edge=e;break;
        }
        if(setting(L"Resume",0)){
            zoom=setting(L"Zoom",50)/100.;
            s=zoom*GetDpiForSystem()/96.;
            auto px=int(setting(L"X",0)),py=int(setting(L"Y",0));
            auto rect=area(px,py-1);
            if(px>=rect.left&&px<=rect.right){x=px;y=rect.bottom;edge={};
                for(auto e:desktop.edges)if(abs(e.top-py)<2&&e.fits(px,14)){edge=e;y=e.top;break;}
            }
            saveSetting(L"Resume",0);
        }
        updates.run(L"load");
        GetCursorPos(&prev);wander=now()+quietPause();idle=now()+5;
    }
    pair<double,double> bounds(){
        auto r=area(x,y-1);
        return {max(r.left+106*s,edge.id?edge.left+46*s:r.left+106*s),min(r.right-106*s,edge.id?edge.right-46*s:r.right-106*s)};
    }
    double matLanding(double aim,double top,const Edge& target){
        auto r=area(aim,top-1);
        return xhMatLandingX(aim,s,r.left,r.right,target.id?target.left:r.left,target.id?target.right:r.right);
    }
    void fall(int pose){
        double dest=area(x,y-1).bottom;Edge target{};
        for(auto e:desktop.edges)if(e.fits(x,46*s)&&e.top>=y-5&&e.top<dest&&e.top>area(x,y-1).top+210*s){dest=e.top;target=e;}
        string name=(dest-y>85*s)?"high":"low";
        fly={now(),x,y,name=="low"?matLanding(x,dest,target):x,dest,clips.at(name).duration()+(pose>=0?7./30:0.),pose,name,target};
        edge={};play("");wander=now()+quietPause();
    }
    void rescan(){
        desktop.refresh();
        followSurface();
    }
    void followSurface(){
        if(down)return;
        Edge& active=fly.duration?fly.edge:edge;
        if(!active.id){
            if(!fly.duration){auto r=area(x,y-1);x=limit(x,r.left+106*s,r.right-106*s);y=r.bottom;}
            return;
        }
        for(auto e:desktop.edges)if(e.id==active.id){
            double delta=e.origin-active.origin,nx=(fly.duration?fly.toX:x)+delta;
            auto r=area(nx,e.top);
            if(!e.fits(nx,46*s)||e.top<r.top+210*s||e.top>r.bottom||
               nx<r.left+95*s||nx>r.right-95*s)continue;
            if(fly.duration){fly.toX=fly.clip=="low"?matLanding(nx,e.top,e):nx;fly.toY=e.top;}
            else{
                if(hypot(delta,e.top-y)>35)play("brace");
                x=nx;y=e.top;
            }
            active=e;return;
        }
        fall(-1);
    }
    const Frame& flying(double t){
        // A support scan can start a passive drop after this tick sampled t.
        // It has no held pose, so it must never enter the lead-in at t < 0.
        double elapsed=max(0.,t-fly.t),phase=min(1.,elapsed/fly.duration);
        auto clip=clips.at(fly.clip);
        const Frame *cell=clip.data;
        if(fly.clip=="walk"||fly.clip=="jump"){
            double u=phase*phase*(3-2*phase);
            x=fly.fromX+(fly.toX-fly.fromX)*u;y=fly.fromY+(fly.toY-fly.fromY)*u-(fly.clip=="jump"?48*s*sin(phase*3.14159265):0);
            cell+=min(clip.count-1,int(phase*clip.count));
        }else{
            double lead=fly.pose<0?0:7./30,contact=lead+(fly.clip=="high"?highContact:lowContact);
            double u=min(1.,elapsed/contact); x=fly.fromX+(fly.toX-fly.fromX)*u*u;y=fly.fromY+(fly.toY-fly.fromY)*u*u;
            if(elapsed+1e-6<lead){
                int k=min(6,int((elapsed+1e-6)*30)),index=fly.pose*6+k-1;
                cell=k?clips.at("recover").data+index:clips.at("hold").data+fly.pose;
                y=min(y,fly.toY-((k?recoverBottoms[index]:bottoms[fly.pose])-224)*s);
            }else while(cell+1<clip.data+clip.count&&cell[1].t<=elapsed-lead+1e-6)++cell;
        }
        if(phase>=1||elapsed+1e-6>=fly.duration){x=fly.toX;y=fly.toY;edge=fly.edge;fly.duration=0;play(fly.clip=="walk"||fly.clip=="jump"?"land":"");scanAt=0;}
        return *cell;
    }
    string hit(double a,double b){
        if(a<0||a>=240||b<0||b>=240)return "";
        if(mood=="heixiu"&&a>177&&b>185)return "friend";
        if(!canvas.opaque(a,b))return "";
        auto m=canvas.painted?canvas.painted->marks:nullptr;
        bool marks=m&&m[0];double dx=a-(marks?m[10]:105),dy=b-(marks?m[11]:85);
        if(dx< -25&&dy< -29)return "dark";
        if(dx>43&&dy<2)return "green";
        if(marks){
            auto closeTo=[&](int i,int r){return hypot(a-m[2*i],b-m[2*i+1])<=r;};
            if(closeTo(0,17)||closeTo(1,13))return "paw";
            if(closeTo(2,17))return "tail";
            if(closeTo(3,14))return "chin";
            if(closeTo(4,21))return "nose";
            if(a>m[2]+7&&b>m[7]+2)return "flank";
            return b<m[7]?"head":"body";
        }
        if(a>156&&b>157)return "tail";
        if((a<103&&b>147&&b<201)||b>198)return "paw";
        if(a>=84&&a<=145&&b>=143&&b<=169)return "chin";
        if(a>=73&&a<=128&&b>=109&&b<=146)return "nose";
        if(a>131&&b>155)return "flank";
        return b<151?"head":"body";
    }
    void touch(){
        double t=now();
        notice(t);
        if(original>=0){int chain[]={1,3,2,0,2,2,2,2,2,10,9,2,2};action(chain[original]);return;}
        if(mood=="sleep")play("peek");
        else if(mood=="peek")play("wake");
        else if(zone=="friend")play("chaseHei");
        else if(mood=="stretch"&&zone=="paw")play("five");
        else if(zone=="dark")action(2);
        else if(zone=="green")action(10);
        else if(zone=="nose")action(2);
        else if(zone=="flank")action(0);
        else if(zone=="chin"||zone=="paw"||zone=="tail"){taps=0;play(zone=="paw"&&mood=="paw"?"bat":zone);}
        else {
            taps=t-lastTap<1.05?taps+1:1;lastTap=t;
            if(taps<2)play(zone=="head"?"blink":"tilt");
            else if(mood!="shield"||t>=until)play("shield");
        }
    }
    void pointer(POINT p,double t){
        double dx=(p.x-x)/s,dy=(p.y-y)/s,ax=dx+8,ay=dy+98;
        double mx=(p.x-prev.x)/s,my=(p.y-prev.y)/s,dist=hypot(mx,my),r=hypot(ax,ay);
        double dt=t-sampleTime,speed=dist/max(.012,dt);
        sampleTime=t;
        bool nearby=xhNearby(dx+110,dy+224);
        if(wasNearby&&!nearby)wander=max(wander,t+4.+5.*rand()/RAND_MAX);
        wasNearby=nearby;
        if(dist)lastMove=t;
        if(abs(dx)>155||dy>0||dy< -215){if(dist){
                if(visit||side)wander=max(wander,t+2.0);
                visit=false;
            }
            side=0;}
        if(abs(dx)>=70&&abs(dx)<=124&&dy>=-172&&dy<=-25){
            if(dist&&!visit&&side!=(dx<0?-1:1)){side=dx<0?-1:1;sideTime=t;}
        }else side=0;
        if(stride.count){
            if(nearby&&!stride.invited)stride.count=min(stride.count,max(1,int(ceil(((t-stride.start)*30-12)/16))));
            return;
        }
        string z=hit(dx+110,dy+224);
        if(dist>.5 && !z.empty()){
            notice(t);
            if(routine.playing)play("");
        }
        SYSTEMTIME localTime;GetLocalTime(&localTime);
        schedule(t,localTime.wHour);
        if(dist && xhOrbitRadius(r) && xhOrbitRadius(hypot(ax-mx,ay-my))){
            double delta=atan2(ay,ax)-atan2(ay-my,ax-mx);delta=atan2(sin(delta),cos(delta));
            if(delta*arc<0&&abs(delta)>.12)arc=0;
            if(abs(delta)<1.7)arc+=delta;
        }else if(r>184||r<70)arc=0;
        string look=abs(ax)>abs(ay)?(ax<0?"left":"right"):(ay<0?"up":"down");
        if(abs(arc)>17.59&&dist){play("pounce");arc=0;return;}
        if(abs(arc)>5.65&&dist){play("circle_"+look,.65);return;}
        if(mood=="hide"&&dy< -29&&abs(dx)>30&&dist>1.5){play("found");return;}
        bool passive=mood.empty()||mood=="lick"||mood=="yawn"||mood=="wash"||mood=="listen"||mood.find("watch_")==0;
        if(side&&!visit&&t-sideTime>=.32&&(mood=="sleep"||mood=="stretch"||mood=="heixiu")){
            play("listen");return;
        }
        bool sniff=mood.find("sniff")==0;
        bool approach=mood.find("startle")==0||sniff;
        bool muzzle=xhAtSnout(dx+110,dy+224);
        int noseDir=xhSnoutVisit(&snout,dx+110,dy+224,speed,t,!z.empty()&&(passive||sniff));
        if(noseDir){
            notice(t);
            if(!sniff){
                play(noseDir<0?"sniff_left":"sniff",0,t);
                arc=stroke=0;
            }
            noseStep=noseDir;
            return;
        }
        if(noseStep&&!xhNearMuzzle(dx+110,dy+224))noseStep=0;
        if(sniff&&xhSniffReady(t-started)){
            int dir=noseStep?noseStep:(!visit&&t-sideTime>=.32&&t-sideTime<4?side:0);
            if(dir){
                auto [lo,hi]=bounds();
                double room=dir>0?hi-x:x-lo;
                notice(t);visit=true;noseStep=0;
                if(room>.5&&hi>lo){
                    play("",0,t);
                    stride.begin(t,room,s,dir,true,true);
                }
                return;
            }
        }
        bool onFace=z=="nose"||z=="chin"||z=="head",chin=z=="chin";
        bool contiguous=onFace&&wasFace&&dt>0&&dt<=.18;
        wasFace=onFace;
        if(!passive&&!approach&&mood!="gaze"){stroke=0;nose=0;return;}
        if(!contiguous||speed>=430||t-lastStroke>.24||strokeChin!=chin)stroke=0;
        if(contiguous&&speed>5&&speed<430&&dist>.5&&(!approach||t-started>=.13)){
            bool deliberate=xhBrushSegment(&brush,stroke,dx+110-mx,dy+224-my,dx+110,dy+224,chin);
            strokeChin=chin;stroke+=dist;lastStroke=t;
            if(deliberate&&stroke>40&&abs(arc)<5.027){
                play(chin?"chin":"rub");stroke=0;arc=0;nose=0;return;
            }
        }
        if(!passive)return;
        if(dist&&!muzzle&&hypot(ax-mx,ay-my)>=110){
            double u=clamp((ax*mx+ay*my)/(dist*dist),0.,1.);
            if(hypot(ax-u*mx,ay-u*my)<110){
                play(string(dist>20?"startle":"sniff")+(ax-mx<0?"_left":""),0,t);return;
            }
        }
        if(dy>=0&&dy<108&&abs(dx)<120&&t-face<1.9){play("hide");face=-5;return;}
        if(z=="nose"||z=="chin"||z=="head")face=t;
        if(z=="nose"&&xhEyeBridge(dx+110,dy+224)&&speed<40){
            if(!nose)nose=t;
            if(t-nose>1.35){play("gaze",0,t);nose=t+3;return;}
        }else nose=0;
        if(!mood.empty()&&side&&!visit&&t-sideTime>=.32&&passive)play("");
        if(!mood.empty())return;
        auto [lo,hi]=bounds();
        bool invited=side&&!visit&&t-sideTime>=.32&&t-sideTime<4;
        if(invited||(!visit&&t>=wander&&!nearby)){
            if(x<=lo+.5)heading=1;
            if(x>=hi-.5)heading=-1;
            int dir=invited?side:heading;
            if(invited){notice(t);visit=true;}
            double room=dir>0?hi-x:x-lo;
            if(room>.5&&hi>lo)stride.begin(t,room,s,dir,invited);
            wander=t+quietPause();return;
        }
        if(abs(arc)>.55&&dist>.8){play("watch_"+look,.6);return;}
        if(t>=idle&&!side&&t-lastMove>.45){
            static const char *bag[]={"yawn","wash","listen","lick","stretch","heixiu","sleep"};
            static int index=0;
            string k=bag[index];index=(index+1+rand()%6)%7;
            play(k,k=="heixiu"?6:k=="lick"?4:k=="sleep"?10:0);
        }
    }
    void clickAway(POINT p,double t){
        if(t-clicked<=GetDoubleClickTime()/1000.&&hypot(p.x-lastClick.x,p.y-lastClick.y)<9){
            auto r=area(p.x,p.y);double dest=r.bottom;Edge target{};
            desktop.refresh();
            for(auto e:desktop.edges)if(abs(e.top-p.y)<13&&e.top>r.top+210*s&&e.fits(p.x,46*s)){target=e;dest=e.top;break;}
            if(target.id||abs(p.y-r.bottom)<16){
                double end=limit(p.x,r.left+106*s,r.right-106*s);
                notice(t);
                bool longJump=hypot(x-end,y-dest)>100*s;
                fly={t,x,y,end,dest,longJump?.65:.5,-1,longJump?"jump":"walk",target};
                edge={};play("");wander=t+quietPause();
            }
            clicked=-5;
        }else{clicked=t;lastClick=p;}
    }
    void tick(){
        if(paused)return;
        double t=now();POINT p;GetCursorPos(&p);
        paused=true;
        bool restart=updates.poll(h,t);
        paused=false;
        if(restart){
            saveSetting(L"Zoom",lround(zoom*100));saveSetting(L"X",lround(x));saveSetting(L"Y",lround(y));saveSetting(L"Resume",1);
            DestroyWindow(h);return;
        }
        if(!updates.pending.is_null()&&!down&&!drag&&!fly.duration&&!stride.count&&mood.empty()){
            updates.activate();canvas.cache.clear();canvas.painted=nullptr;wander=t+quietPause();
        }
        bool left=GetAsyncKeyState(VK_LBUTTON)&0x8000;
        if(left&&!prevDown&&!down&&!fly.duration&&WindowFromPoint(p)!=h)clickAway(p,t);
        prevDown=left;
        if(t>=scanAt){rescan();scanAt=t+.14;}
        if(down&&!drag&&(t-pressed>=.20||hypot(p.x-press.x,p.y-press.y)>4)){
            fly.duration=0;drag=true;edge={};play("");held=0;
        }
        if(down||drag||fly.duration)canvas.relax();
        if(drag){
            auto r=area(p.x,p.y);
            x=limit(originX+p.x-press.x,r.left+106*s,r.right-106*s);
            y=limit(originY+p.y-press.y,r.top+215*s,r.bottom);
            int beat=int((t-started)*25);held=beat<=78?beat:8+(beat-8)%71;
            double surface=r.bottom;
            for(auto e:desktop.edges)if(e.fits(x,14)&&e.top>=y-1)surface=min(surface,e.top);
            canvas.paint(h,clips.at("hold").data[held],x,min(y,surface-max(0,bottoms[held]-224)*s),s);
        }else if(fly.duration){
            auto& f=flying(t);canvas.paint(h,f,x,y,s);
        }else{
            if(!down)pointer(p,t);
            if(stride.count){
                auto [lo,hi]=bounds();
                auto& f=stride.advance(t,x,lo,hi);
                if(!down)canvas.follow((p.x-x)/s+110,(p.y-y)/s+224,t);
                canvas.paint(h,f,x,y,s);
                if(!stride.count){wander=t+quietPause()+((!stride.invited&&(x<=lo+.5||x>=hi-.5))?8.+8.*rand()/RAND_MAX:0);idle=t+5;}
            }else{
                auto c=clips.at(mood.empty()?"lick":mood);
                double age=max(0.,t-started);
                if(original>=0||mood=="lick"||mood=="sleep"||mood=="heixiu")age=fmod(age,c.duration());
                int i=0;if(!mood.empty())while(i+1<c.count&&c.data[i].t<=age)i++;
                if(!down)canvas.follow((p.x-x)/s+110,(p.y-y)/s+224,t);
                canvas.paint(h,c.data[i],x,y,s);
            }
        }
        prev=p;
    }
    void mouseDown(){
        // The longer chin rest can be interrupted by picking the cat up.
        // Keep painting it until movement or a long press starts a new hold.
        if(fly.duration && (fly.clip!="low" || now()-fly.t<lowContact+(fly.pose<0?0:7./30)))return;
        notice(now());wasFace=false;stroke=0;nose=0;noseStep=0;snout.waiting=0;SetCapture(h);GetCursorPos(&press);down=true;pressed=now();originX=x;originY=y;
        zone=hit((press.x-x)/s+110,(press.y-y)/s+224);stride.count=0;wander=pressed+quietPause();
    }
    void mouseUp(){
        if(!down)return;
        down=false;ReleaseCapture();
        if(drag){drag=false;desktop.refresh();y=canvas.last.y+224*s;fall(held);}
        else if(!fly.duration)touch();
    }
    void menu(){
        paused=true;HMENU menu=CreatePopupMenu(),sub=CreatePopupMenu();
        for(int i=0;i<13;i++)AppendMenu(sub,MF_STRING,100+i,titles[i]);
        AppendMenu(menu,MF_POPUP,UINT_PTR(sub),L"和小黑玩");
        AppendMenu(menu,0,1,L"玩法说明");
        AppendMenu(menu,MF_SEPARATOR,0,nullptr);
        double sizes[]={.5,.64,.85};const wchar_t* labels[]={L"小号",L"标准",L"大号"};
        for(int i=0;i<3;i++)AppendMenu(menu,zoom==sizes[i]?MF_CHECKED:0,10+i,labels[i]);
        AppendMenu(menu,MF_SEPARATOR,0,nullptr);
        AppendMenu(menu,0,2,L"回到桌面中央");
        updates.menu(menu);
        AppendMenu(menu,0,3,L"退出罗小黑");
        POINT p;GetCursorPos(&p);SetForegroundWindow(h);
        int cmd=TrackPopupMenu(menu,TPM_RETURNCMD|TPM_RIGHTBUTTON,p.x,p.y,0,h,nullptr);
        DestroyMenu(menu);
        if(cmd)notice(now());
        if(cmd==1)MessageBox(h,L"摸摸额头、下巴，点耳朵、前爪和尾巴，点鼻口打招呼。连戳胸口会歪头、挡脸。点腰侧会扭动，再点打滚、跑步。\n\n12:00–13:00 和 18:00–19:00 闲下来会吃饭。约 3 分钟没人逗它会无聊，约 8 分钟会发呆，之后每隔约 5 分钟轮换。\n\n光标靠近时，小黑会转动眼睛看你。停在鼻尖附近，它会放下前爪，闭眼探头嗅两下，睁眼后朝你挪一步。停在两眼之间可以对视。停在脸旁边，它也会挪过来一步。移远后它偶尔会偷偷走一两步。绕着它转圈，或趁它伸懒腰击掌，成功后会开心地庆祝。\n\n长按抓起，在窗沿上方稍稍提起再松手，它会摊成一张猫毯，趴一会儿再抬眼坐好。提起约一只小黑高，它会仰头展爪。双击窗沿可召唤它。右键小黑或托盘图标可切换大小、退出。",L"和小黑怎么玩",MB_OK);
        updates.command(h,cmd);
        if(cmd==2){auto r=area(p.x,p.y);x=(r.left+r.right)/2;y=r.bottom;edge={};fly={};play("");}
        if(cmd==3)DestroyWindow(h);
        if(cmd>=10&&cmd<13){zoom=sizes[cmd-10];s=zoom*GetDpiForWindow(h)/96.;scanAt=0;}
        if(cmd>=100&&cmd<113&&!fly.duration)action(cmd-100);
        paused=false;
    }
};
static Pet *pet;

static LRESULT CALLBACK windowProc(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    try{
        if(msg==WM_TIMER){pet->tick();return 0;}
        if(msg==WM_LBUTTONDOWN){pet->mouseDown();return 0;}
        if(msg==WM_LBUTTONUP||msg==WM_CAPTURECHANGED){pet->mouseUp();return 0;}
        if(msg==WM_RBUTTONUP||(msg==WM_APP+1&&(lp==WM_RBUTTONUP||lp==WM_LBUTTONUP))){pet->menu();return 0;}
        if(msg==WM_DPICHANGED){pet->s=pet->zoom*LOWORD(wp)/96.;return 0;}
        if(msg==WM_DESTROY){Shell_NotifyIcon(NIM_DELETE,&tray);PostQuitMessage(0);return 0;}
        static UINT restart=RegisterWindowMessage(L"TaskbarCreated");
        if(msg==restart){Shell_NotifyIcon(NIM_ADD,&tray);return 0;}
    }catch(...){KillTimer(h,1);MessageBox(h,L"画面载入失败，请重新安装罗小黑桌宠。",L"罗小黑桌宠",MB_ICONERROR);DestroyWindow(h);return 0;}
    return DefWindowProc(h,msg,wp,lp);
}
int WINAPI wWinMain(HINSTANCE inst,HINSTANCE,LPWSTR,int){
    auto mutex=CreateMutex(nullptr,FALSE,L"Local\\Studio.Xiaohei.WindowFriend");
    if(!mutex||GetLastError()==ERROR_ALREADY_EXISTS)return 0;
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    srand(GetTickCount());CoInitialize(nullptr);GdiplusStartupInput settings;ULONG_PTR token;
    if(GdiplusStartup(&token,&settings,nullptr)!=Ok)return 1;
    {
        Pet state;pet=&state;
        WNDCLASS wc{};wc.lpfnWndProc=windowProc;wc.hInstance=inst;wc.hCursor=LoadCursor(nullptr,IDC_HAND);
        wc.hIcon=LoadIcon(inst,MAKEINTRESOURCE(1));wc.lpszClassName=L"Studio.Xiaohei.Pet";RegisterClass(&wc);
        HWND h=CreateWindowEx(WS_EX_LAYERED|WS_EX_TOPMOST|WS_EX_TOOLWINDOW|WS_EX_NOACTIVATE,wc.lpszClassName,L"罗小黑桌宠",WS_POPUP,0,0,1,1,nullptr,nullptr,inst,nullptr);
        if(!h)return 2;
        state.h=h;state.init();ShowWindow(h,SW_SHOWNOACTIVATE);
        tray.cbSize=sizeof(tray);tray.hWnd=h;tray.uID=1;tray.uFlags=NIF_ICON|NIF_MESSAGE|NIF_TIP;
        tray.hIcon=wc.hIcon;tray.uCallbackMessage=WM_APP+1;wcscpy(tray.szTip,L"罗小黑桌宠 · 右键打开菜单");
        Shell_NotifyIcon(NIM_ADD,&tray);
        SetTimer(h,1,30,nullptr);
        int argc=0;auto argv=CommandLineToArgvW(GetCommandLine(),&argc);
        if(argc==3&&!wcscmp(argv[1],L"--updated")&&wstring(argv[2]).find(L"\\.xh-stage-")!=wstring::npos&&!wcscmp(PathFindFileName(argv[2]),L"ready")){
            state.tick();
            auto ack=CreateFile(argv[2],GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
            if(ack!=INVALID_HANDLE_VALUE){DWORD n;WriteFile(ack,"ok",2,&n,nullptr);CloseHandle(ack);}
        }
        LocalFree(argv);
        MSG m;while(GetMessage(&m,nullptr,0,0)>0){TranslateMessage(&m);DispatchMessage(&m);}
    }
    GdiplusShutdown(token);CoUninitialize();CloseHandle(mutex);return 0;
}
