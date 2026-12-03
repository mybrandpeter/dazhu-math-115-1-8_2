📐 大竹國中 8 年級數學｜作業三步引導自主訂正 Web App

本專案為「大竹國中 115 學年度第 2 次段考 8 年級數學科」專屬之 AI 自主訂正平台（純 Python Streamlit 安全版），結合蘇格拉底式提問引導與防暴雷機制，協助學生靠自己一步步釐清解題盲點。

🔗 正式上線網址：https://你的網址.streamlit.app (部署完成後可貼上此處方便日後查找)

✨ 核心功能

完整段考題庫：收錄選擇題第 1～20 題與計算題 4 小題（共 24 題），支援原生 LaTeX 數學式渲染。

防暴雷解答遮罩：切換題目時標準答案預設模糊遮蔽，未解鎖前不輸出解答至網頁前端；學生自行推導出正確結論後由 AI 自動解鎖並記錄進度。

四階段蘇格拉底式 AI 引導：

思維拆解提問（不直接給答案或完整詳解）

答對通關總結與平行類題邀約

現場生成數字改動的類似題與即時批改

收尾引導前往下一題

三步驟摺疊參考區：整合「破題關鍵字與審題指引」、「核心概念與公式備忘錄（獨立開關）」、「拆解式引導問句」。

伺服器端金鑰保護：所有 Gemini API 呼叫皆在 Python 後端透過標準庫執行，瀏覽器端無法取得 API Key。

📁 專案檔案結構

.
├── app.py              # 主程式（介面、全 24 題題庫、Gemini API 後端呼叫）
├── requirements.txt    # 套件相依清單（僅需 streamlit>=1.35.0）
└── README.md           # 專案說明文件


🔐 Streamlit Cloud 部署設定（Secrets）

於 Streamlit Cloud 後台的 Settings → Secrets 填入以下設定：

GEMINI_API_KEY = "你的_Google_Gemini_API_Key"

# 選填：預設使用 gemini-2.5-flash，若需更換模型再取消下方註解
# GEMINI_MODEL = "gemini-2.5-flash"


⚠️ 安全提醒：因由伺服器後端呼叫 API，若在 Google Cloud Console 設定金鑰限制，請勿勾選「網站（HTTP Referrers）」限制，僅需限制允許 Generative Language API 即可。

💻 本機測試啟動方式（選填）

若未來想在個人電腦上修改並預覽：

# 1. 安裝套件
pip install -r requirements.txt

# 2. 設定環境變數（或啟動後於左側「設定金鑰」暫時輸入）
# macOS / Linux:
export GEMINI_API_KEY="你的_Google_Gemini_API_Key"
# Windows PowerShell:
# $env:GEMINI_API_KEY="你的_Google_Gemini_API_Key"

# 3. 啟動應用程式
streamlit run app.py


🛠️ 日常維護備忘

更新題庫或介面：直接編輯 app.py 內的 QUESTION_BANK 並 Commit 至 main 分支，Streamlit Cloud 會自動重新部署。

課前喚醒：若連續數日未使用，發放網址給學生前可先開啟網頁一次喚醒休眠中的免費伺服器。
