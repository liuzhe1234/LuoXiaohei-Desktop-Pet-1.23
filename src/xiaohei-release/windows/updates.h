#pragma once
#include <commdlg.h>
#include <future>
#include <chrono>
#include <nlohmann/json.hpp>
using Json=nlohmann::json;
static NOTIFYICONDATA tray{};
static wstring artDirectory;
static const wchar_t *settingsKey=L"Software\\Studio.Xiaohei.WindowFriend";
static wstring wide(const string& value){
    int len=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,value.data(),int(value.size()),nullptr,0);
    wstring result(len,0);if(len)MultiByteToWideChar(CP_UTF8,0,value.data(),int(value.size()),result.data(),len);
    return result;
}
static DWORD setting(const wchar_t *name,DWORD fallback){
    DWORD value=0,n=sizeof(value);
    return RegGetValue(HKEY_CURRENT_USER,settingsKey,name,RRF_RT_REG_DWORD,nullptr,&value,&n)==ERROR_SUCCESS?value:fallback;
}
static void saveSetting(const wchar_t *name,DWORD value){
    RegSetKeyValue(HKEY_CURRENT_USER,settingsKey,name,REG_DWORD,&value,sizeof(value));
}
static wstring history(){
    wchar_t buf[8192]={};DWORD size=sizeof(buf);
    RegGetValue(HKEY_CURRENT_USER,settingsKey,L"History",RRF_RT_REG_SZ,nullptr,buf,&size);
    return buf;
}
static void recordUpdate(const wstring& note){
    wstring s=(note+L"\r\n\r\n"+history()).substr(0,4000);
    RegSetKeyValue(HKEY_CURRENT_USER,settingsKey,L"History",REG_SZ,s.c_str(),DWORD((s.size()+1)*sizeof(wchar_t)));
}
static string helper(wstring args){
    wchar_t buf[MAX_PATH]={};GetModuleFileName(nullptr,buf,MAX_PATH);PathRemoveFileSpec(buf);
    wstring exe=wstring(buf)+L"\\Update.exe",cmd=L"\""+exe+L"\" "+args;
    HANDLE readEnd,writeEnd;SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
    if(!CreatePipe(&readEnd,&writeEnd,&sa,0))return {};
    SetHandleInformation(readEnd,HANDLE_FLAG_INHERIT,0);
    STARTUPINFO si{sizeof(si)};si.dwFlags=STARTF_USESTDHANDLES;si.hStdOutput=writeEnd;
    PROCESS_INFORMATION pi{};
    bool started=CreateProcess(exe.c_str(),cmd.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,buf,&si,&pi);
    CloseHandle(writeEnd);string out;
    if(started){
        char chunk[4096];DWORD n;
        while(ReadFile(readEnd,chunk,sizeof(chunk),&n,nullptr)&&n){
            out.append(chunk,n);if(out.size()>65536||out=="READY\n")break;
        }
        CloseHandle(pi.hThread);CloseHandle(pi.hProcess);
    }
    CloseHandle(readEnd);return out;
}
struct Updates {
    future<string> job;
    bool manual=false,loading=false,automatic=!setting(L"ManualOnly",0);
    double next=0,pause=9;
    Json pending,program;
    wstring version=L"罗小黑桌宠 1.24.1";
    void notice(const wstring& message){
        auto n=tray;n.uFlags=NIF_INFO;n.dwInfoFlags=NIIF_INFO|NIIF_NOSOUND;
        lstrcpyn(n.szInfoTitle,L"罗小黑桌宠",64);lstrcpyn(n.szInfo,message.c_str(),256);
        Shell_NotifyIcon(NIM_MODIFY,&n);
    }
    void run(wstring args,bool explicitRequest=false){
        if(job.valid()){if(explicitRequest)notice(L"正在检查，请稍等一下。");return;}
        loading=args==L"load";manual=explicitRequest;
        job=async(launch::async,helper,move(args));
    }
    void prompt(HWND h){
        wstring body=wide(program.at("Notes").get<string>())+L"\n\n现在更新到 "+wide(program.at("Version").get<string>())+L" 吗？只会重启桌宠。选择「否」可稍后更新。";
        if(MessageBox(h,body.c_str(),L"小黑准备好更新了",MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2)==IDYES)
            run(L"apply "+to_wstring(program.at("Seq").get<int>()),true);
    }
    void menu(HMENU parent){
        HMENU sub=CreatePopupMenu();
        AppendMenu(sub,MF_GRAYED,0,version.c_str());AppendMenu(sub,MF_SEPARATOR,0,nullptr);
        AppendMenu(sub,0,21,program.is_null()?L"检查更新…":L"安装已下载的更新…");
        AppendMenu(sub,automatic?MF_CHECKED:0,22,L"自动检查并更新素材");
        AppendMenu(sub,0,23,L"导入更新包…");AppendMenu(sub,0,24,L"更新记录");
        AppendMenu(parent,MF_POPUP,UINT_PTR(sub),L"版本与更新");
    }
    void command(HWND h,int cmd){
        if(cmd==21){if(program.is_null())run(L"check",true);else prompt(h);}
        if(cmd==22){automatic=!automatic;saveSetting(L"ManualOnly",!automatic);next=0;}
        if(cmd==23){
            wchar_t file[MAX_PATH]={};OPENFILENAME of{sizeof(of)};
            of.hwndOwner=h;of.lpstrFilter=L"小黑签名更新包 (*.xh)\0*.xh\0\0";of.lpstrFile=file;of.nMaxFile=MAX_PATH;
            of.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST;
            if(GetOpenFileName(&of))run(L"import \""+wstring(file)+L"\"",true);
        }
        if(cmd==24)MessageBox(h,(history()+L"1.24.1 · 双端安装包版本同步，Windows 保留原有互动\n1.24 · 低处松手摊成猫毯，鼻尖左右都能闭眼探嗅\n1.23 · 修复眼周移动时的闪烁和动作切换黑影\n1.22 · 饭点开饭，久等会无聊发呆，简化点击互动\n1.21 · 眼睛会跟着光标转，安静时偶尔偷偷挪步\n1.20 · 修复前爪轮廓、动作衔接和摸脸反馈\n1.19 · 加入素材热更新和程序更新提醒").c_str(),L"小黑的更新记录",MB_OK);
    }
    bool poll(HWND h,double t){
        if(!job.valid()){
            if(automatic&&t>=next&&program.is_null()){next=t+6*3600;run(L"check");}
            return false;
        }
        if(job.wait_for(chrono::seconds(0))!=future_status::ready)return false;
        try{
            auto data=job.get();if(data=="READY\n")return true;
            auto r=Json::parse(data);string status=r.at("Status");
            if(!r.at("Assets").is_null())pending=r;
            if(!r.at("Program").is_null()){
                program=r.at("Program");if(manual)prompt(h);else notice(L"有新版本啦，右键小黑就能更新。");
            }else if(manual){
                if(status=="current")MessageBox(h,L"已经是最新版本啦。",L"罗小黑桌宠",MB_OK);
                else if(status=="source")MessageBox(h,L"更新地址已设置，可以检查更新了。",L"罗小黑桌宠",MB_OK);
                else if(status=="unconfigured")MessageBox(h,L"测试版暂未连接更新服务。请在「版本与更新」中选择「导入更新包」，打开收到的 .xh 文件。",L"罗小黑桌宠",MB_OK);
                else if(status=="error")throw runtime_error("update");
            }
        }catch(...){if(manual)MessageBox(h,L"这次更新没成功，请检查网络、文件签名和系统版本。小黑可以继续使用。",L"罗小黑桌宠",MB_ICONWARNING);}
        return false;
    }
    void activate(){
        auto item=pending.at("Assets");wstring v=wide(item.at("Version").get<string>());
        version=L"程序 1.24.1 · 素材 "+v;
        artDirectory=wide(pending.at("Directory").get<string>());
        pause=pending.at("Pause").get<double>();if(pause<2||pause>30)pause=9;
        if(pending.at("Status")!="current"){
            recordUpdate(L"素材 "+v+L" · "+wide(item.at("Notes").get<string>()));
            notice(L"喵，换好啦！  "+v);
        }
        pending=nullptr;
    }
};
