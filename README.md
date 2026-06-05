# BrowserOSCLI 使用说明（中文）

BrowserOSCLI 是一个**命令行工具（CLI）**，用于通过 BrowserOS 页面能力执行**网页测试、页面观察、交互验证**以及相关诊断。

> 当前推荐入口命令：`browseros-cli`

---

## 这是什么工具

你可以把 BrowserOSCLI 理解为：

- 一个给用户直接用的命令行入口；
- 一个偏向**网页测试 / 页面读取 / 交互验证**的统一操作台；
- 负责把命令（例如 `doctor`、`page`、`tab`、`action`）转成 BrowserOS 页面工具调用；
- 帮你做基本连通性检查、可用性检查，并给出结构化输出（支持 `--json`）。

它是现在统一对外的 CLI 入口，面向 BrowserOS 页面工具体系，聚焦网页测试、读页观察与交互验证。

---

## 推荐入口：为什么是 `browseros-cli`

请优先使用：

```bash
browseros-cli ...
```

### 为什么不要用 `browserOS`

1. **当前项目已明确对外脚本名是 `browseros-cli`**（见项目入口配置）。
2. `browserOS` 这种写法会引入**大小写差异**问题：
  - Linux/macOS shell 对大小写敏感；
  - `browserOS`、`browseros`、`BrowserOS` 可能被当成不同命令。
3. 对外命令与帮助信息都以 `browseros-cli` 为准，减少不同写法带来的混淆。

结论：**统一只记 `browseros-cli`**，最稳。

---

## 快速开始

### 1) 进入项目并安装（开发态）

```bash
cd /home/yankeeting/.openclaw/projects/BrowserOSCLI
python3 -m pip install -e .
```

安装后可直接使用 `browseros-cli`。

> 如果你还没安装，也可以临时用：
>
> ```bash
> python3 -m browseros_cli --help
> ```

### 2) 先跑健康检查

```bash
browseros-cli doctor
browseros-cli health
browseros-cli ping
```

推荐顺序：`doctor -> health -> ping`。

### 3) 查看可用工具

```bash
browseros-cli tools list
```

### 4) 先用高层读页验证主链路

```bash
browseros-cli page --op read
```

复杂站点建议优先用 `page --op read` 验证读取效果。这个高层读页会按“**增强快照 -> DOM 读取 -> 页面内容读取**”的顺序尽量提取可读内容，比直接手动拼装底层调用更适合作为首个页面观察入口。

---

## 常用命令示例

以下命令均为当前 CLI 已实现入口。

### 诊断 / 连通性

```bash
browseros-cli doctor
browseros-cli health
browseros-cli ping
```

### 工具发现

```bash
browseros-cli tools list
```

### 页面读取 / 标签页 / 窗口

```bash
browseros-cli page --op read
browseros-cli page
browseros-cli tab
browseros-cli window
```

### 动作执行

```bash
browseros-cli action --selector "#login-button"
```

### 历史记录 / 书签

```bash
browseros-cli history
browseros-cli history --query "openclaw"
browseros-cli bookmark
```

### 通用工具调用

```bash
browseros-cli call get_active_page --args '{}'
browseros-cli call click --args '{"page":"current","selector":"#submit"}'
```

### 常用全局参数

```bash
browseros-cli --json doctor
browseros-cli --timeout 10 ping
browseros-cli --debug tools list
```

---

## 常见问题排查

### 1) `browseros-cli: command not found`

可能原因：没安装入口脚本，或 PATH 未包含安装位置。

可按顺序检查：

1. 在项目目录执行安装：
  ```bash
  python3 -m pip install -e .
  ```
2. 临时改用模块方式：
  ```bash
  python3 -m browseros_cli --help
  ```
3. 确认你在当前 Python 环境（虚拟环境）里执行命令。

---

### 2) X server / `$DISPLAY` 相关错误

如果后端需要图形浏览器环境，而当前会话没有可用显示，可能报 `$DISPLAY` 或 X server 错误。

建议：

- 先跑 `browseros-cli doctor` 看诊断信息；
- 确认当前运行环境是否支持图形会话（本地桌面、Xvfb、或你自己的远程图形方案）；
- 在无图形环境下，不要期待所有浏览器操作都可执行。

---

### 3) 页面能力未就绪

CLI 会先检查本地 BrowserOS 页面能力是否处于可用状态；如果当前环境还没就绪，会明确报出未就绪。

建议：

1. 先执行：
  ```bash
  browseros-cli doctor
  ```
2. 再执行：
  ```bash
  browseros-cli health
  browseros-cli ping
  ```
3. 如果仍失败，优先根据 `doctor` 输出继续定位当前 BrowserOS 环境状态。

---

### 4) 文档或命令写法不一致

如果你看到其他资料中的命令写法与这里不同，请按下面原则处理：

- **以本项目 CLI 实际命令为准**（`browseros-cli --help`）。
- **优先当前 CLI 用法**，从 `doctor / health / ping / tools list / page` 这些命令开始。

---

## 面向用户的架构说明（简版）

当前路线可以理解为：

1. 你执行 `browseros-cli`；
2. CLI 将命令映射为 BrowserOS 页面工具调用（如健康检查、标签页、页面读取、动作执行）；
3. CLI 会自动解析并连接当前可用的 BrowserOS 页面能力；
4. 对你来说，重点是：**统一通过 CLI 做网页测试 / 页面观察 / 交互验证**。

---

## 一条最短推荐路径

```bash
browseros-cli doctor
browseros-cli health
browseros-cli ping
browseros-cli tools list
browseros-cli page --op read
```

如果这几步通了，说明你的 BrowserOS 主链路、工具发现能力，以及基础页面读取能力通常已经可用。

后续如果要做更细的交互验证，再继续用：

```bash
browseros-cli call <tool_name> --args '{...}'
```

也就是：**先诊断，再发现工具，再高层读页，最后再下钻到精细动作**。