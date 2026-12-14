// Only run in an isolated Wine prefix. Exercise the same pipe and state as the pet.
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#include <shlwapi.h>
#include <string>
#include <cstdio>
#include <stdexcept>
using namespace std;
#include "updates.h"
int main(){
    Updates u;u.automatic=false;
    auto run=[&](wstring args){
        u.run(args);
        for(int i=0;i<400&&u.job.valid();i++){u.poll(nullptr,0);Sleep(25);}
        if(u.job.valid()||u.pending.is_null())throw runtime_error("no signed result");
        u.activate();
    };
    run(L"import first.xh");
    if(u.pause!=5||history().find(L"1.19.1")==wstring::npos)return 1;
    puts("PASS signed import and version history");
    run(L"load");if(u.pause!=5)return 2;
    puts("PASS offline restore");
    run(L"import restore.xh");if(u.pause!=9)return 3;
    puts("PASS signed rollback");
    if(Json::parse(helper(L"import first.xh")).at("Status")!="current")return 4;
    puts("PASS replay blocked");
}
