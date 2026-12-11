# 纸艺英语学习短片

输入一个教材词条，生成一条五年级孩子可以独立观看的竖屏英语短片。两套 Codex Skill 都有中文引导、英文示范和纸艺小故事。选择哪一套，取决于你希望孩子**写对单词**还是**开口说出整句**。

## 选一个 Skill，先看样片

| 你想练什么 | 孩子会怎么练 | 样片 |
| --- | --- | --- |
| **听到单词，能自己写出来** | **纸艺单词拼写课** `paper-spelling-video`。先看故事、听单词并找出易错的拼写，再遮住英文，留 10 秒纸笔默写，最后揭晓答案。 | [下载 MP4 · Unit 4 `waterfall`（53 秒）](https://github.com/kingqiu/language-learning/releases/download/demo-v1/waterfall-spelling.mp4) |
| **看到生活情境，能自己说出一句话** | **纸艺情境句** `paper-sentence-video`。先听角色说一句自然的英语，分段跟读。回到同一场景后，撤下英文，让孩子自己说，再听整句核对。 | [下载 MP4 · Unit 6 `rubbish`（约 40 秒）](https://github.com/kingqiu/language-learning/releases/download/demo-v1/rubbish-sentence.mp4) |

`waterfall` 示范如何从故事进入遮字默写。`rubbish` 的目标句是 **Please put the rubbish in the bin.**，画面回到同桌准备离开的时候，留出 8 秒让孩子自己提醒同桌。点击上表可下载视频，打开 MP4 即可播放。

## 安装

以下命令适用于 macOS 和 Linux 的终端。请先安装 Python 3.11+、FFmpeg（包括 `ffprobe`）和支持中文的系统字体。下面的命令会准备 Python 环境并安装渲染所需的 Chromium。

```sh
git clone https://github.com/kingqiu/language-learning.git
cd language-learning

python3 -m venv .venv
. .venv/bin/activate
python -m pip install Pillow numpy playwright
python -m playwright install chromium
```

在同一个仓库目录下，把所需 Skill 链接到 Codex 的用户级目录。下面会安装两个入口，也可从 `for` 那行删掉暂时用不到的名称。已有同名入口时，命令会跳过。保留这个克隆目录，日后可在其中运行 `git pull --ff-only` 更新。

```sh
mkdir -p "$HOME/.agents/skills"
for skill in paper-spelling-video paper-sentence-video; do
  destination="$HOME/.agents/skills/$skill"
  if [ ! -e "$destination" ] && [ ! -L "$destination" ]; then
    ln -s "$(pwd -P)/skills/$skill" "$destination"
  fi
done
```

**配音**可使用 ListenHub。在生成项目的 `.env` 或运行环境中设置 `LISTENHUB_API_KEY` 和服务提供的 `LISTENHUB_BASE_URL`。Mac 也可以使用系统的 `say` 生成双语音频，请确认已安装中英文声音。默认音色是 `Tingting` 和 `Samantha`，可运行 `say -v '?'` 查看。

## 在 Codex 里调用

打开要保存视频的项目，新建会话并输入 `$`。从列表选择对应 Skill，再输入词条。以下两条分别生成拼写课和情境句。

```text
$paper-spelling-video waterfall
$paper-sentence-video rubbish
```

两套 Skill 都内置同一份五年级词表，覆盖 Unit 1–8 和附录专名，合计 163 项。可以输入词表里的单词、完整短语或专名。情境句默认根据课内词义编一句生活英语。如果想练课文原句，可以和词条一起提供，例如 `$paper-sentence-video rubbish，使用原句 “Please put the rubbish in the bin.”`。

## 直接运行脚本

在仓库目录中激活前面创建的 `.venv`，再执行对应命令。遇到需要自动编剧的词条时，脚本使用已登录的 Codex CLI。情境句的 `rubbish` 样课自带教案，可以直接渲染。两个入口都可加 `--lookup` 只查教材。

```sh
python skills/paper-spelling-video/scripts/generate.py waterfall
python skills/paper-sentence-video/scripts/generate.py rubbish
```

生成成功后，终端会输出 MP4 和预览图的实际路径。默认放在调用目录的 `outputs/` 下，也可用 `--out-dir` 指定位置。在 Mac 上想显式使用系统配音，可以在命令后加 `--engine say`。指定整句用 `--sentence "Please put the rubbish in the bin."`。

更多选项见[纸艺单词拼写课说明](skills/paper-spelling-video/SKILL.md)和[纸艺情境句说明](skills/paper-sentence-video/SKILL.md)。Codex 的目录位置见[官方 Skill 安装说明](https://developers.openai.com/api/reference/cli)。

第三方渲染组件的来源和 MIT 许可证随每个 Skill 放在 `assets/stage/vendor/`。两个 Skill 的正式更新发布在本仓库的 `main` 分支。
