# 醫療資料互通系統 — 線上公開網址部署指南

本專案已拆分為完全獨立的前端（`frontend/`）與後端（`backend/`），後端已內建 CORS 跨網域支援，可直接部署為公開網站。

## 第一步：部署後端 API（Render 免費方案）
1. 在 GitHub 建立一個新倉庫（例如 `fhir-interop-system`），將 `backend/server.py` 與 `frontend/index.html` 上傳上去。
2. 前往 [Render](https://render.com/) 並用 GitHub 帳號登入。
3. 點擊 **New +** -> **Web Service**，選擇你的倉庫。
4. 設定欄位：
   - **Root Directory**：`backend`
   - **Runtime**：`Python 3`
   - **Build Command**：`echo "No dependencies required"`
   - **Start Command**：`python server.py`
   - **Instance Type**：`Free`
5. 點擊 **Create Web Service**，部署完成後複製上方產生的公開網址（例如 `https://fhir-interop-api.onrender.com`）。

## 第二步：部署前端公開網頁（GitHub Pages 或 Vercel）
### 方法 A：使用 GitHub Pages（最快速）
1. 進入你的 GitHub 倉庫 -> **Settings** -> **Pages**。
2. **Source** 選擇 `Deploy from a branch`，分支選 `main`，資料夾選 `/frontend`（若沒有 `/frontend` 選項，可把 `index.html` 放在根目錄 `/`），按 **Save**。
3. 約 1 分鐘後即可獲得公開網址：`https://<你的帳號>.github.io/<倉庫名稱>/`。

### 方法 B：使用 Vercel
1. 前往 [Vercel](https://vercel.com/) 匯入同一個 GitHub 倉庫。
2. 將 **Root Directory** 設為 `frontend`，按 **Deploy** 即可獲得 `https://xxx.vercel.app` 公開網址。

## 第三步：串接前後端公開網址
打開你的前端公開網址後，在網頁最上方的 **「後端 API 網址」** 欄位貼上 Render 給你的後端網址（例如 `https://fhir-interop-api.onrender.com`），點擊 **「套用並測試連線」** 即可完成公開上線！
*(也可以直接分享帶有參數的連結：`https://你的前端網址/?api=https://你的Render後端網址`，點開就會自動連上後端。)*
