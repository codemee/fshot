# Architecture

[繁體中文](architecture.md) | [English](architecture.en.md)

本文是給初次接觸 FShot 專案的導覽。若要做 macOS 跨平台實作，請同時閱讀 [cross-platform.md](cross-platform.md)。

## Entry Points

- `pyproject.toml`: 專案 metadata、依賴與 `fshot` command。
- `src/fshot/__main__.py`: `python -m fshot` 入口。
- `src/fshot/app.py`: Qt application、系統匣、全域快捷鍵與截圖流程 orchestration。

## Main Modules

- `app.py`
  - 建立 `QApplication`、`FShotApplication`、系統匣圖示。
  - Windows 使用 `RegisterHotKey` 接收全域快捷鍵，避免快捷鍵送到焦點視窗。
  - 收到快捷鍵後隱藏編輯視窗，呼叫 `CaptureService`，截圖完成後加入編輯頁籤並複製到剪貼簿。
  - Windows 恢復編輯器時，原生前景切換採 best-effort；拖放尚未放開等情況若被系統拒絕，仍保留視窗顯示、Z-order fallback 與延遲重試，不讓例外中斷截圖流程。
  - 系統匣提供手動及每日自動更新檢查；確認更新後先處理未儲存資料，再啟動外部 helper 並正常結束程式，重啟時顯示實際更新結果。

- `updates.py`
  - 在 Qt thread pool 執行 `uv-tool-updater` 的同步網路檢查，避免阻塞 UI thread。
  - 使用 `QSettings` 保存自動檢查開關、上次檢查時間及略過版本；背景檢查最多每日一次，手動檢查不受間隔限制。
  - 不直接修改 uv tool environment；安裝、等待程序退出與重新啟動由 `uv-tool-updater` 協調。
  - Frozen EXE／App 改查 GitHub 最新 Release；發現新版時只開啟下載頁面，不自動覆寫未簽章應用程式。

- `packaging/fshot.spec`、`scripts/build_app.py`
  - 使用 PyInstaller 產生 Windows x64 onedir 資料夾（以 ZIP 散布），以及 Apple Silicon macOS App。
  - macOS App 會放入含 Applications 捷徑的 arm64 DMG；Windows 版本資訊、ICO 與 macOS ICNS 在建置時由程式 metadata 及現有相機圖示產生。
  - GitHub Release 發布後，由 `package-apps.yml` 自動在原生 runner 建置、驗證並附加 ZIP、DMG 與 SHA-256；不支援 Intel Mac。

- `capture.py`
  - Windows 全螢幕模式只擷取原生游標所在的單一螢幕；工具列實體／虛擬切換不影響此模式。完整虛擬桌面範圍仍供凍結快照、跨螢幕選取與擷取邊界裁切使用。
  - Windows 區域及視窗／控制項選取共用每個螢幕獨立的遮罩及快照裁切，分別套用該螢幕 Qt 縮放；以螢幕原點及 Qt 邏輯尺寸乘 DPR 配對 Win32 原生螢幕，不依賴可能為 EDID 名稱的 QScreen.name。原生游標及 UIA 邊界轉換為各遮罩的邏輯座標繪製；跨螢幕框選／目標標示同步，點擊或取消時一併關閉所有遮罩，避免不同 DPI 下畫面與選取邊界錯位。
  - 每次選取以 finally 清除遮罩間的循環參照、UIA 快取與快照，再 deleteLater；凍結的控制項也保留所屬視窗身分。UIA resolver 優先讀取現存元件，只有邊界失效才以識別條件查詢，限制候選數量及迭代時間，避免重複掃描完整控制項樹。
  - 快照同步保存原視窗 HWND 及前後順序；選取不因原視窗消失而重新命中下層視窗。UIA live resolver 驗證 RuntimeId／識別資料及所屬視窗，重新建立的元件只允許唯一 AutomationId 配對；虛擬擷取前檢查目標位置仍屬於原 HWND，隱藏或遮擋時停止擷取。
  - 管理所有截圖模式：全螢幕、矩形區域、焦點視窗、選取視窗/控制項。
  - Windows 特有能力集中於此：焦點視窗與選取頂層視窗的 DWM frame bounds、UI Automation 控制項 hit-test、真實游標 bitmap、`mss`/`ImageGrab` fallback。
  - macOS 平台能力委派至 `platforms/macos.py`，包含權限、`AXFocusedWindow`、控制項 hit-test、游標與 Quartz event tap。
  - 延遲截圖流程也在此：Windows 互動式選取於倒數後凍結桌面，其他模式則先決定目標矩形，再倒數並擷取即時畫面。

- `platforms/macos.py`
  - 使用 Accessibility 的 focused window，避免把同程序的 transient popup 當成焦點視窗。
  - 控制項 hit-test 結果必須落在游標下視窗內並包含游標座標，否則 fallback 至該視窗。
  - 管理 Screen Recording／Accessibility 權限、真實游標與可 consume 的全域快捷鍵。

- `platforms/macos_virtual.py`
  - 切換時自動選用固定名稱 FShot-4K 的 4K 延伸螢幕並保存 UUID，名稱重複或作為主螢幕時拒絕使用；使用 AX 元件、PID 與 CGWindowID 追蹤作用中視窗。
  - 比例換算及 AX 移動使用 Quartz points，ScreenCaptureKit 輸出使用 display mode pixels。context manager 在部分搬移失敗、倒數取消與擷取錯誤後還原幾何。
  - 擷取前檢查螢幕配置、視窗幾何及中心遮擋；非同步擷取有十秒逾時，等待時保持 Qt 事件處理。需要 macOS 14 以上。
  - 指定視窗／控制項保留 `WindowCaptureTarget.native_target` 的 `MacCaptureTarget`；以 PID／CGWindowID 配對唯一 AXWindow，驗證 AX 所屬視窗。選取標題列／外框擷取全視窗，控制項移動後重新讀取 AX 邊界並裁切至所屬視窗；失效不重新 hit-test 或按舊座標猜測。AX hit-test 直接指定底下應用程式，避免 FShot 遮罩阻擋。

- `platforms/macos_virtual_setup.py`
  - 使用 BetterDisplay CLI 自動建立／連接固定名稱 FShot-4K 的 1920 × 1080 HiDPI（3840 × 2160 pixels）螢幕，首次可採用同名既有 VirtualScreen 定義。
  - QProcess 使用參數陣列與 35 秒上限，等待時保持 Qt 事件處理。建立前保存固定名稱，建立後保存 tagID／serial／model／vendor 指紋；重試時驗證身分，不設定其他名稱的螢幕。定義與連線跨 FShot 退出保留，不使用全域 discard／disconnect。

- `platforms/macos_virtual_install.py`
  - 偵測 BetterDisplay bundle／CLI；缺少時詢問是否使用 brew，缺少 brew 再另行詢問官方 Homebrew 安裝。拒絕不啟動安裝；已存在有效 FShot-4K 時略過安裝檢查與詢問。
  - 搜尋 PATH、標準 prefix 與使用者 homebrew prefix，支援 Finder 啟動的環境。經同意後由 Terminal 執行官方 Homebrew installer 或 brew cask install；不以 root 執行 brew、不收集密碼。私有暫存 shell wrapper 記錄 exit status，Qt event loop 輪詢完成，成功再驗證安裝存在；30 分鐘逾時不接續建立，提醒 Terminal 程序可能仍在運行。

- `platforms/macos_interactive.py`
  - 虛擬作用中視窗或矩形區域且延遲大於 0 時啟用。ScreenCaptureKit 的 30 fps stream 在 libdispatch serial queue 回呼，CVPixelBuffer 鎖定期間複製為 QImage；跳過非完整 frame，信箱只保留最新影像，Qt queued signal 更新非啟用預覽。首張畫面就緒後才開始倒數。
  - 背景 Quartz event tap 攔截預覽內的滑鼠與 Esc；以顯示後的預覽全域 points 邊界映射實體游標絕對位置，保留原事件 flags／滾輪／點擊資料。由 `GetProcessForPID` 解析原生程序佇列，再以 `CGEventPostToPSN` 派送視窗綁定事件；保留實體游標移動事件，不 warp 全域游標。離開預覽停止轉送，拖曳維持捕捉至放開。鍵盤其他事件不攔截，焦點保留目標程式。點擊紀錄包含映射座標、命中視窗與派送進度；API 無接收確認，實際處理仍需手動驗收。
  - 每 200ms 驗證目標及焦點，每秒檢查螢幕配置，最終擷取前再檢查。倒數到期先停止 timer（避免原生等待重新進入 final capture）、凍結滑鼠輸入及停止 stream，再擷取原生像素與可辨識的新 popup 聯集。
  - finally 關閉 stream、停用／invalidate event tap、釋放按鍵；外層 moved_window 還原視窗。Qt 預覽位於實體螢幕，與擷取螢幕分離。最終游標以映射位置與 HiDPI 比例合成至輸出，實際游標不搬移。
  - 合成事件使用獨立 private source，關閉本機輸入抑制並允許滑鼠／鍵盤／系統事件；轉送後的 delta 與縮放後座標一致。焦點恢復使用獨立的 NSRunningApplication 參照，不覆蓋 QApplication；退出訊號的解除連接置於輸入清理之後。
  - 指定程序事件需先以 NSEvent mouse factory 綁定真正的 `windowNumber` 再轉成 CGEvent；只改 Quartz hit-test annotation 仍會得到 windowNumber=0。轉送前驗證目標視窗編號，保留點擊次數、按鍵、修飾鍵及滾輪 delta／phase；macOS 原生記憶體 roundtrip 測試驗證此差異，不發送測試事件。
  - `CGEventSetLocation` 不會更新獨立儲存的視窗內座標，factory 事件可能保留 `(-1,-1)`。派送前重新驗證同 PID 的 CGWindowID 與即時邊界，使用未公開 `CGEventSetWindowLocation` 補上相對視窗左上角的 points，並由 `CGEventGetWindowLocation` 讀回驗證。符號檢查於攔截輸入前執行，不支援時明確中止；此實驗路徑有 macOS 版本相容性風險。

- `virtual_screen.py`
  - 延遲操作預覽使用獨立背景執行緒，依 Win32 顯示器名稱選用 DXGI output；初始化失敗時回退至執行緒專屬 MSS context。BGRA 轉為 QImage 並縮小至預覽像素尺寸；有鎖的單張信箱只保留最新影像，並以最多一個待處理的 queued signal 通知介面更新，避免累積舊畫面及額外輪詢等待。滑鼠移動以 4ms precise timer 合併轉送，按鍵／滾輪在下一輪事件迴圈處理；游標只更新新舊位置附近區域，預覽繪圖略過未變更的標題。目標邊界每 200ms、螢幕配置每秒及最終擷取前驗證。輸出前停止背景預覽，再由原擷取流程取得完整解析度。
  - `virtual_interactive.py` 僅在虛擬作用中視窗擷取且延遲大於 0 時啟用。實體螢幕的非啟用預覽顯示完整虛擬螢幕；倒數期間以暫時 WH_MOUSE_LL hook 與 SendInput 轉送滑鼠，排除注入事件避免迴圈，鍵盤保留目標視窗焦點。finally 解除 hook、釋放按鍵及還原游標；先擷取原生功能表及新開啟的同程序 owned popup，再關閉預覽。
  - 工具列切換透過 application validator 檢查啟用中的虛擬螢幕；`virtual_display_setup.py` 檢查 VDD 驅動檔／裝置，使用者同意後以 QProcess 啟動 UAC helper，備份設定並建立一個 4K 延伸螢幕。主程式維持事件迴圈，失敗或取消會回到實體模式。
  - `VirtualCaptureSession` 提供快捷鍵模式的直接擷取與獨立 repeat 紀錄：前景視窗在事件處理前保存原生身分；選取控制項保留所屬 HWND，跨 DPI 移動後以 UIA RuntimeId 或唯一的 AutomationId／類型／class／名稱重新尋找元件，不按舊座標猜測。忽略部分 provider 在虛擬螢幕上的 offscreen 標記，但仍要求與所屬視窗相交並裁切其可見部分。矩形區域會搬移作用中視窗，有延遲時先開啟操作預覽，再從完整原生像素快照框選；零延遲直接框選。
  - 依 Windows 顯示卡驅動名稱辨識已啟用的虛擬螢幕，自動選擇像素面積最大的目標；工具列切換統一處理安裝及建立確認，系統匣不提供額外入口。
  - 使用 Win32 螢幕與視窗識別及原生像素座標，不以 Qt 的邏輯座標決定擷取區域。
  - 保存原生 window rect 與 placement，使用 `MonitorFromWindow` 取得來源螢幕；寬、高分別依「原視窗可見尺寸 ÷ 來源螢幕完整尺寸 × 目標螢幕完整尺寸」換算。最大化視窗先還原、以 SWP_NOSIZE 移至目標並等待 DPI 切換，再設定換算尺寸。以 DWM 邊框差校正位置與大小；若不可見外框跨到鄰接螢幕導致 Q-Dir 等程式自行調整，嘗試內移外框後重新定位，仍超出螢幕時拒絕裁切。一般視窗還原 placement 後再依保存的原生座標還原位置、長寬；原本最大化者先回到來源螢幕，等待邊界穩定後再套用原 placement，避免跨 DPI 縮小 rcNormalPosition。
  - 保存原視窗 placement 並在 finally 還原；螢幕斷線或座標／尺寸改變會停止流程。缺少支援的 VDD 時，使用者同意後以 WinGet 安裝官方套件，再接續建立 4K 延伸螢幕；已有驅動則只詢問建立。
  - 跨 DPI 校正以原生邊界連續穩定樣本提早結束幾何等待，達到目標尺寸即停止重複 SetWindowPos；一般視窗不額外執行 SW_RESTORE。所有搬移視窗的模式在 moved_window 內統一依 CaptureSettings.virtual_repaint_seconds 等待重繪（預設 1.5 秒，可設 0–10 秒），不依原生邊界提早結束；完成後才開始倒數、操作預覽或擷取，桌面擷取不等待。設定由螢幕切換按鈕右側下拉面板以毫秒編輯，使用 capture/virtual_repaint_seconds 保存；讀取時限制範圍，無效或非有限值回到預設。子元件擷取合併身分驗證與邊界查詢，紀錄移動及影像就緒時間供手動效能驗收。

- `main_window.py`
  - Windows 由 `window_chrome.py` 讓 42px 工具列兼任標題列：左側 24×24 圖示置中於 32×32 點擊範圍，圖示上下各留白 9px；右側固定 46×42 的最小化、最大化／還原與關閉鈕。hover 填滿矩形，關閉紅底白字，其餘灰底；空白區可拖曳與雙擊最大化。保留原生左右下邊框，透過 `WM_NCCALCSIZE` 收回標題列，`WM_NCHITTEST` 處理縮放、拖曳及 `HTMAXBUTTON`，讓 Windows 11 貼齊版面沿用系統行為。圖示可開啟含「關於」的系統功能表；Linux 保留原生標題列，macOS 另以原生按鈕整合工具列。
  - 編輯主視窗、toolbar、多頁籤、存檔/另存、縮放、設定面板。
  - macOS Cocoa 視窗由 `platforms/macos_titlebar.py` 整合工具列與標題列：Qt 的 `ExpandedClientAreaHint`／`NoTitleBarBackgroundHint` 保留原生視窗裝飾並延伸內容，自行處理左側 90 點留白，停用自動 safe-area 內縮。AppKit 隱藏標題文字但保留視窗標題，調整原生按鈕容器並量測按鈕中心以對齊 42 點工具列；繪製、縮放與狀態變更後同步，只有座標不同才修改。直接讀取原生 fullscreen style mask，全螢幕時恢復一般 12 點左邊距。空白處以 Qt 系統拖曳移動視窗，雙按遵循 macOS 標題列偏好。
  - 狀態列右側的縮放控制提供放大、縮小、符合視窗與可輸入的比例顯示，固定顯示於狀態列右側；Ctrl+0 符合視窗，Ctrl+Alt+0 回到 100%。符合視窗依最大可用 viewport 扣除 Canvas 留白計算；各頁籤以 `zoomChanged` 同步比例文字，不修改影像與 dirty 狀態。比例按鈕寬度為三位數字加百分號與左右各 7px，顯示整數比例；輸入面板提供 1%–800%，欄位最小寬度為 110px，預留自訂增減按鈕空間。
  - 視窗標題會從已安裝套件 metadata 顯示目前版本，並在有文件時附加目前頁籤名稱。
  - 工具列使用 20px 圖示與 34px 固定按鈕，高度固定為 42px，讓按鈕上下各保留 4px 留白，避免 hover 底色貼住標籤頁；畫線按鈕旁另有 20px 寬的端點樣式下拉按鈕。
  - 工具區左側保留 12px；窄視窗的「>>」緊接最後可見群組與分隔線，間距 4px，剩餘空間留在按鈕右側。工具按鈕上下各留白 4px。設定「…」獨立於工具區，在 Windows 固定放在最小化左邊。兩個功能表左右各增加 8px 留白，排版空白不進入功能表。
  - 工具列下方以 1px 細框、6px 圓角包住每個窗格的標籤列與圖片區；外側左右留白 12px、頂部與底部為 0，外框上緣直接作為工具列的分隔線。`EditorTabBar` 透過獨立的 `QProxyStyle` 將 Qt 捲動按鈕分置左右兩端，保留原生捲動與可見區域計算。兩個按鈕各寬 28px，與右側清單按鈕共用 1px 細線條箭頭繪製，顏色依 palette 及停用狀態切換。
  - 標籤列明確使用 `ElideNone`，避免 macOS 先縮短文字而不顯示捲動箭頭。右側標籤清單以 tab bar 的自然寬度判斷是否溢出，不依賴受布局壓縮的 tabRect；視窗縮放後延至子元件布局完成再更新。
  - 「關於 FShot」共用版本、GPL 與專案資訊交談窗。Windows 在原生系統功能表加入自訂指令，重複顯示只更新項目並以 Qt timer 開啟交談窗；macOS 使用無父物件的原生 `QMenuBar` 與 `QAction.AboutRole`，由 Cocoa 合併到 FShot 應用程式選單，供編輯器隱藏時使用。兩者皆隨介面語言更新。
  - 固定「…」只提供快捷鍵設定、語言與配色，沿用原 QAction 及即時文字／圖示更新，設定面板固定以此按鈕定位。工具依繪圖、影像變換與樣式、擷取設定、復原與存檔分為四組，每組是一個固定自然寬度的子 QToolBar，以 QWidgetAction 放入主工具列，Qt 溢位時整組隱藏。「>>」面板以每個隱藏群組一列呈現，列內橫向排列工具按鈕並保留分離式下拉控制，群組間以分隔線區隔。按鈕透過代理 QAction 同步原動作的圖示、提示、啟用與勾選狀態，按下後先關閉面板再觸發原動作；來源工具及面板使用弱參照，避免清理時形成循環。設定功能表仍保持獨立。工具 QAction 同時註冊到主視窗，收進選單後快捷鍵仍然有效。
  - 一般工具按鈕的圖示畫布四邊至按鈕外緣各為 7px，包含 6px padding 與 1px 邊框；20px 寬的端點下拉按鈕使用獨立水平內距。
  - 窄視窗下「>>」按鈕垂直置中，以彈出選單提供整組隱藏工具，維持原動作及勾選狀態；畫線、形狀及虛擬螢幕另提供原有設定子選單。隱藏工具面板以「>>」定位，不增加工具列高度。Qt 的自動選單無法表示 QWidgetAction 群組，因此須維持溢位鈕啟用，並在輸入事件前還原自訂選單。
  - 固定「…」以三圓點繪製：直徑 2.5px、中心間距 6px，整體寬 14.5px，水平與垂直置中；「>>」直接繪製置中的雙箭頭，避免 16 點寬的 Qt 溢位按鈕被樣式內距裁掉文字，顏色沿用 palette 的 ButtonText。
  - 選用工具由編輯器共用；新增或切換標籤頁時，畫布會套用工具列當前選取的工具。
  - 頁籤快捷鍵以視窗範圍的 QAction 註冊：上一頁／下一頁與關閉使用 Qt 平台標準按鍵，另支援 Ctrl+Page Up／Page Down 與 Ctrl+1–8／9（macOS 的 Ctrl 由 Qt 對應為 Command）。切換首尾循環，9 選取最後一頁；關閉沿用未儲存確認流程，沒有頁籤時停用相關動作。
  - 畫線與箭頭整合成單一工具，端點選單直接列出無、箭頭與實心圓的九種組合，單擊即可同時設定兩端。
  - 每個截圖頁籤持有一個 `ImageCanvas`。
  - 關閉頁籤、關閉編輯視窗、結束程式與更新前共用未儲存處理：可儲存／儲存全部、不儲存或取消。逐張儲存使用該文件自己的 Canvas，任何取消或失敗都會中止後續關閉／更新，保留所有頁籤與尚未儲存的變更。
  - 多張未儲存圖片的捨棄按鈕顯示「全部不儲存」。單頁確認只在全視窗有多個頁籤時額外提供同名按鈕，透過獨立 `MessageDialog.DiscardAll` 結果清空所有窗格，保留主視窗；單頁關閉流程檢查文件是否仍存在，避免重複移除已清空的頁籤。`_close_documents` 批次關閉（關閉其他、關閉右側）時設定 `_closing_batch`，「全部不儲存」改為設定 `_batch_discard`，只略過這批頁籤的後續詢問，不呼叫 `_discard_all_tabs`。
  - 已存檔頁籤可用 Windows/Linux <kbd>F2</kbd> 或 macOS <kbd>Return</kbd>，以及雙擊標籤名稱，直接在頁籤內重新命名原始檔案；重新命名保留影像副檔名。
  - 截圖、拖放檔案與剪貼簿影像共用頁籤建立流程；拖放保留來源 `Path` 並以 clean document 開啟，剪貼簿則建立新的 unsaved document。
  - Windows 將 dirty 狀態方塊放在頁籤標題左側、關閉按鈕放在右側；其他平台依 Qt 原生關閉按鈕位置安排。

- `dialogs.py`
  - `TextDialog` 是文字標註的輸入對話框：多行輸入（`Ctrl+Enter` 確定）、字型與大小（6–200）、以目前顏色和大小預覽；可調整尺寸，類別屬性 `_remembered_size` 保存上次大小。樣式放在 `theme.py` 的 `QDialog#messageDialog` 規則，與 `MessageDialog` 共用外觀。
  - 顯示前依完成樣式套用後的版面與文字換行需求計算高度，固定交談窗高度並限制標題垂直延展，避免快捷鍵衝突等提示沿用過大的初始尺寸；確認、警告、儲存與更新提示共用此尺寸處理。
  - 以共用 `MessageDialog(QDialog)` 呈現確認、警告、錯誤與更新提示，提供標題、說明、小型提示圖示與明確操作按鈕；使用純文字顯示檔名及錯誤內容。
  - `MessageDialog.addButton` 在非 macOS 為按鈕文字中的助記字母（`&S`）額外綁定單鍵 `QShortcut`，與 Windows 內建訊息窗一致；訊息窗沒有輸入欄位，所以不需要 `Alt`。同一視窗內字母重複時只綁第一個。macOS 的語系文字已去掉 `&`，因此不綁任何字母。有輸入欄位的 `TextDialog` 維持 `Alt+F`（展開字型清單 `showPopup`）與 `Alt+S`（聚焦並全選大小欄）。
  - 淺色採白底、藍色主按鈕；深色採紫底、螢光綠主按鈕。兩者共用 24px 留白及版面，具焦點與滑鼠狀態；未儲存確認的 Enter／Esc／關閉皆預設取消。訊息可選取及複製，較長內容在最高 240px 的文字區內捲動。

- `annotations.py`
  - 標註物件：`LineAnnotation`、`RectAnnotation`（矩形與橢圓）、`PenAnnotation`（折線）、`TextAnnotation`（多行）、`MosaicAnnotation`。共同基底 `Annotation` 定義繪製、命中、控制點與樣式介面；影像變換的座標換算由 `ImageTransform` 及其子類別 `SpliceTransform` 描述，詳見[編輯模型](#editing-model)。

- `splice.py`
  - 裁剪接合的影像處理：`splice_image` 以 `QPainter` 把一條直條或橫條移除並把兩側接起來，縫隙可畫兩條 `QPainterPath` 波浪線；`drag_span` 把拖曳換成 `(軸向, 起點, 終點)`，`valid_span`、`effective_gap` 處理邊界。預設值為 `SPLICE_*` 與 `MAX_GAP`，只依賴 Qt、不使用 PIL。

- `editable_png.py`
  - `.fshot.png` 的讀寫：PNG 私有區塊、標註序列化、復原紀錄、像素雜湊與存檔檔名規則，詳見[編輯模型](#editing-model)。

- `widgets.py`
  - 共用控制項，`ArrowSpinBox`（自原本在 `main_window.py` 的實作抽出，供樣式面板與文字對話框共用）與 `CheckBox`。Qt 預設的勾選框以文字色畫勾，疊在藍色或螢光綠底上看不清楚，`CheckBox` 自繪指示框：勾選時填滿強調色（`Highlight`），勾號依底色亮度選白色或深色。

- `canvas.py`
  - 編輯區與影像操作。
  - 支援選取工具（點選、移動、拖曳控制點、`Delete` 刪除、雙擊編輯文字）、自由畫筆、具可組合端點樣式的線條、矩形、非破壞性像素丈量、文字、馬賽克、裁剪接合（`Tool.SPLICE`）、裁切控制方塊、圖片旋轉／鏡射／重採樣、顯示縮放與 undo。
  - 選取工具的游標：滑鼠在標註上為 `OpenHandCursor`、拖曳時為 `ClosedHandCursor`；不可使用 `SizeAllCursor`、`WaitCursor`（macOS 會崩潰，見[已知的 Qt 陷阱](qt-pitfalls.md)），測試會檢查原始碼。
  - 像素丈量使用圖片座標計算起點至游標的水平／垂直差值，縮放不影響讀值；丈量框與讀值只在 Canvas overlay 繪製，不會進入輸出影像或 undo stack。
  - 順時針旋轉 90°、水平／垂直鏡射與依 1–99% 比例縮小會直接更新 `QImage`、重設裁切／丈量暫態、同步 Canvas 尺寸並進入 undo stack；比例縮小使用平滑重採樣，其展開面板沿用線條粗細控制的 `ArrowSpinBox`。
  - Canvas 會在圖片外圍預留 padding，讓裁切控制方塊不覆蓋圖片內容。
  - 捲軸只對齊圖片區域，不延伸到裁切控制方塊的 padding；兩端與右下角交會區使用 Canvas 補白色。
  - 淺色與深色主題使用相同尺寸的自訂捲軸，並以各自主題的高對比軌道、滑塊及 hover 色呈現。

- `document.py`
  - `ShotDocument` 管理頁籤標題、存檔路徑、dirty/unsaved 狀態。

- `icons.py`
  - 工具圖示提供 `QIcon.State.On` 強調色版本，隨 QAction 選取狀態自動切換；淺色為藍色，深色為螢光綠。沿用原圖的透明度遮罩與幾何。工具列按鈕使用 8px 圓角，選取時沿用 hover 底色，不繪製選取外框。
  - 程式內自繪 toolbar/system tray icon。
  - `scripts/export_toolbar_icons.py` 同時匯出文件用的淺色圖示（`docs/images/toolbar/`）與深色圖示（`docs/images/toolbar/dark/`）；README 以 `<picture>` 的 `prefers-color-scheme` 選擇版本，並保留帶底色的 `<img>` 備用圖片，兼顧不支援主題切換的 Markdown viewer。
  - 工具圖示以 24 × 24 座標描述，僅在 48 × 48 透明點陣圖繪製，再由 QIcon 縮放至工具列 20 × 20 顯示區。一般圖案約佔來源的 38 × 38px（顯示約 16 × 16px），鍵盤與另存新檔使用較大範圍。34px 按鈕仍提供畫布外各 7px（含邊框）間距。
  - 一般設計筆畫為 1px，48px 圖源中為 2px，縮至 20px 後約為 0.83px。保留抗鋸齒，改由 Qt 重採樣，不再逐 DPI 繪製或對齊最終像素；高 DPI 也共用 48px 圖源。鏡射中線使用兩段較長細線並增加兩側留白；跟隨系統配色維持左右半圓填色。
  - 語言字形依字型的實際像素邊界裁去空白後置中，「中」與「A」分別使用一般圖案範圍的 87.5% 與 80%，在 20px 顯示區約為 14px 與 12.5px。
  - 工作列與系統匣相機圖示分別調整透明邊距，並提供 16–64px 多解析度 pixmap；macOS 選單列另使用接近正方形的相機配置填滿有限高度，讓各平台顯示槽位維持清楚且一致的視覺占比。
  - macOS 應用程式與封裝圖示共用 `camera_icon(macos=True)`：相機置於 Apple 範本圓角方塊（1024 中的 824 px）上，風格與 Finder、地圖一致。封裝後的 `.app` 不在執行時覆蓋 `.icns`，Dock 圖示在任何狀態下大小固定；Windows 工作列與選單列圖示不變。

- `settings.py`
  - `CaptureMode`、`Tool`、`LineEndStyle`、`CaptureSettings`、`DrawingSettings`。

- `hotkeys.py`
  - 定義四種截圖方式及重複擷取動作的可設定組合鍵、格式驗證與 `QSettings` 持久化。
  - UI 只編輯暫存副本；Windows 透過 `RegisterHotKey` 探測衝突，確認成功後才替換目前註冊。註冊失敗時，訊息會標明是哪一組快捷鍵；Windows 無法得知佔用者是哪個程式，因為 `RegisterHotKey` 只回傳錯誤碼 1409，且部分程式（例如 Dia 瀏覽器）不使用系統熱鍵表。

- `theme.py`
  - 管理跟隨系統、淺色與深色三種模式，透過 `QSettings` 持久化，並在系統配色變更時即時套用。
  - 深色採初號機風格：深紫底色、紫色面板、螢光綠選取與焦點、橘色提示。`DARK_COLORS` 共用於 palette、stylesheet、圖示遮罩與文件圖片；螢光綠底上的文字使用深色，維持選取狀態的對比。
  - `ThemeManager` 在 application 層建立並注入 `EditorWindow`，統一管理 palette、stylesheet 與依主題重繪的工具列圖示。
  - 淺色與深色面板使用對應色票但維持相同控制項結構；數值欄位由 `ArrowSpinBox` 提供跨平台一致且可連續操作的上下按鈕。
  - 數值欄位只由外層 QSpinBox 樣式預留箭頭空間；內層 QLineEdit 不重複加入邊框、內距或箭頭留白，避免縮放比例的數字與百分號被裁切。

- `i18n.py`
  - 管理跟隨系統、繁體中文與英文三種語言模式，使用 `QLocale` 判斷系統語言並透過 `QSettings` 持久化。
  - 可見字串集中在翻譯表，`LanguageManager.changed` 會觸發主視窗與系統匣即時更新。
  - 工具列 tooltip 由翻譯文字與 `QAction` 快捷鍵動態組合，避免翻譯表重複維護按鍵名稱。

- `qt_image.py`
  - Pillow 與 Qt image/pixmap 轉換 helper。

## Capture Flow

1. `app.py` 收到全域快捷鍵。
2. 編輯視窗先隱藏，避免被截入畫面。
3. Windows 與 macOS 的無延遲矩形區域及視窗／控制項選取會在 selector 取得焦點前擷取整個虛擬桌面，保留原應用程式中失去焦點即消失的功能表；Windows 的視窗／控制項模式還會在 `WM_HOTKEY` 返回前保存暫態視窗及 UI Automation 功能表控制項邊界。即使目標程式隨後關閉 live menu，overlay 仍能從凍結畫面選取及裁切。
4. 其他模式由 `CaptureService._rect_for_mode()` 決定擷取矩形。
5. 若有延遲，顯示右下角倒數 overlay，期間可按 <kbd>Esc</kbd> 取消；矩形區域與視窗／控制項選取會在倒數後凍結畫面，其他模式則在決定矩形後倒數。
6. 凍結的矩形區域與視窗／控制項直接從保存畫面裁切；其他模式在 overlay 隱藏後呼叫 `_grab_rect()` 擷取畫面。
7. 若啟用包含游標，best-effort 貼上凍結或即時擷取當下的真實游標。
8. `EditorWindow.add_shot()` 建立新頁籤並顯示於左上角。
9. `EditorWindow.copy_current()` 複製目前影像到剪貼簿。

<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Q</kbd> 預設會重複前一次成功的擷取，並可在快捷鍵設定面板自訂。矩形模式保存固定座標；視窗／控制項模式保存原生目標身分並在重複時重新取得目前邊界，目標已消失時不顯示錯誤也不建立頁籤。

## Editing Model

編輯採「底圖 + 標註物件」模型：

| 層 | 內容 | 修改方式 |
| --- | --- | --- |
| 底圖 `_base`（`QImage`） | 擷取或開啟的原始像素 | 只有旋轉、鏡射、縮小、裁切、裁剪接合會改動 |
| 標註 `_items`（`annotations.py`） | 線條、矩形／橢圓、畫筆、文字、馬賽克 | 新增、移動、調整、改樣式、刪除，皆不碰底圖 |

- 標註座標使用圖片座標。繪製時套用 `translate(PADDING)` 與 `scale(zoom)`；`export_image()` 複製底圖後以單位矩陣重畫所有標註，因此存檔、複製與畫面看到的結果一致。
- 每種標註實作同一組介面：`paint`、`bounds`、`hit_test`、`move_by`、`clone`、`handles`、`set_handle`、`set_style`、`finish_edit`，以及 `supports_color`／`supports_width`／`supports_font` 旗標，讓樣式面板知道哪些控制項可用。
- 命中判定以 `QPainterPathStroker` 展開線條，容許誤差 `HIT_TOLERANCE`（6 像素，換算為圖片座標）。
- `MosaicAnnotation` 繼承 `RectAnnotation`，繪製時對底圖縮小再放大取樣，並以含 `base.cacheKey()` 的鍵快取；因此移動或調整後會重新取樣，底圖被旋轉等操作改變時也會失效。
- Undo 項目是 `(底圖或 None, [標註複本])`：只有底圖被改動時才保存底圖快照，其餘只複製標註清單，上限 `MAX_UNDO = 50`。連續的樣式變更以 `_style_key` 合併成單一步驟。
- 旋轉、鏡射、縮小、裁切與裁剪接合都走 `_edit_base(新底圖, ImageTransform)`：先保存復原項目（舊底圖與標註複本），換上新底圖，再讓每個標註執行 `transform()` 跟著換算座標，因此一次復原同時還原兩者。`ImageTransform` 以 `QTransform` 描述座標變化，並帶有 `scale`（只有縮小圖片不為 1）。
  - 線條、畫筆、矩形、橢圓、馬賽克：座標（或矩形四角）換算；矩形換算後重新正規化。
  - 文字：保持直立、不鏡射，只把文字框中心換算過去，位置依新字級重新對齊。
  - 縮小時線寬（下限 `MIN_LINE_WIDTH` = 1）、字級（下限 `MIN_FONT_SIZE` = 6）、馬賽克色塊（2–80）按 `scale` 縮放；其他操作不改這些值。
  - 裁切（`drop_outside=True`）會刪除與新圖片範圍完全不相交的標註；部分在範圍內的保留。
  - 裁剪接合（`SpliceTransform`）：座標分段平移。範圍之前不動，之後移動 `-(end-start)+gap`，範圍內按比例壓進縫隙，所以跨過縫的標註會縮短而不是斷開。`_edit_base` 在換算前用 `change.swallows()` 刪除完全落在範圍內的標註（復原可找回）；`ImageTransform.swallows()` 預設為假，只有接合覆寫。
  - `paintEvent` 繪製標註時裁切到圖片範圍，與匯出一致。
- 標註存在於開啟中的 Canvas。存成一般 PNG、JPG 等格式輸出平面影像，重新開啟不會還原標註；存成 `.fshot.png` 則把標註與原始底圖嵌入檔案，詳見下節。存檔後同一頁籤仍可繼續編輯。

### 可再編輯的 PNG（`.fshot.png`）

`editable_png.py` 負責讀寫：

| 項目 | 設計 |
| --- | --- |
| 檔案 | 一般 PNG（內容是合成後的圖片），在 `IEND` 前插入私有區塊 `fsHT`。Qt 的 `QImage.save` 不能寫自訂區塊，所以先編成 PNG 位元組再以 `_insert_chunk` 插入並計算 CRC |
| 區塊名稱 | 第一個字母小寫（輔助）、第二個小寫（私有）、第四個大寫（不可複製）：不認得的程式會略過它，修改像素的守規矩工具會丟掉它 |
| 區塊內容 | ZIP：`manifest.json`（格式版本、可見像素雜湊、尺寸）、`base.png`（無標註的底圖，無損，不再壓縮）、`annotations.json`；有圖片編輯步驟時另有 `history.json` 與 `history/N.png` |
| 判斷依據 | 開啟時看區塊，不看檔名，所以改名後仍可編輯 |
| 檔案大小 | 約一般 PNG 的 2 倍，每個保留的圖片編輯步驟再加一份圖片 |

- **像素雜湊**：manifest 保存可見圖片轉成 `Format_ARGB32` 後的 SHA-256（含尺寸）。檔案自己的雜湊無法放進檔案內，所以改用解碼後像素。開啟時重新計算，不吻合就回傳 `None`，以一般圖片開啟，避免把舊標註蓋在被其他程式改過的圖上。
- **容錯**：沒有區塊、CRC 錯誤、ZIP 損毀、格式版本較新、出現不認得的標註種類、數值不是有限數字，`read()` 一律回傳 `None`，不拋例外，退回一般圖片。
- **序列化**：每個標註轉成 `{"type": ..., ...}`，顏色用 `#aarrggbb`，列舉用其值。馬賽克必須先於矩形判斷（它是子類別）。每個標註另存 `id`（`Annotation.uid`，複製與復原時保持不變）；曲線直線存 `control1`／`control2`，黏附的線端存 `start_link`／`end_link`（`{id, kind, a, b}`）。缺少這些欄位的舊檔照常讀入，視為直線、未黏附。
- **復原紀錄**：版本 2 加入 `history.json`（最舊在前，每筆 `{image, items, op}`，`image` 指向 `history/N.png` 或為 null，即該步驟沒有改動底圖；`op` 是造成圖片步驟的操作種類 `crop`、`splice`、`rotate`、`flip`、`resize`，標註步驟與舊檔沒有此欄位，對應 `HistoryEntry.kind`）。`trim_history` 只保留最近 `MAX_HISTORY_IMAGES`（5）個帶圖片的步驟，並丟掉第一個圖片步驟之前的純標註步驟；從最舊端截斷不會留下缺口，因為復原由新到舊。因此沒有做過圖片編輯的檔案不含 `history.json`，`manifest.format` 維持 1，0.1.30 以前的版本照常讀取；有歷史時才寫 2。`load()` 回傳 `Restored(base, items, history)`，`read()` 保留為不含歷史的二元組。
- **檔名規則**：`is_editable_path` 以 `.fshot.png` 結尾即視為可編輯；`resolve_save_target` 先看輸入的檔名，只有檔名沒有副檔名或是一般 `.png` 時才套用所選的檔案類型。`Ctrl+S` 依檔名決定格式，從一般 PNG 開啟的檔案不會被升級。
- **存檔流程**（`main_window._save_to_path`）：目標是 `.fshot.png` 且有標註或有圖片復原步驟（`ImageCanvas.has_picture_history`）時，先以 `_confirm_editable_save` 警告（每次）：`_editable_save_warning` 把原因合成一個對話框，逐項條列——有馬賽克（`editable_warning_mosaic`），以及 `editable_png.removed_content_edits` 找出的、檔案實際保存的歷史中屬於 `REMOVING_EDITS`（`crop`、`splice`）的操作，依發生順序、同種只列一次；旋轉、鏡射、縮小不移除內容，不列。種類為空的圖片步驟（0.1.31 存的舊檔，沒有 `op`）列為「種類不明」。沒有任何原因就不跳對話框，回答否就不寫入，再寫入 `*.tmp` 並 `os.replace`，失敗清除暫存檔。沒有標註時只寫一般 PNG。`SAVE_EDITABLE_KEY` 記住上次在對話框選的類型。
- **重新命名**：`with_marker` 確保改名後仍以 `.fshot` 結尾。
- **開啟**：`_open_image_path` 對 `.png` 讀入位元組，`load()` 有結果就以還原的底圖建立頁籤並呼叫 `ImageCanvas.set_annotations(items, history)`（以檔案內的步驟取代復原堆疊、不發出 `changed`），頁籤是乾淨狀態；重開後仍可逐步退回保存下來的圖片編輯。
- **隱私**：嵌入的是未打馬賽克的原圖，復原紀錄裡還有被裁切、接合移除的像素，這是可再編輯的必然代價。對策是檔名記號、對話框類型名稱、有馬賽克或裁切／接合步驟時的警告，以及剪貼簿與拖曳輸出一律是平面圖。

### 貝茲曲線與線端黏附

- **曲線**：`LineAnnotation` 是三次貝茲曲線。`control1`／`control2` 為 `None` 時落在線上 1/3、2/3 處並跟著端點走，所以預設是直線，只有被拖過才存明確座標。雙擊控制點呼叫 `reset_control` 還原。箭頭方向取端點處的切線。
- **吸附**：`Annotation.snap()` 在容許距離（`SNAP_DISTANCE` 個螢幕像素）內回傳 `SnapHit(point, link, at_handle)`。有 `anchor_handles()`（矩形的角與邊中點、橢圓的四個邊中點、文字外框、直線與筆跡的首尾）在範圍內時優先吸到控制點，`ImageCanvas._snap_at` 也讓控制點勝過較近的框線。按 `Ctrl` 停用，`Shift` 軸向鎖定時不吸附。
- **連結**：`AnchorLink(uid, kind, a, b)` 以物件 `uid` 指向目標。`box` 記錄在外框中的比例位置（矩形、橢圓、文字、馬賽克：縮放後仍在同一處）；`path` 記錄沿輪廓長度的比例（直線、筆跡：重塑後仍沿線）。`ImageCanvas._refresh_links()` 在移動、縮放、改樣式、刪除、影像變換之後把被黏的線端移到目標的新位置，目標消失則解除。拖離線端或移動整條線也會解除。復原快照內含連結，因為 `uid` 在 `clone()` 時保留。
- **畫面**：拖曳或繪製時 `_draw_snap_marks` 以選取時的樣式顯示目標的控制點，吸到控制點時改用橘色。

文字標註由 `dialogs.py` 的 `TextDialog` 輸入。字型下拉清單隱藏名稱以 `.` 開頭的系統字型，若目前字型就是其中之一，改以「系統字型」項目表示並保留真實名稱。預設字型取自 `QGuiApplication.font().family()`，原因見[已知的 Qt 陷阱](qt-pitfalls.md)。

拖放開啟的圖片會保留來源路徑，初始狀態為已儲存；首次編輯後才標為 dirty，`Save` 直接寫回來源。剪貼簿貼上的圖片沒有來源路徑，標題使用 `YY-MM-DD-HHMMSS`，首次儲存會進入另存新檔流程。每次成功存檔後，檔案所在資料夾會透過 `QSettings` 保留；其他尚無自身路徑的頁籤會以該資料夾作為存檔交談窗的預設位置，並沿用自己的頁籤標題作為預設檔名。

裁切也是影像操作：拖曳圖片外圍控制方塊後，滑鼠放開即裁切並進入 undo stack。

裁剪接合（`Tool.SPLICE`）：拖曳時以兩端座標的較長方向決定軸向（`drag_span`），`paintEvent` 畫出紅色虛線矩形預覽；放開後呼叫 `ImageCanvas.splice(axis, start, end)`，以 `splice_image` 產生新底圖並走 `_edit_base`。縫隙寬度、波浪線開關、幅度（佔縫隙可容納最大幅度的百分比）與顏色放在 `DrawingSettings.splice_*`，不持久化；工具按鈕右側的下拉選單由 `main_window._populate_splice_menu` 在每次 `aboutToShow` 時重建，因此顯示目前值與語言。

### 右鍵功能表

- `ImageCanvas.contextMenuEvent` 不自己建功能表，只發出 `contextRequested(global_pos)`：滑鼠觸發時先以 `_item_at` 選取游標下的物件（空白處清除選取），功能表鍵則保留目前選取；拖曳或繪製進行中不發出。
- `EditorWindow._canvas_context_menu` 依 `selected_annotation` 決定內容：選到物件時只列該物件的項目（文字：`edit_selected_text`、文字顏色；線條、矩形、手繪：線條與顏色；馬賽克：馬賽克大小；皆加上刪除），不混入針對整張圖片的指令；沒有選取時才列復原、複製影像、貼上影像、儲存、另存新檔與縮放。樣式項目都開同一個樣式面板，面板本身依物件類型停用不適用的控制項。
- `EditorWindow._tab_context_menu` 掛在每個窗格的 `tabBar()`（`CustomContextMenu`），先啟用該窗格與頁籤再建功能表；`_close_documents` 逐一關閉並在使用者取消後停止。
- 項目沿用工具列的 `QAction`，快捷鍵提示與停用狀態一致；與整張圖片有關的「複製」在這兩個功能表改用 `copy_image`（複製影像），避免被當成複製物件。彈出一律經 `_popup_menu`，測試以替換它避免阻塞。
- 樣式：兩種功能表的 `objectName` 為 `contextMenu`，`theme.py` 只替它的圖示加左邊距。刪除圖示 `delete`（垃圾桶）定義在 `icons.py`。
- 尚未支援：已存在線條的箭頭樣式與矩形的形狀（目前只影響新畫的物件），以及物件的複製、剪下與層次調整。
## Testing

目前測試以輕量單元測試和 Qt offscreen smoke 為主：

- `tests/test_canvas.py`、`tests/test_shape_constraints.py`: 標註物件的匯出、選取、移動、調整、樣式、馬賽克、文字對話框與復原，以及禁用游標的原始碼檢查。
- `tests/test_editable_png.py`: `.fshot.png` 的來回讀寫、被修改或損毀檔案的退回、檔名規則、馬賽克警告、存檔對話框與重新命名。
- `tests/test_splice.py`: 接合影像與邊界、拖曳換算、`SpliceTransform` 座標、標註隨之移動與復原、選項、復原紀錄的保存與截斷、格式版本相容性，以及 `CheckBox` 勾號對比。
- `tests/test_document.py`: tab title、dirty/save 狀態、文件 reindex。
- `tests/test_icons.py`: 工作列與系統匣圖示在原生槽位尺寸中的不透明圖案占比，以及工具圖示的視覺置中。
- `tests/test_main_window.py`: 工具列按鈕尺寸、標籤溢出箭頭的位置與捲動邊界、清單選頁、視窗縮放及圖片捲軸排除 Canvas padding 的幾何與補白元件。
- `tests/test_version.py`: 執行時版本與已安裝套件 metadata 保持一致。
- `tests/test_updates.py`: 自動檢查間隔、略過版本、背景執行與錯誤回報。
- 本機執行修改相關測試與手動驗證；Windows／macOS CI 各以 `uv run pytest -q` 執行完整檢查，詳見 [開發指南](development.md)。

重要的 GUI/OS 行為仍需手動驗收，尤其是全域快捷鍵、視窗選取、游標擷取與剪貼簿。

開機自動執行由 `autostart.py` 管理：Windows 使用 HKCU Run 的 FShot 值，macOS 使用使用者 LaunchAgent。系統匣每次開啟都重新讀取作業系統設定；變更失敗時恢復勾選狀態並顯示錯誤。Python 版保存目前環境的 Python 絕對路徑並執行 `-m fshot`，打包版保存目前執行檔路徑。

## 分割窗格

`workspace.py` 的 `SplitWorkspace` 以巢狀 `QSplitter` 管理 `EditorPane`，每個窗格保存自己的文件索引、標籤列、溢位選單與重新命名欄位。拖曳使用工作區專屬 MIME token 與頁面物件參照，放置時才搬移原有 QScrollArea／Canvas 與 ShotDocument，不重建影像或復原歷史。左／右建立水平分隔、下側建立垂直分隔，中央與標籤列接收標籤；空窗格移除後收合單一子項的分隔器。

EditorWindow 的工具列操作指向作用中窗格；各窗格的信號先定位來源窗格，Canvas 的修改信號依文件物件標記 dirty。全域未儲存檢查與關閉會遍歷所有窗格。作用中窗格與暫時更新其他窗格 UI 的 context 分開處理，避免存檔、標籤清單及關閉按鈕套用到錯誤文件。

每個 EditorPane 的圓角外框由不攔截滑鼠的 PaneFrame 覆蓋元件繪製，包住標籤列與圖片區；QTabWidget::pane 不另加內容邊框。工具列移除下緣分隔線，工作區頂部 margin 為 0，由窗格外框上緣作分隔。

狀態列的 imageSizeStatus 標籤由作用中 Canvas 的 QImage 讀取實際寬高，以像素顯示；更新動作狀態及語言時同步刷新，無文件時顯示空狀態。

狀態列高 28px，資訊由左至右排列並垂直置中，文字後以 6px 間距接 12px 高的短分隔線。內容左右邊界與窗格外框的 12px 邊距對齊；工作區底部 margin 為 0，狀態列直接接在圓角框下緣。停用原生 size grip 與 item 外框，避免額外長分隔線。

形狀工具共用 Tool.RECTANGLE，以 DrawingSettings.shape_style 選擇矩形或橢圓；選單、工具列圖示與溢位子選單同步。Canvas 在原圖座標套用 Shift 限制：線條選取水平／垂直主軸，形狀使用相同寬高並限制在圖片範圍。保留未限制的滑鼠位置，使拖曳途中按下／放開 Shift 可以立即更新預覽，放開滑鼠時使用相同幾何規則繪製。

Windows 啟動效能第一階段：以 onedir／ZIP 取代正式單檔 EXE。`entrypoint.py` 在 Qt 前分派版本／自我檢查，`startup_trace.py` 提供選用 JSONL 節點追蹤，`scripts/benchmark_startup.py` 交錯量測已封裝成品。細節與本機數據見 [啟動效能](startup-performance.md)。
