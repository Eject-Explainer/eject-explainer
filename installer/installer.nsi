; Per-user installer: no administrator rights. Build with build.cmd.
Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"

!ifndef VERSION
  !error "Pass /DVERSION=x.y.z"
!endif
!define APP "Eject Explainer"
!define EXE "EjectExplainer.exe"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\EjectExplainer"

Name "${APP}"
OutFile "..\dist\release\EjectExplainer-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\EjectExplainer"
RequestExecutionLevel user
SetCompressor /SOLID lzma

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "${APP} Setup"
VIAddVersionKey "LegalCopyright" "MIT License"

!define MUI_ICON "..\assets\icon.ico"
!define MUI_UNICON "..\assets\icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!insertmacro MUI_PAGE_LICENSE "..\LICENSE"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Wait up to 10 seconds for a running copy to close.
!macro WaitForApp un
Function ${un}WaitForApp
  ; The app lives in the system tray, so ask it to exit.
  FindWindow $0 "EjectExplainerTray"
  StrCmp $0 0 +2
  System::Call 'user32::PostMessageW(p r0, i 0x8003, p 0, p 0)'
  StrCpy $1 0
  loop:
    System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "EjectExplainerMutex") p .r0'
    StrCmp $0 0 done
    System::Call 'kernel32::CloseHandle(p r0)'
    IntOp $1 $1 + 1
    IntCmp $1 20 busy 0 busy
    Sleep 500
    Goto loop
  busy:
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Close ${APP} and try again." /SD IDCANCEL IDRETRY retry
    SetErrorLevel 1
    Abort
  retry:
    StrCpy $1 0
    Goto loop
  done:
FunctionEnd
!macroend
!insertmacro WaitForApp ""
!insertmacro WaitForApp "un."

Section "Install"
  Call WaitForApp
  RMDir /r "$INSTDIR\_internal"
  SetOutPath "$INSTDIR"
  File /r "..\dist\EjectExplainer\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\${EXE}"

  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "Eject Explainer project"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${UNKEY}" "EstimatedSize" $0
SectionEnd

; The auto-updater runs the installer with /S /RELAUNCH.
Function .onInstSuccess
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/RELAUNCH" $1
  IfErrors done
  Exec '"$INSTDIR\${EXE}"'
  done:
FunctionEnd

Section "Uninstall"
  Call un.WaitForApp
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "EjectExplainer"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run" "EjectExplainer"
  Delete "$SMPROGRAMS\${APP}.lnk"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
