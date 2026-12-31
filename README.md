# PyTray

**[English](README.en.md)** | 中文

![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-blue)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab)
![License](https://img.shields.io/badge/License-MIT-green)

热键把任意窗口收进系统托盘的小工具，RBTray 的 Python 精简复刻。带现代深色设置界面，
支持中文 / English 切换、热键自定义、已收起窗口管理。

可按最新窗口标题或临时名称查找。

<details><summary>上一版界面</summary>

![PyTray](docs/screenshot.png)

</details>

## 致敬

本项目致敬经典开源工具 **[RBTray](https://github.com/benbuck/rbtray)** ——
1998–2010 年由 Nikolay Redko 与 J.D. Purcell 创作、2015 年起由 Benbuck Nason
维护的"窗口收托盘"鼻祖（[SourceForge 原项目](https://sourceforge.net/projects/rbtray/)）。
PyTray 的核心行为（热键收窗口、托盘图标恢复、退出时恢复全部窗口、使用窗口自身图标等）
均以 RBTray 为蓝本，用 Python 独立重写，未使用其任何代码。向原作者致敬。

对照 [RBTray c458a72](https://github.com/benbuck/rbtray/blob/c458a72b30c2b2d9b2733a64d991c3b698faa3f6/README.md#exiting)，PyTray 支持 `--exit` 和从任一 PyTray 托盘图标退出，可将热键设为 `Ctrl+Alt+Down`。未加载 RBHook.dll，未提供右键最小化和 Shift 右键标题栏手势。

托盘提示会跟随已收起窗口的标题变化。参考 [RBTray 的标题刷新](https://github.com/benbuck/rbtray/blob/c458a72b30c2b2d9b2733a64d991c3b698faa3f6/RBTray.cpp#L171-L188)，PyTray 复用已有的窗口清理周期，无需拦截鼠标事件。

## 功能

- **热键收窗口**：默认 `Alt+Shift+F9` 把前台窗口收进托盘，任务栏无残留，
  托盘显示**该窗口自己的图标**和标题
- **标题更新**。约每 15 秒检查已收起的窗口。标题改变后，托盘提示和列表会随之更新。临时名称优先显示，色标保留，搜索仍能匹配最新标题。长标题的托盘提示会截短，搜索可匹配提示之外的文字。
- **恢复 / 关闭**：单击托盘图标恢复；主界面列表实时显示所有已收起窗口，
  每行可一键恢复或关闭
- **自定义热键**：点"修改热键"按下新组合即可，自动保存；启动时自动检测
  RegisterHotKey 类占用（如 RBTray、显卡驱动）
- **临时标记**：收起的窗口可改临时显示名、加 12 色色环/色标（支持
  `#RRGGBB` / RGB 自定义）。标记为粘性——恢复后再收起仍保留，
  窗口关闭或手动「清除标记」才消失
- **双语界面**：中文 / English 一键切换，偏好自动保存
- **自身也收托盘**：主窗口最小化或点 × 均收进托盘，单击托盘图标唤回
- **安全退出**：退出时自动恢复所有被收起的窗口，不丢窗口
- 单实例防多开；窗口自行退出或重新显示时自动清理对应托盘图标

## 安装

### 方式一：发布版（推荐）

从 [Releases](../../releases) 下载 `PyTray.exe`，双击即用，无需安装 Python。
`PyTray.exe` 与 `PyTray.ico`（可选，用于窗口图标）放同一目录即可。

### 方式二：源码运行

```
双击 setup.bat     # 建 venv + 装依赖 + 检测默认热键
双击 start.bat     # 启动
```

或手动：

```
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\pythonw.exe pytray.py
```

## 使用

| 操作 | 方式 |
|---|---|
| 收起窗口 | 前台窗口按热键（默认 `Alt+Shift+F9`） |
| 恢复窗口 | 单击托盘图标 / 主界面列表"恢复" |
| 关闭窗口 | 右键托盘图标 → 关闭窗口 / 主界面列表"关闭" |
| 修改热键 | 主界面"修改热键"→ 按下新组合（Esc 取消） |
| 查找 | 主界面 `Ctrl+F`，输入原始标题或临时名称的一部分。搜索框内 `Esc` 清空，仅匹配一个窗口时 `Enter` 恢复。筛选只影响列表，退出仍会恢复所有窗口。 |
| 键盘操作 | `Tab` / `Shift+Tab` 在搜索和操作按钮之间移动，`Enter` 或空格执行按钮操作 |
| 重命名 / 色标 | 列表行 标记 按钮，或托盘右键 → 重命名 / 标记（粘性：恢复后再收起仍保留；关闭窗口或「清除标记」才消失） |
| 切换语言 | 主界面右上角 中文 / English |
| 唤回主界面 | 单击托盘 PyTray 图标 |
| 退出 | 任一 PyTray 托盘图标右键 → 退出 PyTray（恢复全部窗口） |

热键写法：`修饰键+修饰键+主键`，如 `alt+shift+f9`、`ctrl+alt+down`、`ctrl+alt+t`。

命令行临时指定热键（一次性，不写入配置）：`PyTray.exe ctrl+alt+t`

### 命令行安全退出

单独运行 `PyTray.exe --exit` 或 `python pytray.py --exit`。命令不会打开窗口、注册热键或读取设置。正在运行的实例收到请求后，先恢复所有隐藏窗口再退出。请使用同一 Windows 账号、同一登录会话和相同权限运行。同一会话中不同安装目录共用一个实例。旧版请从托盘菜单退出。

返回码 `0` 表示请求已发送，恢复和退出会异步完成。`1` 表示没有兼容实例，`2` 表示带有多余参数，`3` 表示系统或权限错误。窗口无响应时恢复可能延迟。命令不会按进程名强制终止程序。

PyTray 会并行恢复各个窗口。退出时若仍有窗口未能恢复，或等待约 3 秒后仍有操作未完成，PyTray 会保持运行。已发出的操作可能稍后完成。等目标应用恢复响应后，打开主界面查看剩余窗口，点击“恢复”重试，也可以再次请求退出。同一窗口正在恢复时，重复点击不会启动第二次恢复。

主托盘图标在约 3 秒内未能完成初始化时，程序会提示并退出，不启用隐藏热键。单个窗口的托盘图标初始化失败时，程序会尝试恢复该窗口。若主界面循环异常结束，程序会尝试向仍隐藏的窗口发送异步恢复请求。强制结束进程或系统崩溃时无法保证恢复。

实现参考 Microsoft Learn 的[内核对象命名空间](https://learn.microsoft.com/en-us/windows/win32/termserv/kernel-object-namespaces)和[同步对象访问权限](https://learn.microsoft.com/en-us/windows/win32/sync/synchronization-object-security-and-access-rights)。

> **探测局限**：能检出 RegisterHotKey 类占用；AutoHotkey 等低级键盘钩子类热键
> 无法被任何 Windows API 枚举，只能实际按键观察有无双重响应。

## 构建打包版

```
venv\Scripts\pip install pyinstaller
build.bat
```

产物为 `dist\PyTray.exe`（单文件、无控制台、内嵌图标）。

## CI 自动构建与发版指南

仓库同时托管在 GitHub 与 [CNB](https://cnb.cool)（推送前先核对各自的远端地址），
**不依赖任何自托管 Runner**。换人维护请按本节操作。

### 架构（为什么要这样）

PyInstaller 只能在 Windows 上出 `.exe`，CNB 官方构建节点是 Linux，因此：

| 平台 | 配置文件 | 职责 |
|---|---|---|
| GitHub | `.github/workflows/build.yml` | 在 `windows-latest` 上跑单测并**真正打包** `PyTray.exe` |
| CNB | `.cnb.yml` | 打 `v*` 标签时，从 GitHub Release **取下 exe**，再发到 CNB Release |

先用 `git remote get-url --push --all origin` 在本机核对目标。如果只有一个地址，下面的命令只会更新这一站，另一站需要用对应的远端名再推送一次。

### 日常：只改代码

```
git add -A
git commit -m "说明改了什么"
git push origin main
```

自动发生：

- GitHub Actions：单测 + 打包出 `PyTray.exe`（在 Actions 运行记录的 Artifacts 里可下载）
- CNB 云原生构建：语法检查

**不会**生成正式 Release——避免每改一行就发一个版本。

### 发版：给用户下载

在代码已推到 `main` 的前提下：

```
git tag v1.2.2
git push origin main v1.2.2
```

（或分开：`git push origin main` 再 `git push origin v1.2.2`）

自动发生：

1. **GitHub**：重新跑测试和打包 → 创建 Release `v1.2.2` → 挂上 `PyTray.exe`
2. **CNB**：流水线等待 GitHub 出包（约 30 分钟内轮询）→ 创建 CNB Release → 挂上同一 exe

完成后两边都有可下载的 `PyTray.exe`。

> 标签请用 **`v` + 语义化版本**（`v1.2.2`）。CNB 流水线用 `v*` 匹配；
> 不带 `v` 的标签（如 `1.0.0`）**不会**触发 CNB 发版流水线。

### 发版后检查清单

| 检查项 | 位置 | 期望 |
|---|---|---|
| GitHub Actions | [Actions](../../actions) | `build` 绿勾 |
| GitHub Release | [Releases](../../releases) | 有目标版本与 `PyTray.exe` |
| CNB 构建 | 仓库 → 云原生构建 | `tag_push` 那条成功（`v*`） |
| CNB Release | 仓库 → Release | 有同一版本与 `PyTray.exe` |

### 常见问题（CI）

- **CNB 有构建记录但没有 Release**：看 `tag_push` 日志。若停在 `download exe from GitHub release`，
  是 GitHub 还没打完包或 Actions 失败——先确认 GitHub Release 里有没有 exe，再在 CNB 重跑该流水线
- **打标签后 CNB 完全没反应**：确认标签是 `v1.x.x`（要匹配 `v*`），且标签已推到 CNB（`git push origin <tag>`）
- **只想本地出包**：`build.bat`，见上一节

## 开发与测试

```
venv\Scripts\python.exe tests\test_units.py
venv\Scripts\python.exe tests\smoke_test.py
```

单元测试覆盖热键与色标解析、录制异常后的热键恢复和退出清理。取消录制或新组合不可用时，会重新检测旧热键是否冲突，已被占用的组合保持停用。

录制时可直接使用 Page Up、Page Down、Print Screen 和锁定键。旧配置和命令行中的 `pgdn`、`super`、`meta` 等简写仍可用。若当前键盘布局无法绑定新组合，程序会保留配置并重新检测旧组合。旧组合也无法启用时，可直接重新录制。

冒烟测试覆盖启动、主窗口显示、最小化自收托盘、热键收起目标窗口。

## 常见问题

- **托盘看不到图标**：Win11 会把新图标收进溢出区——点任务栏右下角 `^` 展开，
  或在 任务栏设置 → 其他系统托盘图标 中开启
- **启动后热键没反应**：主界面状态行会说明组合被占用，点"修改热键"换一个
- **字体版权**：界面按名称引用 Windows 系统自带 Segoe UI Variable，
  不分发、不内嵌任何字体文件，无版权问题
- **彻底卸载**：退出程序后删除 PyTray.exe / 项目文件夹即可，不写注册表、无残留

## 许可

[MIT](LICENSE)。本项目未使用 RBTray 的任何代码；向其作者致敬（见[致敬](#致敬)）。
