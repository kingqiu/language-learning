---
name: paper-spelling-video
description: 将用户教材词表中的一个英文词条做成有故事、英文发音、遮字默写和自查的五年级纸艺短视频。在本技能或单词视频制作对话中，只给一个词即可启动。
---

# 纸艺单词拼写课

家长输入教材词表中的英文词条。孩子能独立看懂小故事，看到整词和一个可核实的拼写难点，再听词、遮字、用纸笔写下，最后核对答案。沿用中文引导、自然英语示范、竖屏纸艺和 10 秒默写。一条成片常规约 50 秒，上限 60 秒。

## 正常入口

在用户当前项目或选定的输出位置运行如下命令。将 `<skill>` 替换成本文件所在目录。只提供一个词时直接制作，保留教材原有的大小写、空格、连字符与标点。

```sh
python3 "<skill>/scripts/generate.py" "museum"
```

程序先从自带的 [五年级教材词表](assets/textbook.json) 核对词形、单元和释义，再用 Codex 编剧。场景、道具、角色动作、词卡和强调的字母都来自本词教案。配音完成后按音频实长排镜头，生成 1080×1920、30 fps 的 H.264/AAC MP4 与一张预览图，校验合格后交付。默认位置是调用目录下的 `outputs/儿童单词纸艺视频生成器/样片/`。可用 `--out-dir` 和 `--work-dir` 指定目录。重复执行同一输入可接续已有任务和配音；遇到同名旧成片会保留并另存。

词表含 Unit 1–8 及 Proper nouns，共 163 个可见条目。完整短语或专名用引号传入。词表未命中时，告诉用户可选的近似条目，让其决定，随后再合成。可用 `--lookup` 单独查教材。

## 编剧与续作

默认编剧使用已登录的 `codex exec` 生成结构化教案。若宿主没有此 CLI 或编剧服务不可用，**当前 Agent 自行完成编剧**：用同一入口加 `--director-prompt` 取得教材条目、导演规则和 JSON 结构，按规则创作、将 JSON 写到本次工作目录，再执行 `generate.py "词条" --plan <JSON路径>`。无需家长另写脚本。需要单独审稿时用 `--plan-only`。

一条故事只教本条教材义项。核对重点在完整词里的位置和大小写。只有真实的组成词才拆开讲；人为设计的联想要让孩子明白是这个词的记忆提示。让纸偶和道具实际完成故事动作，保持台词与所选场景一致。科目名、句型或复杂专名可用纸卡、书本或标牌演示原词的书写。详细编剧与场景约定见 [导演提示](references/story-director.md)。

## 运行环境

- Python 3.11 或更高版本、Pillow、NumPy、Playwright、Chrome 或 Chromium，以及 PATH 中的 FFmpeg、ffprobe；系统需要可显示中文的字体。Python 包可用 `python3 -m pip install Pillow numpy playwright` 在目标虚拟环境中安装。默认使用 Codex CLI 的既有登录。PaperCraft 和 Three.js 的渲染源码、版本和许可随包提供，画面生成在本机完成。
- 默认优先使用配置好的 ListenHub 生成双语声音。在环境变量或当前项目的 `.env` 配置 `LISTENHUB_API_KEY` 和服务给定的 `LISTENHUB_BASE_URL`；也可指定 `PAPER_SPELLING_ENV_FILE`。若经常切换项目，可在 `~/.config/paper-spelling-video/settings.json` 的 `voice_env_file` 留下既有配音配置文件的路径；当前项目没有配音凭据时会自动复用。也可在环境中配置钥匙串，在 macOS 指定 `LISTENHUB_KEYCHAIN_SERVICE` 即可。请将凭据保存在技能目录之外。可选 `LISTENHUB_ZH_SPEAKER_ID`、`LISTENHUB_EN_SPEAKER_ID`。ListenHub 可能按服务计费。没有对应凭据时，macOS 可自动使用中英文系统音色，也可显式指定 `--engine say`。实际引擎和声音保存在这次的 `timing.json`。
- 本地缓存包含素材、教案和时间线。已取得 ListenHub 原任务 ID 时，重跑会继续查询该任务。若提交时断线且无任务 ID，先从服务找回原任务，按报错中的工作目录用 `narrate.py --resume-id` 恢复，再继续正常入口，避免重复付费。

## 交付检查

使用程序输出的最终 MP4 和预览路径。播放或从 MP4 抽查纸艺动作、目标词全貌、难点、自查；默写从末次整词示范结束算起，完整 10 秒内画面与声音都不给答案，揭晓后逐字核对。区分“样片能播、练习可用”和孩子的实际学习效果。
