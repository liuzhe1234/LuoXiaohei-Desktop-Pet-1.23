// Link against the same sprite resources as the app. No pointer injection.
#include "pet.cpp"
#include <cstdio>
int main() {
    GdiplusStartupInput options;
    ULONG_PTR token;
    if(GdiplusStartup(&token,&options,nullptr)!=Ok)return 2;
    HWND window=CreateWindowEx(WS_EX_LAYERED|WS_EX_TOOLWINDOW,L"STATIC",L"Probe",WS_POPUP,0,0,1,1,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    if(!window)return 3;
    int failures=0;
    for(double scale:{.5,.64,.85,1.0}){
        for(string input:{"nose","approach","chin","air","fast","dwell","sniff","hold","paw","tail"}){
            Pet p;
            p.x=310;p.y=324;p.s=scale;p.wander=p.idle=now()+99;
            double t=now();
            auto paint=[&](){
                auto clip=clips.at(p.mood.empty()?"lick":p.mood);
                int i=0;
                while(!p.mood.empty()&&i+1<clip.count&&clip.data[i].t<=t-p.started)i++;
                p.canvas.paint(window,clip.data[i],p.x,p.y,p.s);
            };
            paint();
            auto sample=[&](int x,int y,double dt){
                POINT point{lround(p.x+(x-110)*scale),lround(p.y+(y-224)*scale)};
                p.pointer(point,t);p.prev=point;t+=dt;paint();
            };
            p.prev={lround(p.x-55*scale),lround(p.y-98*scale)};
            bool ok=false;
            if(input=="nose"){
                for(int x=55;x<=147;x+=4)sample(x,126,.04);
                ok=p.mood=="rub";
            }else if(input=="approach"){
                p.prev={lround(p.x+150*scale),lround(p.y-109*scale)};
                sample(193,115,.036);
                for(int x=159;x>=67;x-=4)sample(x,103,.036);
                ok=p.mood=="rub";
            }else if(input=="chin"){
                for(int i=0;i<20;i++)sample(i%2?120:106,155,.08);
                ok=p.mood=="chin";
            }else if(input=="air"){
                ok=p.hit(78,7).empty();
            }else if(input=="fast"){
                for(int x=55;x<=155;x+=20)sample(x,95,.015);
                ok=p.mood!="rub";
            }else if(input=="dwell"){
                for(int i=0;i<80;i++)sample(102,116,.02);
                ok=p.mood=="gaze";
            }else if(input=="sniff"){
                for(int i=0;i<80;i++)sample(92,146,.02);
                ok=p.mood=="sniff_left" && p.noseStep==-1;
            }else if(input=="hold"){
                p.play("rub");double first=p.started;
                for(int i=0;i<28;i++)sample(i%2?84:95,94,.03);
                ok=p.mood=="rub"&&p.started==first;
            }else if(input=="paw"){ok=p.hit(79,172)=="paw"&&p.hit(124,209)=="paw";}
            else ok=p.hit(174,189)=="tail";
            printf("%s %.2f %s %s\n",ok?"PASS":"FAIL",scale,input.c_str(),p.mood.c_str());
            if(!ok)failures++;
        }
    }
    DestroyWindow(window);GdiplusShutdown(token);
    return failures?1:0;
}
