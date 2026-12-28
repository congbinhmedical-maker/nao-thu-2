; NaoThu2.exe - mở Não thứ 2 (chạy máy chủ cục bộ rồi mở trình duyệt)
Unicode true
!define /ifndef BUILD "..\build"
Name "Não thứ 2"
OutFile "${BUILD}\NaoThu2.exe"
Icon "nao.ico"
SilentInstall silent
RequestExecutionLevel user
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "Não thứ 2"
VIAddVersionKey "FileDescription" "Mở Não thứ 2"
VIAddVersionKey "FileVersion" "1.0.0"

Section
  IfFileExists "$EXEDIR\PhanMem\python\python.exe" +3
    MessageBox MB_ICONSTOP "Thiếu thư mục PhanMem. Hãy cài lại Não thứ 2."
    Quit
  SetOutPath "$EXEDIR\PhanMem"
  System::Call 'Kernel32::SetEnvironmentVariable(t "PYTHONUTF8", t "1")'
  System::Call 'Kernel32::SetEnvironmentVariable(t "TEMP", t "$EXEDIR\HeThong\tam")'
  System::Call 'Kernel32::SetEnvironmentVariable(t "TMP", t "$EXEDIR\HeThong\tam")'
  CreateDirectory "$EXEDIR\HeThong\tam"
  ; Chạy ẩn (pythonw: không có cửa sổ đen). Tắt bằng nút "Tắt Não thứ 2" ở cuối trang
  IfFileExists "$EXEDIR\PhanMem\python\pythonw.exe" 0 +3
    Exec '"$EXEDIR\PhanMem\python\pythonw.exe" "$EXEDIR\PhanMem\bonao.py"'
    Goto +2
  ExecShell "open" '"$EXEDIR\PhanMem\python\python.exe"' '"$EXEDIR\PhanMem\bonao.py"' SW_HIDE
SectionEnd
