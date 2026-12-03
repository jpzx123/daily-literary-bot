# 每日文学共读与金句壁纸（GitHub Actions 云端自动版）

无需开电脑，每天北京时间 **06:40–06:55** 由 GitHub Actions 自动运行：
1. 调用 **Gemini API + Google Search 联网核实**，按星期轮换四大文学品类，防重复、防伪名言；
2. 调用 **Gemini / Imagen 生图 API** 绘制无字艺术底图，并用**思源宋体**合成精确 **`1264×2780`** 手机竖屏金句壁纸（顶部预留锁屏时钟留白）；
3. 自动把壁纸提交到本 GitHub 仓库的 `wallpapers/` 目录作为**免费图床**，并自动清理过期旧图（默认保留最近 30 天，可自定义为 3 天或永久保留）；
4. 通过 **PushPlus** 将“暖色宣纸书摘卡片 + 高清竖屏壁纸”直推微信（国内直连，长按即可保存壁纸）；可选同步发 **QQ 邮箱 SMTP**（附带壁纸附件）。

---

## 目录结构

```text
daily-literary-bot/
├── .github/workflows/daily_literary.yml  # 定时任务（每天北京时间 06:40）与一键手动触发
├── scripts/
│   ├── generate_content.py               # Gemini 联网核实 + 按星期轮换 + 历史去重
│   ├── make_wallpaper.py                 # Imagen/Gemini 生图 + Pillow 合成 1264x2780 宋体壁纸
│   ├── notify.py                         # 暖色书摘卡片 HTML 渲染 + PushPlus / QQ 邮箱推送
│   └── run_daily.py                      # 两阶段流水线（先提交壁纸到图床，再推微信）
├── data/history.json                     # 已推荐书目记录（自动去重）
├── wallpapers/                           # 每日手机壁纸免费图床目录
└── requirements.txt
```

---

## 5 分钟上线指南

### 第 1 步：创建 GitHub 公开仓库（Public）
> **为什么要选 Public？** 因为本仓库只存放公开的文学书摘记录和 AI 壁纸，**不含任何密钥或私人信息**；设为 Public 才能让 `cdn.jsdelivr.net` 免登录直连加载壁纸到你的微信卡片里。所有密钥均加密存放在 GitHub Secrets 中，外人完全看不到。

1. 登录 GitHub，点击右上角 `+` → **New repository**；
2. 仓库名填 `daily-literary-bot`，勾选 **Public**，点击创建；
3. 在 Mac 终端把本项目推送上去：
   ```bash
   cd /Users/wiiiii/.gemini/antigravity/scratch/daily-literary-bot
   git init -b main
   git add .
   git commit -m "init: daily literary reading & wallpaper bot"
   git remote add origin https://github.com/<你的GitHub用户名>/daily-literary-bot.git
   git push -u origin main
   ```

### 第 2 步：配置加密密钥（Repository Secrets）
打开仓库页面 → **Settings → Secrets and variables → Actions → Secrets → New repository secret**，依次添加：

| Secret 名称 | 必填 | 说明 |
| :--- | :---: | :--- |
| `GEMINI_API_KEY` | ✅ 必填 | 在 `https://aistudio.google.com` 生成的 Gemini API Key（Google AI Pro 用户可先领取每月 \$10 开发者抵扣额度） |
| `PUSHPLUS_TOKEN` | ✅ 推荐 | 你的 PushPlus 一对一推送 Token（用于微信接收暖色图文卡片） |
| `QQ_EMAIL` | 可选 | 发件 QQ 邮箱地址（不填则跳过邮件发送） |
| `QQ_AUTH_CODE` | 可选 | QQ 邮箱 16 位 SMTP 授权码 |
| `MAIL_TO` | 可选 | 收件邮箱（如自己邮箱或已绑定发件人的 Muse 邮箱） |

### 第 3 步：按需调整变量（Repository Variables，可不填用默认值）
在同一页面的 **Variables** 标签下，可按需添加：

| Variable 名称 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `KEEP_WALLPAPER_DAYS` | `30` | 图床保留最近多少天的壁纸（想只留 3 天可填 `3`；填 `0` 表示全部永久保留） |
| `GEMINI_TEXT_MODEL` | `gemini-2.5-flash` | 文本生成与联网搜索模型 |
| `GEMINI_IMAGE_MODEL` | `imagen-4.0-generate-001` | 生图模型（失败时自动回退至 `gemini-2.5-flash-image`；若生图均不可用，会自动降级为纯文字暖色卡片不中断推送） |
| `SKIP_WALLPAPER` | `false` | 填 `true` 可先仅用免费层文本模型跑纯文字暖色卡片 |
| `MAIL_PREFIX` | *(空)* | 邮件开头附加提示语（如 `请在 Muse 对话里提醒我，并附上本期正文。`） |

### 第 4 步：一键手动试运行验证
1. 打开仓库顶部 **Actions** → 左侧点击 **Daily Literary Reading & Wallpaper**；
2. 点击右侧 **Run workflow** 按钮立即试跑一次；
3. 约 1 分钟后即可在仓库 `wallpapers/` 看到今日高清竖屏壁纸，同时手机微信会收到带壁纸预览的暖色书摘卡片（长按图片即可保存设壁纸）！
