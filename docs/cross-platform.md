# Cross-Platform Notes

[繁體中文](cross-platform.md) | [English](cross-platform.en.md)

FShot 的 UI 大部分使用 PySide6，可跨平台重用；但截圖、全域快捷鍵、游標、視窗選取與剪貼簿都是平台相依區域。macOS 實作時請優先處理本文件列出的邊界。

配色主題屬於跨平台共用 UI：`ThemeManager` 使用 Qt 系統配色提示與 `QSettings`，支援跟隨系統、淺色及深色模式。修改主題樣式或圖示時，應同時在 Windows 與 macOS 驗證系統配色偵測、即時切換與持久化。
介面語言同樣屬於跨平台共用 UI：`LanguageManager` 在 macOS 優先讀取使用者的 `AppleLanguages`，其他平台使用 Qt locale；繁體中文系統環境顯示繁中，其餘預設英文，並允許使用者手動覆寫。
頁籤關閉按鈕遵循平台位置：macOS 位於左側、Windows 位於右側，但使用 FShot 自繪高對比圖示以確保淺色與深色主題皆清楚可見。Windows 的未存檔狀態方塊位於標題左側；其他平台依原生頁籤配置安排。
標籤文字不使用平台預設省略模式；Windows 與 macOS 在寬度不足時皆顯示分置標籤列兩端的捲動箭頭及右側標籤清單，三個箭頭共用細線條樣式。需驗證新增、關閉標籤及縮放視窗後，控制項的顯示與清單選頁仍正確，首尾標籤不被箭頭遮住，到達兩端時按鈕正確停用。

關於資訊在 Windows 由標題列圖示的系統功能表開啟，macOS 則使用 Qt 原生應用程式選單的 AboutRole。macOS 實機應驗證「FShot → 關於 FShot」的位置、編輯器隱藏時的可用性與語言切換；共用內容包含版本與 GPL-3.0-or-later 授權資訊。
圖片拖放與剪貼簿貼上使用 Qt `QMimeData`／`QUrl`／clipboard API，核心流程可跨平台共用。macOS 驗收時需額外確認 Finder 複製檔案可取得 local file URL、HEIC/HEIF 解碼器是否可用，以及 App Sandbox 打包後是否仍有權限寫回使用者拖入的原始檔案。

## Current Platform State

### Windows

Windows 是目前主要實作平台。

Windows 主編輯器採用自繪標題列，由工具列兼任；其他平台保留原生標題列。Windows 手動驗收需包含拖曳空白區、雙擊最大化／還原、八方向縮放、最大化後內容不被裁切、最小化隱藏到系統匣、關閉時未儲存確認、圖示系統功能表、Windows 11 最大化鈕貼齊版面，以及不同 DPI／負座標螢幕。三顆視窗按鈕需固定靠右，窄視窗工具仍可從溢位選單使用。

已實作：

- 全域快捷鍵：`RegisterHotKey` 接收 `WM_HOTKEY`，避免快捷鍵送到焦點視窗。
- 預設使用 <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Q</kbd> 重複前一次成功擷取（可自訂），並保留前次矩形或選取的視窗／控制項目標。
- 可由工具列鍵盤圖示設定四種截圖方式與重複擷取動作的快捷鍵；Windows 在套用前以 `RegisterHotKey` 探測是否被其他程式占用。
- 全螢幕/矩形擷取：`mss`，失敗時 fallback 到 Pillow `ImageGrab`。
- 矩形區域與視窗／控制項選取會先凍結虛擬桌面，再從凍結畫面裁切，以保留功能表等失去焦點即消失的暫態內容。
- 焦點視窗及選取到的頂層視窗：使用 DWM `DWMWA_EXTENDED_FRAME_BOUNDS`，避免截到不可見 resize frame；視窗內控制項則使用 UI Automation 邊界。
- 選取視窗/控制項：UI Automation 優先，傳統 HWND hit-test fallback。
- snapshot 時會一併保存前景執行緒的暫態視窗及 UI Automation 功能表控制項邊界。之後向原生 menu owner 傳送 `WM_CANCELMODE` 關閉 live popup menu，選取時優先命中保存的控制項，因此凍結畫面上的功能表仍可選取。全螢幕 selector 本身接收並吞掉滑鼠事件；一般視窗則依游標所在 HWND 延遲建立並快取該視窗的 UI Automation target map，不需要 input-transparent overlay、畫面外 mouse catcher 或全域 mouse grab。
- 真實游標貼圖：Win32 cursor handle best-effort 轉 RGBA bitmap，失敗不阻斷截圖。
- 系統匣、編輯器、剪貼簿、存檔、裁切與繪圖工具。

Windows 的虛擬擷取模式使用 Win32 螢幕列舉與視窗 placement，macOS 第一階段使用下述獨立 backend，Linux 的工具列切換停用。不包含驅動程式；切換虛擬模式時檢查現有螢幕與受支援驅動，使用者同意後才啟動 UAC helper 建立一個 4K 延伸螢幕。取消或失敗應回到實體模式；缺少驅動時先詢問是否安裝與建立，同意後以 WinGet 安裝官方套件並接續建立；失敗時提供手動安裝指引。Windows 手動驗收需確認：Windows 全螢幕模式在實體／虛擬切換下都擷取游標所在螢幕，不搬移畫面；視窗模式的寬、高依來源螢幕佔比分別換算，包含來源與目的螢幕長寬比不同的案例；避開工作列；負座標與不同 DPI 下仍擷取正確位置；成功、取消及錯誤後依紀錄還原原位置、長寬與正常／最大化狀態；預覽期間拔除螢幕或修改解析度時能中止；比例換算後超出目的螢幕可用範圍的視窗顯示錯誤。

搬移後依設定等待重繪（預設 1.5 秒，可於螢幕按鈕右側下拉面板設定 0–10000 ms，重新啟動後保留），再開始倒數、預覽或擷取；作用中視窗、指定視窗／控制項、矩形區域及重複擷取共用，無搬移的全螢幕擷取不等待。需以 Q-Dir 驗證不可見外框跨螢幕時的內移重試，並以 Chrome／Claude 驗證最大化視窗的內容填滿目的尺寸，及擷取後按「還原」仍保留原大小；連續擷取、取消與失敗也需驗收，並確認自訂重繪等待及 0 ms 關閉對各模式生效，且不改變擷取倒數。系統 DPI 程式的點陣放大模糊與重繪未完成不同，固定等待無法增加原本不存在的細節；較慢程式仍可能需要額外擷取延遲。上述調整只套用 Windows backend。

Windows 延遲操作預覽的手動驗收另需確認：游標在實體螢幕時能啟動，點擊／拖曳／捲動與鍵盤仍操作原目標，展開原生功能表後倒數到期能包含其邊界；<kbd>Esc</kbd>、焦點切換及目標關閉後能解除滑鼠轉送並還原視窗與游標。比較預覽反應速度時，最終輸出仍需保留原始像素；預覽影像不得出現在截圖內。不同 DPI、管理員程式及自繪功能表需分別驗收。
預覽串流優先以 DXGI 擷取虛擬顯示器；若初始化失敗則回退 `mss`。在同尺寸多螢幕及不同 DPI 設定下，需確認影像與滑鼠映射仍對應正確顯示器。

### macOS

編輯器工具列延伸至原生標題列，保留紅黃綠按鈕與系統縮放／全螢幕行為。`platforms/macos_titlebar.py` 僅在 Cocoa backend 啟用，其他平台與 offscreen 測試維持一般標題列。驗收需確認深淺色、縮放視窗與 HiDPI 下的按鈕對齊、工具列空白處拖曳／雙按、按鈕點擊不觸發拖曳、窄視窗溢位，以及原生全螢幕進出時左側留白的收回與恢復。

虛擬擷取使用 `platforms/macos_virtual.py`，需要 macOS 14 以上及 4K 延伸螢幕。
自動選用固定名稱 FShot-4K，AX 位置與大小以 points 處理，ScreenCaptureKit 以原生 pixels 輸出。
作用中視窗、指定視窗／控制項與重複擷取已接上；作用中視窗與矩形區域的延遲會開啟操作預覽，其他模式為一般倒數。第二階段透過 BetterDisplay CLI 建立／重新連接自建螢幕，保留定義供重試，不修改使用者螢幕。矩形區域沿用作用中視窗搬移與延遲操作預覽，再從完整原生像素快照框選。
手動驗收需確認：HiDPI／非 HiDPI、負座標、不同長寬比、不可縮放視窗、取消／錯誤／拔除目的螢幕後的還原，以及輸出圖片的實際像素尺寸。Windows backend 維持獨立。
第二階段另需驗證非作用中視窗標題列選取、原生與瀏覽器控制項重新布局、移動後 AX 元件失效／隱藏、repeat、CLI 停用、建立失敗／逾時重試與螢幕身分變更。切換模式時已連線 FShot-4K 直接選用；缺少 BetterDisplay／Homebrew 分別詢問安裝並在 Terminal 完成，成功後自動建立或連接同名螢幕。需手動驗證安裝確認、拒絕、權限／網路錯誤與名稱歧義，拒絕／失敗維持實體模式。FShot 退出或切回實體模式時只中斷 FShot-4K 的連線並保留定義，已儲存虛擬模式後第一次擷取會自動重新連接；不關閉或移除其他螢幕。
第三階段需驗證非啟用預覽、鍵盤焦點、滑鼠／拖曳／滾輪轉送、HiDPI points 映射、Esc、焦點切換／目標關閉／螢幕拔除、tap 被停用，以及成功／錯誤後的游標與按鍵還原。預覽只用縮小串流，最終擷取需驗證原生像素與新彈出視窗範圍；同程序 popup 的關聯與跨螢幕選單有平台限制。需授予螢幕錄製、輔助使用；系統拒絕 event tap 時確認輸入監控授權。

已實作：

- Quartz event tap 全域快捷鍵，攔截並 consume <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>A</kbd>、<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>、<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>F</kbd>、<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>W</kbd>。
- 快捷鍵 listener 支援使用者設定的 <kbd>Ctrl</kbd>／<kbd>Shift</kbd>／<kbd>Option</kbd> 與 <kbd>A</kbd>–<kbd>Z</kbd> 字母組合，設定以 `QSettings` 保留。
- 透過 Screen Recording API 檢查並要求螢幕錄製權限。
- 優先使用 Accessibility `AXFocusedWindow` 擷取焦點視窗；失敗時才從前景程序的 Core Graphics 視窗選擇最大正常視窗，避免 Chrome 連結網址等 transient popup 被誤判為焦點視窗。
- 使用 Accessibility API hit-test 最小控制項，並將 bounds 限制在游標下視窗內；無效或未包含游標的結果會 fallback 至游標下視窗。
- 無延遲矩形區域及視窗／控制項選取會在 selector 取得焦點前凍結桌面，保留原應用程式中失去焦點即消失的功能表。
- 使用目前 `NSCursor` 圖像、hotspot 與游標座標貼入截圖。
- 共用 Qt 剪貼簿、系統匣、編輯器與存檔流程。
- 啟動時設定 QApplication 層級的相機圖示，讓 uv／uvx 執行時的 Dock 也能顯示 FShot 圖示；macOS 提供 512px 版本供高解析度顯示。Dock 圖示為 Apple 範本圓角方塊加相機；App 封裝使用相同圖案生成 `.icns`，且執行時不再覆蓋，避免 Dock 圖示大小隨執行狀態改變；選單列圖示維持原尺寸，並使用單色 template 圖示（系統依淺色／深色選單列自動著色）。視窗隱藏時 App 切為 Accessory 模式，Dock 不顯示圖示；視窗顯示時切回一般模式（300 ms 防抖，避免擷取時閃爍）。macOS 全螢幕擷取只取游標所在螢幕；區域選取每個螢幕各建一個覆蓋層（macOS 視窗無法橫跨螢幕），顯示前先啟用 App，並將覆蓋層提升到螢幕保護程式層級，蓋過自動隱藏的 Dock。
- 功能表列圖示左鍵雙按開啟主視窗，右鍵顯示選單。macOS 不直接綁定 QSystemTrayIcon 的原生 context menu，避免第一次 mouse-down 開啟選單而阻擋雙按；改由 Context activation 顯示持有的 QMenu。Windows 保留原生右鍵選單。

首次啟動會要求輔助使用權限，首次截圖會要求螢幕錄製權限。從 DMG 安裝時，請在「系統設定 → 隱私權與安全性 → 輔助使用／螢幕錄製」授權 `FShot.app`；透過 `uv`／`uvx` 執行時，授權對象通常是啟動指令的「終端機」、iTerm2、Warp 或 IDE 宿主程式。變更後需完全結束並重新開啟 FShot 或宿主 App。未授予輔助使用權限時，控制項選取與全域快捷鍵不可用；視窗 hit-test 仍會 best-effort fallback。

### Linux

Linux 尚未作為主要目標。Wayland/X11 差異很大，尤其是全域快捷鍵、截圖權限與視窗查詢。

## Platform Boundaries

跨平台工作應優先把以下能力抽象化，避免把平台分支散落在 UI 層：

- Global hotkeys
  - 目前在 `app.py`。
  - 建議後續抽出 `hotkeys.py`，依平台實作 Windows/macOS/Linux backend。

- Capture backend
  - 目前集中在 `capture.py`。
  - 建議拆成通用 `CaptureService` 加平台 backend，例如 `platforms/windows.py`、`platforms/macos.py`。

- Window/control selection
  - Windows 目前使用 UI Automation + HWND fallback。
  - macOS 應用 Accessibility API 提供同等的 `rect_at_point()`。

- Cursor image
  - Windows 目前 best-effort 轉 RGBA。
  - macOS 需要回傳 `(image, hotspot_x, hotspot_y, screen_x, screen_y)` 等同資料。

- Permissions
  - Windows 目前沒有集中 permission flow。
  - macOS 應在啟動或首次使用時檢查 Screen Recording/Accessibility，並提示使用者。

## macOS Implementation Layout

- `platforms/macos.py`: 權限、Core Graphics/Accessibility 視窗查詢、游標與全域快捷鍵。
- `capture.py`: 保留跨平台擷取流程，僅在平台能力入口委派給 macOS backend。
- `app.py`: Windows native filter、macOS event tap 與其他平台 fallback 的生命週期管理。

## Automatic Updates

- 僅 `uv tool install fshot` 安裝可自動更新；`uvx`、原始碼 checkout 與一般 virtualenv 會保守地顯示為不支援。
- Frozen Windows EXE 與 macOS App 每日檢查 GitHub 最新 Release；發現新版時開啟下載頁面，由使用者驗證後手動替換，不自動覆寫未簽章程式。
- Windows 使用隱藏的 Windows PowerShell helper，macOS/Linux 使用獨立的 `/bin/sh` helper。Helper 只等待 FShot 正常退出，逾時會取消，不會強制終止程式。
- 實際安裝由 uv 執行帶有已驗證目標版本的 `uv tool upgrade`；FShot 不直接修改 tool environment。
- 更新前必須先完成目前的擷取，且有未儲存頁籤時會要求確認。更新後重新啟動的 FShot 會從套件 metadata 驗證實際版本並顯示結果。

## Packaged Applications

- Windows 只發布 x64 資料夾 ZIP；macOS 只發布 Apple Silicon arm64 DMG，不支援 Intel Mac。
- 兩平台皆不套用可信任發行者簽章。Windows 可能顯示 SmartScreen，macOS 需要 Gatekeeper「仍要打開」，詳細流程見各平台安裝文件。
- macOS DMG 內含 `FShot.app` 與 Applications 捷徑。因 App 沒有 Developer ID 簽章或 notarization，更新後可能需要重新確認 Gatekeeper、螢幕錄製與輔助使用權限。

## Manual Acceptance Checklist

每個平台至少要手動驗收：

- 狀態列右側的放大、縮小、符合視窗與比例輸入在窄視窗、不同 DPI 與深淺色下仍可用，比例面板由狀態列向上展開。Windows 使用 Ctrl+0 符合視窗、Ctrl+Alt+0 回到 100%；macOS 使用 ⌘+0／⌘+Option+0。數字切換頁籤的 Ctrl+1–9（macOS 為 ⌘+1–9）不受影響；左側仍顯示實際圖片尺寸。
- 快捷鍵可觸發，且不把按鍵送給焦點 app。
- 快捷鍵設定面板會顯示目前值；「使用預設」只改變面板暫存值，OK 套用並保留，Cancel 不改變目前設定。
- macOS 自訂 <kbd>Ctrl</kbd>／<kbd>Shift</kbd>／<kbd>Option</kbd> 與字母組合可觸發正確的截圖方式，重新啟動後設定仍保留。
- 無延遲和有延遲流程都符合：Windows 矩形區域與視窗／控制項選取於倒數後凍結桌面，其他模式則先決定目標再倒數擷取。
- 全螢幕、矩形、焦點視窗、選取視窗/控制項都可用。
- 擷取成功後 FShot 編輯器會恢復並要求成為 Windows 前景視窗；若一般 `SetForegroundWindow` 被前景鎖定或尚未結束的拖放操作拒絕，錯誤會被視為 best-effort 失敗，並以短暫 topmost／not-topmost 的 Z-order 提升作為 fallback，不中斷截圖流程。擷取完成 200ms 後會再確認一次編輯器位於前景。
- Chrome 等具有 transient popup 的應用程式，焦點視窗擷取不會誤截連結網址或 tooltip。
- <kbd>Esc</kbd> 可取消延遲倒數及矩形／視窗選取。
- 包含游標時顯示當下真實游標。
- 截圖後影像出現在編輯區左上角。
- 複製到剪貼簿可貼到常見 app。
- 存檔 PNG/JPG 正常。
- 拖放圖片以原始檔名開啟、初始不標為 dirty，編輯並儲存後可寫回來源檔。
- 已存檔頁籤可用 Windows/Linux <kbd>F2</kbd>、macOS <kbd>Return</kbd> 或雙擊標籤名稱直接重新命名原始檔案；不覆寫同名檔案且保留副檔名。
- 直接貼上影像與從檔案管理器複製圖片後貼上，會建立使用截圖命名規範的新頁籤。
- 像素丈量拖曳時會即時顯示水平與垂直差值，縮放後讀值仍以原圖像素計算，且不會修改輸出影像。
- 順時針旋轉 90° 會交換圖片寬高；水平／垂直鏡射會沿指定軸翻轉內容；依比例縮小只接受 1–99%。所有修改皆可復原，儲存／複製使用變更後的實際圖片。
- 最小化隱藏、系統匣雙擊顯示、右鍵退出正常。

開機自動執行在 Windows 使用目前使用者的 Run 登錄值，在 macOS 使用 `~/Library/LaunchAgents/io.github.codemee.fshot.plist`，下次登入生效。手動驗收需確認啟用、取消、重新啟動後勾選狀態、路徑含空白與權限錯誤；macOS 尚需實機驗證登入後啟動。

分割窗格使用共用 Qt QDrag／QSplitter，不涉及平台原生視窗。Windows 與 macOS 手動驗收：拖曳門檻、左／右／下預覽、中央合併、跨窗格移動、拖曳取消、巢狀分隔線比例、各窗格獨立標籤溢位清單、深淺色與不同 DPI，以及跨窗格未儲存確認。

Windows 正式封裝以 onedir 資料夾 ZIP 散布；macOS 沿用 App／DMG。驗證完整解壓後的啟動、含空白路徑、不同工作目錄、截圖與更新連結；搬移後需重新設定開機自動執行與捷徑。啟動量測需區分程式回報就緒與作業系統實際繪製完成。
