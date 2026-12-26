# Gemini TTS 實戰筆記（現行直連版）

本專案已定案採用 **直連 Gemini interactions API**：
- **模型：** `gemini-3.8-flash-tts`
- **音色：** Johnny 的複製聲音 `voice_671rii51x0an`（2026-11-21 起全專案採用；舊 prebuilt `Zubenelgenubi` 與 OpenRouter 路徑皆已退役）
- **金鑰：** `.env` 中的 `GEMINI_API_KEY`（只用 `grep -q '^GEMINI_API_KEY=.' .env` 檢查，絕不印出）
- **風格控制：** 透過 `speech_metadata` 傳入 `style` 提示，不再拼在正文前綴

以下整理本專案實測確認的成本、語氣控制規則與必須防範的陷阱。

---

## 一、成本：由輸出音訊長度決定

- 成本幾乎完全取決於**生成的音訊秒數**（24 kHz 音訊約每秒 25 token），與輸入文字長度幾乎無關。
- 現行直連預估費率：**約 US$0.015 / 分鐘音訊**（`validate.py` 的 `COST_PER_MIN`；未對帳，2027 起定價可能調整）。
- 一集 25–35 分鐘音訊，單語預估約 **US$0.4–0.6**（中英兩版時長相近，成本也相近，不是「英文貴三倍」）。
- **429 不一定是每分鐘限額：** Google 專案的每月支出上限（spending cap）用完時也回 429（訊息含 `spending cap`、不帶重試秒數）。`tts.py` 會視同每日額度用完、整批停下；這時只能請 Johnny 到 AI Studio 的 spend 頁調高上限，再加 `--resume` 續跑，不要自己反覆重試。
- **402 是預付額度用完：** 訊息含 `prepayment credits are depleted`。`tts.py` 同樣整批停下；要 Johnny 到 AI Studio 的 billing 頁儲值後，再加 `--resume` 續跑。
- Google 沒有查詢餘額的 API；Gemini TTS 已獲長期授權可直接執行，交付總結時依 `validate.py` 估價回報，並請使用者至 Google AI Studio billing 頁看實際扣款。

---

## 二、風格提示（`style`）的規則與陷阱

### 1. 提示越短越穩，關鍵是「提示 / 正文」比例
實測顯示：長篇導演筆記（數百字）會穩定回空音訊；**40–50 字的短提示效果最自然**。
即使總長只有 45 字，配在 24 字的短路標上仍可能回空音訊（`validate.py` 以 `MIN_TEXT_RATIO = 2.0` 提醒）。

### 2. 固定骨幹 + 動態語氣尾巴（兼顧 `tts.py` 降級階梯）
`pipeline/tts.py` 內建由長到短的降級階梯，靠**第一句的句號**切出骨幹句：
```
完整 style 提示  ->  只留骨幹第一句  ->  「請用台灣口音說。」  ->  不帶提示
```
因此寫 `style` 務必遵守：
- **第一句保持固定骨幹**（中文：`請用台灣人的口音說話，像台北的科技 podcast 主持人那樣。`；英文：`Speak in a neutral American accent, like the host of a tech podcast.`）。
- **第二句依該段真實情緒微調**，整條控制在 **40–50 字內**。
- **提示語言必須與正文一致**，避免降級時口音跑掉。

### 3. 節目名防糊（`brand.NAME_HINT`）
複製聲音在唸「DataSci Ocean」時容易念糊（曾被 Whisper 聽成「DataShare」）。
`b01_identity` 的 `style` 尾端必須接上 `brand.NAME_HINT`（`validate.py` 會硬擋）：
`「DataSci Ocean」是節目名，用英文清楚地念，Data 和 Sci 分開。`

### 4. 行內標籤
`[laughs]`、`[curious]` 等情緒標籤有效且不會被唸出來，建議整集最多使用 1–2 次，點綴即可，過度使用會顯得做作。

---

## 三、四個必須知道的引擎特性與工程細節

1. **沒有可重現的 `seed`：** 同一個請求重跑會有不同的語氣與時長變異；**重跑就是重骰**（刪掉單段 `.wav` 再加 `--resume` 即可）。
2. **長輸出會音色漂移：** 官方建議切小段生成，這正好與我們的 beat 切分一致（單段建議 30–180 秒內）。
3. **輸出格式與動態範圍：**
   - Gemini interactions API 回傳裸 PCM 或 WAV，規格為 **24 kHz / 16-bit / 單聲道**。
   - 複製聲音的音量動態比舊 prebuilt 音色大，且 PCM16 偶有極微量（~0.007%）滿刻度樣本；`assemble.py` 會自動壓平零星尖峰並正規化至 `-19 LUFS` / true peak ≤ `-1 dBTP`，無須為此重錄。
4. **網路中斷與空音訊防護：** 整集合成需 15–40 分鐘，`tts.py` 已內建重試、提示降級、網路例外捕捉與單段跳過機制，不會因單段失敗毀掉整批；中斷後直接加 `--resume` 續跑。

---

## 四、驗證陷阱：區分「TTS 真講錯」與「Whisper 自己幻覺」

- **提示洩漏（必重骰）：** 若 `report.json` 的 `transcribed` 逐字出現風格提示文字，不論語速為何，一定是 TTS 把指示唸出來了，直接刪 wav 重骰。
- **疑似漏唸（必重骰）：** 轉錄長度比稿子短 10% 以上（低於 90%），幾乎必是跳句，直接重骰。
- **尾巴多出本集具體數字或關鍵詞（必重骰）：** Whisper 不會憑空編出本集的數字，不管語速正不正常都直接重骰。
- **結尾重複無關亂碼（幽靈音）：** `verify.py` 已鎖定 `temperature=0.0`、`condition_on_previous_text=False`、`hallucination_silence_threshold=2.0` 大幅抑制 Whisper 幻覺。若仍出現重複亂碼：
  - 看 `chars_per_sec`：**語速正常** → 多半是 Whisper 幻覺（幾百毫秒塞不下上百字），先請使用者聽結尾，不急著重骰。
  - **語速明顯偏慢或失控**（中 < 3.5、英 < 9.0）→ 音檔真的變長，直接重骰。
