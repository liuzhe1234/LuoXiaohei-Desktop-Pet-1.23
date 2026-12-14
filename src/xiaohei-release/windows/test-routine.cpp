// Link with pet.o, use the production action dispatcher with a simulated clock.
#include "pet.cpp"
#include <cassert>
#include <cstdio>
int main(){
    GdiplusStartupInput options; ULONG_PTR token;
    if(GdiplusStartup(&token,&options,nullptr)!=Ok)return 2;
    for(int hour=0;hour<24;++hour){
        Pet p; p.routine=xhRoutineStart(0);
        p.schedule(0,hour);
        p.schedule(4.99,hour);assert(p.original<0);
        p.schedule(5,hour);
        if(hour!=12 && hour!=18){assert(p.original<0);continue;}
        for(int pass=0;pass<3;pass++){
            for(int id:{5,6,7,8}){
                assert(p.original==id);
                double end=p.until;p.schedule(end-.01,hour);assert(p.original==id);
                p.schedule(end,hour);
                if(id==8){
                    assert(p.mood.empty());
                    p.schedule(end+39.99,hour);assert(p.mood.empty());
                    p.schedule(end+40,hour);
                }
            }
        }
        double when=p.started;
        p.schedule(when+1,hour+1);assert(p.routine.playing==0 && p.original<0);
        p.schedule(when+16,hour+1);assert(p.original==12);
    }
    printf("PASS 24 local hours, 3 full cycles at each meal, cutoffs and breaks\n");
    {
        Pet p;
        double t=now();p.schedule(t,12);p.schedule(t+5,12);assert(p.original==5);
        p.zone="body";p.touch();assert(p.original==2);
        p.schedule(t+6,18);p.schedule(t+11,18);assert(p.original==5);
        p.routine=xhRoutineStart(t);p.play("");
        p.schedule(t+179.99,10);assert(p.original<0);
        p.schedule(t+180,10);assert(p.original==12);
        p.schedule(t+480,10);assert(p.original==11);
        p.schedule(t+780,10);assert(p.original==12);
        p.notice(t+782);p.schedule(t+961,10);assert(p.original<0);
        p.schedule(t+962,10);assert(p.original==12);
        p.zone="body";p.touch();assert(p.original==2);
        for(int i=0;i<5;i++){p.touch();assert(p.original==2);}
        p.play("");p.zone="nose";p.touch();assert(p.original==2);
        p.play("");p.zone="body";p.touch();assert(p.mood=="tilt");
        p.touch();assert(p.mood=="shield");double shield=p.started;
        p.touch();assert(p.mood=="shield" && p.started==shield);
        p.settle();assert(p.mood.empty());
        p.zone="flank";
        for(int id:{0,1,3,0,1,3}){p.touch();assert(p.original==id);}
        p.play("stretch");p.zone="paw";p.touch();assert(p.mood=="five");
        p.settle();assert(p.original==4);
        p.play("rub");p.settle();assert(p.original==0);
        printf("PASS interrupted meal, dinner reset, 3/8/13 minutes, attention, nose, chest, flank, high five and rub\n");
    }
    GdiplusShutdown(token);
}
