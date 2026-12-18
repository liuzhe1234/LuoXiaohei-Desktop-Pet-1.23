// Runs the real wizard through window messages. Only use in a throwaway Wine prefix.
#include <windows.h>
#include <cstdio>
#include <cwchar>
#include <shlobj.h>
#include <string>
#include <stdexcept>
using namespace std;
void check(bool good,const char *message){if(!good){printf("FAIL %s\n",message);exit(1);}printf("OK %s\n",message);fflush(stdout);}
HWND waitWindow(const wchar_t *name,const wchar_t *type=L"#32770"){
    for(int i=0;i<200;++i){if(auto h=FindWindow(type,name))return h;Sleep(100);}
    return nullptr;
}
void click(HWND h,int id){PostMessage(h,WM_COMMAND,MAKEWPARAM(id,BN_CLICKED),(LPARAM)GetDlgItem(h,id));Sleep(250);}
void launch(wstring path){
    STARTUPINFO s{sizeof(s)};PROCESS_INFORMATION p{};
    check(CreateProcess(path.c_str(),nullptr,nullptr,nullptr,FALSE,0,nullptr,nullptr,&s,&p),"launch");
    CloseHandle(p.hThread);CloseHandle(p.hProcess);
}
int main(){
    wchar_t dir[260];SHGetFolderPath(nullptr,CSIDL_LOCAL_APPDATA,nullptr,0,dir);
    wstring root=wstring(dir)+L"\\Programs\\Xiaohei";
    const wchar_t* name=L"罗小黑桌宠 1.24.1 安装向导";
    auto enabled=[](){return RegGetValue(HKEY_CURRENT_USER,L"Software\\Microsoft\\Windows\\CurrentVersion\\Run",L"Studio.Xiaohei.WindowFriend",RRF_RT_REG_SZ,nullptr,nullptr,nullptr)==0;};
    for(int round=0;round<4;round++){
        launch(L"Xiaohei-Windows-x64.exe");HWND h=waitWindow(name);check(h,"welcome");
        click(h,IDOK);check(IsWindowVisible(GetDlgItem(h,10)),"desktop shortcut option");
        if(round==0){click(h,IDCANCEL);Sleep(4000);check(!IsWindowVisible(h),"cancel");continue;}
        click(h,IDOK);
        for(int i=0;i<240&&!IsWindowVisible(GetDlgItem(h,11));i++)Sleep(100);
        check(IsWindowVisible(GetDlgItem(h,11)),"finish page");
        check((IsDlgButtonChecked(h,11)==BST_CHECKED)==(round==3),"initial state");
        if(round!=1)SendDlgItemMessage(h,11,BM_CLICK,0,0);
        click(h,IDOK);Sleep(4300);
        check(enabled()==(round==2),"startup registry matches choice");
        check(waitWindow(L"罗小黑桌宠",L"Studio.Xiaohei.Pet"),"pet running");
    }
    launch(root+L"\\Remove.exe");
    HWND prompt=waitWindow(L"罗小黑桌宠");check(prompt&&GetDlgItem(prompt,IDYES),"uninstall confirmation");
    click(prompt,IDYES);
    for(int i=0;i<250&&GetFileAttributes((root+L"\\Remove.exe").c_str())!=INVALID_FILE_ATTRIBUTES;i++)Sleep(100);
    HWND result=waitWindow(L"罗小黑桌宠");check(result,"uninstaller result");
    wchar_t message[400]={};GetDlgItemText(result,65535,message,400);
    click(result,IDOK);Sleep(600);
    check(GetFileAttributes((root+L"\\Xiaohei.exe").c_str())==INVALID_FILE_ATTRIBUTES,"removed exe");
    check(GetFileAttributes((root+L"\\Remove.exe").c_str())==INVALID_FILE_ATTRIBUTES,"removed uninstaller");
    check(!enabled(),"removed login entry");
    check(RegGetValue(HKEY_CURRENT_USER,L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Studio.Xiaohei.WindowFriend",L"DisplayName",RRF_RT_REG_SZ,nullptr,nullptr,nullptr)!=0,"removed uninstall registration");
}
