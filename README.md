# FShot

[繁體中文](https://github.com/codemee/fshot/blob/main/README.md) | [English](https://github.com/codemee/fshot/blob/main/README.en.md)

FShot 是桌面截圖工具，提供全域快捷鍵、系統匣常駐、多頁籤編輯與快速複製／存檔，支援 Windows 與 macOS。

## 支援平台

- Windows 10/11 x64。
- macOS Apple Silicon；不支援 Intel Mac。
- Linux 尚未正式支援。

系統匣選單的「開機自動執行」可設定或取消登入後自動啟動，預設不啟用。Windows 使用目前使用者的啟動設定，macOS 使用使用者 LaunchAgent，不需要管理員權限。移動可攜版或 Python 環境前，請先取消，移動後再重新啟用。

## Quick Start

### 桌面應用程式

一般使用者建議從 [GitHub Releases](https://github.com/codemee/fshot/releases) 下載：

- Windows 10/11 x64：可攜式資料夾包 `FShot-<版本>-windows-x64.zip`，完整解壓後執行資料夾內的 `FShot.exe`，不需要 Python。
- Apple Silicon Mac：`FShot-<版本>-macos-arm64.dmg`，開啟後將 `FShot.app` 拖入 Applications；不支援 Intel Mac。

首次開啟時，Windows 可能顯示 SmartScreen 提示；macOS 可能需要在「系統設定 → 隱私權與安全性」選擇「仍要打開」，並授予「螢幕錄製」與「輔助使用」權限。安裝步驟、權限設定與檔案校驗方式，請閱讀 [Windows 安裝說明](https://github.com/codemee/fshot/blob/main/docs/install-windows.md) 或 [macOS 安裝說明](https://github.com/codemee/fshot/blob/main/docs/install-macos.md)。

### 從 PyPI 執行

FShot 可從 [PyPI](https://pypi.org/project/fshot/) 安裝。不需安裝即可使用 `uvx` 執行最新正式版本：

```powershell
uvx fshot
```

第一次執行會從 PyPI 下載套件並建立 uv 快取環境，後續會重用快取。臨時試用建議使用 `uvx`，若要長期使用則安裝為 uv tool。

使用 uv 從 PyPI 安裝：

```powershell
uv tool install fshot
fshot
```

安裝後可直接執行 `fshot`；更新至 PyPI 最新版本：

```powershell
uv tool upgrade fshot
```

使用 `uv tool install` 安裝時，FShot 啟動後會在背景每日檢查一次 PyPI。系統匣選單可手動「檢查更新…」或停用自動檢查；發現新版時可選擇更新並重新啟動、稍後處理或略過該版本。更新前若有尚未儲存的截圖，FShot 會先要求確認。桌面應用程式版則會檢查 GitHub Release，開啟新版下載頁讓你手動更新。`uvx` 使用者會收到手動更新指引。

程式啟動後會隱藏主視窗並留在系統匣。雙擊系統匣圖示可顯示編輯視窗，右鍵選單可退出。

### 工具列圖示與功能

Windows 由工具列兼任標題列，可拖曳空白處移動視窗，雙擊切換最大化與還原；左側應用程式圖示可開啟系統功能表。關閉按鈕滑過時為紅底白叉，最小化與最大化為灰底。

快捷鍵設定、語言與配色集中在右側固定的「…」功能表；Windows 的「…」位於最小化按鈕左邊。窄視窗時，放不下的工具依繪圖、影像變換與樣式、擷取設定、復原與存檔四個群組，整組收進獨立的「>>」面板；每個群組佔一列，工具按鈕在列內橫向排列。

macOS 的工具列整合於視窗標題列，保留原生紅黃綠按鈕；拖曳工具列空白處可移動視窗，雙按依系統標題列設定執行。進入全螢幕時會收回左側視窗按鈕的預留空間。

工具列下方的圓角外框包住標籤列與圖片區，兩側與工具列對齊；外框上緣直接作為分隔線，工具列不另加下緣線。標籤較多時可用分置標籤列兩側的細線條左右箭頭捲動，或從右側向下箭頭的清單切換標籤；Windows 與 macOS 皆保留完整標籤文字。未儲存狀態仍以小方塊標示。

選取中的狀態按鈕使用 hover 底色與強調色圖示：淺色模式為藍色，深色模式為螢光綠，方便辨識目前啟用的工具與選項。

狀態列右側的縮放控制提供放大、縮小、符合視窗與目前比例；按一下比例會顯示目前數值，可輸入 1%–800%，再按 Enter 或「套用」確認。各標籤頁保留自己的比例，`Ctrl+0` 可符合視窗，`Ctrl+Alt+0` 可回到 100%（macOS 為 `⌘+0`／`⌘+Option+0`）；縮放僅影響顯示，不改變圖片內容。縮放控制固定顯示於狀態列右側。

下表列出工具列與狀態列控制；放大、縮小、符合視窗與顯示比例位於狀態列右側，其餘依工具列由左至右排列。圖示會配合閱讀器的淺色或深色模式顯示。將滑鼠停在按鈕上可查看目前語言的提示與快捷鍵；線條樣式、顏色、延遲及模式圖示會隨設定改變。下列快捷鍵以 Windows 為例。

| 圖示 | 功能 | 操作方式／快捷鍵 |
| --- | --- | --- |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/select.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/select.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/select.png" width="28" height="28" alt="選取"></picture> | 選取並編輯標註 | 點選已畫的線條、矩形、文字、畫筆與馬賽克，拖曳移動，拖曳控制點調整長度或大小，<kbd>Delete</kbd> 刪除；詳見[編輯已畫的標註](#編輯已畫的標註)。<kbd>Alt</kbd>+<kbd>E</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/pen.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/pen.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/pen.png" width="28" height="28" alt="自由畫筆"></picture> | 自由畫筆 | 在圖片上拖曳繪製自由線條。<kbd>Alt</kbd>+<kbd>P</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/line.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/line.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/line.png" width="28" height="28" alt="線條"></picture> | 線條／箭頭 | 拖曳繪製直線，預設以實心圓起始、箭頭結束。<kbd>Alt</kbd>+<kbd>L</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/line_dropdown.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/line_dropdown.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/line_dropdown.png" width="28" height="28" alt="線條樣式下拉"></picture> | 線條端點樣式 | 點擊線條按鈕右側的小箭頭，直接選取無、箭頭與實心圓的九種線條預覽；滑鼠停留時顯示起點／終點樣式提示。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/rectangle.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/rectangle.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/rectangle.png" width="28" height="28" alt="矩形"></picture> | 矩形／橢圓形 | 由右側下拉選單選擇形狀，拖曳繪製；按住 Shift 畫正方形／正圓形。<kbd>Alt</kbd>+<kbd>R</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/measure.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/measure.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/measure.png" width="28" height="28" alt="丈量像素"></picture> | 丈量像素 | 拖曳顯示橫向、縱向像素差；放開保留讀值，重新丈量或切換工具時清除。讀值不寫入圖片。<kbd>Alt</kbd>+<kbd>D</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/text.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/text.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/text.png" width="28" height="28" alt="文字"></picture> | 文字 | 點一下圖片，在對話框輸入文字（可多行）、選擇字型與大小後加入。<kbd>Alt</kbd>+<kbd>T</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/mosaic.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/mosaic.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/mosaic.png" width="28" height="28" alt="馬賽克"></picture> | 馬賽克 | 拖曳選取範圍，以馬賽克遮蔽內容。<kbd>Alt</kbd>+<kbd>M</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/splice.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/splice.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/splice.png" width="28" height="28" alt="裁剪接合"></picture> | 裁剪接合 | 拖曳選取一條橫條或直條，放開就把它移除並把兩側接起來；按鈕右側下拉箭頭可設定留白寬度與波浪線，詳見下方「裁剪接合」。<kbd>Alt</kbd>+<kbd>J</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/rotate_clockwise.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/rotate_clockwise.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/rotate_clockwise.png" width="28" height="28" alt="順時針旋轉"></picture> | 順時針旋轉 | 將圖片順時針旋轉 90°。<kbd>Alt</kbd>+<kbd>C</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/flip_horizontal.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/flip_horizontal.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/flip_horizontal.png" width="28" height="28" alt="水平鏡射"></picture> | 水平鏡射 | 將圖片左右翻轉。<kbd>Alt</kbd>+<kbd>H</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/flip_vertical.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/flip_vertical.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/flip_vertical.png" width="28" height="28" alt="垂直鏡射"></picture> | 垂直鏡射 | 將圖片上下翻轉。<kbd>Alt</kbd>+<kbd>V</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/resize_down.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/resize_down.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/resize_down.png" width="28" height="28" alt="縮小圖片"></picture> | 縮小圖片 | 開啟面板輸入 1–99%，實際縮小圖片像素尺寸，可復原。<kbd>Alt</kbd>+<kbd>S</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/style.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/style.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/style.png" width="28" height="28" alt="線寬與顏色"></picture> | 線寬與顏色 | 開啟面板調整繪圖線寬及顏色，亦可選擇自訂顏色；選取標註時，變更會直接套用到該標註。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/zoom_in.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/zoom_in.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/zoom_in.png" width="28" height="28" alt="放大顯示"></picture> | 放大顯示 | 放大編輯器中的圖片顯示，不改變圖片像素尺寸。<kbd>Ctrl</kbd>+<kbd>+</kbd>／<kbd>Ctrl</kbd>+<kbd>=</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/zoom_out.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/zoom_out.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/zoom_out.png" width="28" height="28" alt="縮小顯示"></picture> | 縮小顯示 | 縮小編輯器中的圖片顯示，不改變圖片像素尺寸。<kbd>Ctrl</kbd>+<kbd>-</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/zoom_fit.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/zoom_fit.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/zoom_fit.png" width="28" height="28" alt="符合視窗"></picture> | 符合視窗 | 依目前可用空間調整顯示比例，完整顯示圖片，不改變圖片像素尺寸。<kbd>Ctrl</kbd>+<kbd>0</kbd> |
| `100%` | 顯示比例 | 顯示目前比例（四捨五入為整數）；按一下可輸入 1%–800%，按 Enter 或「套用」確認；<kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd> 回到 100%。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/cursor_off.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/cursor_off.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/cursor_off.png" width="28" height="28" alt="不含游標"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/cursor_on.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/cursor_on.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/cursor_on.png" width="28" height="28" alt="包含游標"></picture> | 擷取時包含游標 | 單擊切換是否將游標加入截圖；有勾號表示啟用。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/delay_off.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/delay_off.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/delay_off.png" width="28" height="28" alt="關閉延遲"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/delay_5.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/delay_5.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/delay_5.png" width="28" height="28" alt="延遲五秒"></picture> | 延遲擷取 | 開啟面板選擇關閉、1、3、5 秒或自訂 0–60 秒；圖示數字表示目前秒數。虛擬模式的作用中視窗與矩形區域擷取設定延遲後會開啟操作預覽。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/screen_physical.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/screen_physical.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/screen_physical.png" width="28" height="28" alt="實體螢幕"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/screen_virtual.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/screen_virtual.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/screen_virtual.png" width="28" height="28" alt="虛擬螢幕"></picture> | 實體／虛擬螢幕 | 單擊切換，實線表示實體、虛線表示虛擬，設定會保留。虛擬模式可擷取高解析度視窗；[設定步驟與限制](https://github.com/codemee/fshot/blob/main/docs/virtual-screen.md)。Windows 按鈕右側下拉箭頭可設定重繪等待 0–10000 ms，預設 1500 ms，會自動保存。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/undo.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/undo.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/undo.png" width="28" height="28" alt="復原"></picture> | 復原 | 還原前一次圖片編輯。<kbd>Ctrl</kbd>+<kbd>Z</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/copy.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/copy.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/copy.png" width="28" height="28" alt="複製"></picture> | 複製圖片 | 將目前圖片複製至剪貼簿。<kbd>Ctrl</kbd>+<kbd>C</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/save.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/save.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/save.png" width="28" height="28" alt="存檔"></picture> | 存檔 | 儲存目前圖片；已有來源路徑時寫回原檔，新圖片則選擇儲存位置。<kbd>Ctrl</kbd>+<kbd>S</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/save_as.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/save_as.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/save_as.png" width="28" height="28" alt="另存新檔"></picture> | 另存新檔 | 選擇另一個檔名或位置儲存圖片。<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd> |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/keyboard.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/keyboard.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/keyboard.png" width="28" height="28" alt="擷取快捷鍵"></picture> | 設定擷取快捷鍵 | 設定四種擷取模式及重複擷取的 <kbd>Ctrl</kbd>／<kbd>Shift</kbd>／<kbd>Alt</kbd> 加 <kbd>A</kbd>–<kbd>Z</kbd> 組合；<kbd>Shift</kbd> 須搭配 <kbd>Ctrl</kbd> 或 <kbd>Alt</kbd>。按 OK 且註冊成功後套用，Cancel 不變更；「使用預設」重設面板欄位。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/theme_system.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/theme_system.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/theme_system.png" width="28" height="28" alt="跟隨系統主題"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/theme_light.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/theme_light.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/theme_light.png" width="28" height="28" alt="淺色主題"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/theme_dark.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/theme_dark.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/theme_dark.png" width="28" height="28" alt="深色主題"></picture> | 主題 | 單擊循環切換「跟隨系統 → 淺色 → 深色」，並保留選擇；深色採《新世紀福音戰士》初號機風格的紫色與螢光綠配色。圖示依序為半明半暗圓、太陽、月亮。 |
| <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/language_system.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/language_system.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/language_system.png" width="28" height="28" alt="跟隨系統語言"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/language_zh_TW.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/language_zh_TW.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/language_zh_TW.png" width="28" height="28" alt="繁體中文"></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/language_en.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/language_en.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/language_en.png" width="28" height="28" alt="英文"></picture> | 語言 | 單擊循環切換「跟隨系統 → 繁體中文 → English」，並保留選擇；圖示依序為地球、中、A。 |

macOS 的復原、複製、存檔與顯示縮放使用 <kbd>⌘</kbd> 取代表列 <kbd>Ctrl</kbd>，<kbd>Alt</kbd> 對應 <kbd>Option</kbd>。縮放控制位於狀態列右側；貼上、重設縮放、頁籤重新命名及拖曳裁切沒有工具列按鈕，請參閱下方編輯快捷鍵與圖片操作說明。

圖片也可透過拖放或剪貼簿加入編輯器：拖放圖片會以完整檔名建立頁籤、保留來源路徑並在修改後寫回原檔；直接貼上影像或從檔案管理器複製圖片後貼上，會以截圖時間格式建立新的未存檔頁籤。成功存檔後會記住檔案所在資料夾，其他尚未存檔的頁籤會從該資料夾開啟儲存交談窗。Windows/Linux 使用 <kbd>Ctrl</kbd>+<kbd>V</kbd>，macOS 使用 <kbd>⌘</kbd>+<kbd>V</kbd>。

## 虛擬螢幕擷取（實驗功能）

需要高解析度視窗截圖時，可用工具列的螢幕按鈕切換虛擬模式；選擇會保留。此功能需要虛擬顯示器與相應的系統權限。

虛擬模式按 `Ctrl+Shift+R` 可將作用中視窗移至虛擬螢幕，再從完整螢幕的凍結預覽框選矩形區域。延遲大於 0 時可先操作預覽；放開滑鼠即裁切原始像素，`Esc` 或右鍵取消。`Ctrl+Shift+Q` 可重新擷取同一視窗與範圍。

Windows／macOS 的設定步驟、延遲操作預覽與使用限制，請閱讀 [虛擬螢幕擷取指南](https://github.com/codemee/fshot/blob/main/docs/virtual-screen.md)。

## 快捷鍵

- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Q</kbd>: 重複前一次的截圖方式（矩形區域與選取的視窗／控制項會沿用前次目標，可在設定面板自訂）
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>A</kbd>: 擷取目前焦點視窗
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>: 擷取矩形區域
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>F</kbd>: 擷取全螢幕
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>W</kbd>: 選取視窗或控制項後擷取

macOS 使用相同的 <kbd>Ctrl</kbd>+<kbd>Shift</kbd> 字母組合。獨立 App 請授權 `FShot.app`；透過 `uv`／`uvx` 執行時，系統設定中的授權對象通常是啟動指令所在的 App，例如「終端機」、iTerm2 或 IDE。授權後請完全結束並重新開啟 FShot 或該宿主 App。

編輯工具快捷鍵：

- <kbd>Alt</kbd>+<kbd>E</kbd>: 選取並編輯標註
- <kbd>Alt</kbd>+<kbd>P</kbd>: 自由畫筆
- <kbd>Alt</kbd>+<kbd>L</kbd>: 線條
- <kbd>Alt</kbd>+<kbd>R</kbd>: 矩形／橢圓形
- <kbd>Alt</kbd>+<kbd>D</kbd>: 丈量像素
- <kbd>Alt</kbd>+<kbd>T</kbd>: 文字
- <kbd>Alt</kbd>+<kbd>M</kbd>: 馬賽克
- <kbd>Alt</kbd>+<kbd>J</kbd>: 裁剪接合
- <kbd>Alt</kbd>+<kbd>C</kbd>: 順時針旋轉 90°
- <kbd>Alt</kbd>+<kbd>S</kbd>: 依比例縮小圖片
- <kbd>Alt</kbd>+<kbd>H</kbd>: 水平鏡射
- <kbd>Alt</kbd>+<kbd>V</kbd>: 垂直鏡射
- <kbd>Ctrl</kbd>+<kbd>+</kbd> / <kbd>Ctrl</kbd>+<kbd>=</kbd>: 放大
- <kbd>Ctrl</kbd>+<kbd>-</kbd>: 縮小
- <kbd>Ctrl</kbd>+<kbd>0</kbd>: 符合視窗
- <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>0</kbd>: 原始大小（100%）
- <kbd>F2</kbd>: 直接在目前標籤頁重新命名已存檔的檔案（macOS 使用 <kbd>Return</kbd>）

已存檔的標籤頁也可直接雙擊名稱進入重新命名；副檔名會保留不變。

### 標籤頁快捷鍵

以下為 Windows／Linux 的操作，僅在編輯視窗內生效：

| 快捷鍵 | 操作 |
| --- | --- |
| <kbd>Ctrl</kbd>+<kbd>Tab</kbd>／<kbd>Ctrl</kbd>+<kbd>Page Down</kbd> | 下一個頁籤，到最後一頁後回到第一頁 |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Tab</kbd>／<kbd>Ctrl</kbd>+<kbd>Page Up</kbd> | 上一個頁籤，到第一頁後回到最後一頁 |
| <kbd>Ctrl</kbd>+<kbd>1</kbd>–<kbd>8</kbd> | 依左至右順序切換到第 1–8 個頁籤 |
| <kbd>Ctrl</kbd>+<kbd>9</kbd> | 最後一個頁籤 |
| <kbd>Ctrl</kbd>+<kbd>W</kbd>／<kbd>Ctrl</kbd>+<kbd>F4</kbd> | 關閉目前頁籤；未儲存時先要求確認 |

macOS 的關閉與數字選頁使用 <kbd>⌘</kbd> 組合鍵，上一頁／下一頁沿用 Qt 平台標準快捷鍵。關閉最後一個頁籤後，編輯視窗仍保持開啟。

關閉頁籤、編輯視窗或結束程式前，若有未儲存變更，會提供儲存與捨棄選項。關閉主視窗且有多張未儲存圖片時，按鈕明確顯示「全部不儲存」。關閉單一未儲存頁籤時，「不儲存」只關閉該頁；還有其他頁籤時，另提供「全部不儲存」，清空所有窗格的圖片頁籤並保留編輯視窗。只有一個頁籤時不顯示此額外選項。使用頁籤右鍵選單的「關閉其他頁籤」或「關閉右側頁籤」時，「全部不儲存」只捨棄這次要關閉的頁籤，其餘頁籤不受影響。取消存檔或儲存失敗時會保留頁籤，不繼續關閉或更新。關閉編輯視窗後，FShot 仍會留在系統匣。

視窗底部狀態列左側會顯示作用中標籤圖片的實際像素尺寸（寬 × 高），切換窗格或標籤、裁切、旋轉、縮小及復原時會同步更新；顯示縮放不影響此尺寸。

畫線時按住 <kbd>Shift</kbd>，會依拖曳方向固定為水平或垂直。矩形工具右側下拉選單可切換矩形與橢圓形；按住 <kbd>Shift</kbd> 時分別繪製正方形與正圓形。拖曳途中按下或放開 Shift，預覽會即時更新。

## 編輯已畫的標註

線條、矩形／橢圓形、自由畫筆、文字與馬賽克畫下後都是獨立的物件，不會立刻燒進圖片；存檔、複製時才與圖片合成。在同一個頁籤中，存檔後仍可繼續修改。

畫完的物件會自動被選取，顯示控制點；不必切換工具，直接拖曳控制點就能調整。要點選或移動舊的標註，請切換到「選取」工具。

<picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/select.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/select.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/select.png" width="28" height="28" alt="選取"></picture> 切換到「選取」工具（<kbd>Alt</kbd>+<kbd>E</kbd>）後，可以選取、移動任何標註；任何工具都能操作目前選取物件的控制點：

| 想做的事 | 操作 |
| --- | --- |
| 選取標註 | 畫完自動選取；或用選取工具點一下標註。按 <kbd>Esc</kbd> 取消選取（用選取工具點空白處也可以） |
| 移動 | 滑鼠移到標註上會變成張開的手，按住拖曳時變成握住的手 |
| 調整長度或大小 | 拖曳線條端點，或矩形／橢圓形、馬賽克的控制點 |
| 把直線拉成曲線 | 直線其實是貝茲曲線，線上 1/3 與 2/3 處各有一個控制點，拖曳即可彎曲；雙擊控制點讓它回到線上，兩個都回去就是直線 |
| 把線端黏到其他物件 | 畫線或拖曳線端靠近矩形、橢圓、文字外框、直線、筆跡時，會吸附並顯示該物件的控制點；吸到控制點會變橘色。之後移動或縮放該物件，線端會跟著走。按住 <kbd>Ctrl</kbd> 暫停吸附，按住 <kbd>Shift</kbd> 做水平／垂直時不吸附；拖離線端或移動整條線會解除黏附 |
| 改線寬、顏色 | 選取後開啟「線寬與顏色」面板調整，只影響被選取的標註；馬賽克沒有顏色，線寬控制的是色塊大小 |
| 改文字內容、字型、大小 | 用選取工具雙擊文字，在文字對話框修改（<kbd>Enter</kbd>／<kbd>F2</kbd> 保留給頁籤重新命名） |
| 刪除 | 選取後按 <kbd>Delete</kbd> 或 <kbd>Backspace</kbd> |
| 復原 | <kbd>Ctrl</kbd>+<kbd>Z</kbd>，移動、調整、改樣式、刪除都可以復原 |

文字對話框：

- 輸入框可多行，內容太長時出現捲軸；<kbd>Ctrl</kbd>+<kbd>Enter</kbd> 直接確定。
- 可選字型與大小（6–200），預覽以目前顏色和大小顯示。字型預設跟隨系統介面字型。
- 對話框可拖曳邊角調整大小，下次開啟會記住。

注意事項：

- 旋轉、鏡射、縮小圖片、裁切與裁剪接合時，標註會跟著圖片一起變換，仍可個別編輯，一次復原會同時還原圖片與標註：
  - 文字保持直立、不會鏡射，只有位置跟著移動（以文字框中心對應）。
  - 縮小圖片時，線寬、文字大小與馬賽克色塊也按比例縮小；文字不會小於 6 點。
  - 裁切時，完全落在裁切範圍外的標註會被刪除（復原可找回），只有一部分在範圍內的會保留，超出的部分存檔時被裁掉。
- 存成一般 PNG、JPG 等格式時，檔案是合成後的平面影像，重新開啟時標註不會還原。要之後繼續編輯，請存成 `.fshot.png`（見下節）。
- 馬賽克移動後會重新對底圖取樣，所以移到哪裡就遮住哪裡。

## 右鍵功能表

在畫布與頁籤上按右鍵（macOS 可用 <kbd>Ctrl</kbd>+點擊，也可按鍵盤的功能表鍵），功能表只列出對你所指對象有意義的項目。

**畫布**：右鍵會先選取游標下的物件。

| 右鍵點在 | 功能表項目 |
| --- | --- |
| 文字 | 編輯文字…、文字顏色、刪除 |
| 線條、矩形／橢圓、手繪 | 線條與顏色、刪除 |
| 馬賽克 | 馬賽克大小、刪除 |
| 空白處或圖片 | 復原、複製影像、貼上影像、儲存、另存新檔、符合視窗、重設縮放 |

點在物件上時，功能表只有該物件的項目，沒有儲存、複製影像這類針對整張圖片的指令，避免誤會。

**頁籤**

| 右鍵點在 | 功能表項目 |
| --- | --- |
| 頁籤 | 重新命名檔案（已有檔案才有）、儲存、另存新檔、複製影像、在資料夾中顯示（已有檔案才有）、關閉頁籤、關閉其他頁籤、關閉右側頁籤 |
| 頁籤列空白處 | 貼上影像 |

一次關閉多個頁籤時，有未儲存內容的頁籤會逐一詢問；按「取消」就停止，不再關閉後面的頁籤。
## 裁剪接合：移除中間一段

<picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/dark/splice.png"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/splice.png"><img src="https://raw.githubusercontent.com/codemee/fshot/main/docs/images/toolbar/splice.png" width="28" height="28" alt="裁剪接合"></picture> 選擇「裁剪接合」（<kbd>Alt</kbd>+<kbd>J</kbd>），在圖上拖曳選一條橫條或直條，放開滑鼠就把它移除，兩側接在一起。適合拿掉畫面中不重要的中間部分。

| 想做的事 | 操作 |
| --- | --- |
| 移除直條 | 左右拖曳；將被移除的範圍以紅色虛線矩形標示 |
| 移除橫條 | 上下拖曳；以拖曳距離較長的方向決定是直條還是橫條 |
| 放棄 | 拖曳距離小於 3 個螢幕像素會忽略；放開前圖片不會改動 |
| 復原 | <kbd>Ctrl</kbd>+<kbd>Z</kbd> |

按鈕右側的下拉箭頭可以設定接縫：

| 選項 | 範圍 | 預設 |
| --- | --- | --- |
| 留白寬度 | 0–200 px | 12 px |
| 在接合處畫兩條平行波浪線 | 開／關 | 關 |
| 波浪幅度 | 0–100%（相對於縫隙可容納的最大幅度） | 85% |
| 波浪線顏色 | 自選 | 深灰 |
| 回復預設設定 | 一次還原以上選項 | |

- 移除範圍貼著圖片邊緣時不留縫，等於裁掉一側；縫隙小於 3 px 時畫不出波浪線，幅度與顏色會變灰。
- 標註跟著圖片移動；跨過移除範圍的標註會縮短，完全落在範圍內的標註會被刪除（復原可找回）。
- 這些選項不會在關閉程式後保留。

## 儲存成可再編輯的檔案（.fshot.png）

存檔時可以選擇要不要把標註一起存進檔案，重新開啟後仍可選取、修改。

| 存檔類型 | 檔名 | 檔案內容 | 適合 |
| --- | --- | --- | --- |
| PNG Image | `shot.png` | 只有合成後的圖片 | 分享、貼進文件 |
| FShot 可編輯 PNG（含原圖） | `shot.fshot.png` | 合成後的圖片，加上沒有標註的原圖、所有標註物件，以及可退回的圖片編輯步驟 | 自己之後繼續修改 |
| JPEG Image | `shot.jpg` | 只有合成後的圖片 | 需要較小的檔案 |

- **用法**：另存新檔時，在檔案類型選「FShot 可編輯 PNG」；也可以直接把檔名打成 `xxx.fshot.png`。把 `.fshot.png` 拖進 FShot 就能繼續編輯。FShot 會記住你上次選的類型，預設是一般 PNG。
- **其他軟體**：`.fshot.png` 就是一般 PNG，任何看圖軟體、瀏覽器、文件編輯器都能開啟，看到的是合成後的圖片；多出來的資料只有 FShot 讀取。
- **檔案大小**：因為多存了一份原圖，檔案大約是一般 PNG 的兩倍；保留的圖片編輯步驟（見下一項）每步再多一份圖片。
- **復原紀錄**：旋轉、鏡射、縮小、裁切與裁剪接合這些會改變圖片的步驟，連同當時的標註一起存進檔案，重新開啟後仍可用 <kbd>Ctrl</kbd>+<kbd>Z</kbd> 逐步退回。最多保存最近 5 步圖片編輯（以及它們之後的標註操作），更早的不保存；沒有做過圖片編輯的檔案不含復原紀錄。
- **舊版 FShot**：含復原紀錄的檔案要 0.1.31 以上才能還原標註，舊版會當成一般圖片開啟；沒有復原紀錄的檔案新舊版都能編輯。
- **存檔規則**：`Ctrl+S` 依檔名存回原本的類型；從一般 PNG 開啟的檔案不會被悄悄改成 `.fshot.png`。想換類型請用另存新檔。
- **重新命名**：頁籤重新命名時會自動保留 `.fshot`，不會因為少打而變成一般檔名。
- **被其他程式修改過**：如果圖片在 FShot 以外被修改（例如用修圖軟體再存一次），內嵌的標註已不吻合，FShot 會當成一般圖片開啟，不會把舊標註蓋上去。
- **複製與拖曳**：複製到剪貼簿一律只有合成後的圖片，不含原圖或標註。

隱私提醒：`.fshot.png` 內含**沒有標註的原圖**，包含被馬賽克遮住的內容，以及復原紀錄中被裁切、接合移除的部分，取得檔案的人可以取出。分享前請改存一般 PNG。存成 `.fshot.png` 時，如果圖片有馬賽克，或做過裁切、裁剪接合（檔案因此保留了被遮住或移除的內容），FShot 每次都會跳出一個提醒，並條列造成提醒的操作（馬賽克、裁切、裁剪接合）；旋轉、鏡射、縮小不會移除內容，不會提醒。存成一般 PNG 不會提醒，也不含這些資料。部分網站與通訊軟體會改掉檔名，所以檔名只是提醒，不是保護。

## 分割窗格

拖曳標籤到任一窗格內容區的左側、右側或下側，會顯示放置位置提示；放開後即在該方向建立新窗格。可在已有窗格上繼續分割，並拖曳窗格間的分隔線調整寬高比例。

每個窗格都有獨立的標籤列與標籤清單。將標籤拖到另一窗格中央或標籤列，可移入該窗格；拖到同一標籤列可調整順序。移走或關閉最後一個標籤時，空窗格會自動收合。點擊窗格即可切換操作目標，作用中窗格以強調色外框標示；縮放、復原與存檔套用於該窗格目前的圖片。移動標籤會保留其縮放、修改內容與未儲存狀態；結束程式仍會檢查所有窗格的未儲存圖片。

## 更多說明

- [Windows 安裝與權限](https://github.com/codemee/fshot/blob/main/docs/install-windows.md)
- [macOS 安裝與權限](https://github.com/codemee/fshot/blob/main/docs/install-macos.md)
- [虛擬螢幕擷取指南](https://github.com/codemee/fshot/blob/main/docs/virtual-screen.md)

參與開發請閱讀 [開發指南](https://github.com/codemee/fshot/blob/main/docs/development.md)，其中包含架構、跨平台與打包文件的入口。

## 授權

FShot 採用 **GNU General Public License 第三版或更新版本（GPL-3.0-or-later）**。完整條款請參閱 [LICENSE](https://github.com/codemee/fshot/blob/main/LICENSE)。第三方元件維持各自的授權。

Code signing status（程式碼簽章狀態）：[下載驗證與目前的簽章狀態](https://github.com/codemee/fshot/blob/main/docs/code-signing-policy.md)。目前發佈的 Windows exe 尚未簽章。

可從「關於 FShot」查看版本與授權資訊：Windows 位於標題列圖示的系統功能表，macOS 位於選單列的「FShot → 關於 FShot」；也可以在工具列「…」展開的面板最下方點選「關於 FShot 版本…」。

## 鍵盤操作（助記鍵）

選單項目與有輸入欄位的對話框，文字中有底線的字母就是助記鍵，在 Windows、Linux 按 `Alt` + 該字母即可操作；選單開啟時直接按字母。沒有輸入欄位的訊息視窗（未儲存確認、一般詢問、更新通知、警告）和 Windows 內建的一樣，**直接按字母**就能選按鈕，不必按 `Alt`，按 `Alt` + 字母也行。macOS 沒有這項機制，不顯示底線，也不綁字母。

| 位置 | 助記鍵 |
| --- | --- |
| 未儲存確認 | 儲存 `S`、不儲存 `N`、全部不儲存 `D` |
| 一般詢問 | 繼續 `C`（取消請按 `Esc`） |
| 更新通知 | 更新並重新啟動 `U`、開啟下載頁面 `D`、稍後 `L`、略過這個版本 `S` |
| 系統匣選單 | 檢查更新 `U`、自動檢查更新 `A`、開機自動執行 `S`、結束 `X` |
| 「…」選單 | 設定截圖快捷鍵 `K`、語言 `L`、配色主題 `T` |
| 文字輸入視窗 | `Alt+F` 展開字型清單、`Alt+S` 跳到大小欄 |
