# 已知的 Qt 陷阱

[繁體中文](qt-pitfalls.md) | [English](qt-pitfalls.en.md)

開發 FShot 時踩過、而且從程式碼本身看不出原因的平台問題。每一條都附上症狀、根因、怎麼驗證，以及程式裡的對策。新增類似功能前請先讀過。

| 問題 | 平台 | 對策 |
| --- | --- | --- |
| [`SizeAllCursor`、`WaitCursor` 使程式崩潰](#1-sizeallcursor-與-waitcursor-在-macos-崩潰) | macOS | 改用手形游標；測試禁止出現這兩個名稱 |
| [第一次輸入中文時卡約 2 秒](#2-第一次輸入中文時卡約-2-秒) | Windows | 預設字型跟隨系統介面字型 |
| [字型清單出現 `.AppleSystemUIFont` 等隱藏字型](#3-字型清單出現點開頭的隱藏字型) | macOS | 清單過濾點開頭名稱，改顯示「系統字型」 |

## 1. `SizeAllCursor` 與 `WaitCursor` 在 macOS 崩潰

**症狀**：選取工具讓滑鼠經過標註時，整個程式突然結束，沒有 Python 例外。

**根因**：macOS 的 Qt（cocoa 外掛）沒有對應的系統游標，這兩個形狀要先從圖片建立。轉換圖片時在 `CGColorSpaceGetType` 中止（`EXC_BREAKPOINT`／`SIGTRAP`），呼叫順序為：

```
QWidget::setCursor → QWindowPrivate::setCursor → QImage::toCGImage
  → CGImageCreate → CGColorSpaceGetType  ← 中止
```

**逐形狀實測**（在 macOS 上對每個 `Qt.CursorShape` 呼叫 `setCursor`）：

| 結果 | 形狀 |
| --- | --- |
| 崩潰 | `SizeAllCursor`、`WaitCursor` |
| 正常 | `ArrowCursor`、`CrossCursor`、`IBeamCursor`、`PointingHandCursor`、`OpenHandCursor`、`ClosedHandCursor`、`DragMoveCursor`、`SizeHorCursor`／`SizeVerCursor`／`SizeBDiagCursor`／`SizeFDiagCursor`、`SplitHCursor`／`SplitVCursor`、`BusyCursor`、`ForbiddenCursor`，以及自訂 `QPixmap` 游標 |

**走過的冤枉路**：

- 一開始懷疑畫筆的自訂游標圖，加了快取與 macOS 專用十字游標，崩潰依然發生；這些修改從未進入 `main`。
- 為游標圖指定 sRGB 色彩空間會立刻崩潰，不要這樣做。

**對策**：

- 選取工具在標註上用 `OpenHandCursor`，拖曳時用 `ClosedHandCursor`（`canvas.py` 的 `_update_select_cursor`）。
- 需要忙碌游標時用 `BusyCursor`，不要用 `WaitCursor`。
- `tests/test_canvas.py` 有測試掃描 `src/` 所有原始碼，出現 `SizeAllCursor` 或 `WaitCursor` 就失敗。

**怎麼驗證**：在 macOS 上對每個形狀呼叫 `widget.setCursor(shape)` 後立即 `QApplication.processEvents()`，每個形狀獨立程序執行並檢查結束碼（崩潰為 -5）。

## 2. 第一次輸入中文時卡約 2 秒

**症狀**：Windows 上第一次在圖片加入文字，對話框關閉後要等約 1.5–2.3 秒文字才出現；之後就很快。

**根因**：預設字型是 Latin 專用的 Segoe UI。第一次要畫 CJK 字元時，Qt 找不到該字形，會在整個系統的字型中搜尋備援字型，這個搜尋只做一次，之後會快取。

**排除的做法**：在背景執行緒預先暖機沒有用。搜尋期間 Python 的 GIL 被持有，介面一樣凍結。

**對策**：預設字型改取 `QGuiApplication.instance().font().family()`（`settings.py` 的 `DrawingSettings.default()`），也就是系統介面字型。中文系統的介面字型本來就含 CJK 字形，不需要備援搜尋；macOS 與 Linux 同樣跟隨介面字型。取不到時才退回 `Segoe UI`。

## 3. 字型清單出現點開頭的隱藏字型

**症狀**：macOS 的文字對話框字型下拉清單出現 `.AppleSystemUIFont`、`.Apple Color Emoji UI` 等名稱，使用者看不懂也不該選。

**根因**：`QFontDatabase.families()` 會列出系統內部使用、名稱以 `.` 開頭的字型。實測約 270 項中有 17 項是這類名稱。而 macOS 的預設介面字型正好是 `.AppleSystemUIFont`，所以預設字型本身也是隱藏字型。

**對策**（`dialogs.py` 的 `TextDialog`）：

- 清單過濾掉點開頭的名稱。
- 若目前字型是點開頭，清單第一項顯示本地化的「系統字型」（英文為 System font），選項資料保存真實名稱；`font_family()` 回傳 `currentData() or currentText()`，因此存下來的仍是真實字型名稱。
