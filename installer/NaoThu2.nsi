; Bản cài Não thứ 2 - mọi thứ nằm trong 1 thư mục trên ổ F
Unicode true
SetCompressor /SOLID lzma
!define /ifndef VERSION "1.0.0"
!define /ifndef BUILD "..\build"
!define /ifndef APP "..\app"
!define DRIVE "F:"

Name "Não thứ 2"
OutFile "..\dist\NaoThu2-CaiDat-${VERSION}.exe"
InstallDir "${DRIVE}\NaoThu2"
RequestExecutionLevel user
ShowInstDetails show
BrandingText "Não thứ 2 ${VERSION}"

!include "MUI2.nsh"
!define MUI_ICON "nao.ico"
!define MUI_UNICON "nao.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Cài Não thứ 2"
!define MUI_WELCOMEPAGE_TEXT "Kho kiến thức chạy ngay trên máy anh.$\r$\n$\r$\nToàn bộ phần mềm, dữ liệu, chỉ mục AI và file xuất đều nằm trong 1 thư mục: ${DRIVE}\NaoThu2.$\r$\n$\r$\nCài không cần mạng, Python và mọi thư viện đã có sẵn trong bản cài."
!define MUI_DIRECTORYPAGE_TEXT_TOP "Chỉ được cài trên ổ ${DRIVE}. Nên giữ nguyên ${DRIVE}\NaoThu2."
!define MUI_FINISHPAGE_RUN "$INSTDIR\NaoThu2.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Mở Não thứ 2 ngay"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Vietnamese"

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=${LANG_VIETNAMESE} "ProductName" "Não thứ 2"
VIAddVersionKey /LANG=${LANG_VIETNAMESE} "FileDescription" "Bản cài Não thứ 2"
VIAddVersionKey /LANG=${LANG_VIETNAMESE} "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_VIETNAMESE} "LegalCopyright" "Công Bình Medical"

Function .onInit
  IfFileExists "${DRIVE}\*.*" +3
    MessageBox MB_ICONSTOP "Không thấy ổ ${DRIVE}.$\r$\nNão thứ 2 chỉ cài và lưu trên ổ ${DRIVE}. Hãy cắm hoặc mở ổ ${DRIVE} rồi chạy lại."
    Abort
FunctionEnd

Function .onVerifyInstDir
  StrCpy $0 $INSTDIR 2
  StrCmp $0 "${DRIVE}" +2
    Abort
FunctionEnd

Section "Não thứ 2 (bắt buộc)" SecMain
  SectionIn RO
  ; Tắt Não thứ 2 đang chạy (chỉ các tiến trình Python nằm trong thư mục cài) để chép đè không bị khóa file
  DetailPrint "Đang tắt Não thứ 2 đang chạy (nếu có)..."
  nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Process python,pythonw,basic-memory -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like \"$INSTDIR\*\" } | Stop-Process -Force"'
  Sleep 1500
  RMDir /r "$INSTDIR\PhanMem\_capnhat"   ; bỏ bản cập nhật tải dở/cũ: cài bản đầy đủ là bản mới nhất
  SetOutPath "$INSTDIR\PhanMem"
  File "${APP}\bonao.py"
  File "${BUILD}\VERSION"
  File /r "${APP}\web"
  File /r "${APP}\mau-thu-muc"
  SetOutPath "$INSTDIR\PhanMem\python"
  File /r "${BUILD}\python\*.*"
  SetOutPath "$INSTDIR\PhanMem\cai-dat"
  File "cau_hinh_ai.py"
  File "cai-dat-ai.cmd"
  SetOutPath "$INSTDIR"
  File "${BUILD}\NaoThu2.exe"
  File "..\HUONG-DAN.md"
  ; Dữ liệu: chỉ tạo mẫu PARA khi chưa có, KHÔNG BAO GIỜ ghi đè dữ liệu cũ
  IfFileExists "$INSTDIR\DuLieu\*.*" +3
    CreateDirectory "$INSTDIR\DuLieu"
    CopyFiles /SILENT "$INSTDIR\PhanMem\mau-thu-muc\*.*" "$INSTDIR\DuLieu"
  CreateDirectory "$INSTDIR\Xuat"
  CreateDirectory "$INSTDIR\HeThong\tam"
  WriteUninstaller "$INSTDIR\GoCaiDat.exe"
SectionEnd

Section "Kết nối AI: Basic Memory, tìm theo ý nghĩa 5 ngôn ngữ, đổi Word/PDF/Excel sang Markdown" SecAI
  SetOutPath "$INSTDIR\HeThong\uv"
  File "${BUILD}\uv\uv.exe"
  SetOutPath "$INSTDIR\HeThong\goi"
  File "${BUILD}\goi\*.*"
  SetOutPath "$INSTDIR\HeThong\basic-memory\fastembed_cache"
  File /r "${BUILD}\fastembed_cache\*.*"
  DetailPrint "Đang cài Basic Memory và bộ chuyển đổi (không cần mạng), mất 1-3 phút..."
  nsExec::ExecToLog '"$INSTDIR\PhanMem\cai-dat\cai-dat-ai.cmd" "$INSTDIR"'
  Pop $0
  StrCmp $0 "0" +2
    MessageBox MB_ICONEXCLAMATION "Phần Kết nối AI chưa cài xong. Xem $INSTDIR\HeThong\cai-dat-ai.log và gửi cho người hỗ trợ.$\r$\nPhần mềm chính vẫn dùng được."
SectionEnd

Section "Tự nối các AI trên máy: Claude, ChatGPT, Cursor... (sửa file cấu hình của AI ở ổ C, có sao lưu)" SecClaude
  nsExec::ExecToLog '"$INSTDIR\PhanMem\python\python.exe" "$INSTDIR\PhanMem\cai-dat\cau_hinh_ai.py" "$INSTDIR" --claude'
  Pop $0
SectionEnd

Section /o "Lối tắt trên Desktop (lối tắt nằm ở ổ C)" SecDesk
  CreateShortCut "$DESKTOP\Não thứ 2.lnk" "$INSTDIR\NaoThu2.exe" "" "$INSTDIR\NaoThu2.exe" 0
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "Phần mềm, Python riêng và mẫu thư mục PARA. Dữ liệu ở ${DRIVE}\NaoThu2\DuLieu."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAI} "Cho Claude, ChatGPT, Cursor, VS Code... đọc và ghi vào Não thứ 2. Tìm theo ý nghĩa tiếng Việt, Anh, Trung, Hàn, Nhật. Tự đổi Word, PDF, Excel, PowerPoint sang Markdown."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecClaude} "Nối Não thứ 2 vào mọi AI đã cài: Claude Desktop, ChatGPT Desktop, Claude Code, Codex, Gemini CLI, Cursor, Windsurf, VS Code, LM Studio. Sao lưu cấu hình cũ ở ${DRIVE}\NaoThu2\KetNoiAI\ban-sao."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesk} "Tạo lối tắt trên màn hình. Bỏ chọn nếu muốn tuyệt đối không ghi gì ra ổ C."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  IfFileExists "$INSTDIR\PhanMem\python\python.exe" 0 +2
    nsExec::ExecToLog '"$INSTDIR\PhanMem\python\python.exe" "$INSTDIR\PhanMem\cai-dat\cau_hinh_ai.py" "$INSTDIR" --go-claude'
  RMDir /r "$INSTDIR\PhanMem"
  RMDir /r "$INSTDIR\HeThong"
  Delete "$INSTDIR\NaoThu2.exe"
  Delete "$INSTDIR\HUONG-DAN.md"
  Delete "$DESKTOP\Não thứ 2.lnk"
  Delete "$INSTDIR\GoCaiDat.exe"
  MessageBox MB_ICONINFORMATION "Đã gỡ phần mềm.$\r$\nDữ liệu kiến thức vẫn giữ nguyên tại $INSTDIR\DuLieu, file xuất tại $INSTDIR\Xuat."
SectionEnd
