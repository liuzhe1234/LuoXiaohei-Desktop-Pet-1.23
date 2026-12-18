#define NOMINMAX
#include <windows.h>
#include <shlobj.h>
#include <commctrl.h>
#include <string>
#include <stdexcept>
#include <vector>
using namespace std;
const wchar_t *runKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
const wchar_t *appKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Studio.Xiaohei.WindowFriend";
const wchar_t *runName=L"Studio.Xiaohei.WindowFriend";
const wchar_t *title=L"罗小黑桌宠";
wstring folder(int kind){
    wchar_t p[MAX_PATH];if(FAILED(SHGetFolderPath(nullptr,kind|CSIDL_FLAG_CREATE,nullptr,0,p)))throw runtime_error("folder");
    return p;
}
wstring root,exe,removePath,desktop,start;
wstring quoted(const wstring& p){return L"\""+p+L"\"";}
void set(const wchar_t *key,const wchar_t *name,const wstring& val){
    if(RegSetKeyValue(HKEY_CURRENT_USER,key,name,REG_SZ,val.c_str(),DWORD((val.size()+1)*2))!=ERROR_SUCCESS)throw runtime_error("registry");
}
void clearRun(){
    auto status=RegDeleteKeyValue(HKEY_CURRENT_USER,runKey,runName);
    if(status!=ERROR_SUCCESS&&status!=ERROR_FILE_NOT_FOUND&&status!=ERROR_PATH_NOT_FOUND)throw runtime_error("startup");
}
void closePet(){
    auto h=FindWindow(L"Studio.Xiaohei.Pet",nullptr);
    if(!h)return;
    DWORD pid=0;GetWindowThreadProcessId(h,&pid);
    auto proc=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|SYNCHRONIZE,FALSE,pid);
    wchar_t path[MAX_PATH];DWORD size=MAX_PATH;
    if(proc&&QueryFullProcessImageName(proc,0,path,&size)&&!_wcsicmp(path,exe.c_str())){
        PostMessage(h,WM_CLOSE,0,0);if(WaitForSingleObject(proc,12000)!=WAIT_OBJECT_0){CloseHandle(proc);throw runtime_error("running");}
    }
    if(proc)CloseHandle(proc);
}
bool launch(const wstring& path,const wchar_t *args=nullptr){
    return INT_PTR(ShellExecute(nullptr,L"open",path.c_str(),args,nullptr,SW_SHOWNORMAL))>32;
}
#ifdef UNINSTALL
void erase(const wstring& name){
    if(!DeleteFile(name.c_str())&&GetLastError()!=ERROR_FILE_NOT_FOUND&&GetLastError()!=ERROR_PATH_NOT_FOUND)throw runtime_error("delete");
}
int run(LPWSTR arg){
    if(wcscmp(arg,L"/finish")){
        if(MessageBox(nullptr,L"要卸载罗小黑桌宠吗？快捷方式和自动启动设置也会一并移除。",title,MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2)!=IDYES)return 0;
        wchar_t tmp[MAX_PATH],name[MAX_PATH];
        if(!GetTempPath(MAX_PATH,tmp)||!GetTempFileName(tmp,L"Xhr",0,name))throw runtime_error("temp");
        wstring file=wstring(name)+L".exe";DeleteFile(name);
        if(!CopyFile(removePath.c_str(),file.c_str(),TRUE)||!launch(file,L"/finish"))throw runtime_error("uninstall");
        return 0;
    }
    closePet();clearRun();
    erase(root+L"\\Update.exe");erase(exe);erase(desktop);erase(start);erase(root+L"\\NOTICE.txt");
    for(int i=0;i<50&&GetFileAttributes(removePath.c_str())!=INVALID_FILE_ATTRIBUTES;i++){
        if(DeleteFile(removePath.c_str()))break;
        Sleep(80);
    }
    if(GetFileAttributes(removePath.c_str())!=INVALID_FILE_ATTRIBUTES)throw runtime_error("locked");
    RemoveDirectory(root.c_str());RegDeleteTree(HKEY_CURRENT_USER,appKey);
    MessageBox(nullptr,L"已卸载罗小黑桌宠。",title,MB_OK|MB_ICONINFORMATION);
    return 0;
}
#else
void shortcut(const wstring& path){
    IShellLink *link=nullptr;
    if(FAILED(CoCreateInstance(CLSID_ShellLink,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&link))))throw runtime_error("link");
    IPersistFile *file=nullptr;
    HRESULT hr=link->SetPath(exe.c_str());
    if(SUCCEEDED(hr))hr=link->SetWorkingDirectory(root.c_str());
    if(SUCCEEDED(hr))hr=link->QueryInterface(IID_PPV_ARGS(&file));
    if(SUCCEEDED(hr))hr=file->Save(path.c_str(),TRUE);
    if(file)file->Release();
    link->Release();
    if(FAILED(hr))throw runtime_error("save");
}
void extract(int id,const wstring& path){
    auto h=FindResource(nullptr,MAKEINTRESOURCE(id),RT_RCDATA);
    DWORD len=SizeofResource(nullptr,h),written=0;
    auto bytes=LockResource(LoadResource(nullptr,h));
    if(!len||!bytes)throw runtime_error("resource");
    auto file=CreateFile(path.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(file==INVALID_HANDLE_VALUE)throw runtime_error("file");
    bool ok=WriteFile(file,bytes,len,&written,nullptr)&&len==written&&FlushFileBuffers(file);
    CloseHandle(file);if(!ok)throw runtime_error("write");
}
void install(HWND h){
    auto result=SHCreateDirectoryEx(nullptr,root.c_str(),nullptr);
    if(result&&result!=ERROR_ALREADY_EXISTS)throw runtime_error("mkdir");
    wchar_t temp[MAX_PATH];if(!GetTempFileName(root.c_str(),L"Xhi",0,temp))throw runtime_error("temp");
    DeleteFile(temp);if(!CreateDirectory(temp,nullptr))throw runtime_error("stage");
    vector<wstring> names={exe,removePath,root+L"\\NOTICE.txt",root+L"\\Update.exe",start};
    if(IsDlgButtonChecked(h,10))names.push_back(desktop);
    vector<wstring> stages,backups;
    size_t changed=0;
    try{
        for(size_t i=0;i<names.size();i++){
            stages.push_back(wstring(temp)+L"\\"+to_wstring(i)+(i>=4?L".lnk":L".bin"));
            backups.push_back(stages.back()+L".old");
            if(i<4)extract(40+i,stages.back());else shortcut(stages.back());
            SendDlgItemMessage(h,13,PBM_SETPOS,20+i*15,0);
        }
        closePet();
        for(size_t i=0;i<names.size();i++){
            auto target=names[i].c_str();
            if(GetFileAttributes(target)!=INVALID_FILE_ATTRIBUTES&&!MoveFile(target,backups[i].c_str()))throw runtime_error("busy");
            changed++;
            if(!MoveFile(stages[i].c_str(),target))throw runtime_error("move");
        }
        set(appKey,L"DisplayName",title);set(appKey,L"DisplayIcon",exe);set(appKey,L"DisplayVersion",L"1.24.1");
        set(appKey,L"InstallLocation",root);set(appKey,L"UninstallString",quoted(removePath));
        DWORD size=66500,yes=1;
        RegSetKeyValue(HKEY_CURRENT_USER,appKey,L"EstimatedSize",REG_DWORD,&size,sizeof(size));
        for(auto k:{L"NoModify",L"NoRepair"})RegSetKeyValue(HKEY_CURRENT_USER,appKey,k,REG_DWORD,&yes,sizeof(yes));
        for(auto& b:backups)for(int retry=0;retry<40;retry++){if(DeleteFile(b.c_str())||GetLastError()==ERROR_FILE_NOT_FOUND)break;Sleep(100);}
        if(names.size()==5)DeleteFile(desktop.c_str());
        RemoveDirectory(temp);
    }catch(...){
        for(size_t i=0;i<changed;i++){
            DeleteFile(names[i].c_str());MoveFile(backups[i].c_str(),names[i].c_str());
        }
        for(auto& p:stages)DeleteFile(p.c_str());
        RemoveDirectory(temp);throw;
    }
}
int page=0;
void show(HWND h,int p){
    page=p;
    auto visible=[&](int i,bool yes){ShowWindow(GetDlgItem(h,i),yes?SW_SHOW:SW_HIDE);};
    visible(10,p==1);visible(11,p==3);visible(12,p==3);visible(13,p==2);visible(15,p==1);visible(IDCANCEL,p<=1);
    const wchar_t *heads[]={L"欢迎安装罗小黑桌宠",L"准备安装",L"正在安装罗小黑桌宠…",L"安装成功"};
    const wchar_t *buttons[]={L"下一步(&N)",L"安装(&I)",L"安装中",L"完成(&F)"};
    wstring info[]={L"让小黑坐在窗沿，安静陪你工作。\n\n安装仅对当前用户生效，约需 66 MB 磁盘空间。",L"安装位置\n"+root+L"\n\n将添加到开始菜单，更新时会关闭旧版。",L"正在复制程序和动作素材，请稍候。",L"希望每次开机登录后都见到小黑吗？\n\n你也可以稍后在系统的「启动应用」里管理它。"};
    SetDlgItemText(h,8,heads[p]);SetDlgItemText(h,9,info[p].c_str());SetDlgItemText(h,IDOK,buttons[p]);
    EnableWindow(GetDlgItem(h,IDOK),p!=2);
    if(p!=2)SetFocus(GetDlgItem(h,IDOK));
}
INT_PTR CALLBACK wizard(HWND h,UINT msg,WPARAM wp,LPARAM){
    if(msg==WM_INITDIALOG){
        SendMessage(h,WM_SETICON,ICON_BIG,LPARAM(LoadIcon(GetModuleHandle(nullptr),MAKEINTRESOURCE(1))));
        CheckDlgButton(h,10,BST_CHECKED);CheckDlgButton(h,12,BST_CHECKED);
        CheckDlgButton(h,11,RegGetValue(HKEY_CURRENT_USER,runKey,runName,RRF_RT_REG_SZ,nullptr,nullptr,nullptr)==ERROR_SUCCESS?BST_CHECKED:BST_UNCHECKED);
        show(h,0);return FALSE;
    }
    if(msg==WM_CLOSE||(msg==WM_COMMAND&&LOWORD(wp)==IDCANCEL)){
        if(page!=2)EndDialog(h,0);
        return TRUE;
    }
    if(msg!=WM_COMMAND)return FALSE;
    if(LOWORD(wp)==15&&page==1){show(h,0);return TRUE;}
    if(LOWORD(wp)!=IDOK)return FALSE;
    try{
        if(page==0)show(h,1);
        else if(page==1){show(h,2);UpdateWindow(h);install(h);show(h,3);}
        else if(page==3){
            if(IsDlgButtonChecked(h,11))set(runKey,runName,quoted(exe));else clearRun();
            if(IsDlgButtonChecked(h,12)&&!launch(exe))MessageBox(h,L"请从开始菜单打开罗小黑桌宠。",title,MB_ICONWARNING);
            EndDialog(h,0);
        }
    }catch(...){
        MessageBox(h,page==3?L"无法保存自动启动选项，请检查系统权限。":L"无法完成安装。请退出正在运行的小黑，并检查剩余空间和文件夹权限后重试。",title,MB_ICONERROR);
        if(page==2)show(h,1);
    }
    return TRUE;
}
int run(LPWSTR){
    INITCOMMONCONTROLSEX c{sizeof(c),ICC_PROGRESS_CLASS};InitCommonControlsEx(&c);
    return DialogBox(GetModuleHandle(nullptr),MAKEINTRESOURCE(100),nullptr,wizard);
}
#endif
int WINAPI wWinMain(HINSTANCE,HINSTANCE,LPWSTR arg,int){
    SetProcessDPIAware();CoInitialize(nullptr);
    auto mutex=CreateMutex(nullptr,FALSE,L"Local\\Studio.Xiaohei.Setup");
    if(GetLastError()==ERROR_ALREADY_EXISTS&&wcscmp(arg,L"/finish"))return 0;
    int result=1;
    try{
        root=folder(CSIDL_LOCAL_APPDATA)+L"\\Programs\\Xiaohei";
        exe=root+L"\\Xiaohei.exe";removePath=root+L"\\Remove.exe";
        desktop=folder(CSIDL_DESKTOPDIRECTORY)+L"\\罗小黑桌宠.lnk";start=folder(CSIDL_PROGRAMS)+L"\\罗小黑桌宠.lnk";
        result=run(arg);
    }catch(...){MessageBox(nullptr,L"操作未完成，请退出罗小黑桌宠后重试。",title,MB_ICONERROR);}
    CloseHandle(mutex);CoUninitialize();return result;
}
