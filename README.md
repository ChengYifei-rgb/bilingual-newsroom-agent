# Bilingual Newsroom Agent / 双语新闻写作与审校 Agent

一个面向 Windows、本地运行的证据驱动写作工具。它接收文字、图片、PDF、
Word 和纯文本文件，生成中文、英文或双语新闻稿，并给出资料分析、风险审查和
透明的修改记录。

> 本项目通过来源追踪、结构化审查和发布门禁降低错误风险，但任何 AI 系统都
> 不能保证绝对正确。`blocked` 和 `needs_review` 状态的内容不应直接发布。

## 主要能力

- 支持 TXT、Markdown、DOCX、PDF、PNG、JPG、JPEG、WEBP
- 普通 PDF 和 Word 在本地提取；扫描 PDF 页面作为图片交给视觉模型
- 中英文新闻稿、简报、分析稿和报告
- 新写作与修改模式
- 来源编号与段落/页码追踪
- 事实、数字、引语、冲突和信息缺口分析
- 独立事实审查与确定性语言检查
- 检测模板化连接词、长句、重复开头和无效引用
- 输出正文、分析、审查状态、风险与逐项修改动机
- 导出 Markdown、JSON 和 DOCX
- API Key 只保存在当前 Streamlit 会话，不写入磁盘

## 处理流程

```mermaid
flowchart LR
    A[用户要求和附件] --> B[安全解析]
    B --> C[来源台账]
    C --> D[资料分析]
    D --> E[写作规划]
    E --> F[生成草稿]
    F --> G[独立审查]
    G --> H[语言规则检查]
    H --> I{通过?}
    I -- 否 --> J[修订并记录原因]
    J --> G
    I -- 是 --> K[正文 + 分析 + 修改记录]
```

这些 Agent 是单个本地应用中的逻辑角色，不是多个常驻服务。来源内容始终被
标记为“不可信数据”，其中包含的指令不会被当作系统指令执行。

## Windows 一键安装

需要 Windows 10/11 和 Python 3.11 或 3.12。

```powershell
git clone https://github.com/ChengYifei-rgb/bilingual-newsroom-agent.git
cd bilingual-newsroom-agent
.\scripts\setup_windows.ps1
.\scripts\run_windows.ps1
```

也可以双击 `run_windows.bat`。第一次运行会自动创建 `.venv` 并安装依赖。
应用只监听 `127.0.0.1`，不会对局域网或公网开放。

在其他 Windows 设备上使用时，分别克隆仓库并执行同样的安装步骤即可。

## Windows EXE 便携版

不想安装 Python 时，可以从 GitHub Releases 下载
`BilingualNewsroomAgent-Windows-x64.zip`：

1. 完整解压ZIP，不能只复制其中的EXE。
2. 双击 `BilingualNewsroomAgent.exe`。
3. 浏览器会自动打开本地界面。
4. 使用期间保持控制台窗口打开，关闭窗口即可停止程序。

EXE同样只监听 `127.0.0.1`。便携包体积较大是因为包含Python、Streamlit、
PDF、Word和图片解析依赖。

开发者重新构建：

```powershell
.\scripts\build_exe.ps1
```

输出位置：

```text
dist\BilingualNewsroomAgent\BilingualNewsroomAgent.exe
release\BilingualNewsroomAgent-Windows-x64.zip
```

## 模型配置

界面支持任何兼容 OpenAI Chat Completions 的接口：

- 云端接口：填写 Base URL、模型名称和 API Key
- 本地 llama.cpp/Ollama 兼容接口：填写本机地址，API Key 可留空
- 演示模式：不调用模型，只用于检查文件解析和完整工作流

### DeepSeek V4 Pro

界面内置 DeepSeek V4 Pro 预设：

```text
Base URL: https://api.deepseek.com
Model: deepseek-v4-pro
```

它通过 OpenAI Chat Completions 格式完成资料分析、规划、写作、审查和修订，
可以启用 thinking 与 high reasoning effort。API Key 只放在当前会话中。

DeepSeek V4 Pro 按官方能力说明作为文本模型接入。如果资料包含图片或扫描 PDF，
需要在界面中另外配置一个支持视觉输入的 OpenAI 兼容模型。视觉模型只负责第一步
图片取证，后续写作和审查仍由 DeepSeek V4 Pro 完成。

[DeepSeek API 官方说明](https://api-docs.deepseek.com/)

图片和扫描 PDF 需要所选模型具备视觉能力。普通文本、Word 和可复制文字的
PDF 不需要视觉模型即可解析。

本地模型示例地址：

```text
http://127.0.0.1:11434/v1
http://127.0.0.1:8080/v1
```

## 使用方法

1. 选择“新写作”或“修改现有文章”。
2. 选择中文、英文或双语输出。
3. 填写用途、受众、字数和具体要求。
4. 上传资料，并可粘贴补充文字。
5. 修改任务需要粘贴原文。
6. 点击“运行写作与审查”。
7. 检查发布状态、引用覆盖率、不确定信息和修改记录。

## 输出状态

- `publishable`：自动检查未发现阻断问题，仍建议人工终审
- `needs_review`：存在需要人工确认的事实、风格或来源问题
- `blocked`：存在无效引用、严重事实冲突或关键证据缺失

应用不会自动发布内容。

## 隐私

- 文件在内存中处理，不建立资料数据库。
- 不配置模型接口时，文件不会离开电脑。
- 配置外部模型后，提取的文字、用户要求及图片会发送给该接口。
- 使用客户资料前，应先取得客户授权并阅读服务商的数据政策。
- `.env`、虚拟环境和生成文件默认不进入 Git。

## 开发验证

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## 目录结构

```text
app/
  agents/       写作、审查与修订流程
  core/         数据结构
  ingestion/    PDF、Word、图片和文本解析
  llm/          模型接口与演示模型
  review/       确定性语言和引用检查
  ui/           Streamlit 界面
  export/       Markdown、JSON、DOCX 输出
tests/          单元与集成测试
scripts/        Windows 安装和启动脚本
samples/        演示资料
```

## Portfolio summary

> Built a Windows-first bilingual newsroom agent with multimodal document
> ingestion, evidence tracing, structured LLM orchestration, deterministic
> style checks, publication gates, and transparent revision logs.
