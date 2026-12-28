; Up to 0.5.3 the app was called Pythia. Windows keeps programs apart by name,
; so without this the old one would stay installed beside the new one.
; Settings, books and keys belong to com.senseiissei.pythia and stay: the old
; uninstaller deletes them only when somebody ticks that box in its window.

!define OLD_UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\Pythia"

!macro NSIS_HOOK_PREINSTALL
  ; Both use the same saved state. Asks first, like Tauri does for the new name.
  !insertmacro CheckIfAppIsRunning "pythia.exe" "Pythia"
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ReadRegStr $R5 SHCTX "${OLD_UNINSTALL}" "Publisher"
  ReadRegStr $R6 SHCTX "${OLD_UNINSTALL}" "UninstallString"
  ${If} $R5 == "${MANUFACTURER}"
  ${AndIf} $R6 != ""
    ExecWait '$R6 /S'
  ${EndIf}
!macroend
