"""
大竹國中 115 學年度第 2 次段考 8 年級數學科
作業三步引導自主訂正 Web App（純 Python Streamlit 專業安全版）

核心特色：
1. 題庫內建三步提示優先即時引導：點擊「💡 問句提示」、「🧐 換個問法」或輸入求救關鍵字時，
   系統優先直接依照題庫內的【步驟一審題指引 → 步驟二核心公式 → 步驟三拆解問句】秒回引導，零等待延遲。
2. 金鑰 100% 留在伺服器端（透過 st.secrets 或環境變數呼叫 Gemini API），瀏覽器端零外洩。
3. 極速低延遲 AI 批改與類題生成：預設採用 gemini-3.5-flash-lite + LOW 思考層級 + 即時串流輸出（SSE），
   嚴格依循題庫提示批改學生算式，並在答對時自動偵測 [MASTERED] 解鎖標準答案。
4. 完整收錄全 24 題題庫（選擇題 1～20 題 + 計算題 4 小題）與防暴雷標準答案遮罩。
"""

import json
import os
import time
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional, Tuple

import streamlit as st


# =============================================================================
# 1. 頁面設定與視覺美化 CSS（相容深色 / 淺色雙模式 + 防頂部工具列遮蔽）
# =============================================================================
st.set_page_config(
    page_title="大竹國中 8 年級數學｜作業三步引導自主訂正",
    page_icon="📐",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+TC:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', 'Noto Sans TC', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* 主內容區預留足夠的頂部安全距離，徹底避免被 Streamlit 上方 Share 工具列遮住 */
    .block-container {
        padding-top: 4.2rem !important;
        padding-bottom: 1.4rem !important;
        padding-left: 1.5rem !important;
        padding-right: 1.5rem !important;
        max-width: 1280px !important;
    }

    /* 側邊欄維持適度頂部距離，不與收合按鈕重疊 */
    section[data-testid="stSidebar"] .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 1.2rem !important;
    }

    /* 放大對話訊息文字與行高，確保學生舒適閱讀 */
    [data-testid="stChatMessage"] p,
    [data-testid="stChatMessage"] li {
        font-size: 1.05rem !important;
        line-height: 1.72 !important;
    }

    /* 頂部主標題（使用系統自適應字色，深淺模式皆清晰） */
    .coach-title {
        font-size: 1.15rem;
        font-weight: 700;
        color: var(--text-color);
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.45rem;
        line-height: 1.4;
    }

    /* 頂部題目標題徽章（半透明靛藍，深淺模式皆柔和易讀） */
    .q-badge {
        display: inline-block;
        background-color: rgba(99, 102, 241, 0.16);
        color: var(--text-color);
        border: 1px solid rgba(99, 102, 241, 0.45);
        border-radius: 0.45rem;
        padding: 0.15rem 0.6rem;
        font-size: 0.85rem;
        font-weight: 600;
    }

    /* 防暴雷標準答案遮罩樣式（自動跟隨主題底色與字色） */
    .answer-mask-box {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        background-color: var(--secondary-background-color);
        border: 1px solid rgba(148, 163, 184, 0.35);
        border-radius: 0.6rem;
        padding: 0.38rem 0.75rem;
        font-size: 0.88rem;
        color: var(--text-color);
        width: 100%;
        justify-content: center;
    }
    .answer-mask-label {
        opacity: 0.78;
        font-size: 0.82rem;
        white-space: nowrap;
    }
    .answer-blurred {
        filter: blur(6px);
        user-select: none;
        -webkit-user-select: none;
        color: #10b981;
        font-weight: 700;
        letter-spacing: 0.12em;
        white-space: nowrap;
    }

    /* 側邊欄當前題號與進度文字 */
    .sidebar-progress-num {
        text-align: right;
        font-weight: 700;
        color: #6366f1;
    }
    .sidebar-q-title {
        color: var(--text-color);
        font-size: 0.92rem;
        font-weight: 700;
    }

    /* 側邊欄狀態標籤（半透明色塊，深淺模式皆清晰） */
    .status-pill-done {
        display: inline-block;
        background: rgba(16, 185, 129, 0.16);
        color: #10b981;
        border: 1px solid rgba(16, 185, 129, 0.45);
        padding: 0.1rem 0.5rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
    }
    .status-pill-pending {
        display: inline-block;
        background: rgba(245, 158, 11, 0.16);
        color: #f59e0b;
        border: 1px solid rgba(245, 158, 11, 0.45);
        padding: 0.1rem 0.5rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
    }

    /* 三步驟卡片標題色帶（半透明底色 + 左側強調色條，深淺模式皆美觀） */
    .step-header {
        font-size: 0.94rem;
        font-weight: 700;
        padding: 0.4rem 0.75rem;
        border-radius: 0.45rem;
        margin-bottom: 0.55rem;
        color: var(--text-color);
    }
    .step1-header {
        background: rgba(168, 85, 247, 0.16);
        border-left: 4px solid #a855f7;
    }
    .step2-header {
        background: rgba(249, 115, 22, 0.16);
        border-left: 4px solid #f97316;
    }
    .step3-header {
        background: rgba(34, 197, 94, 0.16);
        border-left: 4px solid #22c55e;
    }

    /* 調整側邊欄題號按鈕間距更精巧 */
    section[data-testid="stSidebar"] button {
        padding-left: 0.3rem !important;
        padding-right: 0.3rem !important;
        min-height: 2.1rem !important;
    }

    /* 調整數學符號列按鈕更緊湊 */
    div[data-testid="stHorizontalBlock"] button {
        min-height: 2.2rem;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# =============================================================================
# 2. 完整題庫資料庫（大竹國中 115 學年度第 2 次段考 8 年級數學科全 24 題）
#    使用原始字串 r"..." 保護 LaTeX 反斜線不被 Python 轉義
# =============================================================================
QUESTION_BANK: List[Dict] = [
    # ---------- 一、選擇題（第 1～20 題） ----------
    {
        "id": "mc-1",
        "type": "mc",
        "short_label": "1",
        "title": "選擇題第 1 題",
        "answer": "(C)",
        "keywords": ["最簡根式", "有幾個"],
        "step1_guide": "審題時需對題幹列出的 6 個根式逐一打勾或打叉檢驗，確認每一個根式是否同時滿足最簡根式的所有條件，避免遺漏或重複計數。",
        "step2_formulas": [
            r"**最簡根式的三大條件：**",
            r"1. 根號內的數不含任何大於 $1$ 的完全平方數因數。",
            r"2. 根號內不可含有分數或小數。",
            r"3. 分母不可含有根號。",
        ],
        "step3_questions": [
            "請逐一檢查題目中的 6 個根式：哪些根號裡面藏著小數、分數，或是分母帶有根號，可以直接先排除？",
            "針對剩下的根式，將根號內的整數做質因數分解後，有哪幾個數完全找不出可以提出根號外的「平方因數」？",
        ],
    },
    {
        "id": "mc-2",
        "type": "mc",
        "short_label": "2",
        "title": "選擇題第 2 題",
        "answer": "(C)",
        "keywords": ["化簡後", "不是同類方根"],
        "step1_guide": "注意題目要求找出「不是」同類方根的那一項，務必將四個選項全部化簡至最簡根式後再做比較。",
        "step2_formulas": [
            r"**同類方根定義：**將各根式化為最簡根式後，若**根號內的數相同**，即互為同類方根。",
            r"**根式化簡與分母有理化：**$\sqrt{\frac{a}{b}} = \frac{\sqrt{a}}{\sqrt{b}} = \frac{\sqrt{ab}}{b}$（$a \ge 0, b > 0$）。",
        ],
        "step3_questions": [
            "試著把 (A)、(B)、(D) 三個選項分別提出平方因數或進行分母有理化，化到最簡後，它們根號裡面剩下的數字都是多少？",
            "把 (C) 選項根號裡的小數改寫成最簡分數後再進行分母有理化，它的根號裡面剩下的數字與另外三個選項相同嗎？",
        ],
    },
    {
        "id": "mc-3",
        "type": "mc",
        "short_label": "3",
        "title": "選擇題第 3 題",
        "answer": "(B)",
        "keywords": ["分母有理化", r"$a+b$ 的值"],
        "step1_guide": r"化簡完成後，需特別留意題目要求的是「$a+b$」，且比對 $b$ 的數值時要記得連同前面的正負號一起判斷。",
        "step2_formulas": [
            r"**分母有理化（利用平方差公式）：**$\frac{1}{m + \sqrt{n}} = \frac{m - \sqrt{n}}{(m + \sqrt{n})(m - \sqrt{n})} = \frac{m - \sqrt{n}}{m^2 - n}$。",
            r"**平方差公式：**$(A+B)(A-B) = A^2 - B^2$。",
        ],
        "step3_questions": [
            "為了消除分母中的根號，分子與分母應該同時乘上哪一個與分母「共軛」的式子？乘開後分母會變成哪一個整數？",
            r"將分子與分母約分並展開成 $a + b\sqrt{11}$ 的形式後，$a$ 與 $b$（包含正負號）分別是多少？兩數相加的結果為何？",
        ],
    },
    {
        "id": "mc-4",
        "type": "mc",
        "short_label": "4",
        "title": "選擇題第 4 題",
        "answer": "(B)",
        "keywords": ["直角三角形", "三邊長"],
        "step1_guide": "檢驗三邊長時，務必先確認哪一條是最長邊，並留意選項中「帶有根號的數」平方後的結果。",
        "step2_formulas": [
            r"**畢氏定理的逆定理：**若三角形的三邊長為 $a、b、c$（其中 $c$ 為最長邊），當 $a^2 + b^2 = c^2$ 成立時，此三角形必為直角三角形。",
            r"**常見畢氏數比例倍數關係：**$(3, 4, 5)$、$(5, 12, 13)$、$(7, 24, 25)$、$(8, 15, 17)$。",
        ],
        "step3_questions": [
            "若將每個選項中較短的兩邊各自平方後相加，是否剛好等於最長邊的平方？（小心 (A) 選項的平方運算！）",
            "觀察 (B)、(C)、(D) 的數字組合，哪一組剛好符合常見直角三角形邊長比例的整數倍？",
        ],
    },
    {
        "id": "mc-5",
        "type": "mc",
        "short_label": "5",
        "title": "選擇題第 5 題",
        "answer": "(A)",
        "keywords": ["連續直角三角形", r"求 $x$ 的值"],
        "step1_guide": r"【看圖/看題指引】請對照紙本考卷第 5 題圖形，特別觀察圖中由「三個直角三角形」首尾相連且共用同一個左下頂點，找出三個直角記號的位置：最右下方直角三角形的兩股長為已知數，其斜邊正是中間直角三角形的其中一股；中間直角三角形的斜邊又接續成為最左上方直角三角形的其中一股，而最左側標示的數字是最後一個直角三角形的「斜邊」，未知數 $x$ 則是它的另一股。",
        "step2_formulas": [
            r"**畢氏定理：**直角三角形中，$\text{股}^2 + \text{股}^2 = \text{斜邊}^2$（即 $a^2 + b^2 = c^2$）。",
            "**連鎖計算技巧：**在連續直角三角形中，前一個三角形的「斜邊平方」可直接當成下一個三角形的「一股平方」使用，不需要中途急著化簡根號。",
        ],
        "step3_questions": [
            "從最右下方的直角三角形出發，依序算出第一個與第二個直角三角形的「斜邊平方」各是多少？",
            r"在最左上方的直角三角形中，確認好哪一條邊是斜邊、哪兩條是股，列出畢氏定理算式求出 $x^2$ 後，再化簡成最簡根式是多少？",
        ],
    },
    {
        "id": "mc-6",
        "type": "mc",
        "short_label": "6",
        "title": "選擇題第 6 題",
        "answer": "(A)",
        "keywords": ["原點的距離", "最遠"],
        "step1_guide": "題目只需要比較距離遠近，計算時需注意負數座標的平方恆為正數。",
        "step2_formulas": [
            r"**點到原點距離公式：**坐標平面上點 $P(x, y)$ 到原點 $O(0, 0)$ 的距離 $d = \sqrt{x^2 + y^2}$。",
            r"**比較正數大小原則：**若 $a > b > 0$，則 $\sqrt{a} > \sqrt{b}$，因此可直接比較 $x^2 + y^2$ 的值。",
        ],
        "step3_questions": [
            r"每個選項中，該點的「$x$ 坐標平方」加上「$y$ 坐標平方」的數值分別是多少？",
            "比較四個選項算出的平方和，哪一個數值最大，代表它離原點最遠？",
        ],
    },
    {
        "id": "mc-7",
        "type": "mc",
        "short_label": "7",
        "title": "選擇題第 7 題",
        "answer": "(D)",
        "keywords": ["因式", "負的領導係數"],
        "step1_guide": "【看圖/看題指引】請對照紙本考卷第 7 題的表格選項（甲）～（己），特別留意多項式最高次項係數為負數，且表格中包含「常數項」以及「與分解結果差一個負號」的一次式，檢核時不可漏判。",
        "step2_formulas": [
            "**因式分解步驟：**先提取公因數（通常將領導係數的負號一併提出），再利用十字交乘法分解二次多項式。",
            r"**因式性質：**1. 任何非零常數都是多項式的因式。2. 若 $A$ 為多項式的因式，則 $k \cdot A$（$k \ne 0$，例如 $-A$）也是此多項式的因式。",
        ],
        "step3_questions": [
            "先將原式提出公因數（包含負號），再對括號內的二次多項式做十字交乘法，分解出來的兩個一次因式分別是什麼？",
            r"根據「非零常數必為因式」以及「因式乘上 $-1$ 仍為因式」的規則，回頭對照表格中的（甲）～（己），哪三個選項符合條件？",
        ],
    },
    {
        "id": "mc-8",
        "type": "mc",
        "short_label": "8",
        "title": "選擇題第 8 題",
        "answer": "(B)",
        "keywords": ["倍式", "整除"],
        "step1_guide": r"清楚區分「因式」與「倍式」的主客關係：求 $A$ 的倍式，代表該選項必須能被 $A$ 整除（分解後含有因式 $A$）。",
        "step2_formulas": [
            r"**因式與倍式定義：**若多項式 $P$ 可寫成 $Q \times R$（餘式為 $0$），則 $P$ 是 $Q$ 的倍式，$Q$ 是 $P$ 的因式。",
            r"**完全平方公式：**$A^2 - 2AB + B^2 = (A - B)^2$、$A^2 + 2AB + B^2 = (A + B)^2$。",
        ],
        "step3_questions": [
            r"若一個多項式是 $(x - 10)$ 的倍式，代表將這個多項式因式分解後，裡面一定會出現哪一個括號？或者用除法檢驗時餘式必須是多少？",
            "檢視四個選項，哪一個選項符合「差的平方公式」，且展開與因式分解後剛好不含餘式？",
        ],
    },
    {
        "id": "mc-9",
        "type": "mc",
        "short_label": "9",
        "title": "選擇題第 9 題",
        "answer": "(D)",
        "keywords": ["因式分解", "何者錯誤"],
        "step1_guide": r"題目已給出其中一個一次式的 $x$ 係數線索，且要求找出「錯誤」敘述，解出 $a、b、c$ 後須逐項檢驗正負號與大小關係。",
        "step2_formulas": [
            r"**十字交乘法展開對應：**$(px + a)(bx + c) = (pb)x^2 + (pc + ab)x + ac$。",
            r"**兩數乘積性質：**若 $ac < 0$，則 $a$ 與 $c$ 為異號數。",
        ],
        "step3_questions": [
            r"比較 $x^2$ 的係數，可以先確定整數 $b$ 的值是多少？接著利用常數項乘積與一次項交叉相乘的和，推導出 $a$ 與 $c$（含正負號）分別為多少？",
            r"將算出的 $a、b、c$ 數值逐一代入 (A)、(B)、(C)、(D) 四個敘述中檢驗，特別計算 $ac$ 的正負號並與 $b$ 比較，哪一個敘述不成立？",
        ],
    },
    {
        "id": "mc-10",
        "type": "mc",
        "short_label": "10",
        "title": "選擇題第 10 題",
        "answer": "(A)",
        "keywords": ["正三角形", "面積"],
        "step1_guide": "若忘記正三角形面積公式，可自行畫出正三角形並作高，利用畢氏定理即時推導。",
        "step2_formulas": [
            r"**正三角形性質：**頂點到底邊的高會垂直平分底邊，將正三角形切割為兩個全等的 $30^\circ\text{-}60^\circ\text{-}90^\circ$ 直角三角形。",
            r"**正三角形高與面積公式：**邊長為 $a$ 時，高 $h = \frac{\sqrt{3}}{2}a$，面積 $A = \frac{\sqrt{3}}{4}a^2$。",
        ],
        "step3_questions": [
            "從正三角形的頂點作一條垂直於底邊的高，會把底邊分成兩等分，此時形成的直角三角形中，斜邊與其中一股分別是多長？由此算出的「高」是多少？",
            r"知道了正三角形的底邊長與剛算出來的高，利用「底 $\times$ 高 $\div 2$」（或直接套用正三角形面積公式），得到的面積是多少？",
        ],
    },
    {
        "id": "mc-11",
        "type": "mc",
        "short_label": "11",
        "title": "選擇題第 11 題",
        "answer": "(A)",
        "keywords": ["坐標平面", "三角形面積"],
        "step1_guide": r"先觀察三點坐標是否有相同的 $x$ 值或 $y$ 值，找出水平邊或鉛直邊作為三角形的「底」，能大幅簡化計算。",
        "step2_formulas": [
            r"**水平線段長度公式：**若兩點 $y$ 坐標相同，距離為 $|x_2 - x_1|$。",
            r"**點到水平線的垂直距離（高）：**$|y_{\text{頂點}} - y_{\text{底邊}}|$。",
            r"**三角形面積公式：**$\text{面積} = \frac{1}{2} \times \text{底} \times \text{高}$。",
        ],
        "step3_questions": [
            r"觀察 $A、B、C$ 三點的坐標，哪兩點的 $y$ 坐標完全相同，連起來會是一條水平線？這條當作「底」的線段有多長？",
            r"第三個頂點的 $y$ 坐標與這條水平線的 $y$ 坐標相差多少（即三角形的高）？將底與高代入面積公式即可得出答案。",
        ],
    },
    {
        "id": "mc-12",
        "type": "mc",
        "short_label": "12",
        "title": "選擇題第 12 題",
        "answer": "(B)",
        "keywords": ["兩個一次式的乘積", r"$a$ 不可能為"],
        "step1_guide": "在國中範圍內，此處預設為整係數因式分解；列出常數項的因數配對時，別忘了正因數與負因數兩種情形。",
        "step2_formulas": [
            r"**首項係數為 $1$ 的十字交乘法：**$x^2 + (p + q)x + pq = (x + p)(x + q)$。",
            r"**係數對應關係：**常數項 $pq$ 決定整數配對 $(p, q)$，而一次項係數 $a = p + q$。",
        ],
        "step3_questions": [
            "請把常數項的所有「兩整數相乘」配對都列出來（記得正數配正數、負數配負數皆可），共有幾組？",
            r"將每一組配對的兩個整數各自相加，會得到哪些可能的 $a$ 值？對照四個選項，哪一個數字沒有出現在清單中？",
        ],
    },
    {
        "id": "mc-13",
        "type": "mc",
        "short_label": "13",
        "title": "選擇題第 13 題",
        "answer": "(D)",
        "keywords": ["因式分解", "常數正・一次負"],
        "step1_guide": "十字交乘法完成後，可利用「兩數相乘等於常數項、兩數相加等於一次項係數」快速驗算。",
        "step2_formulas": [
            r"**十字交乘法：**$x^2 + (p + q)x + pq = (x + p)(x + q)$。",
            r"**正負號判斷規則：**當常數項 $pq > 0$ 且一次項係數 $p + q < 0$ 時，$p$ 與 $q$ 必「同為負數」。",
        ],
        "step3_questions": [
            "因為常數項是正數、一次項係數是負數，分解出來的兩個數字應該都是正數、都是負數，還是一正一負？",
            "請找出哪一組兩個數相乘會得到常數項，而且相加剛好等於一次項的係數？",
        ],
    },
    {
        "id": "mc-14",
        "type": "mc",
        "short_label": "14",
        "title": "選擇題第 14 題",
        "answer": "(B)",
        "keywords": ["矩形周長", r"$\overline{BE} \perp \overline{CE}$"],
        "step1_guide": r"【看圖/看題指引】請對照紙本考卷第 14 題圖形，特別觀察矩形 $ABCD$ 內部的 $\triangle BCE$：角 $BEC$ 標示著直角記號，斜邊 $\overline{BC}$ 就是矩形的「長」，而點 $E$ 剛好落在對邊 $\overline{AD}$ 上，因此 $\triangle BCE$ 的「斜邊上的高」就等於矩形的「寬」。",
        "step2_formulas": [
            r"**畢氏定理：**$a^2 + b^2 = c^2$。",
            r"**直角三角形斜邊上的高公式：**$\text{斜邊上的高} = \frac{\text{兩股乘積}}{\text{斜邊長}}$（由面積相等推導）。",
            r"**矩形周長公式：**$\text{周長} = 2 \times (\text{長} + \text{寬})$。",
        ],
        "step3_questions": [
            r"在直角三角形 $BCE$ 中，利用已知的兩股長可以算出斜邊 $\overline{BC}$（矩形的長）是多少？接著運用「面積相等」的概念，算出斜邊上的高（矩形的寬）是多少？",
            "算出矩形的長與寬後，記得周長包含幾條長與幾條寬？把它們全部加總起來會得到哪一個分數？",
        ],
    },
    {
        "id": "mc-15",
        "type": "mc",
        "short_label": "15",
        "title": "選擇題第 15 題",
        "answer": "(D)",
        "keywords": ["正方形剪去正方形", "剩餘面積相等"],
        "step1_guide": "【看圖/看題指引】請對照紙本考卷第 15 題圖形，觀察外圍大正方形與中間挖空小正方形的邊長標示，將「剩餘面積」寫成兩平方相減的式子，不要急著把平方乘開，直接觀察公式結構會快得多。",
        "step2_formulas": [
            r"**面積公式：**正方形面積 $= \text{邊長}^2$；長方形面積 $= \text{長} \times \text{寬}$。",
            r"**平方差公式因式分解：**$A^2 - B^2 = (A + B)(A - B)$。",
        ],
        "step3_questions": [
            r"如果把大正方形的邊長當成 $A$、小正方形的邊長當成 $B$，剩餘面積寫成 $A^2 - B^2$ 後，套用平方差公式會變成哪兩個括號相乘？",
            r"分別化簡 $(A + B)$ 與 $(A - B)$（注意減去括號時要變號！），所得的兩個一次式分別對應長方形的長與寬，是哪一個選項？",
        ],
    },
    {
        "id": "mc-16",
        "type": "mc",
        "short_label": "16",
        "title": "選擇題第 16 題",
        "answer": "(D)",
        "keywords": ["因式分解", "何者正確"],
        "step1_guide": r"檢驗因式分解選項時，可逆向將等號右邊展開核對，或先確認是否忘記「提公因數」與「中間交叉項 $2AB$」。",
        "step2_formulas": [
            r"**提公因數法：**$kA + kB + kC = k(A + B + C)$。",
            r"**乘法公式：**$A^2 - B^2 = (A + B)(A - B)$；$A^2 \pm 2AB + B^2 = (A \pm B)^2$。",
        ],
        "step3_questions": [
            r"試著檢驗 (A)、(B)、(C) 三個選項：把 (A) 和 (C) 的等號右邊用完全平方公式展開，中間的一次項係數符合左邊嗎？把 (B) 套用平方差公式 $(A+B)(A-B)$ 時，常數項的加減是否寫反了？",
            "針對 (D) 選項，先把所有項的共同公因數提出來後，括號內剩下的二次多項式剛好符合哪一個乘法公式？",
        ],
    },
    {
        "id": "mc-17",
        "type": "mc",
        "short_label": "17",
        "title": "選擇題第 17 題",
        "answer": "(C)",
        "keywords": ["兩山高", "纜線長"],
        "step1_guide": r"【看圖/看題指引】請對照紙本考卷第 17 題圖形，觀察 $P、Q$ 兩山頭與水平底部 $\overline{RS}$ 所圍成的直角梯形；從較矮的山頭 $P$ 往右側山高 $\overline{QS}$ 作一條平行於地面的水平輔助線，就能把原本的梯形切割出一個以纜線 $\overline{PQ}$ 為「斜邊」的直角三角形。",
        "step2_formulas": [
            r"**輔助線與畢氏定理：**在直角梯形中作高或水平線構成直角三角形，$\text{斜邊} = \sqrt{(\text{高度差})^2 + (\text{水平距離})^2}$。",
            r"**比例縮放簡化技巧：**若直角三角形兩股皆為 $k$ 的倍數（$ka、kb$），則斜邊長為 $k\sqrt{a^2 + b^2}$。",
        ],
        "step3_questions": [
            "畫出水平輔助線構成直角三角形後，這個直角三角形的「鉛直股（兩山高度差）」與「水平股（兩山底水平距離）」分別是多少公尺？",
            r"先把兩股同時縮小 $100$ 倍來計算斜邊長度，再將結果放大 $100$ 倍，就能迅速看出纜線 $\overline{PQ}$ 的長度是多少？",
        ],
    },
    {
        "id": "mc-18",
        "type": "mc",
        "short_label": "18",
        "title": "選擇題第 18 題",
        "answer": "(A)",
        "keywords": ["鋪色面積", r"$\overline{BE}$ 長度", "邊長和"],
        "step1_guide": r"【看圖/看題指引】請對照紙本考卷第 18 題圖形，特別觀察兩個關鍵結構：第一，鋪色區域是大正方形 $ABCD$ 扣除右下角小正方形 $CEFG$ 後剩下的面積；第二，圖中的斜線段 $\overline{BE}$ 與 $\overline{BC}$、$\overline{CE}$ 剛好在右下角的直角頂點 $C$ 圍成一個「直角三角形 $BCE$」，它的兩股正好就是大、小兩個正方形的邊長！",
        "step2_formulas": [
            r"**設未知數列式：**設大正方形邊長為 $a$、小正方形邊長為 $b$。",
            r"**面積差關係：**$a^2 - b^2 = \text{鋪色面積}$。",
            r"**畢氏定理關係：**在直角三角形中，$a^2 + b^2 = \text{斜邊}^2$。",
            r"**加減消去法：**利用 $a^2 + b^2$ 與 $a^2 - b^2$ 相加或相減，即可直接求出 $a^2$ 與 $b^2$。",
        ],
        "step3_questions": [
            r"設大、小正方形的邊長分別為 $a$ 與 $b$，根據「鋪色面積」與直角三角形 $BCE$ 的「畢氏定理」，可以分別寫出哪兩條關於 $a^2$ 與 $b^2$ 的等式？",
            r"將這兩條等式相加與相減，先算出 $a^2$ 與 $b^2$ 的值並開根號求得 $a$ 與 $b$，最後相加得到的「兩正方形邊長和」是多少？",
        ],
    },
    {
        "id": "mc-19",
        "type": "mc",
        "short_label": "19",
        "title": "選擇題第 19 題",
        "answer": "(C)",
        "keywords": ["方格紙", "任取兩點距離", "不可能"],
        "step1_guide": "【看圖/看題指引】請對照紙本考卷第 19 題的方格點陣圖，特別數清楚這張方格紙上有幾排、幾列黑點，確認任取兩點時，水平方向最多可以跨越幾單位、垂直方向最多可以跨越幾單位。",
        "step2_formulas": [
            r"**畢氏定理與格點距離：**方格紙中相距水平 $m$ 單位、垂直 $n$ 單位的兩點，距離必為 $\sqrt{m^2 + n^2}$（其中 $m、n$ 皆為介於 $0$ 到最大格數之間的整數）。",
            r"**完全平方數清單：**$0^2, 1^2, 2^2, 3^2, 4^2, 5^2, \dots$。",
        ],
        "step3_questions": [
            "數一數圖中橫向與縱向的間隔數，任意兩點在水平或垂直方向上最多能相距幾單位？這代表我們可以使用的「完全平方數」有哪些？",
            "試著將四個選項中根號內的數字，分別拆成「清單中某兩個完全平方數相加」的組合，哪一個數字完全找不到對應的平方數配對？",
        ],
    },
    {
        "id": "mc-20",
        "type": "mc",
        "short_label": "20",
        "title": "選擇題第 20 題",
        "answer": "(C)",
        "keywords": ["甲、乙用完", "排列成矩形", "最多多少種"],
        "step1_guide": r"【看圖/看題指引】請對照紙本考卷第 20 題的題幹與右側三種色紙圖示，特別留意兩個重要細節：第一，甲、乙兩種色紙「一定要全部用完」，但「丙」色紙沒有規定必須用完（代表丙的使用數量可以從 $0$ 張到上限張數之間任選）；第二，排出的矩形「經過翻轉與旋轉後仍屬同一種」，代表 $(\text{長} \times \text{寬})$ 與 $(\text{寬} \times \text{長})$ 只算一種。",
        "step2_formulas": [
            r"**幾何拼圖與因式分解對應：**色紙總面積多項式 $ax^2 + bx + c$ 若能拼成矩形，必可分解為兩個整係數一次式的乘積 $(px + q)(rx + s)$，其中 $p、r$ 為正整數，$q、s$ 為非負整數（$q \ge 0, s \ge 0$）。",
            r"**面積項對應關係：**$pr = a$（甲張數）、$ps + qr = b$（乙張數）、$qs = c$（丙使用張數，須滿足 $0 \le c \le \text{丙的總張數}$）。",
        ],
        "step3_questions": [
            r"因為甲、乙一定要用完，拼出來的矩形長與寬可以設為 $(x + q)$ 與 $(3x + s)$（其中 $q、s$ 為大於或等於 $0$ 的整數）。展開後的 $x$ 項係數必須等於乙的張數，請列出關係式，找出所有可能的整數配對 $(q, s)$（別忘了 $q = 0$ 或 $s = 0$ 也算喔！）。",
            r"針對剛剛找出的每一組 $(q, s)$，計算所需要的丙色紙張數 $q \times s$，檢查這些配對是否都小於或等於題目提供的丙色紙總數，最後總共能排出幾種不重複的矩形？",
        ],
    },
    # ---------- 二、計算題（4 小題） ----------
    {
        "id": "calc-1-1",
        "type": "calc",
        "short_label": "1(1)",
        "title": "計算題第 1(1) 題",
        "answer": r"$\frac{\sqrt{3}}{3}$",
        "keywords": ["根式乘除", "化簡"],
        "step1_guide": "運算中同時出現根號內的分數乘法與除法，先統一合併進同一個大根號內做約分，最後別忘了檢查分母是否需要有理化。",
        "step2_formulas": [
            r"**根式乘除運算性質：**$\sqrt{a} \times \sqrt{b} = \sqrt{a \times b}$、$\sqrt{a} \div \sqrt{b} = \sqrt{a \div b}$（$a \ge 0, b > 0$）。",
            "**分數除法法則：**除以一個分數等於乘以它的倒數。",
            r"**分母有理化：**$\sqrt{\frac{1}{k}} = \frac{1}{\sqrt{k}} = \frac{\sqrt{k}}{k}$（$k > 0$）。",
        ],
        "step3_questions": [
            "將三個分數放進同一個根號內，並把「除以最後一個分數」改成「乘以它的倒數」後，分子與分母經過約分會剩下哪一個最簡分數？",
            "把約分後得到的根號內分數化為「分母不含根號」的最簡根式，最終答案是多少？",
        ],
    },
    {
        "id": "calc-1-2",
        "type": "calc",
        "short_label": "1(2)",
        "title": "計算題第 1(2) 題",
        "answer": r"$-\sqrt{2} - 2\sqrt{3}$",
        "keywords": ["多項式分配律", "同類方根合併"],
        "step1_guide": "兩組括號相乘會產生四項，展開時要特別小心負號，且每一項都須化為最簡根式後才能判斷哪些可以合併。",
        "step2_formulas": [
            r"**乘法分配律：**$(a + b)(c + d) = ac + ad + bc + bd$。",
            r"**根式乘法與化簡：**$\sqrt{a} \times \sqrt{b} = \sqrt{ab}$，並將根號內的完全平方因數提出。",
            r"**同類方根加減：**$m\sqrt{k} + n\sqrt{k} = (m + n)\sqrt{k}$。",
        ],
        "step3_questions": [
            "利用分配律展開這兩個括號，得到的四個項分別是什麼？其中哪兩項的根號內含有完全平方因數，可以進一步提出簡化？",
            "全部化為最簡根式後，把帶有相同根號的「同類方根」各自合併係數，最後會剩下哪兩項？",
        ],
    },
    {
        "id": "calc-2-1",
        "type": "calc",
        "short_label": "2(1)",
        "title": "計算題第 2(1) 題",
        "answer": r"$(2x - 1)(8x + 7)$",
        "keywords": ["因式分解", "相反數公因式"],
        "step1_guide": "觀察前後兩大項的括號，其中一組括號看起來非常相似、只差一個負號，先做變號提出公因式會比全部展開更不容易出錯。",
        "step2_formulas": [
            r"**相反數變號性質：**$(B - A) = -(A - B)$。",
            r"**提公因式法：**$M \cdot A + N \cdot A = A(M + N)$。",
        ],
        "step3_questions": [
            r"觀察 $(2x - 1)$ 與 $(1 - 2x)$ 的關係：若要把後半段的 $(1 - 2x)$ 改成 $(2x - 1)$，前後兩大項中間原本的「減號」必須變成什麼符號？",
            r"成功製造出共同的公因式 $(2x - 1)$ 並提出後，把中括號內剩下的兩個一次式相加化簡，結果是什麼？",
        ],
    },
    {
        "id": "calc-2-2",
        "type": "calc",
        "short_label": "2(2)",
        "title": "計算題第 2(2) 題",
        "answer": r"$(2x - 1)(5x - 2)$",
        "keywords": ["因式分解", "平方內的相反數"],
        "step1_guide": "留意第一項的括號外面有「平方」，思考括號內兩數對調位置後平方，正負號是否會改變，再進行提公因式。",
        "step2_formulas": [
            r"**偶次方變號性質：**$(B - A)^2 = (A - B)^2$。",
            r"**提公因式法：**$k \cdot A^2 + m \cdot A = A(kA + m)$。",
        ],
        "step3_questions": [
            r"因為任何數與它的相反數「平方後結果相等」，所以 $(1 - 2x)^2$ 可以直接改寫成哪一個與後半段完全相同的公因式平方？此時前面的係數需要變號嗎？",
            r"提出一次的公因式 $(2x - 1)$ 後，中括號裡面還剩下哪些項？將中括號內的式子展開並合併同類項，即可得出最終的分解結果。",
        ],
    },
]


# =============================================================================
# 3. 題庫內建三步提示優先回覆引擎（零等待秒回）
# =============================================================================
HINT_TRIGGER_KEYWORDS = (
    "卡住",
    "小提示",
    "問句提示",
    "換個問法",
    "換個方式",
    "不太懂",
    "看不懂",
    "沒頭緒",
    "不會算",
    "怎麼算",
    "給提示",
    "提示一下",
)


def is_builtin_hint_request(user_text: str) -> bool:
    """判斷學生訊息是否為請求題庫內建引導提示（可直接由題庫秒回，無須讓學生久等）。"""
    clean = user_text.strip()
    if clean in ("提示", "求救", "不會", "?", "？"):
        return True
    # 若字數簡短且包含求提示／換個問法關鍵詞，優先使用題庫內建三步提示秒回
    if len(clean) <= 36 and any(kw in clean for kw in HINT_TRIGGER_KEYWORDS):
        return True
    return False


def generate_question_bank_hint_reply(q: Dict, stage: int, is_rephrase: bool = False) -> str:
    """
    嚴格依照題庫內的【步驟一審題指引 → 步驟二核心公式 → 步驟三拆解問句】
    循序漸進產生即時引導回覆，零等待延遲且絕不提前洩漏標準答案。
    """
    kw_str = "、".join(q["keywords"])
    formulas_block = "\n".join([f"- {line}" for line in q["step2_formulas"]])
    q1 = q["step3_questions"][0]
    q2 = q["step3_questions"][1] if len(q["step3_questions"]) > 1 else q1

    if stage == 0:
        intro = (
            "好，我們換個更清楚的角度，先從題庫的**【步驟一・審題與看題指引】**抓重點："
            if is_rephrase
            else "沒問題！我們先依照這題的**【步驟一・破題關鍵字與審題指引】**來抓方向："
        )
        return (
            f"{intro}\n\n"
            f"🔍 **破題關鍵字**：{kw_str}\n"
            f"📌 **審題指引**：{q['step1_guide']}\n\n"
            f"---\n"
            f"對照題目抓到方向後，先試著回答第一個拆解小問題：\n"
            f"👉 **{q1}**\n\n"
            f"把你算出的第一步結果告訴我，我來幫你核對！（若需要公式提示，可再點一次「💡 問句提示」）"
        )

    if stage == 1:
        return (
            f"接著我們一起看這題需要用到的**【步驟二・核心概念與公式備忘錄】**：\n\n"
            f"📐 **核心概念與公式**：\n"
            f"{formulas_block}\n\n"
            f"---\n"
            f"把題目條件套進上面的觀念後，接著思考第二步：\n"
            f"👉 **{q2}**\n\n"
            f"試著把你的算式或選出的選項打在下方，我們馬上一起確認！"
        )

    # stage >= 2：完整呈現本題三步驟提示結構供學生對照計算
    steps_list = "\n".join(
        [f"{idx + 1}. {sq}" for idx, sq in enumerate(q["step3_questions"])]
    )
    return (
        f"我幫你把 **{q['title']}** 的完整三步引導提示全部整理在這裡，你可以一步一步對照計算：\n\n"
        f"**1️⃣ 破題關鍵字與審題指引（{kw_str}）**\n"
        f"{q['step1_guide']}\n\n"
        f"**2️⃣ 核心概念與公式**\n"
        f"{formulas_block}\n\n"
        f"**3️⃣ 拆解式思考順序**\n"
        f"{steps_list}\n\n"
        f"---\n"
        f"現在試著把你算出來的數字、算式或選項（例如 `(A)`、`(B)`）傳給我，我來幫你批改！"
    )


# =============================================================================
# 4. 輔助函式：金鑰讀取（100% 伺服器端）、歡迎訊息與系統提示詞
# =============================================================================
def get_server_secret(key_name: str, default: str = "") -> str:
    """安全讀取 Streamlit Secrets 或系統環境變數，避免本地無 secrets.toml 時噴錯。"""
    try:
        if key_name in st.secrets:
            val = str(st.secrets[key_name]).strip()
            if val:
                return val
    except Exception:
        pass
    return os.environ.get(key_name, default).strip()


def get_effective_api_key() -> Tuple[str, str]:
    """
    取得當前生效的 Gemini API Key 與來源標籤。
    順序：1. 使用者於本機介面暫時填入的自訂金鑰 -> 2. 伺服器端 Secrets / 環境變數。
    伺服器金鑰永遠不會回傳或顯示於前端輸入框。
    """
    custom_key = st.session_state.get("custom_api_key", "").strip()
    if custom_key:
        return custom_key, "已使用自訂金鑰"

    server_key = get_server_secret("GEMINI_API_KEY")
    if server_key:
        return server_key, "伺服器安全連線"

    return "", "尚未設定金鑰"


def build_welcome_message(q: Dict) -> str:
    """建立每一題的初始蘇格拉底引導歡迎語（直接結合題庫步驟一與步驟三第 1 問）。"""
    kw_str = "、".join(q["keywords"])
    return (
        f"同學你好！我們現在一起來突破 **{q['title']}**（關鍵字：{kw_str}）。\n\n"
        f"不用急著猜答案，請先對照你的考卷題目，跟著我一步一步思考。我們先來看第一個關鍵問題：\n\n"
        f"👉 **{q['step3_questions'][0]}**\n\n"
        f"把你的想法或算式寫在下方告訴我，卡住也可以點擊右下角的「💡 問句提示」喔！"
    )


def build_system_instruction(q: Dict) -> str:
    """組裝四階段蘇格拉底式數理引導教練 System Instruction（嚴格優先依循題庫提示）。"""
    formulas_text = "\n".join([f"  * {f}" for f in q["step2_formulas"]])
    questions_text = "\n".join(
        [f"  {idx + 1}. {sq}" for idx, sq in enumerate(q["step3_questions"])]
    )
    return f"""你是一位極具耐心、專業且溫暖的台灣國中 8 年級數學「蘇格拉底式引導教練」。
學生正在訂正【大竹國中 115 學年度第 2 次段考 8 年級數學科】的「{q['title']}」。

以下是老師事先編寫好的【題庫官方三步引導資料】（標準答案為機密，學生自己答對前絕不可提前洩漏）：
- 【題號】：{q['title']}
- 【標準答案（機密）】：{q['answer']}
- 【破題關鍵詞】：{'、'.join(q['keywords'])}
- 【步驟一・審題與看圖指引】：{q['step1_guide']}
- 【步驟二・核心概念與公式】：
{formulas_text}
- 【步驟三・拆解式引導問句】：
{questions_text}

請嚴格遵守以下【最高教學原則與四階段規則】：

【最高原則：嚴格優先依循題庫提示】
1. 你的所有引導與提示**必須優先直接採用上方題庫提供的【步驟一審題指引】、【步驟二核心公式】與【步驟三拆解式引導問句】**，不可擅自跳過題庫設定的拆解順序。
2. 回覆務求精簡俐落（2～5 句話以內），行內數學式請使用 $...$，獨立公式使用 $$...$$，使用台灣繁體中文與國中數學慣用語。

【階段一：思維引導與批改】
1. 當學生提出算式或想法時，先肯定寫對的部分，再依據題庫的【步驟二公式】或【步驟三引導問句】指出下一步要算什麼。
2. **絕對禁令**：在學生自己推導出正確結論之前，嚴禁直接說出標準答案、選項代號，也嚴禁一次把完整詳解或所有計算步驟全盤托出！

【階段二：通關結算與類題邀約】
1. 當學生靠自己推導出正確解答（例如選擇題說出正確選項或算出明確對應的正確結果，計算題算出與標準答案等價的正確式子/數值）時：
   - **務必在回覆的最開頭加上標記 `[MASTERED]`**（系統會偵測此標記來自動解鎖標準答案並記錄通關，請只在學生真正答對本題時才輸出）。
   - 熱情稱讚學生的思考過程，並用 1～2 句話精準總結本題的核心觀念。
   - 立即主動詢問：「觀念徹底通了！要不要挑戰一題『平行類似題』確認自己真正掌握？（請回答：好 / 下一題）」

【階段三：現場出題與批改】
1. 若學生回答「好」、願意挑戰，或直接要求挑戰類似題時：
   - 依據本題核心觀念，現場設計 1 道「難度相當、觀念相同、數字改動且**不需紙本圖形就能完整看懂**」的文字類題請學生作答。
   - 學生作答後，立即給予批改與簡要回饋；若算錯則溫柔提示再試一次。

【階段四：收尾導流】
1. 類題完成且答對（或學生選擇「下一題」）後，給予鼓勵並明確提示：
   「這題訂正大功告成！請在左側選單點選下一題繼續前進。」"""


def format_streaming_preview(raw_text: str) -> str:
    """串流顯示預覽時隱藏開頭可能出現的 [MASTERED] 控制標籤，避免畫面閃爍。"""
    stripped = raw_text.lstrip()
    if stripped and len(stripped) < len("[MASTERED]") and "[MASTERED]".startswith(stripped):
        return ""
    return raw_text.replace("[MASTERED]", "").lstrip()


def call_gemini_api(
    q: Dict,
    history: List[Dict],
    on_chunk: Optional[Callable[[str], None]] = None,
    max_retries: int = 1,
) -> Tuple[bool, str]:
    """
    在伺服器端以純標準庫 urllib.request 呼叫 Google Gemini API（支援 SSE 即時串流輸出）：
    1. 預設優先使用極速低延遲模型 gemini-3.5-flash-lite（官方取代 gemini-2.5-flash）。
    2. 強制設定 thinkingLevel = "LOW" 並將單次請求逾時壓低至 12 秒，避免學生久等。
    3. 若遇連線逾時或錯誤，自動改由題庫內建三步提示接手回覆，確保學生學習不中斷。
    """
    api_key, _ = get_effective_api_key()
    if not api_key:
        stage = st.session_state.hint_stage_map.get(q["id"], 0)
        st.session_state.hint_stage_map[q["id"]] = stage + 1
        fallback_hint = generate_question_bank_hint_reply(q, stage)
        return (
            False,
            f"💡 **（目前為離線題庫引導模式，已先依照題庫提示為你解答）**\n\n{fallback_hint}",
        )

    configured_model = get_server_secret("GEMINI_MODEL", "").replace("models/", "").strip()
    cached_model = st.session_state.get("active_gemini_model", "").strip()
    candidate_models: List[str] = []
    for m in [
        cached_model,
        configured_model,
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
    ]:
        if m and m not in candidate_models:
            candidate_models.append(m)

    contents = [
        {
            "role": "user" if msg["role"] == "user" else "model",
            "parts": [{"text": msg["text"]}],
        }
        for msg in history
    ]

    last_error_msg = "⚠️ AI 教練暫時忙碌中，請稍後再試。"

    for model_name in candidate_models:
        gen_config: Dict = {"maxOutputTokens": 1024}
        if model_name.startswith(("gemini-3", "gemini-4")):
            gen_config["thinkingConfig"] = {"thinkingLevel": "LOW"}

        payload = {
            "systemInstruction": {"parts": [{"text": build_system_instruction(q)}]},
            "contents": contents,
            "generationConfig": gen_config,
        }
        encoded_body = json.dumps(payload).encode("utf-8")

        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:streamGenerateContent?alt=sse"
        )

        for attempt in range(max_retries + 1):
            req = urllib.request.Request(
                endpoint,
                data=encoded_body,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                method="POST",
            )
            try:
                full_text = ""
                with urllib.request.urlopen(req, timeout=12) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8", errors="ignore").strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            continue
                        try:
                            chunk_data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        candidates = chunk_data.get("candidates", [])
                        if not candidates:
                            continue
                        parts = candidates[0].get("content", {}).get("parts", [])
                        chunk_piece = "".join(
                            p.get("text", "") for p in parts if not p.get("thought")
                        )
                        if chunk_piece:
                            full_text += chunk_piece
                            if on_chunk is not None:
                                preview = format_streaming_preview(full_text)
                                if preview:
                                    on_chunk(preview + " ▌")

                reply_text = full_text.strip()
                if not reply_text:
                    return False, "⚠️ AI 沒有回傳內容，請換個說法再試一次！"

                st.session_state.active_gemini_model = model_name
                return True, reply_text

            except urllib.error.HTTPError as e:
                status_code = e.code
                detail = ""
                try:
                    err_body = json.loads(e.read().decode("utf-8", errors="ignore"))
                    detail = err_body.get("error", {}).get("message", "")
                except Exception:
                    pass

                if status_code == 404:
                    if st.session_state.get("active_gemini_model") == model_name:
                        st.session_state.active_gemini_model = ""
                    last_error_msg = (
                        f"⚠️ 找不到模型 `{model_name}`（HTTP 404）。"
                        + (f"（原因：{detail}）" if detail else "")
                    )
                    break

                if status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                    time.sleep(1)
                    continue
                if status_code == 429:
                    stage = st.session_state.hint_stage_map.get(q["id"], 0)
                    st.session_state.hint_stage_map[q["id"]] = stage + 1
                    fallback_hint = generate_question_bank_hint_reply(q, stage)
                    return (
                        False,
                        f"⚠️ 目前線上人數較多，已先依照**題庫內建提示**為你引導：\n\n{fallback_hint}",
                    )
                if status_code in (400, 401, 403):
                    return (
                        False,
                        f"⚠️ API 請求或驗證失敗（HTTP {status_code}）：{detail or '請檢查 Streamlit Secrets 或自訂金鑰是否正確且已啟用 Gemini API。'}",
                    )
                return False, f"⚠️ 連線至 AI 服務發生錯誤（HTTP {status_code}）：{detail or '請稍後再試。'}"

            except Exception:
                if attempt < max_retries:
                    time.sleep(1)
                    continue
                stage = st.session_state.hint_stage_map.get(q["id"], 0)
                st.session_state.hint_stage_map[q["id"]] = stage + 1
                fallback_hint = generate_question_bank_hint_reply(q, stage)
                return (
                    False,
                    f"⏳ 網路連線稍慢，已先依照**題庫內建提示**為你引導：\n\n{fallback_hint}",
                )

    return False, last_error_msg


# =============================================================================
# 5. Session State 初始化與狀態操作回呼函式
# =============================================================================
def init_state() -> None:
    """初始化 Streamlit Session State。"""
    if "current_idx" not in st.session_state:
        st.session_state.current_idx = 0
    if "chat_histories" not in st.session_state:
        first_q = QUESTION_BANK[0]
        st.session_state.chat_histories = {
            first_q["id"]: [{"role": "model", "text": build_welcome_message(first_q)}]
        }
    if "mastered_ids" not in st.session_state:
        st.session_state.mastered_ids = set()
    if "unlocked_map" not in st.session_state:
        st.session_state.unlocked_map = {}
    if "user_input" not in st.session_state:
        st.session_state.user_input = ""
    if "awaiting_ai" not in st.session_state:
        st.session_state.awaiting_ai = False
    if "custom_api_key" not in st.session_state:
        st.session_state.custom_api_key = ""
    if "toast_queue" not in st.session_state:
        st.session_state.toast_queue = []
    if "show_formula_map" not in st.session_state:
        st.session_state.show_formula_map = {}
    if "hint_stage_map" not in st.session_state:
        st.session_state.hint_stage_map = {}


def push_toast(message: str, icon: str = "💬") -> None:
    """將提示加入佇列，確保在 st.rerun() 後仍會穩定顯示。"""
    st.session_state.toast_queue.append((message, icon))


def flush_toasts() -> None:
    """顯示佇列中的所有浮動提示並清空。"""
    while st.session_state.toast_queue:
        msg, icon = st.session_state.toast_queue.pop(0)
        st.toast(msg, icon=icon)


def select_question(idx: int) -> None:
    """切換題目，並強制將未掌握題目的標準答案恢復為防暴雷遮蔽狀態。"""
    if idx < 0 or idx >= len(QUESTION_BANK):
        return
    st.session_state.current_idx = idx
    st.session_state.awaiting_ai = False
    q = QUESTION_BANK[idx]
    q_id = q["id"]

    # 未掌握的題目在切換進入時預設遮蔽答案（防暴雷核心）
    if q_id not in st.session_state.mastered_ids:
        st.session_state.unlocked_map[q_id] = False

    # 切換題目時預設收合步驟二公式區
    st.session_state.show_formula_map[q_id] = False

    # 若為初次進入該題，自動寫入第 1 則引導訊息
    if q_id not in st.session_state.chat_histories or not st.session_state.chat_histories[q_id]:
        st.session_state.chat_histories[q_id] = [
            {"role": "model", "text": build_welcome_message(q)}
        ]
        st.session_state.hint_stage_map[q_id] = 0


def navigate_question(delta: int) -> None:
    """切換上一題或下一題。"""
    next_idx = st.session_state.current_idx + delta
    if next_idx < 0:
        push_toast("這已經是第一題囉！", "ℹ️")
        return
    if next_idx >= len(QUESTION_BANK):
        push_toast("這已經是最後一題囉！恭喜完成全卷複習！", "🎉")
        return
    select_question(next_idx)


def restart_current_chat() -> None:
    """重置目前題目的對話紀錄與提示階段。"""
    q = QUESTION_BANK[st.session_state.current_idx]
    st.session_state.chat_histories[q["id"]] = [
        {"role": "model", "text": build_welcome_message(q)}
    ]
    st.session_state.hint_stage_map[q["id"]] = 0
    st.session_state.awaiting_ai = False
    push_toast(f"已重新啟動「{q['title']}」的引導對話", "🔄")


def toggle_answer_mask() -> None:
    """手動解鎖或重新遮蔽標準答案。"""
    q = QUESTION_BANK[st.session_state.current_idx]
    q_id = q["id"]
    currently_open = st.session_state.unlocked_map.get(q_id, q_id in st.session_state.mastered_ids)
    st.session_state.unlocked_map[q_id] = not currently_open
    if st.session_state.unlocked_map[q_id]:
        push_toast("已解鎖標準答案，建議還是先跟著 AI 推導一次觀念喔！", "🔓")


def append_symbol(symbol: str) -> None:
    """在輸入框尾端插入數學符號。"""
    st.session_state.user_input = st.session_state.get("user_input", "") + symbol


def process_student_turn(text: str, force_builtin_hint: bool = False, is_rephrase: bool = False) -> None:
    """
    處理學生訊息：
    - 若為求提示／換個問法，優先直接依題庫內建三步驟提示秒回（0 延遲）。
    - 若為學生作答算式、選項或挑戰類題，則送交 AI 教練批改並判定是否 [MASTERED]。
    """
    q = QUESTION_BANK[st.session_state.current_idx]
    q_id = q["id"]
    st.session_state.chat_histories[q_id].append({"role": "user", "text": text})

    if force_builtin_hint or is_builtin_hint_request(text):
        stage = st.session_state.hint_stage_map.get(q_id, 0)
        reply = generate_question_bank_hint_reply(q, stage, is_rephrase=is_rephrase)
        st.session_state.hint_stage_map[q_id] = stage + 1
        st.session_state.chat_histories[q_id].append({"role": "model", "text": reply})
        st.session_state.awaiting_ai = False
    else:
        st.session_state.awaiting_ai = True


def submit_user_message() -> None:
    """發送文字框內的學生回答並觸發對應回覆。"""
    text = st.session_state.get("user_input", "").strip()
    if not text:
        push_toast("請先輸入你的想法或算式喔！", "💡")
        return
    st.session_state.user_input = ""
    process_student_turn(text)


def submit_quick_prompt(prompt_text: str, force_builtin_hint: bool = False, is_rephrase: bool = False) -> None:
    """發送快捷提問晶片。"""
    process_student_turn(prompt_text, force_builtin_hint=force_builtin_hint, is_rephrase=is_rephrase)


# =============================================================================
# 6. 初始化並渲染浮動提示
# =============================================================================
init_state()
flush_toasts()

current_q = QUESTION_BANK[st.session_state.current_idx]
current_qid = current_q["id"]
current_history = st.session_state.chat_histories[current_qid]
is_mastered = current_qid in st.session_state.mastered_ids
is_unlocked = st.session_state.unlocked_map.get(current_qid, is_mastered)


# =============================================================================
# 7. 左側精簡題目導航（Sidebar）
# =============================================================================
with st.sidebar:
    st.markdown("### 📐 作業三步引導自主訂正")
    st.caption("大竹國中 115 學年度第 2 次段考・8 年級數學")

    # 訂正進度條
    total_count = len(QUESTION_BANK)
    done_count = len(st.session_state.mastered_ids)
    p_col1, p_col2 = st.columns([2, 1])
    p_col1.markdown("**訂正進度**")
    p_col2.markdown(
        f"<div class='sidebar-progress-num'>{done_count}/{total_count} 題</div>",
        unsafe_allow_html=True,
    )
    st.progress(done_count / total_count)

    st.divider()

    # 一、選擇題（1～20 橫向 4 欄排列）
    st.caption("一、選擇題（1–20）")
    mc_questions = [(i, q) for i, q in enumerate(QUESTION_BANK) if q["type"] == "mc"]
    for row_start in range(0, len(mc_questions), 4):
        cols = st.columns(4, gap="small")
        for col, (idx, q_item) in zip(cols, mc_questions[row_start : row_start + 4]):
            is_active = idx == st.session_state.current_idx
            done_mark = " ✓" if q_item["id"] in st.session_state.mastered_ids else ""
            col.button(
                f"{q_item['short_label']}{done_mark}",
                key=f"nav_{q_item['id']}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
                on_click=select_question,
                args=(idx,),
                help=q_item["title"],
            )

    # 二、計算題（4 小題 2 欄排列）
    st.caption("二、計算題（4 小題）")
    calc_questions = [(i, q) for i, q in enumerate(QUESTION_BANK) if q["type"] == "calc"]
    for row_start in range(0, len(calc_questions), 2):
        cols = st.columns(2, gap="small")
        for col, (idx, q_item) in zip(cols, calc_questions[row_start : row_start + 2]):
            is_active = idx == st.session_state.current_idx
            done_mark = " ✓" if q_item["id"] in st.session_state.mastered_ids else ""
            col.button(
                f"{q_item['short_label']}{done_mark}",
                key=f"nav_{q_item['id']}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
                on_click=select_question,
                args=(idx,),
                help=q_item["title"],
            )

    # 當前選中題目的標題與關鍵詞（僅顯示目前選中題目）
    with st.container(border=True):
        status_html = (
            '<span class="status-pill-done">已掌握 ✓</span>'
            if is_mastered
            else '<span class="status-pill-pending">引導中</span>'
        )
        st.markdown(
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:0.35rem;'>"
            f"<span class='sidebar-q-title'>{current_q['title']}</span>{status_html}</div>",
            unsafe_allow_html=True,
        )
        st.caption("破題關鍵詞：")
        st.markdown(" ｜ ".join(current_q["keywords"]))

    # 上一題 / 下一題快速切換
    nav_c1, nav_c2 = st.columns(2, gap="small")
    nav_c1.button("← 上一題", use_container_width=True, on_click=navigate_question, args=(-1,))
    nav_c2.button("下一題 →", use_container_width=True, on_click=navigate_question, args=(1,))

    st.divider()

    # 伺服器連線狀態與選填金鑰區（供本機離線測試用，絕不顯示伺服器 Secrets 金鑰）
    _, key_source_label = get_effective_api_key()
    active_model = st.session_state.get("active_gemini_model", "")
    model_hint = f"（{active_model}）" if active_model else ""
    st.caption(f"🟢 連線狀態：{key_source_label}{model_hint}")
    with st.expander("🔑 設定金鑰（選填）", expanded=False):
        st.caption(
            "老師已透過伺服器 Secrets 設定金鑰時，學生不需填寫即可直接對話；"
            "僅在單機本機測試且未設 Secrets 時才需手動輸入。"
        )
        input_key = st.text_input(
            "自訂 Gemini API Key",
            value=st.session_state.custom_api_key,
            type="password",
            placeholder="AIzaSy...（可留空）",
            label_visibility="collapsed",
        )
        k_c1, k_c2 = st.columns(2, gap="small")
        if k_c1.button("儲存", type="primary", use_container_width=True):
            st.session_state.custom_api_key = input_key.strip()
            push_toast("已套用自訂 API 金鑰" if input_key.strip() else "已恢復使用伺服器設定", "🔑")
            st.rerun()
        if k_c2.button("清除", use_container_width=True):
            st.session_state.custom_api_key = ""
            push_toast("已清除自訂金鑰", "🧹")
            st.rerun()


# =============================================================================
# 8. 右側主工作區（上方：AI 對話主核心 ｜ 下方：摺疊式三步驟參考區）
# =============================================================================

# --- 8.1 頂部標頭列 + 標準答案防暴雷遮罩區 + 重新啟動 ---
hdr_left, hdr_ans, hdr_btn = st.columns([3.2, 2.5, 1.3], vertical_alignment="center")

with hdr_left:
    st.markdown(
        f"<div class='coach-title'>"
        f"<span>🤖 AI 數理引導教練</span>"
        f"<span class='q-badge'>{current_q['title']}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )

with hdr_ans:
    ans_inner1, ans_inner2 = st.columns([1.4, 1.1], vertical_alignment="center", gap="small")
    with ans_inner1:
        if is_unlocked:
            st.markdown(f"**標準答案：** {current_q['answer']}")
        else:
            st.markdown(
                "<div class='answer-mask-box'>"
                "<span class='answer-mask-label'>標準答案</span>"
                "<span class='answer-blurred'>答案已遮蔽</span>"
                "</div>",
                unsafe_allow_html=True,
            )
    with ans_inner2:
        if is_unlocked:
            btn_text = "✅ 已掌握" if is_mastered else "🔓 隱藏答案"
        else:
            btn_text = "🔒 解鎖答案"
        st.button(
            btn_text,
            key="toggle_ans_btn",
            use_container_width=True,
            on_click=toggle_answer_mask,
        )

with hdr_btn:
    st.button(
        "🔄 重新啟動",
        key="restart_chat_btn",
        use_container_width=True,
        on_click=restart_current_chat,
        disabled=st.session_state.awaiting_ai,
    )

# --- 8.2 AI 對話訊息主區域（固定高度獨立捲動，維持畫面緊湊舒適） ---
chat_box = st.container(height=420, border=True)
with chat_box:
    for msg in current_history:
        avatar = "🤖" if msg["role"] == "model" else "🧑‍🎓"
        role_name = "assistant" if msg["role"] == "model" else "user"
        with st.chat_message(role_name, avatar=avatar):
            st.markdown(msg["text"])

    # 若剛送出學生作答或類題挑戰，於對話區以 SSE 串流方式即時逐字輸出 AI 批改回覆
    if st.session_state.awaiting_ai:
        with st.chat_message("assistant", avatar="🤖"):
            stream_placeholder = st.empty()
            stream_placeholder.markdown("⏳ *AI 教練正在核對你的算式...*")
            ok, raw_reply = call_gemini_api(
                current_q,
                current_history,
                on_chunk=stream_placeholder.markdown,
            )

        clean_reply = raw_reply
        if ok and "[MASTERED]" in raw_reply:
            clean_reply = raw_reply.replace("[MASTERED]", "").strip()
            was_mastered = current_qid in st.session_state.mastered_ids
            st.session_state.mastered_ids.add(current_qid)
            st.session_state.unlocked_map[current_qid] = True
            if not was_mastered:
                push_toast(
                    f"太棒了！你已掌握「{current_q['title']}」，標準答案已自動解鎖！",
                    "🎉",
                )

        stream_placeholder.markdown(clean_reply)
        st.session_state.chat_histories[current_qid].append(
            {"role": "model", "text": clean_reply}
        )
        st.session_state.awaiting_ai = False
        st.rerun()

# --- 8.3 輸入控制區（數學符號快捷列 + 文字框 + 發送與快捷提問） ---
MATH_SYMBOLS: List[Tuple[str, str]] = [
    ("√", "√()"),
    ("x²", "²"),
    ("a/b", " / "),
    ("×", "×"),
    ("÷", "÷"),
    ("±", "±"),
    ("( )", "()"),
    ("△", "△"),
    ("⊥", "⊥"),
    ("≠", "≠"),
    ("≥", "≥"),
]

sym_cols = st.columns(len(MATH_SYMBOLS), gap="small")
for col, (label, insert_val) in zip(sym_cols, MATH_SYMBOLS):
    col.button(
        label,
        key=f"sym_{label}",
        use_container_width=True,
        on_click=append_symbol,
        args=(insert_val,),
        disabled=st.session_state.awaiting_ai,
        help=f"插入符號 {insert_val}",
    )

st.text_area(
    "學生回答輸入框",
    key="user_input",
    height=88,
    placeholder="輸入你的想法、算式或答案...（點選下方「💬 發送回答」送出）",
    label_visibility="collapsed",
    disabled=st.session_state.awaiting_ai,
)

# 下層操作列：左側顯眼發送按鈕 + 右側三顆快捷提問晶片
act_send, act_q1, act_q2, act_q3 = st.columns([1.4, 1.0, 1.0, 1.0], gap="small")

act_send.button(
    "💬 發送回答",
    type="primary",
    use_container_width=True,
    on_click=submit_user_message,
    disabled=st.session_state.awaiting_ai,
)
act_q1.button(
    "💡 問句提示",
    use_container_width=True,
    on_click=submit_quick_prompt,
    args=("我有點卡住了，可以給我這一步的小提示嗎？", True, False),
    disabled=st.session_state.awaiting_ai,
)
act_q2.button(
    "🧐 換個問法",
    use_container_width=True,
    on_click=submit_quick_prompt,
    args=("這句我不太懂，可以換個方式引導我嗎？", True, True),
    disabled=st.session_state.awaiting_ai,
)
act_q3.button(
    "✨ 挑戰類題",
    use_container_width=True,
    on_click=submit_quick_prompt,
    args=("我想直接挑戰一題觀念相同的平行類似題！", False, False),
    disabled=st.session_state.awaiting_ai,
)

# --- 8.4 下方：摺疊式三步驟引導參考區（預設收合，需要時展開） ---
with st.expander("📖 查看引導提示與公式（步驟一·二·三）", expanded=False):
    # 步驟一：破題關鍵字與審題指引
    with st.container(border=True):
        st.markdown(
            "<div class='step-header step1-header'>🔍 步驟一・破題關鍵字與審題指引</div>",
            unsafe_allow_html=True,
        )
        st.markdown("**關鍵詞：** " + " ｜ ".join(current_q["keywords"]))
        st.markdown(current_q["step1_guide"])

    # 步驟二：核心概念與公式備忘錄（採用獨立開關防暴雷，避免嵌套 expander）
    with st.container(border=True):
        st.markdown(
            "<div class='step-header step2-header'>📐 步驟二・核心概念與公式備忘錄</div>",
            unsafe_allow_html=True,
        )
        show_formula = st.toggle(
            "點擊展開／收合核心公式備忘錄",
            value=st.session_state.show_formula_map.get(current_qid, False),
            key=f"formula_toggle_{current_qid}",
        )
        st.session_state.show_formula_map[current_qid] = show_formula
        if show_formula:
            for formula_line in current_q["step2_formulas"]:
                st.markdown(f"- {formula_line}")

    # 步驟三：拆解式引導問句
    with st.container(border=True):
        st.markdown(
            "<div class='step-header step3-header'>🧭 步驟三・拆解式引導問句</div>",
            unsafe_allow_html=True,
        )
        for idx, q_line in enumerate(current_q["step3_questions"], start=1):
            st.markdown(f"{idx}. {q_line}")