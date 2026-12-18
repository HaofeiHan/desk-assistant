# 桌面助手 (Desk Assistant) — 中文说明

> English version: [README.md](README.md). 界面是英文的，这份中文说明给自己看。

一个跑在树莓派 4B + 7 寸触摸屏（1024×600）上的私人助手。首页是一间手绘风格的小房间（窗外天色随时间变化，晚上墙会变暗）：墙上的**日历**是日程、**软木板**是事项、桌上的**电子钟**是计时（可选正计时或倒计时，倒计时 5–120 分钟、每次加减 5 分钟，可以不绑任务，结束时响提示音）、**台灯**是助手、**显示器**是设备状态、**文件柜**是 About you。点哪个，进哪个详情页。

核心想法：**数字由代码算，语言由模型说。** 估时、提醒时机、日程倒计时都是确定性代码；语言模型只负责把话说得自然。没有 API key 或没网时，自动退回规则模式，界面会标「演示模式 / 离线」。

## 在电脑上先跑起来（不需要树莓派）

```bash
pip install -r requirements.txt     # 只有 Flask
python3 app.py                      # 打开 http://127.0.0.1:5000
```

浏览器窗口任意大小都可以，界面固定 1024×600 并自动缩放。想看屏幕上的样子：把窗口调成 1024×600，或直接在 Pi 上看。

首次启动会载入**带「样例」标记**的演示数据（历史记录、待办、日程），设备页里一键清除。

## 部署到树莓派

带桌面的系统和 **Lite（无桌面）** 都支持：脚本会自动判断。Lite 会装一个很小的 Wayland 合成器 `cage` 来全屏显示 Chromium。

1. 刷 **Raspberry Pi OS 64-bit**（带桌面或 Lite 均可），用 Imager 预设 WiFi 和 SSH。
2. 在电脑上把压缩包拷过去：`scp desk-assistant.zip <用户名>@<pi 的 IP>:~/`，登录后 `unzip desk-assistant.zip`。
3. 在 Pi 上运行一键安装：`bash ~/desk-assistant/deploy/install.sh`，装完 `sudo reboot`，屏幕会自动全屏出现首页。
4. 出问题时看：`curl -s 127.0.0.1:5000/api/state | head -c 200`（后端）、`journalctl -u desk-assistant -f`（后端日志）、`cat /tmp/desk-assistant-kiosk.log`（浏览器日志）。Lite 上按 `Ctrl+Alt+F2` 可以切到另一个控制台；也可以 SSH 进去 `pkill cage`。

> `deploy/` 里的脚本没有在真机上完整跑过。`chromium` 在旧系统上可能叫 `chromium-browser`，脚本两个都试。

**供电很重要**：Pi 4 需要 5V/3A。供电不足时开机或运行中会提示 `Undervoltage detected`，会导致死机、触摸掉线甚至损坏 SD 卡。可以用 `vcgencmd get_throttled` 检查，结果不是 `0x0` 就说明出过问题。设备页的“供电”一栏也会显示。

屏幕相关的坑：触摸走标 “5V+Touch” 的 micro-USB 口；Pi 4B 用 micro-HDMI；声音走 HDMI。如果 `cat /sys/class/drm/card*-HDMI-A-*/status` 全是 `disconnected`，说明 Pi 没检测到屏幕，先检查线是否插紧。

## 接入 Claude / 日历

复制 `.env.example` 为 `.env`，按需修改（**`.env` 已在 `.gitignore`，不要提交**）：

```
LLM_PROVIDER=anthropic
LLM_MODEL=claude-haiku-5-5
LLM_API_KEY=sk-ant-...
ICS_URL=<日历的私密 ICS 链接，只读>
```

`LLM_PROVIDER=openai_compat` + `LLM_BASE_URL` 可接任何 OpenAI 兼容服务（包括局域网里的 Ollama）。

## 本地语言模型（可选，Ollama）

在家联网时运行一次：`bash ~/desk-assistant/deploy/setup_ollama.sh`。它会安装 Ollama，下载 qwen2.5:0.5b 和 1.5b，测速，然后把助手切换到本地模型。之后不需要网络，也不需要账号和 key。
Pi 4 跑模型很慢，所以默认只用在"整理任务标题"和"拆解任务"两处，聊天仍然用即时的规则。模型回答里出现没给过的数字会被直接丢掉，改用规则回答。
换成更小的模型：`bash deploy/setup_ollama.sh qwen2.5:0.5b`；关掉模型：把 `.env` 里的 `LLM_PROVIDER` 改回 `mock` 再重启服务。

## 演示时的网络

教室网络不可控，所以：不依赖任何 CDN，全部资源本地；模型调用失败自动退回规则模式并在顶栏标出「离线 · 演示模式」；样例数据保证首页永远有内容。演示前建议跑一遍：开始计时 → 完成 → 问助手 → 看提醒。

## 它怎么做决定

- **估时**：取你过去「实际 / 估计」比值的中位数，至少 3 条记录才启用；优先用真实记录，只有样例时会明说；结果取整到 5 分钟；和你的估计差不到 2 分钟就不改。
- **主动提醒**：纯规则。夜间 23:00–07:00 不提醒；正在计时不打扰；「稍后」「别再提这类」都可用，后者写进「我了解你」，删掉那一行就恢复。
- **我了解你**：只存你明确说出口、并点了「记下」的内容。不猜、不推断，每条可改可删。
- **助手回复**：每条都附「这条回复用到了」：日程、事项还是记忆。

## 测试

```bash
pip install pytest && python3 -m pytest -q     # 48 个，覆盖中英文解析、估时、提醒规则、日程增删改和全部 API
```

## 目录

```
app.py          Flask 入口与全部 /api 路由
core/           logic（估时/提醒/解析）· brain（模型与规则回复）· db · profile · ics · device · seed
static/         index.html · css/style.css · js/{main,scene,pages,util,keyboard}.js · data/pinyin.json（无构建、无 CDN）
deploy/         install.sh（Pi 一键）· kiosk.sh（Chromium 全屏）
tools/          build_pinyin.py（重新生成拼音词库，需要 jieba + pypinyin，平时用不到）
tests/          pytest
data/           运行时生成：assistant.db、profile.md（已 gitignore）
```

## 专属于这个项目的界面

界面不是来自任何 UI 库、模板或组件库，没有用框架，也没有用 CSS 库。只有一份手写的样式表和原生 JavaScript，不依赖 CDN，运行时不下载任何东西。整个界面是为这一块屏幕（1024×600、只能触摸）和我一个人设计的。

- 房间就是我脑海里各个功能的样子：日程是墙上的日历，任务是软木板上的便签，计时是桌上的闹钟。每个物件放在哪里、点开是什么，都是我决定的。期末展示时老师问过这个界面是不是来自 UI 库，答案是没有，这种个人化的布局也是这个项目的重点之一。
- 画面由 ChatGPT 根据我的描述生成，所有会变化的部分都由代码实时画在上面：窗外天色随时间变化，挂钟和日历是实时的，每个任务一张颜色不同的便签，桌上闹钟显示计时，有提醒时台灯会亮。
- 屏幕键盘（英文 + 离线拼音）、日程编辑器、计时器的大号加减按钮都是为这块屏幕专门写的。

## 声音

屏幕通过 HDMI 出声。倒计时结束、完成任务时会响提示音，声音由浏览器用代码合成，没有音频文件。第一次在 Pi 上使用前运行：

```
bash ~/desk-assistant/deploy/setup_audio.sh      # 屏幕插在另一个 HDMI 口就加参数 vc4hdmi1
sudo reboot
```

开机后到 Device 页面点 Test chime 试听。那里也有静音开关。

## 画面素材

房间插画和 4 张便签由 ChatGPT（OpenAI 图像生成）根据我的描述生成，原图在 `art/src/`。`tools/build_room.py` 会擦掉原图里的挂钟指针和日历格子，把画布加宽，并生成白天和夜晚两种墙面，输出到 `static/img/`。窗外天色、指针、月历、便签文字、桌面闹钟、显示器和标签都是代码实时画在图上的。手写字体是 Patrick Hand（OFL 1.1），存在本地 `static/fonts/`。

## 已知限制

- 界面和助手回复都是英文；输入英文或中文都能识别（today / tomorrow / Fri / Dec 9 / 2 hours，以及 明天 / 周三 / 1小时）。
- 日程在 Pi 上直接添加、修改、删除，只存在 Pi 上。（可选：填 ICS_URL 会再合并一份只读的外部日历。）
- 没有语音输入（没有麦克风）。输入靠屏幕键盘、示例按钮和快捷问题，插 USB 键盘也行。
- 屏幕键盘是自己写的（`static/js/keyboard.js`）：默认英文，可切换拼音中文，词库约 1.3 MB，离线可用。
  它在 kiosk / 触屏 / 网址带 `?osk=1` 时才出现；电脑上用实体键盘就不会弹。拼音不支持首字母缩写和模糊音，选词靠点候选。
- ICS 支持每日/每周重复，不支持每月重复和排除日期。
- 访问令牌：只有把 `HOST` 设成 `0.0.0.0`（让手机/电脑访问）时才需要，务必同时设置 `ACCESS_TOKEN`。
- 首页是手绘房间（图片图层 + 代码实时绘制）：墙上日历 = 日程，软木板 = 事项，桌上电子钟 = 计时（正计时或倒计时），台灯 = 助手，显示器 = 设备，文件柜 = About you；盆栽、书盒、窗户、挂钟只是装饰。Pi 上若卡顿，点右上角按钮切换成方块网格。详情页还是原来的深色风格。
- **离线时时间会不准**：Pi 没有带电池的时钟，断网开机会接着上次保存的时间走。手动修正：`sudo timedatectl set-ntp false`，再 `sudo timedatectl set-time "YYYY-MM-DD HH:MM:SS"`（接 USB 键盘，按 `Ctrl+Alt+F2` 进入命令行）。
- **学校 WiFi 没连上**：展示那天 Pi 在学校没有网络（学校网络可能需要用户名登录或网页登录）。所有功能照常离线运行，只是顶栏显示 Offline，电脑也无法 SSH。
- **屏幕上没有关机按钮**：安全关机需要 SSH 或 USB 键盘（`sudo shutdown now`）。
- **估时只用一个倍数**：所有任务共用同一个修正比例，不区分任务类型；至少要有 3 个计过时的任务才会开始修正。
